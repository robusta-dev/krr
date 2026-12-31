from __future__ import annotations

import asyncio
import inspect
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

import click
import typer
import urllib3
from pydantic import ValidationError  # noqa: F401
from typer.models import OptionInfo

from robusta_krr import formatters as concrete_formatters  # noqa: F401
from robusta_krr.core.abstract import formatters
from robusta_krr.core.abstract.strategies import BaseStrategy
from robusta_krr.core.models.config import Config
from robusta_krr.core.models.metric_dialects import MetricDialectName, OwnerResolutionName
from robusta_krr.core.runner import Runner, publish_input_error
from robusta_krr.utils.version import get_version

app = typer.Typer(
    pretty_exceptions_show_locals=False,
    pretty_exceptions_short=True,
    no_args_is_help=True,
    help="IMPORTANT: Run `krr simple --help` to see all cli flags!",
)

# NOTE: Disable insecure request warnings, as it might be expected to use self-signed certificates inside the cluster
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger("krr")


@app.command(rich_help_panel="Utils")
def version() -> None:
    typer.echo(get_version())


def __process_type(_T: type) -> type:
    """Process type to a python literal"""
    if _T in (int, float, str, bool, datetime, UUID):
        return _T
    elif _T is Optional:
        return Optional[{__process_type(_T.__args__[0])}]  # type: ignore
    else:
        return str  # If the type is unknown, just use str and let pydantic handle it


