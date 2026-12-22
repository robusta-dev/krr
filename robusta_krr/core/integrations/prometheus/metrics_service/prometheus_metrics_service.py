import asyncio
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

from kubernetes.client import ApiClient
from prometheus_api_client import PrometheusApiClientException
from prometrix import PrometheusNotFound, get_custom_prometheus_connect
from tenacity import retry, stop_after_attempt, wait_random

from robusta_krr.core.abstract.strategies import PodsTimeData
from robusta_krr.core.integrations import openshift
from robusta_krr.core.models.config import settings
from robusta_krr.core.models.metric_dialects import (
    DEFAULT_DIALECT,
    DIALECTS,
    MetricDialect,
    MetricDialectName,
    OwnerResolutionName,
    get_dialect,
)
from robusta_krr.core.models.objects import K8sObjectData, PodData
from robusta_krr.utils.batched import batched
from robusta_krr.utils.service_discovery import MetricsServiceDiscovery

from ..metrics import PrometheusMetric
from ..prometheus_utils import ClusterNotSpecifiedException, generate_prometheus_config
from .base_metric_service import MetricsService

PROM_REFRESH_CREDS_SEC = int(os.environ.get("PROM_REFRESH_CREDS_SEC", "600"))  # 10 minutes

# Workload types covered by the `namespace_workload_pod:kube_pod_owner:relabel`
# recording rule. Any other kind falls back to owner metrics.
RECORDING_RULE_WORKLOAD_TYPES = frozenset({"deployment", "daemonset", "statefulset", "job", "replicaset"})

# Lookback used by dialect and owner resolution detection.
DIALECT_PROBE_WINDOW = os.environ.get("KRR_DIALECT_PROBE_WINDOW", "1h")

# How long to use the fallback before probing again when a detection probe failed.
# Without a pause, a Prometheus that keeps rejecting probes would be probed, with
# all the query retries, once per workload.
DETECTION_RETRY_SECONDS = 60

logger = logging.getLogger("krr")


class DetectionProbeError(Exception):
    """A detection probe could not be answered, so nothing is known about the metric."""


class PrometheusDiscovery(MetricsServiceDiscovery):
    def find_metrics_url(self, *, api_client: Optional[ApiClient] = None) -> Optional[str]:
        """
        Finds the Prometheus URL using selectors.
        Args:
            api_client (Optional[ApiClient]): A Kubernetes API client. Defaults to None.
        Returns:
            Optional[str]: The discovered Prometheus URL, or None if not found.
        """

        return super().find_url(
            selectors=[
                "app=kube-prometheus-stack-prometheus",
                "app=prometheus,component=server",
                "app=prometheus-server",
                "app=prometheus-operator-prometheus",
                "app=rancher-monitoring-prometheus",
                "app=prometheus-prometheus",
                "app.kubernetes.io/name=prometheus,app.kubernetes.io/component=server",
                "app=stack-prometheus",
            ]
        )


