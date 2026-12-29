import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import patch

from kubernetes.client import ApiException
from rich.console import Console

from robusta_krr.core.integrations.kubernetes import ClusterLoader
from robusta_krr.core.integrations.kubernetes.aks import (
    AKS_AGENTPOOL_LABEL,
    AKS_LEGACY_AGENTPOOL_LABEL,
    AKS_SYSTEM_MODE_LABEL,
    AKS_SYSTEM_POOL_WARNING,
    apply_aks_system_pool_warnings,
    extract_aks_system_node_pools,
    match_aks_system_pools,
)
from robusta_krr.core.models.allocations import ResourceAllocations, ResourceType
from robusta_krr.core.models.config import Config
from robusta_krr.core.models.objects import K8sObjectData, PodData
from robusta_krr.core.models.result import ResourceScan, Result, StrategyData
from robusta_krr.formatters.table import table
from robusta_krr.utils.object_like_dict import ObjectLikeDict


def _make_node(labels):
    return SimpleNamespace(metadata=SimpleNamespace(labels=labels))


def _make_deployment(node_selector=None, terms=None):
    node_affinity = (
        SimpleNamespace(required_during_scheduling_ignored_during_execution=SimpleNamespace(node_selector_terms=terms))
        if terms is not None
        else None
    )
    affinity = SimpleNamespace(node_affinity=node_affinity) if node_affinity is not None else None
    pod_spec = SimpleNamespace(node_selector=node_selector, affinity=affinity)
    return SimpleNamespace(spec=SimpleNamespace(template=SimpleNamespace(spec=pod_spec)))


def _make_scan(
    *,
    cluster="aks-prod",
    name="coredns",
    container="coredns",
    kind="Deployment",
    current_cpu="500m",
    recommended_cpu="100m",
    current_mem="256Mi",
    recommended_mem="256Mi",
    system_pools=None,
):
    obj = K8sObjectData(
        cluster=cluster,
        name=name,
        container=container,
        pods=[PodData(name=f"{name}-0", deleted=False)],
        namespace="kube-system",
        kind=kind,
        allocations=ResourceAllocations(
            requests={ResourceType.CPU: current_cpu, ResourceType.Memory: current_mem},
            limits={ResourceType.CPU: None, ResourceType.Memory: current_mem},
        ),
    )
    obj._aks_system_pools = dict(system_pools or {})
    recommendation = ResourceAllocations(
        requests={ResourceType.CPU: recommended_cpu, ResourceType.Memory: recommended_mem},
        limits={ResourceType.CPU: None, ResourceType.Memory: recommended_mem},
    )
    return ResourceScan.calculate(obj, recommendation)


def test_extract_aks_system_node_pools():
    assert extract_aks_system_node_pools([]) == ({}, False)

    non_aks = [_make_node({"kubernetes.io/os": "linux"}), _make_node(None)]
    assert extract_aks_system_node_pools(non_aks) == ({}, False)

    single_system = [
        _make_node({AKS_SYSTEM_MODE_LABEL: "system", AKS_AGENTPOOL_LABEL: "nodepool1"}),
        _make_node({AKS_SYSTEM_MODE_LABEL: "system", AKS_AGENTPOOL_LABEL: "nodepool1"}),
    ]
    assert extract_aks_system_node_pools(single_system) == ({"nodepool1": 2}, True)

    mixed_with_legacy = [
        _make_node({AKS_SYSTEM_MODE_LABEL: "system", AKS_LEGACY_AGENTPOOL_LABEL: "syslegacy"}),
        _make_node({AKS_SYSTEM_MODE_LABEL: "system"}),
        _make_node({AKS_SYSTEM_MODE_LABEL: "user", AKS_AGENTPOOL_LABEL: "userpool"}),
        _make_node(None),
    ]
    assert extract_aks_system_node_pools(mixed_with_legacy) == ({"syslegacy": 1, "system": 1}, False)


