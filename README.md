<!-- @format -->

<a name="readme-top"></a>

<!-- [![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url] -->

![Product Name Screen Shot][product-screenshot]

<div align="center">
  <h2 align="center">Get Kubernetes Resource Recommendations based on your existing data in Prometheus/Coralogix/Thanos/Mimir and more!</h2>
  <p align="center">    
    <a href="#installation"><strong>Installation</strong></a>
    .
    <a href="#how-krr-works"><strong>How KRR works</strong></a>
    .
    <a href="#krr-ui-on-robusta-saas"><strong>KRR UI</strong></a>
    <br />
    <a href="#usage">Usage</a>
    ·
    <a href="https://github.com/robusta-dev/krr/issues">Report Bug</a>
    ·
    <a href="https://github.com/robusta-dev/krr/issues">Request Feature</a>
    ·
    <a href="#support">Support</a>
  </p>
</div>
<!-- TABLE OF CONTENTS -->
<!-- <details>
  <summary>Table of Contents</summary>
  <ol>
    <li>
      <a href="#about-the-project">About The Project</a>
      <ul>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#roadmap">Roadmap</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details> -->
<!-- ABOUT THE PROJECT -->

## About The Project

Robusta KRR (Kubernetes Resource Recommender) is a CLI tool for **optimizing resource allocation** in Kubernetes clusters. It gathers pod usage data from Prometheus and **recommends requests and limits** for CPU and memory. This **reduces costs and improves performance**.

### Auto-Apply Mode

Put right-sizing on auto-pilot by applying recommendations automatically. See the [KRR Enforcer docs](https://github.com/robusta-dev/krr/tree/main/enforcer).

### Data Integrations

[![Used to send data to KRR](./images/krr-datasources.svg)](#data-source-integrations)


_View Instructions for: [Prometheus](#prometheus-victoria-metrics-and-thanos-auto-discovery), [Thanos](#prometheus-victoria-metrics-and-thanos-auto-discovery), [Victoria Metrics](#prometheus-victoria-metrics-and-thanos-auto-discovery), [Google Managed Prometheus](./docs/google-cloud-managed-service-for-prometheus.md), [Amazon Managed Prometheus](#amazon-managed-prometheus), [Azure Managed Prometheus](#azure-managed-prometheus), [Coralogix](#coralogix-managed-prometheus),[Grafana Cloud](#grafana-cloud-managed-prometheus) and [Grafana Mimir](#grafana-mimir-auto-discovery)_



### Reporting Integrations

[![Used to receive information from KRR](./images/krr-other-integrations.svg)](#integrations)

_View instructions for: [Seeing recommendations in a UI](#ui-for-krr-recommendations), [Sending recommendations to Slack](#slack-notification), [Setting up KRR as a k9s plugin](#k9s-plugin), [Azure Blob Storage Export with Teams Notification](#azure-blob-teams-integration)_

### Features

- **No Agent Required**: Run a CLI tool on your local machine for immediate results. (Or run in-cluster for weekly [Slack reports](#slack-notification).)
- **Prometheus Integration**: Get recommendations based on the data you already have
- **Explainability**: [Understand how recommendations were calculated with explanation graphs](#krr-ui-on-robusta-saas)
- **Extensible Strategies**: Easily create and use your own strategies for calculating resource recommendations.
- **SaaS Platform**: See why KRR recommends what it does, by using the [Robusta SaaS platform](https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=features-saas-platform).
- **Agentic Cost Savings**: Go beyond KRR's rule-based recommendations with [HolmesGPT](#krr-ui-on-robusta-saas) — an AI agent that investigates your cluster to find and fix cost-saving opportunities, and generates fixes for KRR's recommendations.
- **Future Support**: Upcoming versions will support custom resources (e.g. GPUs) and custom metrics.

### How Much Can I Expect to Save with KRR?

According to a recent [Sysdig study](https://sysdig.com/blog/millions-wasted-kubernetes/), on average, Kubernetes clusters have:

- 69% unused CPU
- 18% unused memory

By right-sizing your containers with KRR, you can save an average of 69% on cloud costs.

Read more about [how KRR works](#how-krr-works)

## Difference with Kubernetes VPA

| Feature 🛠️                  | Robusta KRR 🚀                                                                                             | Kubernetes VPA 🌐                                           |
| --------------------------- | ---------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------- |
| Resource Recommendations 💡 | ✅ CPU/Memory requests and limits                                                                          | ✅ CPU/Memory requests and limits                           |
| Installation Location 🌍    | ✅ Not required to be installed inside the cluster, can be used on your own device, connected to a cluster | ❌ Must be installed inside the cluster                     |
| Workload Configuration 🔧   | ✅ No need to configure a VPA object for each workload                                                     | ❌ Requires VPA object configuration for each workload      |
| Immediate Results ⚡         | ✅ Gets results immediately (given Prometheus is running)                                                  | ❌ Requires time to gather data and provide recommendations |
| Reporting 📊                | ✅ Json, CSV, Markdown, [Web UI](#ui-for-krr-recommendations), and more!                                   | ❌ Not supported                                            |
| Extensibility 🔧            | ✅ Add your own strategies with few lines of Python                                                        | :warning: Limited extensibility                             |
| Explainability 📖           | ✅ [See graphs explaining the recommendations](#krr-ui-on-robusta-saas)                                    | ❌ Not supported                                            |
| Custom Metrics 📏           | 🔄 Support in future versions                                                                              | ❌ Not supported                                            |
| Custom Resources 🎛️         | 🔄 Support in future versions (e.g., GPU)                                                                  | ❌ Not supported                                            |
| Autoscaling 🔀              | 🔄 Support in future versions                                                                              | ✅ Automatic application of recommendations                 |
| Default History 🕒          | 14 days                                                                                                    | 8 days                                                     |
| Supports HPA 🔥             | ✅ Enable using `--allow-hpa` flag                                                                         | ❌ Not supported                                            |


<!-- GETTING STARTED -->

## Installation

### Requirements

KRR requires Prometheus 2.26+, [kube-state-metrics](https://github.com/kubernetes/kube-state-metrics) & [cAdvisor](https://github.com/google/cadvisor). cAdvisor is always required; kube-state-metrics can be replaced by an OpenTelemetry Collector, see [Using OpenTelemetry instead of kube-state-metrics](#requirements).

<details>
  <summary>Which metrics does KRR need?</summary>
No setup is required if you use kube-prometheus-stack or <a href="https://docs.robusta.dev/master/configuration/alertmanager-integration/embedded-prometheus.html">Robusta's Embedded Prometheus</a>.

If you have a different setup, make sure the following metrics exist:

- `container_cpu_usage_seconds_total` (cAdvisor)
- `container_memory_working_set_bytes` (cAdvisor)
- `kube_replicaset_owner` (kube-state-metrics)
- `kube_pod_owner` (kube-state-metrics)
- `kube_pod_status_phase` (kube-state-metrics)

The cluster summary additionally uses `kube_node_status_capacity` and `kube_pod_container_resource_requests`, and the OOMKill-aware strategies use `kube_pod_container_resource_limits` and `kube_pod_container_status_last_terminated_reason` (all kube-state-metrics). Scanning CronJobs also needs `kube_job_owner`, and DeploymentConfigs `kube_replicationcontroller_owner`.

_Note: If `kube_replicaset_owner`, `kube_pod_owner` or `kube_pod_status_phase` is absent, KRR will still work, but it will only consider currently-running pods when calculating recommendations. Historic pods that no longer exist in the cluster will not be taken into consideration._
</details>

<details>
  <summary>Using OpenTelemetry instead of kube-state-metrics</summary>

If your Kubernetes state metrics come from an OpenTelemetry Collector rather than from kube-state-metrics, KRR can query the OpenTelemetry metric names instead. Pass `--prometheus-metrics-dialect otel`, or leave the default `auto` and KRR will detect it by probing for `kube_pod_status_phase` first and `k8s_pod_phase` second (over the last hour, so a scrape gap does not change the result).

**The Kubernetes resource attributes have to be mapped onto the `namespace`, `pod` and `container` labels.** A Collector that exports them verbatim produces `k8s_namespace_name` / `k8s_pod_name` / `k8s_container_name`, which cannot be joined with the cAdvisor usage metrics. Detection checks for the mapped `namespace` and `pod` labels and logs what is missing rather than accepting such a pipeline. A `transform` processor in the metrics pipeline does the mapping:

```yaml
processors:
  transform/krr:
    metric_statements:
      - context: datapoint
        statements:
          - set(attributes["namespace"], resource.attributes["k8s.namespace.name"]) where resource.attributes["k8s.namespace.name"] != ""
          - set(attributes["pod"], resource.attributes["k8s.pod.name"]) where resource.attributes["k8s.pod.name"] != ""
          - set(attributes["container"], resource.attributes["k8s.container.name"]) where resource.attributes["k8s.container.name"] != ""
          - set(attributes["node"], resource.attributes["k8s.node.name"]) where resource.attributes["k8s.node.name"] != ""
          - set(attributes["host_name"], resource.attributes["host.name"]) where resource.attributes["host.name"] != ""
```

The `host_name` label is only used for node capacity. The `hostmetrics` receiver does not set `host.name` itself, so add the `resourcedetection` processor (for example with the `system` detector) before `transform/krr` in that pipeline.

| What KRR needs | kube-state-metrics dialect | `otel` dialect | OpenTelemetry source |
| --- | --- | --- | --- |
| node memory | `kube_node_status_capacity{resource="memory"}` (by `node`) | `system_memory_limit_bytes` (by `host_name`) | `hostmetrics` receiver, `memory` scraper with `system.memory.limit` enabled |
| node CPU | `kube_node_status_capacity{resource="cpu"}` (by `node`) | `system_cpu_logical_count` (by `host_name`) | `hostmetrics` receiver, `cpu` scraper with `system.cpu.logical.count` enabled |
| memory requests | `kube_pod_container_resource_requests{resource="memory"}` | `k8s_container_memory_request_bytes` | `k8s_cluster` receiver |
| CPU requests | `kube_pod_container_resource_requests{resource="cpu"}` | `k8s_container_cpu_request` | `k8s_cluster` receiver |
| memory limits | `kube_pod_container_resource_limits{resource="memory"}` | `k8s_container_memory_limit_bytes` | `k8s_cluster` receiver |
| pod phase | `kube_pod_status_phase{phase="Running"} == 1` | `k8s_pod_phase == 2` | `k8s_cluster` receiver |
| OOMKills | `kube_pod_container_status_last_terminated_reason{reason="OOMKilled"}` | `k8s_container_status_reason{k8s_container_status_reason="OOMKilled"}` | `k8s_cluster` receiver, `k8s.container.status.reason` enabled (off by default) |

_Note: OOMKill detection (`--use-oomkill-data`) is best effort with the `otel` dialect. `kube_pod_container_status_last_terminated_reason` keeps reporting the last termination after a container restarts, while `k8s.container.status.reason` describes the current state only: it returns to 0 as soon as the container restarts or enters `CrashLoopBackOff`. An OOMKill is seen only if the Collector collects while the container is still in the terminated state, so most are missed. Use kube-state-metrics if you rely on `--use-oomkill-data`._

Container **usage** metrics (`container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`) are always queried under their cAdvisor names, in every dialect. An OpenTelemetry-only setup must therefore still scrape cAdvisor, for example with the Collector's `prometheus` receiver.

Pod owners are resolved separately from the dialect, because the OpenTelemetry `k8s_cluster` receiver has no equivalent of the `kube_*_owner` metrics:

- `--prometheus-owner-resolution kube-state-metrics` walks the `kube_replicaset_owner` / `kube_replicationcontroller_owner` / `kube_job_owner` / `kube_pod_owner` chain. This is what KRR has always done.
- `--prometheus-owner-resolution recording-rule` resolves the pods of a workload with a single query against a pod owner recording rule, `namespace_workload_pod:kube_pod_owner:relabel` by default (override with `--prometheus-workload-recording-rule`). The rule must expose the `workload`, `workload_type`, `pod` and `namespace` labels, plus the label passed to `--prometheus-cluster-label` when that flag is used. It only covers Deployments, DaemonSets, StatefulSets, Jobs and ReplicaSets; any other kind falls back to the owner chain. This also cuts one query per workload on large clusters.
- `--prometheus-owner-resolution auto` (the default) uses the owner chain when `kube_pod_owner` has data, the recording rule when it does not but the rule has data, and the owner chain otherwise.
</details>


### Installation Methods

<details>
  <summary>Brew (Mac/Linux)</summary>

1. Add our tap:

```sh
brew tap robusta-dev/homebrew-krr
```

2. Install KRR:

```sh
brew install krr
```

3. Check that installation was successful:

```sh
krr --help
```

4. Run KRR (first launch might take a little longer):

```sh
krr simple
```
</details>

<details>
  <summary>Windows</summary>

You can install using brew (see above) on [WSL2](https://docs.brew.sh/Homebrew-on-Linux), or install from source (see below).
</details>

<details>
  <summary>Docker image, binaries, and airgapped installation (offline environments)</summary>

You can download pre-built binaries from <a href="https://github.com/robusta-dev/krr/releases">Releases</a> or use the prebuilt Docker container. Replace `<version>` with the latest version from the Releases page:

```
us-central1-docker.pkg.dev/genuine-flight-317411/robusta/krr:<version>
```

We do **not** recommend installing KRR from source in airgapped environments due to the headache of installing Python dependencies. Use one of the above methods instead and contact us (via Slack, GitHub issues, or email) if you need assistance.
</details>

<details>
  <summary>In-Cluster</summary>

Apart from running KRR as a CLI tool you can also run KRR inside your cluster. We suggest installing KRR via the <a href="https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=in-cluster-robusta-platform">Robusta Platform</a>
. It gives you a <a href="https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=in-cluster-ui">UI</a> with some features like the following
* View application usage history graphs on which recommendations are based.
* Get application, namespace and cluster level recommendations.
* YAML configuration to apply the suggested recommendation and more

<img src="./images/ui_screenshot_new.png">

<img src="./images/ui_recommendation.png">

You can also run KRR in-cluster as a Kubernetes Job, if you don't want to view results easily in a <a href="https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=in-cluster-ui">UI</a>. 

```
kubectl apply -f https://raw.githubusercontent.com/robusta-dev/krr/refs/heads/main/docs/krr-in-cluster/krr-in-cluster-job.yaml

```
</details>


<details>
  <summary>From Source</summary>

1. Make sure you have [Python 3.10](https://www.python.org/downloads/) (or greater, up to 3.12.9) installed
2. Clone the repo:

```sh
git clone https://github.com/robusta-dev/krr
```

3. Navigate to the project root directory (`cd ./krr`)
4. Install requirements:

```sh
pip install -r requirements.txt
```

5. Run the tool:

```sh
python krr.py --help
```

Notice that using source code requires you to run as a python script, when installing with brew allows to run `krr`.
All above examples show running command as `krr ...`, replace it with `python krr.py ...` if you are using a manual installation.

</details>

### Additional Options

- [View KRR Reports in a Web UI](#ui-for-krr-recommendations)
- [Receive KRR Reports Weekly in Slack](#slack-notification)

### Environment-Specific Instructions
Setup KRR for...
- [Google Cloud Managed Prometheus](./docs/google-cloud-managed-service-for-prometheus.md)
- [Azure Managed Prometheus](#azure-managed-prometheus)
- [Amazon Managed Prometheus](#amazon-managed-prometheus)
- [Coralogix Managed Prometheus](#coralogix-managed-prometheus)
- [Grafana Cloud Managed Prometheus](#grafana-cloud-managed-prometheus)
- [Grafana Mimir](#grafana-mimir-auto-discovery)

<p align="right">(<a href="#readme-top">back to top</a>)</p>


**Trusting custom Certificate Authority (CA) certificate:**

If your llm provider url uses a certificate from a custom CA, in order to trust it, base-64 encode the certificate, and store it in an environment variable named ``CERTIFICATE``

## KRR UI on Robusta SaaS

We highly recommend using the [Robusta SaaS platform](https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=krr-ui-robusta-saas-platform). You can:

- Understand individual app recommendations with app usage history
- Sort and filter recommendations by namespace, priority, and more
- Give devs a YAML snippet to fix the problems KRR finds
- Automatically generate fixes for KRR recommendations using AI and HolmesGPT

KRR right-sizes your workloads using predetermined strategies. To uncover cost-saving opportunities that go beyond fixed rules, the platform pairs KRR with [HolmesGPT](https://github.com/robusta-dev/holmesgpt) — an AI agent that investigates your clusters and reasons about where you're overspending, instead of relying on hardcoded rules. Let it find and fix cost-saving opportunities for you.

<p align="center">
  <img src="./images/krr-create-pr.png" alt="Create PR with AI-generated fix for KRR recommendation" width="450">
</p>

<!-- USAGE EXAMPLES -->


## Usage

<details>
  <summary>Basic usage</summary>

```sh
krr simple
```
</details>

<details>
  <summary>Tweak the recommendation algorithm (strategy)</summary>

Most helpful flags:

- `--cpu-min` Sets the minimum recommended cpu value in millicores
- `--mem-min` Sets the minimum recommended memory value in MB
- `--history_duration` The duration of the Prometheus history data to use (in hours)

More specific information on Strategy Settings can be found using

```sh
krr simple --help
```
</details>

<details>
  <summary>Giving an Explicit Prometheus URL</summary>

If your Prometheus is not auto-connecting, you can use `kubectl port-forward` for manually forwarding Prometheus.

For example, if you have a Prometheus Pod called `kube-prometheus-st-prometheus-0`, then run this command to port-forward it:

```sh
kubectl port-forward pod/kube-prometheus-st-prometheus-0 9090
```

Then, open another terminal and run krr in it, giving an explicit Prometheus url:

```sh
krr simple -p http://127.0.0.1:9090
```
</details>

<details>
  <summary>Run on specific namespaces</summary>

List as many namespaces as you want with `-n` (in this case, `default` and `ingress-nginx`)

```sh
krr simple -n default -n ingress-nginx
```

The -n flag also supports regex matches like -n kube-.*. To use regexes, you must have permissions to list namespaces in the target cluster.

```sh
krr simple -n default -n 'ingress-.*'
```

See [example ServiceAccount and RBAC permissions](./tests/single_namespace_permissions.yaml)
</details>

<details>
  <summary>Run on workloads filtered by label</summary>

Use a <a href="https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/#api">label selector</a>

```sh
python krr.py simple --selector 'app.kubernetes.io/instance in (robusta, ingress-nginx)'
```
</details>

<details>
  <summary>Group jobs by specific labels</summary>

Group jobs that have specific labels into GroupedJob objects for consolidated resource recommendations. This is useful for batch jobs, data processing pipelines, or any workload where you want to analyze resource usage across multiple related jobs.

```sh
krr simple --job-grouping-labels app,team
```

This will:
- Group jobs that have either `app` or `team` labels (or both)
- Create GroupedJob objects with names like `app=frontend`, `team=backend`, etc.
- Provide resource recommendations for the entire group instead of individual jobs
- Jobs with the specified labels will be excluded from regular Job listing

You can specify multiple labels separated by commas:

```sh
krr simple --job-grouping-labels app,team,environment
```

Each job will be grouped by each label it has, so a job with `app=api,team=backend` will appear in both `app=api` and `team=backend` groups.

### Limiting how many jobs are included per group

Use `--job-grouping-limit <N>` to cap how many jobs are included **per group** (useful when there are many historical jobs).

```sh
krr simple --job-grouping-labels app,team --job-grouping-limit 3
```

* Each label group will include at most **N** jobs (e.g., the first 3 returned by the API).
* Other matching jobs beyond the limit are ignored for that group.
* If not specified, the default limit is **500** jobs per group.

</details>

<details>
  <summary>Override the kubectl context</summary>

By default krr will run in the current context. If you want to run it in a different context:

```sh
krr simple -c my-cluster-1 -c my-cluster-2
```

</details>

<details>
  <summary>Output formats for reporting (JSON, YAML, CSV, and more)</summary>

Currently KRR ships with a few formatters to represent the scan data:

- `table` - a pretty CLI table used by default, powered by [Rich](https://github.com/Textualize/rich) library
- `json`
- `yaml`
- `pprint` - data representation from python's pprint library
- `csv` - export data to a csv file in the current directory
- `csv-raw` - csv with raw data for calculation
- `html`

To run a strategy with a selected formatter, add a `-f` flag. Usually this should be combined with `--fileoutput <filename>` to write clean output to file without logs:

```sh
krr simple -f json --fileoutput krr-report.json
```

If you prefer, you can also use `--logtostderr` to get clean formatted output in one file and error logs in another:

```sh
krr simple --logtostderr -f json > result.json 2> logs-and-errors.log
```
</details>

<details>
  <summary>Centralized Prometheus (multi-cluster)</summary>
  <p ><a href="#scanning-with-a-centralized-prometheus">See below on filtering output from a centralized prometheus, so it matches only one cluster</a></p>

</details>

<details>
  <summary>Prometheus Authentication</summary>

KRR supports all known authentication schemes for Prometheus, VictoriaMetrics, Coralogix, and other Prometheus compatible metric stores.

Refer to `krr simple --help`, and look at the flags `--prometheus-url`, `--prometheus-auth-header`, `--prometheus-headers` `--prometheus-ssl-enabled`, `--coralogix-token`, and the various `--eks-*` flags.

If you need help, contact us on Slack, email, or by opening a GitHub issue.
</details>

<details>
  <summary>Debug mode</summary>
If you want to see additional debug logs:

```sh
krr simple -v
```

</details>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

## How KRR works

### Metrics Gathering

Robusta KRR uses the following Prometheus queries to gather usage data:

- CPU Usage:

  ```
  sum(irate(container_cpu_usage_seconds_total{{namespace="{object.namespace}", pod="{pod}", container="{object.container}"}}[{step}]))
  ```

- Memory Usage:

  ```
  sum(container_memory_working_set_bytes{job="kubelet", metrics_path="/metrics/cadvisor", image!="", namespace="{object.namespace}", pod="{pod}", container="{object.container}"})
  ```

[_Need to customize the metrics? Tell us and we'll add support._](https://github.com/robusta-dev/krr/issues/new)

Get a breakdown of KRR recommendations in the [Robusta SaaS](#krr-ui-on-robusta-saas).

### Algorithm

By default, we use a _simple_ strategy to calculate resource recommendations. It is calculated as follows (_The exact numbers can be customized in CLI arguments_):

- For CPU, we set a request at the 95th percentile with no limit. Meaning, in 95% of the cases, your CPU request will be sufficient. For the remaining 5%, we set no limit. This means your pod can burst and use any CPU available on the node - e.g. CPU that other pods requested but aren’t using right now.

- For memory, we take the maximum value over the past week and add a 15% buffer.

### Prometheus connection

Find about how KRR tries to find the default Prometheus to connect <a href="#prometheus-victoria-metrics-and-thanos-auto-discovery">here</a>.

<p align="right">(<a href="#readme-top">back to top</a>)</p>


<!-- ADVANCED USAGE EXAMPLES -->



## Data Source Integrations
<details id="prometheus-victoria-metrics-and-thanos-auto-discovery"><summary> Prometheus, Victoria Metrics and Thanos auto-discovery</summary>

By default, KRR will try to auto-discover the running Prometheus Victoria Metrics and Thanos.
For discovering Prometheus it scans services for those labels:

```python
"app=kube-prometheus-stack-prometheus"
"app=prometheus,component=server"
"app=prometheus-server"
"app=prometheus-operator-prometheus"
"app=rancher-monitoring-prometheus"
"app=prometheus-prometheus"
```

For Thanos its these labels:

```python
"app.kubernetes.io/component=query,app.kubernetes.io/name=thanos",
"app.kubernetes.io/name=thanos-query",
"app=thanos-query",
"app=thanos-querier",
```

And for Victoria Metrics its the following labels:

```python
"app.kubernetes.io/name=vmsingle",
"app.kubernetes.io/name=victoria-metrics-single",
"app.kubernetes.io/name=vmselect",
"app=vmselect",
```

If none of those labels result in finding Prometheus, Victoria Metrics or Thanos, you will get an error and will have to pass the working url explicitly (using the `-p` flag).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

<details id="scanning-with-a-centralized-prometheus">
<summary>Scanning with a Centralized Prometheus</summary>

If your Prometheus monitors multiple clusters we require the label you defined for your cluster in Prometheus.

For example, if your cluster has the Prometheus label `cluster: "my-cluster-name"`, then run this command:

```sh
krr.py simple --prometheus-label cluster -l my-cluster-name
```

You may also need the `-p` flag to explicitly give Prometheus' URL.

</details>


<details id="azure-managed-prometheus">
<summary>Azure Managed Prometheus</summary>

For Azure managed Prometheus you need to generate an access token, which can be done by running the following command:

```sh
# If you are not logged in to Azure, uncomment out the following line
# az login
AZURE_BEARER=$(az account get-access-token --resource=https://prometheus.monitor.azure.com  --query accessToken --output tsv); echo $AZURE_BEARER
```

Than run the following command with PROMETHEUS_URL substituted for your Azure Managed Prometheus URL:

```sh
python krr.py simple --namespace default -p PROMETHEUS_URL --prometheus-auth-header "Bearer $AZURE_BEARER"
```

<p ><a href="#scanning-with-a-centralized-prometheus">See here about configuring labels for centralized prometheus</a></p>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

<details id="google-managed-prometheus">
<summary>Google Managed Prometheus (GMP)</summary>

Please find the detailed GMP usage instructions [here](https://github.com/robusta-dev/krr/blob/main/docs/google-cloud-managed-service-for-prometheus.md)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

<details id="amazon-managed-prometheus">
<summary>Amazon Managed Prometheus</summary>

For Amazon Managed Prometheus you need to add your Prometheus link and the flag --eks-managed-prom and krr will automatically use your aws credentials

```sh
python krr.py simple -p "https://aps-workspaces.REGION.amazonaws.com/workspaces/..." --eks-managed-prom
```

Additional optional parameters are:

```sh
--eks-profile-name PROFILE_NAME_HERE # to specify the profile to use from your config
--eks-access-key ACCESS_KEY # to specify your access key
--eks-secret-key SECRET_KEY # to specify your secret key
--eks-service-name SERVICE_NAME # to use a specific service name in the signature
--eks-managed-prom-region REGION_NAME # to specify the region the Prometheus is in
```

<p ><a href="#scanning-with-a-centralized-prometheus">See here about configuring labels for centralized prometheus</a></p>

<p align="right">(<a href="#readme-top">back to top</a>)</p>
</details>


<details id="coralogix-managed-prometheus">
<summary>Coralogix Managed Prometheus</summary>

For Coralogix managed Prometheus you need to specify your Prometheus link and add the flag coralogix_token with your Logs Query Key

```sh
python krr.py simple -p "https://prom-api.coralogix..." --coralogix_token
```

<p ><a href="#scanning-with-a-centralized-prometheus">See here about configuring labels for centralized prometheus</a></p>

<p align="right">(<a href="#readme-top">back to top</a>)</p>
</details>

<details id="grafana-cloud-managed-prometheus">
<summary>Grafana Cloud Managed Prometheus</summary>

For Grafana Cloud managed Prometheus you need to specify Prometheus link, Prometheus user, and an access token of your Grafana Cloud stack. The Prometheus link and user for the stack can be found on the Grafana Cloud Portal. An access token with a `metrics:read` scope can also be created using Access Policies on the same portal.

Next, run the following command, after setting the values of PROM_URL, PROM_USER, and PROM_TOKEN variables with your Grafana Cloud stack's Prometheus link, Prometheus user, and access token.

```sh
python krr.py simple -p $PROM_URL --prometheus-auth-header "Bearer ${PROM_USER}:${PROM_TOKEN}" --prometheus-ssl-enabled
```

<p ><a href="#scanning-with-a-centralized-prometheus">See here about configuring labels for centralized prometheus</a></p>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

<details id="grafana-mimir-auto-discovery">
<summary> Grafana Mimir auto-discovery</summary>

By default, KRR will try to auto-discover the running Grafana Mimir.

For discovering Prometheus it scans services for those labels:
```python
  "app.kubernetes.io/name=mimir,app.kubernetes.io/component=query-frontend"
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

## Integrations

<details id="ui-for-krr-recommendations">
<summary>UI for KRR recommendations</summary>

We highly recommend using the [Robusta SaaS platform](https://platform.robusta.dev/signup/?benefits=krr&utm_source=github&utm_medium=krr-readme&utm_content=integrations-robusta-saas-platform). You can:

- Understand individual app recommendations with app usage history
- Sort and filter recommendations by namespace, priority, and more
- Give dev's a YAML snippet to fix the problems KRR finds
- Automatically generate fixes for KRR recommendations using AI and HolmesGPT
- Go beyond KRR's rule-based recommendations with [HolmesGPT](https://github.com/robusta-dev/holmesgpt), an AI agent that investigates your cluster to find and fix cost-saving opportunities


</details>

<details id="slack-notification">
<summary>Slack Notification</summary>

Put cost savings on autopilot. Get notified in Slack about recommendations above X%. Send a weekly global report, or one report per team.

![Slack Screen Shot][slack-screenshot]

### Prerequisites

- A Slack workspace

### Setup

1. [Install Robusta with Helm to your cluster and configure slack](https://docs.robusta.dev/master/installation.html)
2. Create your KRR slack playbook by adding the following to `generated_values.yaml`:

```
customPlaybooks:
# Runs a weekly krr scan on the namespace devs-namespace and sends it to the configured slack channel
customPlaybooks:
- triggers:
  - on_schedule:
      fixed_delay_repeat:
        repeat: -1 # number of times to run or -1 to run forever
        seconds_delay: 604800 # 1 week
  actions:
  - krr_scan:
      args: "--namespace devs-namespace" ## KRR args here
  sinks:
      - "main_slack_sink" # slack sink you want to send the report to here
```

3. Do a Helm upgrade to apply the new values: `helm upgrade robusta robusta/robusta --values=generated_values.yaml --set clusterName=<YOUR_CLUSTER_NAME>`


<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

<details id="k9s-plugin">
<summary>k9s Plugin</summary>

  Install our k9s Plugin to get recommendations directly in deployments/daemonsets/statefulsets views.

  Plugin: [resource recommender](https://github.com/derailed/k9s/blob/master/plugins/resource-recommendations.yaml)

  Installation instructions: [k9s docs](https://k9scli.io/topics/plugins/)
</details>

<details id="azure-blob-teams-integration">
<summary>Azure Blob Storage Export with Microsoft Teams Notifications</summary>

Export KRR reports directly to Azure Blob Storage and get notified in Microsoft Teams when reports are generated.

![Teams Notification Screenshot][teams-screenshot]

### Prerequisites

- An Azure Storage Account with a container for storing reports
- A Microsoft Teams channel with an incoming webhook configured
- Azure SAS URL with write permissions to your storage container

### Setup

1. **Create Azure Storage Container**: Set up a container in your Azure Storage Account (e.g., `fileuploads`)

2. **Generate SAS URL**: Create a SAS URL for your container with write permissions:
   ```bash
   # Example SAS URL format (replace with your actual values)
   https://yourstorageaccount.blob.core.windows.net/fileuploads?sv=2024-11-04&ss=bf&srt=o&sp=wactfx&se=2026-07-21T21:12:48Z&st=2025-07-21T12:57:48Z&spr=https&sig=...
   ```

3. **Configure Teams Webhook**: Set up an incoming webhook in your Microsoft Teams channel (located in the Workflows tab)

4. **Run KRR with Azure Integration**:
   ```bash
   krr simple -f html \
     --azurebloboutput "https://yourstorageaccount.blob.core.windows.net/fileuploads?sv=..." \
     --teams-webhook "https://your-teams-webhook-url" \
     --azure-subscription-id "your-subscription-id" \
     --azure-resource-group "your-resource-group"
   ```

### Features

- **Automatic File Upload**: Reports are automatically uploaded to Azure Blob Storage with timestamped filenames
- **Teams Notifications**: Rich adaptive cards are sent to Teams when reports are generated
- **Direct Links**: Teams notifications include direct links to view files in Azure Portal
- **Multiple Formats**: Supports all KRR output formats (JSON, CSV, HTML, YAML, etc.)
- **Secure**: Uses SAS URLs for secure, time-limited access to your storage

### Command Options

| Flag | Description |
|------|-------------|
| `--azurebloboutput` | Azure Blob Storage SAS URL base path (make sure you include the container name; filename will be auto-appended) |
| `--teams-webhook` | Microsoft Teams webhook URL for notifications |
| `--azure-subscription-id` | Azure Subscription ID (for Azure Portal links in Teams) |
| `--azure-resource-group` | Azure Resource Group name (for Azure Portal links in Teams) |

### Example Usage

```bash
# Basic Azure Blob export
krr simple -f json --azurebloboutput "https://mystorageaccount.blob.core.windows.net/reports?sv=..."

# With Teams notifications
krr simple -f html \
  --azurebloboutput "https://mystorageaccount.blob.core.windows.net/reports?sv=..." \
  --teams-webhook "https://outlook.office.com/webhook/..." \
  --azure-subscription-id "12345678-1234-1234-1234-123456789012" \
  --azure-resource-group "my-resource-group"
```

### Teams Notification Features

The Teams adaptive card includes:
- 📊 Report generation announcement
- Namespace and format details  
- Generation timestamp
- Storage account and container information
- Direct "View in Azure Storage" button linking to Azure Portal

<p align="right">(<a href="#readme-top">back to top</a>)</p>

</details>

## Creating a Custom Strategy/Formatter

Look into the [examples](https://github.com/robusta-dev/krr/tree/main/examples) directory for examples on how to create a custom strategy/formatter.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- TESTING -->

## Testing

_We use pytest to run tests._

1. Install the project manually (see above)
2. Navigate to the project root directory
3. Install [poetry](https://python-poetry.org/docs/#installing-with-the-official-installer)
4. Install dev dependencies:

```sh
poetry install --group dev
```

5. Install robusta_krr as editable dependency:

```sh
pip install -e .
```

6. Run the tests:

```sh
poetry run pytest
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTRIBUTING -->

## Contributing

Contributions are what make the open source community such an amazing place to learn, inspire, and create. Any contributions you make are **greatly appreciated**.

If you have a suggestion that would make this better, please fork the repo and create a pull request. You can also simply open an issue with the tag "enhancement".
Don't forget to give the project a star! Thanks again!

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->

## License

Distributed under the MIT License. See [LICENSE.txt](https://github.com/robusta-dev/krr/blob/main/LICENSE) for more information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->

## Support

If you have any questions, contact **support@robusta.dev** or message us on [robustacommunity.slack.com](https://bit.ly/robusta-slack)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
<!-- https://www.markdownguide.org/basic-syntax/#reference-style-links -->

[contributors-shield]: https://img.shields.io/github/contributors/othneildrew/Best-README-Template.svg?style=for-the-badge
[contributors-url]: https://github.com/othneildrew/Best-README-Template/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/othneildrew/Best-README-Template.svg?style=for-the-badge
[forks-url]: https://github.com/othneildrew/Best-README-Template/network/members
[stars-shield]: https://img.shields.io/github/stars/othneildrew/Best-README-Template.svg?style=for-the-badge
[stars-url]: https://github.com/othneildrew/Best-README-Template/stargazers
[issues-shield]: https://img.shields.io/github/issues/othneildrew/Best-README-Template.svg?style=for-the-badge
[issues-url]: https://github.com/othneildrew/Best-README-Template/issues
[license-shield]: https://img.shields.io/github/license/othneildrew/Best-README-Template.svg?style=for-the-badge
[license-url]: https://github.com/othneildrew/Best-README-Template/blob/master/LICENSE.txt
[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555
[linkedin-url]: https://linkedin.com/in/othneildrew
[product-screenshot]: images/screenshot.jpeg
[slack-screenshot]: images/krr_slack_example.png
[ui-screenshot]: images/ui_video.gif
[teams-screenshot]: images/krr_teams_example.png
