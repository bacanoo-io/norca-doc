---
title: "Metrics Store HTTP API"
linkTitle: "Metrics Store"
description: "The /metrics endpoints return the history of the task group usage, the nodes, the cluster and the quotas the servers keep."
---

The `/metrics` endpoints return the history of the
[metrics store](/docs/configuration/metrics_store) of a server: the history of
a metric, the list of the series, and the usage summary of a task group.

## Read History

Every server keeps the full history, so the server that answers the request
reads its own store; **the request is not forwarded to the leader**.

| Method | Path                  | Produces           |
| ------ | --------------------- | ------------------ |
| `GET`  | `/v1/metrics/history` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `namespace:read-job` for a metric of a task group (`norca.group.*`, an application value `norca.group.app.<name>` and a reported value `norca.group.reported.<name>` too) and, in the namespace of the label `ns`, for a scaling metric (`norca.scaling.*`; without `ns` only a management token), `node:read` for a cluster, nodes or node metric, `quota:read` for a quota metric, `operator:read` for the autopilot, scheduler, secrets, security, autoscaler, store, server (`norca.server.*`, `norca.bus.*`) and object count metrics, `namespace:list-jobs` in the namespace `ns` for the job metrics, `backup:read` for the backup metrics, `read` on the objects of the kind for the node group, load balancer and `norca.object.reported.<name>` metrics; see [Access](/docs/configuration/metrics_store#access) |

### Parameters

- `metric` `(string: "norca.group.cpu")` - One of the
  [metrics](/docs/configuration/metrics_store#metrics), or the
  [application value](/docs/configuration/metrics_store#application-values-and-scaling-series)
  `norca.group.app.<name>` of a scaled task group (it is listed in the `App` of
  the group in the [series list](#list-series)), a value an operator
  [reported](/docs/api/reported-metrics), `norca.group.reported.<name>` (listed
  in `Reported`), or a scaling metric,
  `norca.scaling.desired`, `running`, `observed` or `held`. A name of an
  application value that is not valid is refused as an unknown metric.
- `job` `(string: "")` - The ID of the job; required for a metric of a task
  group. For a scaling metric it is the label of the same name.
- `group` `(string: "")` - The name of the task group; required for a metric
  of a task group.
- `namespace` `(string: "default")` - The namespace of the job.
- `dc`, `pool` `(string: "")` - The datacenter and node pool of a cluster,
  nodes or node metric.
- `class` `(string: "")` - The node class of a cluster metric. Without it
  the series covers all the nodes of the datacenter and pool; with a node
  class, only the nodes of that class.
- `node` `(string: "")` - The node ID of a node metric (`norca.node.*`). A
  node metric needs all four labels as the series list shows them: `node`,
  and the `dc`, `pool` and `class` of the node.
- `quota` `(string: "")` - The quota of a quota metric.
- The labels of the other metrics are parameters of the same name:
  - `ns` for `norca.jobs.*`, `norca.lb.*` and `norca.scaling.*`; the scaling
    metrics also take `job` and `group`, `policy` (the ID of the scaling
    policy), `kind` and `name` (the custom object of a policy; empty for a task
    group) and, for `norca.scaling.held`, `reason`. A request names all of the
    labels of a series, as the series list shows them,
  - `name` for `norca.lb.*`,
  - `ns`, `kind` (as `<group>/<Kind>`) and `name` for the values an operator
    reported for a custom object, `norca.object.reported.<name>` (`ns` is empty
    for an object of a cluster-scoped kind); they need `read` on the kind,
    in the namespace `ns` or, for an empty `ns`, in the namespace `*`,
  - `destination` for `norca.backup.size_bytes` and `duration_seconds`,
  - `webhook` for `norca.security.webhook_*`,
  - `group` for `norca.nodegroup.*` and `type` for `norca.nodegroup.condition`,
  - `kind` for `norca.objects.*`,
  - `peer` for `norca.server.raft_append_entries_seconds`.

  A metric without labels (`norca.sched.*`, for example) takes none.
- `from` `(string: "1h")` - The start of the history: an RFC 3339 time, Unix
  seconds, or a duration before now.
- `to` `(string: "")` - The end of the history (exclusive), in the same
  formats; empty is now.
- `max_points` `(int: 360)` - The largest number of points, up to 2000. The
  stored points are combined into steps of at least the sample interval: the
  mean of the averages and the largest maximum of each step. Steps without
  points are left out.
- `server_id` `(string: "")` - The name or ID of a server of the region to read
  instead. The [server metrics](/docs/configuration/metrics_store#server-metrics)
  (`norca.server.*`, `norca.bus.*`) are those of the server that answers, so
  this is how to read those of another server.

### Sample Request

```shell-session
$ curl -H "X-Nomad-Token: $NORCA_TOKEN" \
    "https://localhost:4646/v1/metrics/history?job=api&group=web&from=6h&max_points=3"
```

An application value and the count a policy asked for, of a scaled group (the
labels of a scaling series are all given, `kind` and `name` empty for a task
group):

```shell-session
$ curl -H "X-Nomad-Token: $NORCA_TOKEN" \
    "https://localhost:4646/v1/metrics/history?metric=norca.group.app.http_requests_in_flight&job=api&group=web&from=1h"
$ curl -H "X-Nomad-Token: $NORCA_TOKEN" \
    "https://localhost:4646/v1/metrics/history?metric=norca.scaling.desired&ns=default&job=api&group=web&policy=$POLICY_ID&kind=&name=&from=1h"
```

### Sample Response

`Enabled` is `false`, with no points, when the server keeps no history. The
request fails with `503` when the server could not open its
[metrics store](/docs/configuration/metrics_store#crashes-and-full-disks).
`Step` is in nanoseconds. `Retention` (nanoseconds) is the retention of the
server that answers for the store that keeps the metric: `host_retention`
for the node and server metrics (`norca.node.*`, `norca.server.*`,
`norca.bus.*`), which the hosts store keeps, `retention` for the others. It
is the longest range the server holds of the metric.

`JobID` is the job whose history it is. For a run of a periodic or dispatched job
that is the parent job, which has the history of all its runs.

```json
{
  "Enabled": true,
  "Metric": "norca.group.cpu",
  "JobID": "api",
  "Step": 7200000000000,
  "Retention": 2592000000000000,
  "Points": [
    { "Time": "2026-10-31T04:00:00Z", "Avg": 21.4, "Max": 63.0 },
    { "Time": "2026-10-31T06:00:00Z", "Avg": 24.9, "Max": 71.5 },
    { "Time": "2026-10-31T08:00:00Z", "Avg": 18.2, "Max": 40.1 }
  ]
}
```

## List Series

This endpoint lists the task groups with series in the namespaces the token
may read jobs of, and the series of the other metrics (cluster, nodes, quota,
scheduler and control plane, objects) the token may read.

| Method | Path                 | Produces           |
| ------ | -------------------- | ------------------ |
| `GET`  | `/v1/metrics/series` | `application/json` |

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | none; the list is filtered |

### Sample Response

`Retention` is the retention of the main store of the server that answers,
`HostRetention` that of its hosts store (the node and server metrics), in
nanoseconds.

For each task group:

- `Scaled` is `true` while an enabled scaling policy scales the group (see
  [the scaled groups](/docs/configuration/metrics_store#application-values-and-scaling-series)).
  Only a scaled group has application values and
  [scaling series](/docs/configuration/metrics_store#application-values-and-scaling-series).
- `App` lists the names of its application values, sorted; the history of a name
  is the metric `norca.group.app.<name>` of the group. The field is left out when
  the group has none.
- `Reported` lists the names of the values an operator reported for the group,
  sorted; the history of a name is the metric `norca.group.reported.<name>`. The
  field is left out when the group has none. A reported value is stored like an
  application value, with an average and a maximum; the history keeps it after
  its time to live ended, which only the autoscaler applies.
- The scaling series of the group are in `Gauges`, with the
  labels to put in the history request.

```json
{
  "Enabled": true,
  "Retention": 2592000000000000,
  "HostRetention": 604800000000000,
  "Groups": [
    { "Namespace": "default", "JobID": "api", "Group": "web", "App": ["http_requests_in_flight"], "Scaled": true },
    { "Namespace": "default", "JobID": "api", "Group": "batch", "Scaled": false }
  ],
  "Gauges": [
    { "Metric": "norca.cluster.cpu_used", "Labels": { "dc": "dc1", "pool": "default", "class": "" } },
    { "Metric": "norca.scaling.desired", "Labels": { "ns": "default", "job": "api", "group": "web", "policy": "5ef1b0a2-4c1e-8d3b-7a69-0f2d1c4e8b37", "kind": "", "name": "" } },
    { "Metric": "norca.node.cpu_used", "Labels": { "node": "f7476465-4d6e-c0de-26d0-e383c49be941", "dc": "dc1", "pool": "default", "class": "" } }
  ]
}
```

## Read Usage Summary

This endpoint returns the usage of a task group over a window, per
allocation, against the CPU and memory an allocation of the current job
version has: for every usage metric the mean of the interval averages, the
95th percentile and the largest of the interval maxima.

| Method | Path                  | Produces           |
| ------ | --------------------- | ------------------ |
| `GET`  | `/v1/metrics/summary` | `application/json` |

| Blocking Queries | ACL Required         |
| ---------------- | -------------------- |
| `NO`             | `namespace:read-job` |

### Parameters

- `job` `(string: <required>)` - The ID of the job.
- `group` `(string: <required>)` - The name of the task group.
- `namespace` `(string: "default")` - The namespace of the job.
- `window` `(string: "720h")` - The range before now.
- `server_id` `(string: "")` - The name or ID of a server of the region to read
  instead.

### Sample Response

```json
{
  "Enabled": true,
  "JobID": "api",
  "Window": 2592000000000000,
  "AllocatedCPUMHz": 2000,
  "AllocatedMemoryMB": 1024,
  "Metrics": {
    "norca.group.cpu_mhz": { "Avg": 312.5, "P95": 451.0, "Max": 980.2, "Samples": 86400 },
    "norca.group.memory_mb": { "Avg": 402.1, "P95": 488.0, "Max": 612.7, "Samples": 86400 }
  }
}
```

The summary has `norca.group.cpu`, `cpu_mhz`, `cpu_throttled`, `memory`,
`memory_mb` and `memory_cache_mb`. `JobID` is the job whose usage it is: the
parent job for a run of a periodic or dispatched job.

## Read Metrics Store Status

This endpoint returns the state of the metrics store of the server that
answers the request, or of the server named by `server_id`.

| Method | Path                         | Produces           |
| ------ | ---------------------------- | ------------------ |
| `GET`  | `/v1/operator/metrics-store` | `application/json` |

| Blocking Queries | ACL Required    |
| ---------------- | --------------- |
| `NO`             | `operator:read` |

### Parameters

- `server_id` `(string: "")` - The name or ID of a server of the region to
  report.

### Sample Response

Durations are in nanoseconds. The fields at the top are those of the main
store; `Hosts` is the state of the hosts store, which keeps the node and
server metrics (`null` when the store is disabled). `Error` tells why the
server could not open its store, which is enabled; `Enabled` is `false` then.
`Series` counts the series of the jobs, which `MaxSeries` limits, and `ClusterSeries`
those of the nodes and the cluster, which have a
[limit of their own](/docs/configuration/metrics_store#series-of-the-cluster);
`Hosts.Series` counts the series in the hosts store. `Retention`, `MaxDiskSize`, `Hosts.Retention`,
`Hosts.MaxDiskSize` and `MaxSeries` are the effective values, which a
[reload](/docs/configuration/metrics_store#reload) of the server changes. **An
`Oldest` point younger than the retention of its store, on a store that has
run for longer, means that its disk cap (`max_disk_size` or
`host_max_disk_size`) removed partitions before their time.** The counters of
what the store left out are:

- **`DroppedReports`:** reports too old to store, or late for a window that was
  written already.
- **`DroppedGroups`:** task groups no policy scales, and gauges that are not
  those of a scaled group, left out at the series limit less the reserve.
- **`DroppedNames`:** application or reported values left out because their task
  group or custom object has 16 names already. A task group or an object
  first gives up the name it stopped reporting, if there is one.
- **`DroppedScaledSeries`:** series of scaled task groups and of the scaling
  series refused at the series limit.
- **`DroppedClusterSeries`:** series of the nodes and the cluster refused at their
  limit, `MaxClusterSeries`.

```json
{
  "Enabled": true,
  "Server": "nomad-1.global",
  "Error": "",
  "Partitions": 14,
  "DiskPartitions": 12,
  "DiskBytes": 48211968,
  "MaxDiskSize": 4294967296,
  "Series": 700,
  "MaxSeries": 50000,
  "ClusterSeries": 260,
  "MaxClusterSeries": 160000,
  "Oldest": "2026-10-28T08:00:00Z",
  "Newest": "2026-10-31T08:41:30Z",
  "DroppedReports": 0,
  "DroppedGroups": 0,
  "DroppedNames": 0,
  "DroppedScaledSeries": 0,
  "DroppedClusterSeries": 0,
  "ForgottenSeries": 0,
  "Retention": 2592000000000000,
  "SampleInterval": 30000000000,
  "Hosts": {
    "Partitions": 6,
    "DiskPartitions": 4,
    "DiskBytes": 9437184,
    "MaxDiskSize": 1073741824,
    "Series": 240,
    "Oldest": "2026-10-28T08:00:00Z",
    "Newest": "2026-10-31T08:41:30Z",
    "Retention": 604800000000000
  }
}
```