def test_match_aks_system_pools_selectors_and_affinity():
    pools = {"sys1": 2, "sys2": 3}

    assert match_aks_system_pools(_make_deployment(), "Deployment", {}, False) == {}
    assert match_aks_system_pools(_make_deployment(), "Deployment", pools, False) == {}
    assert match_aks_system_pools(_make_deployment(), "Deployment", {"sys1": 2}, True) == {"sys1": 2}

    assert (
        match_aks_system_pools(
            _make_deployment(node_selector={AKS_SYSTEM_MODE_LABEL: "system"}), "Deployment", pools, False
        )
        == pools
    )
    assert (
        match_aks_system_pools(
            _make_deployment(node_selector={AKS_SYSTEM_MODE_LABEL: "user"}), "Deployment", pools, False
        )
        == {}
    )
    assert match_aks_system_pools(
        _make_deployment(node_selector={AKS_AGENTPOOL_LABEL: "sys1"}), "Deployment", pools, False
    ) == {"sys1": 2}
    assert (
        match_aks_system_pools(
            _make_deployment(node_selector={AKS_AGENTPOOL_LABEL: "userpool"}), "Deployment", pools, False
        )
        == {}
    )

    sys_only_term = SimpleNamespace(
        match_expressions=[SimpleNamespace(key=AKS_SYSTEM_MODE_LABEL, operator="In", values=["system"])]
    )
    mixed_term = SimpleNamespace(
        match_expressions=[SimpleNamespace(key=AKS_SYSTEM_MODE_LABEL, operator="In", values=["system", "user"])]
    )
    assert match_aks_system_pools(_make_deployment(terms=[sys_only_term]), "Deployment", pools, False) == pools
    assert match_aks_system_pools(_make_deployment(terms=[sys_only_term, mixed_term]), "Deployment", pools, False) == {}

    rollout = ObjectLikeDict(
        {
            "spec": {
                "template": {
                    "spec": {
                        "affinity": {
                            "nodeAffinity": {
                                "requiredDuringSchedulingIgnoredDuringExecution": {
                                    "nodeSelectorTerms": [
                                        {
                                            "matchExpressions": [
                                                {
                                                    "key": AKS_AGENTPOOL_LABEL,
                                                    "operator": "In",
                                                    "values": ["sys1"],
                                                }
                                            ]
                                        }
                                    ]
                                }
                            }
                        }
                    }
                }
            }
        }
    )
    assert match_aks_system_pools(rollout, "Rollout", pools, False) == {"sys1": 2}

    cronjob = SimpleNamespace(
        spec=SimpleNamespace(
            job_template=SimpleNamespace(
                spec=SimpleNamespace(
                    template=SimpleNamespace(
                        spec=SimpleNamespace(node_selector={AKS_AGENTPOOL_LABEL: "sys1"}, affinity=None)
                    )
                )
            )
        )
    )
    assert match_aks_system_pools(cronjob, "CronJob", pools, False) == {"sys1": 2}


def test_apply_aks_system_pool_warnings_logs_once_per_pool(caplog):
    scan_a = _make_scan(name="coredns", container="coredns", system_pools={"nodepool1": 2})
    scan_b = _make_scan(name="coredns", container="sidecar", system_pools={"nodepool1": 2})
    scan_c = _make_scan(
        name="metrics-server",
        current_cpu="100m",
        recommended_cpu="100m",
        current_mem="256Mi",
        recommended_mem="128Mi",
        system_pools={"nodepool1": 2},
    )
    scan_one_node = _make_scan(name="konnectivity", system_pools={"tiny": 1})
    scan_three_nodes = _make_scan(name="large-pool-app", system_pools={"sys3": 3})
    scan_mixed_sys_pools = _make_scan(name="unpinned-sys", system_pools={"nodepool1": 2, "sys3": 3})
    scan_increase = _make_scan(
        name="grow-me", current_cpu="100m", recommended_cpu="500m", system_pools={"nodepool1": 2}
    )
    scan_unknown = _make_scan(
        name="unknown-me",
        current_cpu="500m",
        recommended_cpu=float("NaN"),
        current_mem="256Mi",
        recommended_mem=None,
        system_pools={"nodepool1": 2},
    )

    with caplog.at_level(logging.WARNING, logger="krr"):
        apply_aks_system_pool_warnings(
            [scan_a, scan_b, scan_c, scan_one_node, scan_three_nodes, scan_mixed_sys_pools, scan_increase, scan_unknown]
        )

    assert AKS_SYSTEM_POOL_WARNING in scan_a.object.warnings
    assert AKS_SYSTEM_POOL_WARNING in scan_b.object.warnings
    assert AKS_SYSTEM_POOL_WARNING in scan_c.object.warnings
    assert AKS_SYSTEM_POOL_WARNING in scan_one_node.object.warnings
    assert AKS_SYSTEM_POOL_WARNING not in scan_three_nodes.object.warnings
    assert AKS_SYSTEM_POOL_WARNING not in scan_mixed_sys_pools.object.warnings
    assert AKS_SYSTEM_POOL_WARNING not in scan_increase.object.warnings
    assert AKS_SYSTEM_POOL_WARNING not in scan_unknown.object.warnings

    messages = [record.message for record in caplog.records]
    assert len(messages) == 2
    assert "'nodepool1' has 2 nodes" in messages[0]
    assert "2 workloads" in messages[0]
    assert "'tiny' has 1 node " in messages[1]
    assert "1 workload" in messages[1]


