---
title: "nomad-apm: built-in metrics"
linkTitle: "nomad-apm"
description: "The \"nomad-apm\" source serves the CPU and memory usage of task groups that the clients report to the servers."
upstream:
  path: "website/content/tools/autoscaling/plugins/apm/nomad.mdx"
---

The `nomad-apm` source provides the CPU and memory usage of task groups without
an additional application. In the built-in autoscaler it does not query the
clients at evaluation time: the clients aggregate the usage of their allocations
per task group over a short window (`client_metrics_interval`, default `10s`) and
publish it on the [system bus](/docs/features/system-bus#task-group-usage). The leader keeps the
reports in memory for `metrics_window` (default `5m`) in a fixed number of time
buckets per task group, so the memory used does not depend on the number of
nodes or allocations, and no RPC is made per allocation.

A check may set a `query_window` longer than `metrics_window`, up to the
retention of the [metrics store](/docs/configuration/metrics_store), for
example `query_window = "1h"` to scale on the usage of the last hour: such a
query is read from the store, at its 30 second resolution, instead of from the
leader's memory.

`nomad-apm` is the default `source` of a check. It needs no `apm` block and no
ACL token, but **it needs the system bus: without it the clients report no usage
and the checks of this source return an error.**

> [!NOTE]
> The window is kept in the memory of the leader. After a leader change the new
> leader fills it from its [metrics store](/docs/configuration/metrics_store),
> which every server keeps from the same reports, so the checks continue at
> once. Without the store, or when
> [the store has a gap in the window](/docs/configuration/metrics_store#autoscaler),
> checks of this source return an "insufficient data" error until one full
> `metrics_window` has been collected.
> With the default `on_check_error = "ignore"` such a check is left out of the
> evaluation, and the group is not lowered until the window is complete.

## Built-in metrics

The typed form of a check names the metric with `metric`, without a query:

```hcl
check "cpu" {
  metric   = "norca.cpu"
  strategy = "target-value"
  target   = 70
}
```

| Metric | Value |
| --- | --- |
| `norca.cpu` | CPU usage as a percentage of the CPU reserved by the allocations |
| `norca.memory` | Memory usage as a percentage of the memory reserved by the allocations |
| `norca.cpu_mhz` | CPU usage in MHz |
| `norca.memory_mb` | Memory usage in MiB |

Each value is the average over the allocations of the task group and over the
[`query_window`](/docs/features/autoscaler/reference/policy#check-options) of the
check (default `1m`, limited to `metrics_window`). With
`query_window = "instant"` only the latest time bucket is used.

**A value from less than half of the running allocations does not lower the count,** see
[few reports](/docs/features/autoscaler#few-reports-and-the-count-held).

The source accepts more names, which Norca adds next to these (the four above
stay as they are). They work as the `metric` of a check and as the `query` of a
check with this source:

- `group.cpu`, `group.memory`, `group.cpu_mhz` and `group.memory_mb`: the same
  values as the `norca.*` names.
- `group.cpu_throttled`: percent of the time the tasks were throttled by their
  CPU limit; `group.memory_cache_mb`: page cache, in MiB.
- `group.oom_kills`: tasks killed for running out of memory in the window, of
  all allocations. **Each kill counts once,** in the window in which the client
  sees it, also when the task is killed right after its start.
- `group.allocs_running` and `group.allocs_queued`: allocations that run, and
  that wait for a placement; the mean over the window, or the current count with
  `query_window = "instant"`.
- `app.<name>` and `group.app.<name>`: an
  [application value](/docs/features/autoscaler#application-values) of the
  group's [`metrics`](/docs/job-specification/metrics) block, the average over
  the allocations.

A name is 1 to 64 characters of `a-z`, `0-9` and `_`. Every name takes the suffix
`/<group>/<job>@<namespace>` of the [query form](#query-form) to read another
group.

## Query form

For compatibility with policies written for the external autoscaler, a check can
also use `source = "nomad-apm"` (or no source) with a query of the form
`<operation>_<metric>`:

```hcl
check "memory" {
  source = "nomad-apm"
  query  = "avg_memory-allocated"

  strategy "target-value" {
    target = 75
  }
}
```

The operations are:

- `avg` - the average of the metric value across the allocations of the task
  group.

- `max` - the highest metric value among the allocations of the task group.

- `sum` - the average multiplied by the average number of allocations of the task
  group that ran in the query window. For a window longer than 15 minutes it is the
  number that runs now.

The metrics are:

- `cpu-allocated` - the percentage of CPU used out of the total CPU reserved for
  the allocation.

- `memory-allocated` - the percentage of memory used out of the total memory
  reserved for the allocation.

- `memory` - memory usage in bytes.

The `min` operation, the `cpu` metric and the client node queries
(`percentage-allocated_cpu`, `percentage-allocated_memory`) of the external
autoscaler are not supported: the built-in autoscaler does not scale clients.

A query normally refers to the task group of its policy. The canonical form
`<query>/<group>/<job>@<namespace>`, for example
`avg_cpu-allocated/cache/example@default`, reads the usage of another task
group. **A query of another namespace needs `read-job` there** when the job is
submitted; see [other namespaces and the rights they need](/docs/features/autoscaler#other-namespaces-and-the-rights-they-need).