class PrometheusMetricsService(MetricsService):
    """
    A class for fetching metrics from Prometheus.
    """

    service_discovery: type[MetricsServiceDiscovery] = PrometheusDiscovery
    url_postfix: str = ""
    additional_headers: dict[str, str] = {}

    def __init__(
        self,
        *,
        cluster: Optional[str] = None,
        api_client: Optional[ApiClient] = None,
        executor: Optional[ThreadPoolExecutor] = None,
    ) -> None:
        super().__init__(api_client=api_client, cluster=cluster, executor=executor)

        logger.info(f"Trying to connect to {self.name()} for {self.cluster} cluster")

        self.auth_header = (
            settings.prometheus_auth_header.get_secret_value() if settings.prometheus_auth_header else None
        )
        self.ssl_enabled = settings.prometheus_ssl_enabled

        if settings.openshift:
            logger.info("Openshift flag is set, trying to load token from service account.")
            openshift_token = openshift.load_token()

            if openshift_token:
                logger.info("Openshift token is loaded successfully.")
                self.auth_header = self.auth_header or f"Bearer {openshift_token}"
            else:
                logger.warning("Openshift token is not found, trying to connect without it.")

        self.prometheus_discovery = self.service_discovery(api_client=self.api_client)

        self.url = settings.prometheus_url
        self.url = self.url or self.prometheus_discovery.find_metrics_url()

        if not self.url:
            raise PrometheusNotFound(
                f"{self.name()} instance could not be found while scanning in {self.cluster} cluster."
            )

        self.url += self.url_postfix

        logger.info(f"Using {self.name()} at {self.url} for cluster {cluster or 'default'}")

        headers = self.additional_headers
        headers |= {k: v.get_secret_value() for k, v in settings.prometheus_other_headers.items()}

        if self.auth_header:
            headers |= {"Authorization": self.auth_header}
        elif not settings.inside_cluster and self.api_client is not None:
            self.api_client.update_params_for_auth(headers, {}, ["BearerToken"])
        self.headers = headers
        self.prom_config = None
        self.prometheus = None
        self._last_init_at = None
        self._dialect: Optional[MetricDialect] = None
        self._dialect_retry_at = 0.0
        self._dialect_lock = asyncio.Lock()
        self._owner_resolution: Optional[OwnerResolutionName] = None
        self._owner_resolution_retry_at = 0.0
        self._owner_resolution_lock = asyncio.Lock()
        self.get_prometheus()

    def get_prometheus(self):
        now = datetime.utcnow()
        if (
            not self.prometheus
            or not self._last_init_at
            or now - self._last_init_at >= timedelta(seconds=PROM_REFRESH_CREDS_SEC)
        ):
            self.prom_config = generate_prometheus_config(url=self.url, headers=self.headers, metrics_service=self)  # type: ignore
            self.prometheus = get_custom_prometheus_connect(self.prom_config)
            self._last_init_at = now
        return self.prometheus

    def check_connection(self):
        """
        Checks the connection to Prometheus.
        Raises:
            PrometheusNotFound: If the connection to Prometheus cannot be established.
        """
        self.get_prometheus().check_prometheus_connection()

    @retry(wait=wait_random(min=2, max=10), stop=stop_after_attempt(5))
    async def query(self, query: str) -> dict:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self.executor,
            lambda: self.get_prometheus().safe_custom_query(query=query)["result"],
        )

    @retry(wait=wait_random(min=2, max=10), stop=stop_after_attempt(5))
    async def query_range(self, query: str, start: datetime, end: datetime, step: timedelta) -> dict:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self.executor,
            lambda: self.get_prometheus().safe_custom_query_range(
                query=query, start_time=start, end_time=end, step=f"{step.seconds}s"
            )["result"],
        )

    def validate_cluster_name(self):
        if not settings.prometheus_cluster_label and not settings.prometheus_label:
            return

        cluster_label = settings.prometheus_cluster_label
        cluster_names = self.get_cluster_names()

        if cluster_names is None or len(cluster_names) <= 1:
            # there is only one cluster of metrics in this prometheus
            return

        if not cluster_label:
            raise ClusterNotSpecifiedException(
                f"No label specified, Rerun krr with the flag `-l <cluster>` where <cluster> is one of {cluster_names}"
            )
        if cluster_label not in cluster_names:
            raise ClusterNotSpecifiedException(
                f"Label {cluster_label} does not exist, Rerun krr with the flag `-l <cluster>` where <cluster> is one of {cluster_names}"
            )

    def get_cluster_names(self) -> Optional[List[str]]:
        try:
            return self.get_prometheus().get_label_values(label_name=settings.prometheus_label)
        except PrometheusApiClientException:
            logger.error("Labels api not present on prometheus client")
            return []

    async def get_history_range(self, history_duration: timedelta) -> tuple[datetime, datetime]:
        """
        Get the history range from Prometheus, based on container_memory_working_set_bytes.
        Returns:
            float: The first history point.
        """

        now = datetime.now()
        result = await self.query_range(
            "max(prometheus_tsdb_head_series)",
            start=now - history_duration,
            end=now,
            step=timedelta(hours=1),
        )
        try:
            values = result[0]["values"]
            start, end = values[0][0], values[-1][0]
            return datetime.fromtimestamp(start), datetime.fromtimestamp(end)
        except (KeyError, IndexError) as e:
            logger.debug(f"Returned from get_history_range: {result}")
            raise ValueError("Error while getting history range") from e

    def _single_cluster_label(self) -> str:
        # use this for queries with no labels. turn ', cluster="xxx"' to 'cluster="xxx"'
        return self.get_prometheus_cluster_label().lstrip(", ")

    @staticmethod
    def _join_matchers(*matchers: str) -> str:
        """Joins PromQL label matchers, skipping the empty ones."""

        return ", ".join(matcher for matcher in matchers if matcher)

    async def _metric_has_data(self, metric: str, selector: str = "") -> bool:
        """
        Checks whether a metric exists in this Prometheus within the probe window.
        Used to auto-detect which metric naming dialect this cluster exposes.

        The window matters: an instant vector only sees the Prometheus lookback
        delta, so a scrape gap or a collector restart would report the metric as
        absent and silently switch the whole scan to another dialect.

        Raises:
            DetectionProbeError: if the query failed, which says nothing about
                whether the metric exists.
        """

        matchers = self._join_matchers(selector, self._single_cluster_label())
        query = f"count(last_over_time({metric}{{ {matchers} }}[{DIALECT_PROBE_WINDOW}]))"
        try:
            return bool(await self.query(query))
        except Exception as e:
            raise DetectionProbeError(f"Probe query for {metric} failed: {e}") from e

    async def get_dialect(self) -> MetricDialect:
        """
        Returns the metric naming dialect to use, detecting it once per service.

        If a probe fails, the default is returned without being cached, and
        detection runs again after DETECTION_RETRY_SECONDS.
        """

        if self._dialect is not None:
            return self._dialect

        async with self._dialect_lock:
            if self._dialect is None:
                if time.monotonic() < self._dialect_retry_at:
                    return DEFAULT_DIALECT
                try:
                    self._dialect = await self._detect_dialect()
                except DetectionProbeError as e:
                    self._dialect_retry_at = time.monotonic() + DETECTION_RETRY_SECONDS
                    logger.warning(
                        f"Could not detect the metrics dialect, using '{DEFAULT_DIALECT.name.value}' until the next "
                        f"attempt: {e}"
                    )
                    return DEFAULT_DIALECT
                logger.info(f"Using the '{self._dialect.name.value}' metrics dialect for cluster {self.cluster}")
            return self._dialect

    async def _detect_dialect(self) -> MetricDialect:
        configured = settings.prometheus_metrics_dialect
        if configured != MetricDialectName.AUTO:
            return get_dialect(configured)

        for dialect in DIALECTS:
            if await self._metric_has_data(dialect.probe_metric, dialect.probe_selector):
                return dialect

        # A dialect whose metric is there but whose labels are not is a
        # configuration mistake worth naming, rather than a missing metrics source.
        for dialect in DIALECTS:
            if dialect.probe_selector and await self._metric_has_data(dialect.probe_metric):
                logger.warning(
                    "%s exists but has no series matching {%s}, so the '%s' dialect cannot be used. Map the Kubernetes resource "
                    "attributes onto the namespace / pod / container labels in your metrics pipeline, see "
                    "https://github.com/robusta-dev/krr#requirements",
                    dialect.probe_metric,
                    dialect.probe_selector,
                    dialect.name.value,
                )

        logger.warning(
            "Could not detect a metrics dialect (none of %s returned data in the last %s), falling back to '%s'. "
            "Set --prometheus-metrics-dialect to select one explicitly.",
            ", ".join(dialect.probe_metric for dialect in DIALECTS),
            DIALECT_PROBE_WINDOW,
            DEFAULT_DIALECT.name.value,
        )
        return DEFAULT_DIALECT

    async def get_owner_resolution(self) -> OwnerResolutionName:
        """
        Returns the strategy used to map a workload to its pods, detecting it once per service.

        Failed probes are handled as in `get_dialect`.
        """

        if self._owner_resolution is not None:
            return self._owner_resolution

        async with self._owner_resolution_lock:
            if self._owner_resolution is None:
                if time.monotonic() < self._owner_resolution_retry_at:
                    return OwnerResolutionName.KUBE_STATE_METRICS
                try:
                    self._owner_resolution = await self._detect_owner_resolution()
                except DetectionProbeError as e:
                    self._owner_resolution_retry_at = time.monotonic() + DETECTION_RETRY_SECONDS
                    logger.warning(
                        "Could not detect the pod owner resolution, using "
                        f"'{OwnerResolutionName.KUBE_STATE_METRICS.value}' until the next attempt: {e}"
                    )
                    return OwnerResolutionName.KUBE_STATE_METRICS
                logger.info(
                    f"Using the '{self._owner_resolution.value}' pod owner resolution for cluster {self.cluster}"
                )
            return self._owner_resolution

    async def _detect_owner_resolution(self) -> OwnerResolutionName:
        configured = settings.prometheus_owner_resolution
        if configured != OwnerResolutionName.AUTO:
            return configured

        # kube-state-metrics owner metrics are the historical behaviour, so they win when present.
        if await self._metric_has_data("kube_pod_owner"):
            return OwnerResolutionName.KUBE_STATE_METRICS
        if await self._metric_has_data(settings.prometheus_workload_recording_rule):
            return OwnerResolutionName.RECORDING_RULE

        logger.warning(
            "Neither kube_pod_owner nor %s returned data in the last %s, so no workload can be mapped to its "
            "historic pods and recommendations will only cover running pods. Falling back to '%s'. Set "
            "--prometheus-owner-resolution and --prometheus-workload-recording-rule explicitly to override.",
            settings.prometheus_workload_recording_rule,
            DIALECT_PROBE_WINDOW,
            OwnerResolutionName.KUBE_STATE_METRICS.value,
        )
        return OwnerResolutionName.KUBE_STATE_METRICS

    async def gather_data(
        self,
        object: K8sObjectData,
        LoaderClass: type[PrometheusMetric],
        period: timedelta,
        step: timedelta = timedelta(minutes=30),
    ) -> PodsTimeData:
        """
        ResourceHistoryData: The gathered resource history data.
        """
        logger.debug(f"Gathering {LoaderClass.__name__} metric for {object}")
        dialect = await self.get_dialect()
        try:
            metric_loader = LoaderClass(self.get_prometheus(), self.name(), self.executor, dialect)
            data = await metric_loader.load_data(object, period, step)
        except Exception:
            logger.exception("Failed to gather resource history data for %s", object)
            data = {}

        if len(data) == 0:
            if "CPU" in LoaderClass.__name__:
                object.add_warning("NoPrometheusCPUMetrics")
            elif "Memory" in LoaderClass.__name__:
                object.add_warning("NoPrometheusMemoryMetrics")

            if LoaderClass.warning_on_no_data:
                # NOTE: not read off the loader, which is unbound when its constructor raised.
                logger.warning(f"{self.name()} returned no {LoaderClass.__name__} metrics for {object}")

        return data

    async def query_and_validate(self, prom_query) -> Any:
        result = await self.query(prom_query)
        if len(result) != 1:
            logger.warning(
                f"Error: Expected exactly one result from Prometheus query but instead got {len(result)}. {prom_query}"
            )
            return None

        result_value = result[0].get("value")

        # Verify that the "value" list has exactly two elements (timestamp and value)
        if not result_value:
            logger.warning(f"Error: Missing value in Prometheus result. {prom_query}")
            return None

        if len(result_value) != 2:
            logger.warning(f"Error: Prometheus result values are not of expected size. {prom_query}")
            return None

        return result_value[1]

    async def get_cluster_summary(self) -> Dict[str, Any]:
        cluster_label = self.get_prometheus_cluster_label()
        single_cluster_label = self._single_cluster_label()
        dialect = await self.get_dialect()

        node_memory_matchers = self._join_matchers(dialect.node_memory_selector, single_cluster_label)
        node_cpu_matchers = self._join_matchers(dialect.node_cpu_selector, single_cluster_label)

        memory_query = f"""
            sum(max by ({dialect.node_group_by_label}) ({dialect.node_memory_total}{{ {node_memory_matchers} }}))
        """
        cpu_query = f"""
            sum(max by ({dialect.node_group_by_label}) ({dialect.node_cpu_total}{{ {node_cpu_matchers} }}))
        """
        kube_system_requests_mem = f"""
            sum(max({dialect.container_memory_request}{{ {dialect.memory_resource_selector}namespace="kube-system" {cluster_label} }})  by (job, pod, container) )
        """
        kube_system_requests_cpu = f"""
            sum(max({dialect.container_cpu_request}{{ {dialect.cpu_resource_selector}namespace="kube-system" {cluster_label} }})  by (job, pod, container) )
        """
        try:
            cluster_memory_result = await self.query_and_validate(memory_query)
            cluster_cpu_result = await self.query_and_validate(cpu_query)
            kube_system_mem_result = await self.query_and_validate(kube_system_requests_mem)
            kube_system_cpu_result = await self.query_and_validate(kube_system_requests_cpu)
            return {
                "cluster_memory": float(cluster_memory_result),
                "cluster_cpu": float(cluster_cpu_result),
                "kube_system_mem_req": float(kube_system_mem_result),
                "kube_system_cpu_req": float(kube_system_cpu_result),
            }

        except Exception as e:
            logger.error(f"Exception occurred while getting cluster summary: {e}")
            return {}

    async def _load_related_pods_by_owner_metrics(
        self, object: K8sObjectData, period_literal: str, cluster_label: str
    ) -> list[dict]:
        """
        Resolves the pods of a workload by walking the kube-state-metrics owner chain.
        """

        pod_owners: Iterable[str]
        pod_owner_kind: str

        if object.kind in ["Deployment", "Rollout"]:
            replicasets = await self.query(f"""
                    kube_replicaset_owner{{
                        owner_name="{object.name}",
                        owner_kind="{object.kind}",
                        namespace="{object.namespace}"
                        {cluster_label}
                    }}[{period_literal}]
                """)
            pod_owners = {replicaset["metric"]["replicaset"] for replicaset in replicasets}
            pod_owner_kind = "ReplicaSet"

            del replicasets

        elif object.kind == "DeploymentConfig":
            replication_controllers = await self.query(f"""
                    kube_replicationcontroller_owner{{
                        owner_name="{object.name}",
                        owner_kind="{object.kind}",
                        namespace="{object.namespace}"
                        {cluster_label}
                    }}[{period_literal}]
                """)
            pod_owners = {
                repl_controller["metric"]["replicationcontroller"] for repl_controller in replication_controllers
            }
            pod_owner_kind = "ReplicationController"

            del replication_controllers

        elif object.kind == "CronJob":
            jobs = await self.query(f"""
                    kube_job_owner{{
                        owner_name="{object.name}",
                        owner_kind="{object.kind}",
                        namespace="{object.namespace}"
                        {cluster_label}
                    }}[{period_literal}]
                """)
            pod_owners = {job["metric"]["job_name"] for job in jobs}
            pod_owner_kind = "Job"

            del jobs
        elif object.kind == "GroupedJob":
            if hasattr(object._api_resource, "_grouped_jobs"):
                pod_owners = [job.name for job in object._api_resource._grouped_jobs]
                pod_owner_kind = "Job"
            else:
                pod_owners = [object.name]
                pod_owner_kind = object.kind
        else:
            pod_owners = [object.name]
            pod_owner_kind = object.kind

        related_pods_result: list[dict] = []
        batch_size = int(os.environ.get("KRR_OWNER_BATCH_SIZE", 100))
        for owner_group in batched(pod_owners, batch_size):
            owners_regex = "|".join(owner_group)
            related_pods_result_item = await self.query(f"""
                    last_over_time(
                        kube_pod_owner{{
                            owner_name=~"{owners_regex}",
                            owner_kind="{pod_owner_kind}",
                            namespace="{object.namespace}"
                            {cluster_label}
                        }}[{period_literal}]
                    )
                """)
            related_pods_result.extend(related_pods_result_item)

        return related_pods_result

    async def _load_related_pods_by_recording_rule(
        self, object: K8sObjectData, period_literal: str, cluster_label: str
    ) -> list[dict]:
        """
        Resolves the pods of a workload with a single query against a pod owner
        recording rule (`namespace_workload_pod:kube_pod_owner:relabel` by default).

        This replaces the owner chain with one query, which matters on large
        clusters, and it is the only option when raw owner metrics are not
        available - for example when Kubernetes state metrics come from the
        OpenTelemetry `k8s_cluster` receiver instead of kube-state-metrics.
        """

        return await self.query(f"""
                last_over_time(
                    {settings.prometheus_workload_recording_rule}{{
                        workload="{object.name}",
                        workload_type="{object.kind.lower()}",
                        namespace="{object.namespace}"
                        {cluster_label}
                    }}[{period_literal}]
                )
            """)

    async def load_pods(self, object: K8sObjectData, period: timedelta) -> list[PodData]:
        """
        List pods related to the object and add them to the object's pods list.
        Args:
            object (K8sObjectData): The Kubernetes object.
            period (timedelta): The time period for which to gather data.
        """

        logger.debug(f"Adding historic pods for {object}")

        period_seconds = int(period.total_seconds())
        if period_seconds <= 86400:  # one day
            hours_literal = min(period_seconds // 3600, 32)
            period_literal = f"{hours_literal}h"
        else:
            days_literal = min(period_seconds // 3600 // 24, 32)
            period_literal = f"{days_literal}d"

        cluster_label = self.get_prometheus_cluster_label()
        dialect = await self.get_dialect()
        owner_resolution = await self.get_owner_resolution()

        use_recording_rule = owner_resolution == OwnerResolutionName.RECORDING_RULE
        if use_recording_rule and object.kind.lower() not in RECORDING_RULE_WORKLOAD_TYPES:
            logger.debug(
                f"{object.kind} is not covered by {settings.prometheus_workload_recording_rule}, "
                "resolving its pods with owner metrics instead"
            )
            use_recording_rule = False

        if use_recording_rule:
            related_pods_result = await self._load_related_pods_by_recording_rule(object, period_literal, cluster_label)
        else:
            related_pods_result = await self._load_related_pods_by_owner_metrics(object, period_literal, cluster_label)

        if related_pods_result == []:
            return []

        related_pod_label = os.environ.get("KRR_RELATED_POD_LABEL", "pod")
        related_pods = [pod["metric"][related_pod_label] for pod in related_pods_result]

        current_pods_set = set()
        del related_pods_result

        for pod_group in batched(related_pods, 100):
            group_regex = "|".join(pod_group)
            pods_status_result = await self.query(f"""
                    {dialect.pod_phase_metric}{{
                        {dialect.pod_phase_running_selector}{related_pod_label}=~"{group_regex}",
                        namespace="{object.namespace}"
                        {cluster_label}
                    }} == {dialect.pod_phase_running_value}
                """)
            current_pods_set |= {pod["metric"][related_pod_label] for pod in pods_status_result}
            del pods_status_result

        return list({PodData(name=pod, deleted=pod not in current_pods_set) for pod in related_pods})