def test_apply_aks_system_pool_warnings_separates_clusters(caplog):
    east_scan = _make_scan(cluster="aks-east", name="coredns", system_pools={"nodepool1": 2})
    west_scan = _make_scan(cluster="aks-west", name="coredns", system_pools={"nodepool1": 2})

    with caplog.at_level(logging.WARNING, logger="krr"):
        apply_aks_system_pool_warnings([east_scan, west_scan])

    assert AKS_SYSTEM_POOL_WARNING in east_scan.object.warnings
    assert AKS_SYSTEM_POOL_WARNING in west_scan.object.warnings

    messages = [record.message for record in caplog.records]
    assert len(messages) == 2
    assert "in cluster 'aks-east'" in messages[0]
    assert "1 workload" in messages[0]
    assert "in cluster 'aks-west'" in messages[1]
    assert "1 workload" in messages[1]


def _configure_krr():
    Config.set_config(
        Config(
            resources=[],
            format="table",
            show_cluster_name=False,
            strategy="simple",
            log_to_stderr=False,
            other_args={},
        )
    )


def test_table_caption_shows_aks_floor_warning_only_when_present():
    _configure_krr()
    warned_scan = _make_scan(system_pools={"nodepool1": 2})
    apply_aks_system_pool_warnings([warned_scan])
    warned_result = Result(scans=[warned_scan], strategy=StrategyData(name="simple", settings={}))

    plain_scan = _make_scan(system_pools={"sys3": 3})
    apply_aks_system_pool_warnings([plain_scan])
    plain_result = Result(scans=[plain_scan], strategy=StrategyData(name="simple", settings={}))

    console_warned = Console(record=True, width=200)
    console_warned.print(table(warned_result))
    assert "2-node HA minimum floor" in console_warned.export_text()

    console_plain = Console(record=True, width=200)
    console_plain.print(table(plain_result))
    assert "2-node HA minimum floor" not in console_plain.export_text()

    warned_json = warned_result.json()
    assert AKS_SYSTEM_POOL_WARNING in warned_json
    assert "_aks_system_pools" not in warned_json


def test_cluster_loader_handles_node_list_and_forbidden():
    _configure_krr()
    loader = ClusterLoader()
    node_list = SimpleNamespace(
        items=[
            _make_node({AKS_SYSTEM_MODE_LABEL: "system", AKS_AGENTPOOL_LABEL: "nodepool1"}),
            _make_node({AKS_SYSTEM_MODE_LABEL: "system", AKS_AGENTPOOL_LABEL: "nodepool1"}),
        ]
    )
    with patch.object(loader.core, "list_node", return_value=node_list):
        assert asyncio.run(loader._try_list_aks_system_pools()) == ({"nodepool1": 2}, True)

    with patch.object(loader.core, "list_node", side_effect=ApiException(status=403, reason="Forbidden")):
        assert asyncio.run(loader._try_list_aks_system_pools()) == ({}, False)

    with patch.object(loader.core, "list_node", side_effect=RuntimeError("boom")):
        assert asyncio.run(loader._try_list_aks_system_pools()) == ({}, False)


