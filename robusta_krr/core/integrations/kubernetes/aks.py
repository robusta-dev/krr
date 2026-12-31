from __future__ import annotations

import logging
import math
from typing import TYPE_CHECKING, Any, Iterable, Optional

from robusta_krr.utils.object_like_dict import ObjectLikeDict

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
    if isinstance(mapping, ObjectLikeDict):
        return dict(mapping.__dict__)
    if isinstance(mapping, dict):
        return mapping
    items_fn = getattr(mapping, "items", None)
    if callable(items_fn):
        return dict(items_fn())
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


def combine_aks_pool_matches(matches: Iterable[dict[str, int]]) -> dict[str, int]:
    """Combine system-pool matches across multiple pods/jobs; return {} if any member is unconfined."""
    match_list = list(matches)
    if not match_list or any(not match for match in match_list):
        return {}
    return {pool: count for match in match_list for pool, count in match.items()}


def _get_pod_specs(item: Any, kind: str) -> list[Any]:
    spec = getattr(item, "spec", None)
    if kind == "CronJob":
        job_template = _get_attr(spec, "job_template", "jobTemplate")
        spec = getattr(job_template, "spec", None)
    elif kind == "StrimziPodSet":
        pods = list(getattr(spec, "pods", None) or [])
        return [getattr(pod, "spec", None) for pod in pods]

    template = getattr(spec, "template", None)
    if template is None:
        template = getattr(item, "_resolved_template", None)
    return [getattr(template, "spec", None)]


def _match_term_pools(
    term: Any,
    candidate_pools: set[str],
    allows_non_system: bool,
    system_pool_names: set[str],
) -> tuple[set[str], bool]:
    expressions = list(_get_attr(term, "match_expressions", "matchExpressions") or [])
    term_pools = set(candidate_pools)
    term_allows_non_system = allows_non_system
    in_by_key: dict[str, set[str]] = {}
    notin_by_key: dict[str, set[str]] = {}
    absent_keys: set[str] = set()

    for expr in expressions:
        key = getattr(expr, "key", None)
        operator = getattr(expr, "operator", None)
        values = set(getattr(expr, "values", None) or [])

        if key == AKS_SYSTEM_MODE_LABEL:
            if operator == "In":
                if "system" not in values:
                    term_pools = set()
                if values <= {"system"}:
                    term_allows_non_system = False
            elif operator == "NotIn" and "system" in values:
                term_pools = set()
            elif operator == "DoesNotExist":
                term_pools = set()
        elif key in (AKS_AGENTPOOL_LABEL, AKS_LEGACY_AGENTPOOL_LABEL):
            if operator == "In":
                in_by_key[key] = (in_by_key[key] & values) if key in in_by_key else set(values)
            elif operator == "NotIn":
                notin_by_key.setdefault(key, set()).update(values)
            elif operator == "DoesNotExist":
                absent_keys.add(key)

    if any(key in in_by_key for key in absent_keys):
        return set(), False

    for notin_vals in notin_by_key.values():
        term_pools -= notin_vals

    combined_in_pools: Optional[set[str]] = None
    for key, in_vals in in_by_key.items():
        effective_vals = in_vals - notin_by_key.get(key, set())
        term_pools &= effective_vals
        combined_in_pools = effective_vals if combined_in_pools is None else (combined_in_pools & effective_vals)

    if combined_in_pools is not None and combined_in_pools <= system_pool_names:
        term_allows_non_system = False

    return term_pools, term_allows_non_system


def _match_pod_spec_pools(
    pod_spec: Any,
    system_pools: dict[str, int],
    all_nodes_system: bool,
) -> dict[str, int]:
    system_pool_names = set(system_pools)
    candidate_pools = set(system_pool_names)
    allows_non_system = not all_nodes_system

    node_selector = _as_dict(_get_attr(pod_spec, "node_selector", "nodeSelector"))

    mode = node_selector.get(AKS_SYSTEM_MODE_LABEL)
    if mode is not None:
        if mode != "system":
            return {}
        allows_non_system = False

    for pool_label in (AKS_AGENTPOOL_LABEL, AKS_LEGACY_AGENTPOOL_LABEL):
        if pool_label in node_selector:
            explicit_pool = node_selector[pool_label]
            if explicit_pool not in system_pools:
                return {}
            candidate_pools &= {explicit_pool}
            allows_non_system = False

    if not candidate_pools:
        return {}

    affinity = getattr(pod_spec, "affinity", None)
    node_affinity = _get_attr(affinity, "node_affinity", "nodeAffinity")
    required = _get_attr(
        node_affinity,
        "required_during_scheduling_ignored_during_execution",
        "requiredDuringSchedulingIgnoredDuringExecution",
    )
    terms = list(_get_attr(required, "node_selector_terms", "nodeSelectorTerms") or [])

    if terms:
        evaluated = [_match_term_pools(term, candidate_pools, allows_non_system, system_pool_names) for term in terms]
        allows_non_system = any(term_non_sys for _, term_non_sys in evaluated)
        candidate_pools = set().union(*(term_pools for term_pools, _ in evaluated))

    if allows_non_system or not candidate_pools:
        return {}

    return {name: system_pools[name] for name in candidate_pools}


def match_aks_system_pools(
    item: Any,
    kind: str,
    system_pools: dict[str, int],
    all_nodes_system: bool,
) -> dict[str, int]:
    """Return matching AKS system node pools (pool name -> node count) for a workload."""
    if not system_pools:
        return {}

    pod_specs = _get_pod_specs(item, kind)
    return combine_aks_pool_matches(
        _match_pod_spec_pools(pod_spec, system_pools, all_nodes_system) for pod_spec in pod_specs
    )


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
    affected_pools: dict[tuple[str, str, int], set[tuple[Optional[str], str, str, str]]] = {}

    for scan in scans:
        pools = getattr(scan.object, "_aks_system_pools", None)
        if not pools or not all(count <= AKS_SYSTEM_POOL_MIN_NODES for count in pools.values()):
            continue
        if not has_request_reduction(scan):
            continue

        scan.object.add_warning(AKS_SYSTEM_POOL_WARNING)
        workload_key = (scan.object.cluster, scan.object.namespace, scan.object.kind, scan.object.name)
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
