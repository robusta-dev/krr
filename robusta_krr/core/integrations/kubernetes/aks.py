from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Iterable, Optional

if TYPE_CHECKING:
    from robusta_krr.core.models.result import ResourceScan

logger = logging.getLogger("krr")

AKS_SYSTEM_MODE_LABEL = "kubernetes.azure.com/mode"
AKS_AGENTPOOL_LABEL = "kubernetes.azure.com/agentpool"
AKS_LEGACY_AGENTPOOL_LABEL = "agentpool"
AKS_SYSTEM_POOL_MIN_NODES = 2
AKS_SYSTEM_POOL_WARNING = "AKSSystemPoolMinNodeFloor"


def _get_attr(obj: Any, snake: str, camel: Optional[str] = None) -> Any:
    if obj is None:
        return None
    value = getattr(obj, snake, None)
    if value is None and camel is not None:
        value = getattr(obj, camel, None)
    return value


def _as_dict(mapping: Any) -> dict[str, Any]:
    if mapping is None:
        return {}
    if isinstance(mapping, dict):
        return mapping
    if hasattr(mapping, "items"):
        return dict(mapping.items())
    return {}


def extract_aks_system_node_pools(nodes: Iterable[Any]) -> tuple[dict[str, int], bool]:
    """Count AKS system node pools keyed by pool name and whether all nodes are system nodes."""
    system_pools: dict[str, int] = {}
    total_nodes = 0
    system_nodes = 0

    for node in nodes:
        total_nodes += 1
        metadata = getattr(node, "metadata", None)
        labels = _as_dict(getattr(metadata, "labels", None))
        if labels.get(AKS_SYSTEM_MODE_LABEL) != "system":
            continue

        system_nodes += 1
        pool_name = labels.get(AKS_AGENTPOOL_LABEL) or labels.get(AKS_LEGACY_AGENTPOOL_LABEL) or "system"
        system_pools[pool_name] = system_pools.get(pool_name, 0) + 1

    all_nodes_system = total_nodes > 0 and system_nodes == total_nodes
    return system_pools, all_nodes_system


def _get_pod_spec(item: Any, kind: str) -> Any:
    spec = getattr(item, "spec", None)
    if kind == "CronJob":
        job_template = _get_attr(spec, "job_template", "jobTemplate")
        spec = getattr(job_template, "spec", None)
    elif kind == "StrimziPodSet":
        pods = getattr(spec, "pods", None)
        return getattr(pods[0], "spec", None) if pods else None

    template = getattr(spec, "template", None)
    return getattr(template, "spec", None)


def _match_term_pools(term: Any, system_pool_names: set[str]) -> Optional[set[str]]:
    expressions = _get_attr(term, "match_expressions", "matchExpressions") or []
    matched: Optional[set[str]] = None

    for expr in expressions:
        key = getattr(expr, "key", None)
        operator = getattr(expr, "operator", None)
        values = set(getattr(expr, "values", None) or [])

        if key == AKS_SYSTEM_MODE_LABEL:
            if operator == "In" and values == {"system"}:
                matched = set(system_pool_names) if matched is None else matched & system_pool_names
            elif operator == "In":
                return None
        elif key in (AKS_AGENTPOOL_LABEL, AKS_LEGACY_AGENTPOOL_LABEL):
            if operator == "In" and values and values.issubset(system_pool_names):
                matched = values if matched is None else matched & values
            elif operator == "In":
                return None

    return matched or None


def match_aks_system_pools(
    item: Any,
    kind: str,
    system_pools: dict[str, int],
    all_nodes_system: bool,
) -> dict[str, int]:
    """Return matching AKS system node pools (pool name -> node count) for a workload."""
    if not system_pools:
        return {}

    pod_spec = _get_pod_spec(item, kind)
    node_selector = _as_dict(_get_attr(pod_spec, "node_selector", "nodeSelector"))

    explicit_pool = node_selector.get(AKS_AGENTPOOL_LABEL) or node_selector.get(AKS_LEGACY_AGENTPOOL_LABEL)
    if explicit_pool is not None:
        return {explicit_pool: system_pools[explicit_pool]} if explicit_pool in system_pools else {}

    mode = node_selector.get(AKS_SYSTEM_MODE_LABEL)
    if mode is not None and mode != "system":
        return {}

    affinity = getattr(pod_spec, "affinity", None)
    node_affinity = _get_attr(affinity, "node_affinity", "nodeAffinity")
    required = _get_attr(
        node_affinity,
        "required_during_scheduling_ignored_during_execution",
        "requiredDuringSchedulingIgnoredDuringExecution",
    )
    terms = _get_attr(required, "node_selector_terms", "nodeSelectorTerms") or []

    if terms:
        system_pool_names = set(system_pools)
        term_matches = [_match_term_pools(term, system_pool_names) for term in terms]
        if all(match is not None for match in term_matches):
            matched_names: set[str] = set().union(*term_matches)  # type: ignore[arg-type]
            return {name: system_pools[name] for name in matched_names}

    if mode == "system" or all_nodes_system:
        return dict(system_pools)

    return {}


def has_request_reduction(scan: ResourceScan) -> bool:
    """Return True when KRR recommends lowering CPU or memory requests below current values."""
    for resource_type, recommended in scan.recommended.requests.items():
        current = scan.object.allocations.requests.get(resource_type)
        rec_value = recommended.value if hasattr(recommended, "value") else recommended
        if (
            isinstance(current, (int, float))
            and not isinstance(current, bool)
            and isinstance(rec_value, (int, float))
            and not isinstance(rec_value, bool)
            and not math.isnan(current)
            and not math.isnan(rec_value)
            and rec_value < current
        ):
            return True
    return False


def apply_aks_system_pool_warnings(scans: Iterable[ResourceScan]) -> None:
    """Tag affected scans and log one warning per AKS system pool at or below the 2-node floor."""
    affected_pools: dict[tuple[str, str, int], set[tuple[Optional[str], str, str]]] = {}

    for scan in scans:
        pools = getattr(scan.object, "_aks_system_pools", None)
        if not pools or not all(count <= AKS_SYSTEM_POOL_MIN_NODES for count in pools.values()):
            continue
        if not has_request_reduction(scan):
            continue

        scan.object.add_warning(AKS_SYSTEM_POOL_WARNING)
        workload_key = (scan.object.cluster, scan.object.namespace, scan.object.name)
        cluster_key = scan.object.cluster or ""
        for pool_name, node_count in pools.items():
            affected_pools.setdefault((cluster_key, pool_name, node_count), set()).add(workload_key)

    multi_cluster = len({cluster for (cluster, _, _) in affected_pools if cluster}) > 1
    for (cluster, pool_name, node_count), workloads in sorted(affected_pools.items()):
        node_label = "node" if node_count == 1 else "nodes"
        workload_count = len(workloads)
        workload_label = "workload" if workload_count == 1 else "workloads"
        cluster_suffix = f" in cluster '{cluster}'" if multi_cluster and cluster else ""
        logger.warning(
            f"AKS system node pool '{pool_name}'{cluster_suffix} has {node_count} {node_label} "
            f"(at or below the {AKS_SYSTEM_POOL_MIN_NODES}-node HA minimum floor); "
            f"reducing pod requests for {workload_count} {workload_label} may not lower node count or node billing."
        )