def test_match_aks_system_pools_handles_items_key_shadowing():
    pools = {"sys1": 2, "sys2": 3}
    rollout = ObjectLikeDict(
        {
            "spec": {
                "template": {
                    "spec": {
                        "nodeSelector": {
                            "items": "worker",
                            AKS_AGENTPOOL_LABEL: "sys1",
                        }
                    }
                }
            }
        }
    )
    assert match_aks_system_pools(rollout, "Rollout", pools, False) == {"sys1": 2}


def test_match_aks_system_pools_intersects_selector_and_affinity():
    pools = {"sys1": 2, "sys2": 3}
    affinity_term = SimpleNamespace(
        match_expressions=[SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "userpool"])]
    )
    dep = _make_deployment(node_selector={AKS_SYSTEM_MODE_LABEL: "system"}, terms=[affinity_term])
    assert match_aks_system_pools(dep, "Deployment", pools, False) == {"sys1": 2}


def test_match_aks_system_pools_checks_all_strimzipodset_pods():
    pools = {"sys1": 2, "sys2": 3}
    both_system = ObjectLikeDict(
        {
            "spec": {
                "pods": [
                    {"spec": {"nodeSelector": {AKS_AGENTPOOL_LABEL: "sys1"}}},
                    {"spec": {"nodeSelector": {AKS_AGENTPOOL_LABEL: "sys1"}}},
                ]
            }
        }
    )
    mixed_pods = ObjectLikeDict(
        {
            "spec": {
                "pods": [
                    {"spec": {"nodeSelector": {AKS_AGENTPOOL_LABEL: "sys1"}}},
                    {"spec": {"nodeSelector": {AKS_AGENTPOOL_LABEL: "userpool"}}},
                ]
            }
        }
    )
    assert match_aks_system_pools(both_system, "StrimziPodSet", pools, False) == {"sys1": 2}
    assert match_aks_system_pools(mixed_pods, "StrimziPodSet", pools, False) == {}


def test_list_rollouts_uses_resolved_workload_ref_template():
    _configure_krr()
    loader = ClusterLoader()
    loader._ClusterLoader__hpa_list = {}
    loader._aks_system_pools = {"sys1": 2, "sys2": 3}
    loader._all_nodes_system = False

    rollout = ObjectLikeDict(
        {
            "metadata": {"name": "web-rollout", "namespace": "default"},
            "spec": {"workloadRef": {"name": "web-deploy"}},
        }
    )
    container = SimpleNamespace(name="web", resources=None)
    deployment = SimpleNamespace(
        spec=SimpleNamespace(
            template=SimpleNamespace(
                spec=SimpleNamespace(
                    containers=[container],
                    node_selector={AKS_AGENTPOOL_LABEL: "sys1"},
                    affinity=None,
                )
            )
        )
    )

    async def fake_list(*args, **kwargs):
        return [rollout]

    with (
        patch.object(loader, "_list_namespaced_or_global_objects", side_effect=fake_list),
        patch.object(loader.apps, "read_namespaced_deployment", return_value=deployment),
    ):
        objects = asyncio.run(loader._list_rollouts())

    assert len(objects) == 1
    assert objects[0]._aks_system_pools == {"sys1": 2}