def load_commands() -> None:
    for strategy_name, strategy_type in BaseStrategy.get_all().items():  # type: ignore
        # NOTE: This wrapper here is needed to avoid the strategy_name being overwritten in the loop
        def strategy_wrapper(_strategy_name: str = strategy_name):
            def run_strategy(
                ctx: typer.Context,
                kubeconfig: Optional[str] = typer.Option(
                    None,
                    "--kubeconfig",
                    "-k",
                    help="Path to kubeconfig file. If not provided, will attempt to find it.",
                    rich_help_panel="Kubernetes Settings",
                ),
                impersonate_user: Optional[str] = typer.Option(
                    None,
                    "--as",
                    help="Impersonate a user, just like `kubectl --as`. For example, system:serviceaccount:default:krr-account.",
                    rich_help_panel="Kubernetes Settings",
                ),
                impersonate_group: Optional[str] = typer.Option(
                    None,
                    "--as-group",
                    help="Impersonate a user inside of a group, just like `kubectl --as-group`. For example, system:authenticated.",
                    rich_help_panel="Kubernetes Settings",
                ),
                clusters: List[str] = typer.Option(
                    None,
                    "--context",
                    "--cluster",
                    "-c",
                    help="List of clusters to run on. By default, will run on the current cluster. Use --all-clusters to run on all clusters.",
                    rich_help_panel="Kubernetes Settings",
                ),
                all_clusters: bool = typer.Option(
                    False,
                    "--all-clusters",
                    help="Run on all clusters. Overrides --context.",
                    rich_help_panel="Kubernetes Settings",
                ),
                namespaces: List[str] = typer.Option(
                    None,
                    "--namespace",
                    "-n",
                    help="List of namespaces to run on. By default, will run on all namespaces except 'kube-system'.",
                    rich_help_panel="Kubernetes Settings",
                ),
                resources: List[str] = typer.Option(
                    None,
                    "--resource",
                    "-r",
                    help="List of resources to run on (Deployment, StatefulSet, DaemonSet, Job, Rollout, StrimziPodSet). By default, will run on all resources. Case insensitive.",
                    rich_help_panel="Kubernetes Settings",
                ),
                selector: Optional[str] = typer.Option(
                    None,
                    "--selector",
                    "-s",
                    help="Selector (label query) to filter workloads. Applied to labels on the workload (e.g. deployment) not on the individual pod! Supports '=', '==', and '!='.(e.g. -s key1=value1,key2=value2). Matching objects must satisfy all of the specified label constraints.",
                    rich_help_panel="Kubernetes Settings",
                ),
                prometheus_url: Optional[str] = typer.Option(
                    None,
                    "--prometheus-url",
                    "-p",
                    help="Prometheus URL. If not provided, will attempt to find it in kubernetes cluster",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_auth_header: Optional[str] = typer.Option(
                    None,
                    "--prometheus-auth-header",
                    help="Prometheus authentication header.",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_other_headers: Optional[List[str]] = typer.Option(
                    None,
                    "--prometheus-headers",
                    "-H",
                    help="Additional headers to add to Prometheus requests. Format as 'key: value', for example 'X-MyHeader: 123'. Trailing whitespaces will be stripped.",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_ssl_enabled: bool = typer.Option(
                    False,
                    "--prometheus-ssl-enabled",
                    help="Enable SSL for Prometheus requests.",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_cluster_label: Optional[str] = typer.Option(
                    None,
                    "--prometheus-cluster-label",
                    "-l",
                    help="The label in prometheus for your cluster.(Only relevant for centralized prometheus)",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_label: str = typer.Option(
                    None,
                    "--prometheus-label",
                    help="The label in prometheus used to differentiate clusters. (Only relevant for centralized prometheus)",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_metrics_dialect: MetricDialectName = typer.Option(
                    MetricDialectName.AUTO.value,
                    "--prometheus-metrics-dialect",
                    help="Naming of the Kubernetes state metrics: 'kube-state-metrics' (kube_* metrics, cAdvisor and "
                    "node-exporter), 'otel' (OpenTelemetry Collector k8s_cluster and hostmetrics receivers), or "
                    "'auto' to detect it. Container usage metrics always use cAdvisor names.",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_owner_resolution: OwnerResolutionName = typer.Option(
                    OwnerResolutionName.AUTO.value,
                    "--prometheus-owner-resolution",
                    help="How to find the pods of a workload: 'kube-state-metrics' walks the kube_*_owner chain, "
                    "'recording-rule' uses a single pod owner recording rule, 'auto' prefers the owner chain and "
                    "falls back to the recording rule when only the rule has data.",
                    rich_help_panel="Prometheus Settings",
                ),
                prometheus_workload_recording_rule: str = typer.Option(
                    "namespace_workload_pod:kube_pod_owner:relabel",
                    "--prometheus-workload-recording-rule",
                    help="Recording rule used by the 'recording-rule' pod owner resolution. Must expose the "
                    "'workload', 'workload_type', 'pod' and 'namespace' labels, plus the label passed to "
                    "--prometheus-cluster-label when that flag is used.",
                    rich_help_panel="Prometheus Settings",
                ),
                eks_managed_prom: bool = typer.Option(
                    False,
                    "--eks-managed-prom",
                    help="Adds additional signitures for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_managed_prom_profile_name: Optional[str] = typer.Option(
                    None,
                    "--eks-profile-name",
                    help="Sets the profile name for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_access_key: Optional[str] = typer.Option(
                    None,
                    "--eks-access-key",
                    help="Sets the access key for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_secret_key: Optional[str] = typer.Option(
                    None,
                    "--eks-secret-key",
                    help="Sets the secret key for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_service_name: Optional[str] = typer.Option(
                    "aps",
                    "--eks-service-name",
                    help="Sets the service name for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_managed_prom_region: Optional[str] = typer.Option(
                    None,
                    "--eks-managed-prom-region",
                    help="Sets the region for eks prometheus connection.",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                eks_assume_role: Optional[str] = typer.Option(
                    None,
                    "--eks-assume-role",
                    help="Sets the assumed role for eks prometheus connection. (for cross-account role assumption)",
                    rich_help_panel="Prometheus EKS Settings",
                ),
                coralogix_token: Optional[str] = typer.Option(
                    None,
                    "--coralogix-token",
                    help="Adds the token needed to query Coralogix managed prometheus.",
                    rich_help_panel="Prometheus Coralogix Settings",
                ),
                openshift: bool = typer.Option(
                    False,
                    "--openshift",
                    help="Connect to Prometheus with a token read from /var/run/secrets/kubernetes.io/serviceaccount/token - recommended when running KRR inside an OpenShift cluster",
                    rich_help_panel="Prometheus Openshift Settings",
                ),
                cpu_min_value: int = typer.Option(
                    10,
                    "--cpu-min",
                    help="Sets the minimum recommended cpu value in millicores.",
                    rich_help_panel="Recommendation Settings",
                ),
                memory_min_value: int = typer.Option(
                    100,
                    "--mem-min",
                    help="Sets the minimum recommended memory value in MB.",
                    rich_help_panel="Recommendation Settings",
                ),
                max_workers: int = typer.Option(
                    10,
                    "--max-workers",
                    "-w",
                    help="Max workers to use for async requests.",
                    rich_help_panel="Threading Settings",
                ),
                job_grouping_labels: Optional[str] = typer.Option(
                    None,
                    "--job-grouping-labels",
                    help="Label name(s) to use for grouping jobs into GroupedJob workload type. Can be a single label or comma-separated labels (e.g., 'app,team').",
                    rich_help_panel="Job Grouping Settings",
                ),
                job_grouping_limit: int = typer.Option(
                    500,
                    "--job-grouping-limit",
                    help="Maximum number of jobs/pods to query per GroupedJob group (default: 500).",
                    rich_help_panel="Job Grouping Settings",
                ),
                discovery_job_batch_size: int = typer.Option(
                    5000,
                    "--discovery-job-batch-size",
                    help="Batch size for Kubernetes job API calls (default: 5000).",
                    rich_help_panel="Job Discovery Settings",
                ),
                discovery_job_max_batches: int = typer.Option(
                    100,
                    "--discovery-job-max-batches",
                    help="Maximum number of job batches to process to prevent infinite loops (default: 100).",
                    rich_help_panel="Job Discovery Settings",
                ),
                format: str = typer.Option(
                    "table",
                    "--formatter",
                    "-f",
                    help=f"Output formatter ({', '.join(formatters.list_available())})",
                    rich_help_panel="Logging Settings",
                ),
                show_cluster_name: bool = typer.Option(
                    False,
                    "--show-cluster-name",
                    help="In table output, always show the cluster name even for a single cluster",
                    rich_help_panel="Output Settings",
                ),
                show_severity: bool = typer.Option(
                    True,
                    " /--exclude-severity",
                    help="Whether to include the severity in the output or not",
                    rich_help_panel="Output Settings",
                ),
                verbose: bool = typer.Option(
                    False, "--verbose", "-v", help="Enable verbose mode", rich_help_panel="Logging Settings"
                ),
                quiet: bool = typer.Option(
                    False, "--quiet", "-q", help="Enable quiet mode", rich_help_panel="Logging Settings"
                ),
                log_to_stderr: bool = typer.Option(
                    False, "--logtostderr", help="Pass logs to stderr", rich_help_panel="Logging Settings"
                ),
                width: Optional[int] = typer.Option(
                    None,
                    "--width",
                    help="Width of the output. Will use console width by default.",
                    rich_help_panel="Logging Settings",
                ),
                file_output: Optional[str] = typer.Option(
                    None,
                    "--fileoutput",
                    help="Filename to write output to (if not specified, file output is disabled)",
                    rich_help_panel="Output Settings",
                ),
                file_output_dynamic: bool = typer.Option(
                    False,
                    "--fileoutput-dynamic",
                    help="Ignore --fileoutput and write files to the current directory in the format krr-{datetime}.{format} (e.g. krr-20240518223924.csv)",
                    rich_help_panel="Output Settings",
                ),
                slack_output: Optional[str] = typer.Option(
                    None,
                    "--slackoutput",
                    help="Send output to Slack. Values starting with # will be interpreted to be channel names but other values may refer to channel IDs. SLACK_BOT_TOKEN env variable must exist with permissions: chat:write, files:write, chat:write.public. Bot must be added to the channel.",
                    rich_help_panel="Output Settings",
                ),
                slack_title: Optional[str] = typer.Option(
                    None,
                    "--slacktitle",
                    help="Title of the slack message. If not provided, will use the default 'Kubernetes Resource Report for <environment>'.",
                    rich_help_panel="Output Settings",
                ),
                azureblob_output: Optional[str] = typer.Option(
                    None,
                    "--azurebloboutput",
                    help="Provide Azure Blob Storage SAS URL (with the container) to upload the output file to (e.g., https://mystorageaccount.blob.core.windows.net/container?sv=...). The filename will be automatically appended.",
                    rich_help_panel="Output Settings",
                ),
                teams_webhook: Optional[str] = typer.Option(
                    None,
                    "--teams-webhook",
                    help="Microsoft Teams webhook URL to send notifications when files are uploaded to Azure Blob Storage",
                    rich_help_panel="Output Settings",
                ),
                azure_subscription_id: Optional[str] = typer.Option(
                    None,
                    "--azure-subscription-id",
                    help="Azure Subscription ID for Teams notification Azure Portal links",
                    rich_help_panel="Output Settings",
                ),
                azure_resource_group: Optional[str] = typer.Option(
                    None,
                    "--azure-resource-group",
                    help="Azure Resource Group for Teams notification Azure Portal links",
                    rich_help_panel="Output Settings",
                ),
                publish_scan_url: Optional[str] = typer.Option(
                    None,
                    "--publish_scan_url",
                    help="Sends the output to a robusta_runner instance",
                    rich_help_panel="Publish Scan Settings",
                ),
                start_time: Optional[str] = typer.Option(
                    None,
                    "--start_time",
                    help="Start time of the scan",
                    rich_help_panel="Publish Scan Settings",
                ),
                scan_id: Optional[str] = typer.Option(
                    None,
                    "--scan_id",
                    help="A UUID scan identifier",
                    rich_help_panel="Publish Scan Settings",
                ),
                named_sinks: Optional[List[str]] = typer.Option(
                    None,
                    "--named_sinks",
                    help="A list of sinks to send the scan to",
                    rich_help_panel="Publish Scan Settings",
                ),
                **strategy_args,
            ) -> None:
                f"""Run KRR using the `{_strategy_name}` strategy"""
                if not show_severity and format != "csv":
                    raise click.BadOptionUsage("--exclude-severity", "--exclude-severity works only with format=csv")

                try:
                    config = Config(
                        kubeconfig=kubeconfig,
                        impersonate_user=impersonate_user,
                        impersonate_group=impersonate_group,
                        clusters="*" if all_clusters else clusters,
                        namespaces="*" if "*" in namespaces else namespaces,
                        resources="*" if "*" in resources else resources,
                        selector=selector,
                        prometheus_url=prometheus_url,
                        prometheus_auth_header=prometheus_auth_header,
                        prometheus_other_headers=prometheus_other_headers,
                        prometheus_ssl_enabled=prometheus_ssl_enabled,
                        prometheus_cluster_label=prometheus_cluster_label,
                        prometheus_label=prometheus_label,
                        prometheus_metrics_dialect=prometheus_metrics_dialect,
                        prometheus_owner_resolution=prometheus_owner_resolution,
                        prometheus_workload_recording_rule=prometheus_workload_recording_rule,
                        eks_managed_prom=eks_managed_prom,
                        eks_managed_prom_region=eks_managed_prom_region,
                        eks_assume_role=eks_assume_role,
                        eks_managed_prom_profile_name=eks_managed_prom_profile_name,
                        eks_access_key=eks_access_key,
                        eks_secret_key=eks_secret_key,
                        eks_service_name=eks_service_name,
                        coralogix_token=coralogix_token,
                        openshift=openshift,
                        max_workers=max_workers,
                        job_grouping_labels=job_grouping_labels,
                        job_grouping_limit=job_grouping_limit,
                        discovery_job_batch_size=discovery_job_batch_size,
                        discovery_job_max_batches=discovery_job_max_batches,
                        format=format,
                        show_cluster_name=show_cluster_name,
                        verbose=verbose,
                        cpu_min_value=cpu_min_value,
                        memory_min_value=memory_min_value,
                        quiet=quiet,
                        log_to_stderr=log_to_stderr,
                        width=width,
                        file_output=file_output,
                        file_output_dynamic=file_output_dynamic,
                        slack_output=slack_output,
                        slack_title=slack_title,
                        azureblob_output=azureblob_output,
                        teams_webhook=teams_webhook,
                        azure_subscription_id=azure_subscription_id,
                        azure_resource_group=azure_resource_group,
                        show_severity=show_severity,
                        strategy=_strategy_name,
                        other_args=strategy_args,
                        publish_scan_url=publish_scan_url,
                        start_time=start_time,
                        scan_id=scan_id,
                        named_sinks=named_sinks,
                    )
                    Config.set_config(config)
                except ValidationError as e:
                    logger.exception("Error occured while parsing arguments")
                    publish_input_error(publish_scan_url, scan_id, start_time, str(e), named_sinks)
                else:
                    runner = Runner()
                    exit_code = asyncio.run(runner.run())
                    raise typer.Exit(code=exit_code)

            run_strategy.__name__ = strategy_name
            signature = inspect.signature(run_strategy)
            run_strategy.__signature__ = signature.replace(  # type: ignore
                parameters=list(signature.parameters.values())[:-1]
                + [
                    inspect.Parameter(
                        name=field_name,
                        kind=inspect.Parameter.KEYWORD_ONLY,
                        default=OptionInfo(
                            default=field_meta.default,
                            param_decls=list(set([f"--{field_name}", f"--{field_name.replace('_', '-')}"])),
                            help=f"{field_meta.field_info.description}",
                            rich_help_panel="Strategy Settings",
                        ),
                        annotation=__process_type(field_meta.type_),
                    )
                    for field_name, field_meta in strategy_type.get_settings_type().__fields__.items()
                ]
            )

            app.command(rich_help_panel="Strategies")(run_strategy)

        strategy_wrapper()


def run() -> None:
    load_commands()
    app()


if __name__ == "__main__":
    run()