def test_list_all_groupedjobs_requires_all_members_confined():
    _configure_krr()
    loader = ClusterLoader()
    loader._ClusterLoader__hpa_list = {}
    loader._aks_system_pools = {"sys1": 2, "sys2": 3}
    loader._all_nodes_system = False

    def make_job(name, group, node_selector):
        container = SimpleNamespace(name="worker", resources=None)
        return SimpleNamespace(
            metadata=SimpleNamespace(
                name=name,
                namespace="default",
                labels={"app": group},
                annotations=None,
                owner_references=[],
            ),
            spec=SimpleNamespace(
                template=SimpleNamespace(
                    spec=SimpleNamespace(containers=[container], node_selector=node_selector, affinity=None)
                )
            ),
        )

    jobs = [
        make_job("sys-job-1", "all-sys", {AKS_AGENTPOOL_LABEL: "sys1"}),
        make_job("sys-job-2", "all-sys", {AKS_AGENTPOOL_LABEL: "sys1"}),
        make_job("mix-job-1", "mixed", {AKS_AGENTPOOL_LABEL: "sys1"}),
        make_job("mix-job-2", "mixed", {AKS_AGENTPOOL_LABEL: "userpool"}),
    ]

    async def fake_batched(*args, **kwargs):
        return jobs, None

    mock_settings = SimpleNamespace(
        job_grouping_labels=["app"],
        job_grouping_limit=10,
        discovery_job_max_batches=5,
        discovery_job_batch_size=100,
        resources="*",
        namespaces="*",
    )

    with (
        patch("robusta_krr.core.integrations.kubernetes.settings", mock_settings),
        patch.object(loader, "_list_namespaced_or_global_objects_batched", side_effect=fake_batched),
    ):
        objects = asyncio.run(loader._list_all_groupedjobs())

    by_name = {obj.name: obj for obj in objects}
    assert by_name["app=all-sys"]._aks_system_pools == {"sys1": 2}
    assert by_name["app=mixed"]._aks_system_pools == {}


def test_match_aks_system_pools_intersects_multiple_agentpool_in_expressions():
    pools = {"sys1": 2, "sys2": 3}
    affinity_term = SimpleNamespace(
        match_expressions=[
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user1"]),
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user2"]),
        ]
    )
    dep = _make_deployment(terms=[affinity_term])
    assert match_aks_system_pools(dep, "Deployment", pools, False) == {"sys1": 2}


def test_match_aks_system_pools_applies_notin_to_agentpool_in_expression():
    pools = {"sys1": 2, "sys2": 3}
    affinity_term = SimpleNamespace(
        match_expressions=[
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user1"]),
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="NotIn", values=["user1"]),
        ]
    )
    dep = _make_deployment(terms=[affinity_term])
    assert match_aks_system_pools(dep, "Deployment", pools, False) == {"sys1": 2}


def test_match_aks_system_pools_intersects_across_both_agentpool_keys():
    pools = {"sys1": 2, "sys2": 3}
    affinity_term = SimpleNamespace(
        match_expressions=[
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user1"]),
            SimpleNamespace(key=AKS_LEGACY_AGENTPOOL_LABEL, operator="In", values=["sys1", "user2"]),
        ]
    )
    dep = _make_deployment(terms=[affinity_term])
    assert match_aks_system_pools(dep, "Deployment", pools, False) == {"sys1": 2}


def test_match_aks_system_pools_rejects_contradictory_does_not_exist_term():
    contradictory_term = SimpleNamespace(
        match_expressions=[
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user1"]),
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="NotIn", values=["user1"]),
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="DoesNotExist", values=None),
        ]
    )
    dep_only_contradictory = _make_deployment(terms=[contradictory_term])
    assert match_aks_system_pools(dep_only_contradictory, "Deployment", {"sys1": 2}, True) == {}

    valid_term = SimpleNamespace(
        match_expressions=[
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="In", values=["sys1", "user1"]),
            SimpleNamespace(key=AKS_AGENTPOOL_LABEL, operator="NotIn", values=["user1"]),
        ]
    )
    dep_with_valid = _make_deployment(terms=[contradictory_term, valid_term])
    assert match_aks_system_pools(dep_with_valid, "Deployment", {"sys1": 2, "sys2": 3}, False) == {"sys1": 2}


def test_apply_aks_system_pool_warnings_distinguishes_same_name_different_kinds(caplog):
    dep_scan = _make_scan(name="metrics", kind="Deployment", system_pools={"nodepool1": 2})
    sts_scan = _make_scan(name="metrics", kind="StatefulSet", system_pools={"nodepool1": 2})

    with caplog.at_level(logging.WARNING, logger="krr"):
        apply_aks_system_pool_warnings([dep_scan, sts_scan])

    assert AKS_SYSTEM_POOL_WARNING in dep_scan.object.warnings
    assert AKS_SYSTEM_POOL_WARNING in sts_scan.object.warnings
    messages = [record.message for record in caplog.records]
    assert len(messages) == 1
    assert "2 workloads" in messages[0]
