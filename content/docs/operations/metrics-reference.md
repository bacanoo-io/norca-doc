---
title: "Metrics Reference"
description: "Learn about the different metrics available in Norca."
upstream:
  path: "website/content/docs/operations/metrics-reference.mdx"
---

The Norca agent collects various runtime metrics about the performance of
different libraries and subsystems. These metrics are aggregated on a ten
second interval and are retained for one minute.

This data can be accessed via an HTTP endpoint or via sending a signal to the
Norca process. This data is available via HTTP at `/metrics`. See
[Metrics](/docs/api/metrics/) for more information.

To view this data via sending a signal to the Norca process: on Unix,
this is `USR1` while on Windows it is `BREAK`. Once Norca receives the signal,
it will dump the current telemetry information to the agent's `stderr`.

This telemetry information can be used for debugging or otherwise
getting a better view of what Norca is doing.

The same metrics can be served in the Prometheus format and pushed over
OTLP/gRPC to an OpenTelemetry Collector or any OTLP receiver; see
[Metrics over OTLP](#metrics-over-otlp).

To configure the telemetry output please see the [agent
configuration](/docs/configuration/telemetry/).

Below is sample output of a telemetry dump:

```text
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.broker.total_pending': 0.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.plan.queue_depth': 0.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.malloc_count': 7568.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.total_gc_runs': 8.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.broker.total_ready': 0.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.num_goroutines': 56.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.sys_bytes': 3999992.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.heap_objects': 4135.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.heartbeat.active': 1.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.broker.total_unacked': 0.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.server.broker.total_waiting': 0.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.alloc_bytes': 634056.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.free_count': 3433.000
[2015-09-17 16:59:40 -0700 PDT][G] 'norca.runtime.total_gc_pause_ns': 6572135.000
[2015-09-17 16:59:40 -0700 PDT][C] 'norca.memberlist.msg.alive': Count: 1 Sum: 1.000
[2015-09-17 16:59:40 -0700 PDT][C] 'norca.serf.member.join': Count: 1 Sum: 1.000
[2015-09-17 16:59:40 -0700 PDT][C] 'norca.raft.barrier': Count: 1 Sum: 1.000
[2015-09-17 16:59:40 -0700 PDT][C] 'norca.raft.apply': Count: 1 Sum: 1.000
[2015-09-17 16:59:40 -0700 PDT][C] 'norca.server.rpc.query': Count: 2 Sum: 2.000
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.serf.queue.Query': Count: 6 Sum: 0.000
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.fsm.register_node': Count: 1 Sum: 1.296
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.serf.queue.Intent': Count: 6 Sum: 0.000
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.runtime.gc_pause_ns': Count: 8 Min: 126492.000 Mean: 821516.875 Max: 3126670.000 Stddev: 1139250.294 Sum: 6572135.000
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.raft.leader.dispatchLog': Count: 3 Min: 0.007 Mean: 0.018 Max: 0.039 Stddev: 0.018 Sum: 0.054
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.leader.reconcileMember': Count: 1 Sum: 0.007
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.leader.reconcile': Count: 1 Sum: 0.025
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.raft.fsm.apply': Count: 1 Sum: 1.306
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.client.get_allocs': Count: 1 Sum: 0.110
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.worker.dequeue_eval': Count: 29 Min: 0.003 Mean: 363.426 Max: 503.377 Stddev: 228.126 Sum: 10539.354
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.serf.queue.Event': Count: 6 Sum: 0.000
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.raft.commitTime': Count: 3 Min: 0.013 Mean: 0.037 Max: 0.079 Stddev: 0.037 Sum: 0.110
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.leader.barrier': Count: 1 Sum: 0.071
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.client.register': Count: 1 Sum: 1.626
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.server.eval.dequeue': Count: 21 Min: 500.610 Mean: 501.753 Max: 503.361 Stddev: 1.030 Sum: 10536.813
[2015-09-17 16:59:40 -0700 PDT][S] 'norca.memberlist.gossip': Count: 12 Min: 0.009 Mean: 0.017 Max: 0.025 Stddev: 0.005 Sum: 0.204
```

### Metric Types

| Type    | Description                                                                                                         | Quantiles |
| ------- | ------------------------------------------------------------------------------------------------------------------- | --------- |
| Gauge   | Gauge types report an absolute number at the end of the aggregation interval                                        | false     |
| Counter | Counts are incremented and flushed at the end of the aggregation interval and then are reset to zero                | true      |
| Timer   | Timers measure the time to complete a task and will include quantiles, means, standard deviation, etc per interval. | true      |

### Tagged Metrics

Norca emits metrics in a tagged format. Each metric can support more than one
tag, meaning that it is possible to do a match over metrics for datapoints
such as a particular datacenter, and return all metrics with this tag. Norca
supports labels for namespaces as well.

### Metric Names

Every metric name starts with `norca.`, followed by the family of the part of
the agent that emits it:

| Family | Emitted by | Examples |
| --- | --- | --- |
| `norca.server.*` | the servers | `norca.server.rpc.request`, `norca.server.fsm.*`, `norca.server.backup.*` |
| `norca.client.*` | the client agents | `norca.client.allocs.*`, `norca.client.host.*` |
| `norca.raft.*` | Raft on the servers | `norca.raft.apply`, `norca.raft.commitTime` |
| `norca.state.*` | the state store of the servers | `norca.state.snapshotIndex` |
| `norca.scheduler.*` | the schedulers | `norca.scheduler.allocs.reschedule.*` |
| `norca.autoscaler.*` | the built-in autoscaler on the leader | see [Autoscaler telemetry](/docs/features/autoscaler/reference/telemetry) |
| `norca.rebalancer.*` | the rebalancer on the leader | see [Rebalancer metrics](#rebalancer-metrics) |
| `norca.badger.<db>.*` | the Badger databases of the Raft log and of the client state | `norca.badger.raft.lsm_bytes` |
| `norca.agent.*` | every agent | `norca.agent.http.exceeded`, `norca.agent.otlp.export_errors`, `norca.agent.otlp.dropped`, `norca.agent.state_disk.free_bytes` |
| `norca.http.*` | the rate limit of the HTTP API of every agent | `norca.http.rate_limited` |
| `norca.runtime.*` | the Go runtime of every agent | `norca.runtime.num_goroutines` |
| `norca.memberlist.*`, `norca.serf.*` | the gossip of the servers | `norca.memberlist.gossip`, `norca.serf.member.join` |

The names are the same in `/v1/metrics`, in a `SIGUSR1` dump and in the OTLP
export. The Prometheus output replaces the dots by underscores:
`norca.server.rpc.request` is `norca_server_rpc_request`. The prefixes of
[`prefix_filter`](/docs/configuration/telemetry#prefix_filter) start with
`norca.` too.

### Metrics over OTLP

With the [`otlp` block](/docs/configuration/telemetry#otlp) of `telemetry`
the agent pushes the metrics of this page over OTLP/gRPC, every
`otlp.metrics.interval` (30 seconds):

- **Names** are those of this page, with the dots.
- **Gauges** are OTLP gauges with the last value of each series.
- **Counters** are monotonic OTLP sums, cumulative from the start of the agent
  (or delta with `temporality = "delta"`).
- **A gauge or counter series that was not updated for 60 seconds is no
  longer reported**, so the series of stopped allocations disappear.
- **Timers are histograms in milliseconds** (unit `ms`), with the explicit
  buckets 0, 5, 10, 25, 50, 75, 100, 250, 500, 750, 1000, 2500, 5000, 7500
  and 10000, or exponential histograms with `histograms = "exponential"`. The
  backend computes the quantiles.
- The samples of the libraries that are not times keep their own unit:
  `norca.runtime.gc_pause_ns` in nanoseconds; `norca.memberlist.size.remote`,
  `norca.serf.msgs.received` and `norca.serf.msgs.sent` in bytes;
  `norca.raft.fsm.applyBatchNum`, `norca.memberlist.queue.broadcasts` and
  `norca.serf.queue.*` as counts; `norca.raft.thread.main.saturation` and
  `norca.raft.thread.fsm.saturation` as ratios from 0 to 1.
- **Labels are attributes**, except the `host` label: the host is the
  `host.name` [resource attribute](/docs/configuration/telemetry#resource-attributes),
  next to the agent's region, datacenter, node and server IDs.
- A metric keeps at most 2,000 series; more are aggregated into one series
  with the attribute `otel.metric.overflow`.

Export errors are counted in `norca.agent.otlp.export_errors` (see
[Agent Metrics](#agent-metrics)), which `/v1/metrics` shows even while the
receiver is down.

## Key Metrics

The metrics in the table below are the most important metrics for monitoring
the overall health of a Norca cluster.

The interval in the table below is 10 seconds, the aggregation interval of
the in-memory metrics behind `/v1/metrics` and the `SIGUSR1` dump.

| Metrics                                      | Description                                                                                                                                                                                                       | Unit                           | Type    |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------| ------------------------------ | ------- |
| `norca.runtime.alloc_bytes`                  | Memory utilization                                                                                                                                                                                                | # of bytes                     | Gauge   |
| `norca.runtime.heap_objects`                 | Number of objects on the heap. General memory pressure indicator                                                                                                                                                  | # of heap objects              | Gauge   |
| `norca.runtime.num_goroutines`               | Number of goroutines and general load pressure indicator                                                                                                                                                          | # of goroutines                | Gauge   |
| `norca.server.broker.total_pending`           | Evaluations that are pending until an existing evaluation for the same job completes                                                                                                                              | # of evaluations               | Gauge   |
| `norca.server.broker.total_ready`             | Number of evaluations ready to be processed                                                                                                                                                                       | # of evaluations               | Gauge   |
| `norca.server.broker.total_unacked`           | Evaluations dispatched for processing but incomplete                                                                                                                                                              | # of evaluations               | Gauge   |
| `norca.server.clock.nodes_differing`          | Clients whose [clock](/docs/operations/clocks) differs from that of the leader by more than one second. Only on the leader                                                                                        | # of clients                   | Gauge   |
| `norca.server.clock.node_difference_max_seconds` | The largest difference between the clock of a client and that of the leader. Only on the leader                                                                                                                   | Seconds                        | Gauge   |
| `norca.server.clock.servers_differing`        | Servers whose clock differs from that of the leader by more than one second. Only on the leader                                                                                                                   | # of servers                   | Gauge   |
| `norca.server.clock.server_difference_max_seconds` | The largest difference between the clock of a server and that of the leader. Only on the leader                                                                                                                   | Seconds                        | Gauge   |
| `norca.server.heartbeat.active`               | Number of active heartbeat timers. Each timer represents a Norca Client connection                                                                                                                                | # of heartbeat timers          | Gauge   |
| `norca.server.heartbeat.invalidate`           | The length of time it takes to invalidate a Norca Client due to failed heartbeats                                                                                                                                 | ms / Heartbeat Invalidation    | Timer   |
| `norca.server.plan.evaluate`                  | Time to validate a scheduler Plan. Higher values cause lower scheduling throughput. Similar to `norca.server.plan.submit` but does not include RPC time or time in the Plan Queue                                        | ms / Plan Evaluation           | Timer   |
| `norca.server.plan.node_rejected`             | Number of times a node has had a plan rejected. A node with a high rate of rejections may have an underlying issue causing it to be unschedulable. Refer to [Plan rejection tracker](/docs/operations/monitoring-nomad#plan-rejection-tracker) for more information | # of rejected plans            | Counter |
| `norca.server.plan.queue_depth`               | Number of scheduler Plans waiting to be evaluated                                                                                                                                                                 | # of plans                     | Gauge   |
| `norca.server.plan.submit`                    | Time to submit a scheduler Plan. Higher values cause lower scheduling throughput                                                                                                                                  | ms / Plan Submit               | Timer   |
| `norca.server.rpc.query`                      | Number of RPC queries                                                                                                                                                                                             | RPC Queries / `interval`       | Counter |
| `norca.server.rpc.request_error`              | Number of RPC requests being handled that result in an error                                                                                                                                                      | RPC Errors / `interval`        | Counter |
| `norca.server.rpc.request`                    | Number of RPC requests being handled                                                                                                                                                                              | RPC Requests / `interval`      | Counter |
| `norca.server.vault.token_last_renewal`       | Time since last successful Vault token renewal                                                                                                                                                                    | Milliseconds                   | Gauge   |
| `norca.server.vault.token_next_renewal`       | Time until next Vault token renewal attempt                                                                                                                                                                       | Milliseconds                   | Gauge   |
| `norca.server.worker.invoke_scheduler.<type>` | Time to run the scheduler of the given type                                                                                                                                                                       | ms / Scheduler Run             | Timer   |
| `norca.server.worker.wait_for_index`          | Time waiting for Raft log replication from leader. High delays result in lower scheduling throughput                                                                                                              | ms / Raft Index Wait           | Timer   |
| `norca.raft.apply`                           | Number of Raft transactions                                                                                                                                                                                       | Raft transactions / `interval` | Counter |
| `norca.raft.leader.lastContact`              | Time since last contact to leader. General indicator of Raft latency                                                                                                                                              | ms / Leader Contact            | Timer   |
| `norca.raft.replication.appendEntries`       | Raft transaction commit time                                                                                                                                                                                      | ms / Raft Log Append           | Timer   |

## Client Metrics

The Norca client emits metrics related to the resource usage of the allocations
and tasks running on it and the node itself. **Operators have to explicitly turn
on publishing host and allocation metrics.** Publishing allocation and host
metrics can be turned on by setting the value of `publish_allocation_metrics`
and `publish_node_metrics` to `true`.

By default the collection interval is 1 second but it can be changed by
changing the value of the `collection_interval` key in the `telemetry`
configuration block.

Please see the [agent configuration](/docs/configuration/telemetry/)
page for more details.

Additional labels are emitted for [parameterized](/docs/job-specification/parameterized/) and
[periodic](/docs/job-specification/periodic/) jobs. Norca
emits the parent job id as a new label `parent_id`. Also, the labels `dispatch_id`
and `periodic_id` are emitted, containing the ID of the specific invocation of the
parameterized or periodic job respectively. For example, a dispatch job with the id
`myjob/dispatch-1312323423423`, will have the following labels.

| Label       | Value                          |
| ----------- | ------------------------------ |
| job         | `myjob/dispatch-1312323423423` |
| parent_id   | `myjob`                        |
| dispatch_id | `1312323423423`                |

## Host Metrics

Norca will emit [tagged metrics][tagged-metrics], in the below format:

| Metric                                    | Description                                                                          | Unit       | Type    | Labels                                                                                           |
|-------------------------------------------|--------------------------------------------------------------------------------------|------------|---------|--------------------------------------------------------------------------------------------------|
| `norca.client.allocated.cpu`              | Total amount of CPU shares the scheduler has allocated to tasks                      | Mhz        | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocated.memory`           | Total amount of memory the scheduler has allocated to tasks                          | Megabytes  | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocated.disk`             | Total amount of disk space the scheduler has allocated to tasks                      | Megabytes  | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.blocked`        | Number of allocations waiting for previous versions to exit                          | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.migrating`      | Number of allocations migrating data from previous versions (see [`sticky`][sticky]) | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.pending`        | Number of allocations pending (received by the client but not yet running)           | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.running`        | Number of allocations running                                                        | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.start`          | Number of allocations starting                                                       | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocations.terminal`       | Number of allocations terminal                                                       | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.allocs.oom_killed`          | Number of allocations OOM killed                                                     | Integer    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.host.cpu.idle`              | CPU utilization in idle state, with the time in which a CPU waits for a disk         | Percentage | Gauge   | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.cpu.system`            | CPU utilization in system space                                                      | Percentage | Gauge   | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.cpu.total_percent`     | Total CPU utilization in percentage                                                  | Percentage | Gauge   | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.cpu.total_ticks`       | Total CPU utilization in ticks                                                       | Integer    | Gauge   | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.cpu.total_ticks_count` | Total CPU utilization in ticks since startup                                         | Integer    | Counter | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.cpu.user`              | CPU utilization in user space                                                        | Percentage | Gauge   | cpu, datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status  |
| `norca.client.host.disk.available`        | Amount of space which is available                                                   | Bytes      | Gauge   | datacenter, disk, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status |
| `norca.client.host.disk.inodes_percent`   | Disk space consumed by the inodes                                                    | Percentage | Gauge   | datacenter, disk, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status |
| `norca.client.host.disk.size`             | Total size of the device                                                             | Bytes      | Gauge   | datacenter, disk, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status |
| `norca.client.host.disk.used_percent`     | Percentage of disk space used                                                        | Percentage | Gauge   | datacenter, disk, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status |
| `norca.client.host.disk.used`             | Amount of space which has been used                                                  | Bytes      | Gauge   | datacenter, disk, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status |
| `norca.client.host.memory.available`      | Total amount of memory available to processes which includes free and cached memory  | Bytes      | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.host.memory.free`           | Amount of memory which is free                                                       | Bytes      | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.host.memory.total`          | Total amount of physical memory on the node                                          | Bytes      | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.host.memory.used`           | Amount of memory used by processes                                                   | Bytes      | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.unallocated.cpu`            | Total amount of CPU shares free for the scheduler to allocate to tasks               | Mhz        | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.unallocated.disk`           | Total amount of disk space free for the scheduler to allocate to tasks               | Megabytes  | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.unallocated.memory`         | Total amount of memory free for the scheduler to allocate to tasks                   | Megabytes  | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |
| `norca.client.uptime`                     | Uptime of the host running the Norca client                                          | Seconds    | Gauge   | datacenter, host, node_class, node_id, node_pool, node_scheduling_eligibility, node_status       |

## Allocation Metrics

The following metrics are emitted for each allocation if allocation metrics
are enabled.

> [!NOTE]
> Note that allocation metrics available may be dependent on factors
> such as the task driver and control group (cgroup) version in use.

| Metric                                        | Description                                                       | Unit        | Type    | Labels                                           |
|-----------------------------------------------|-------------------------------------------------------------------|-------------|---------|--------------------------------------------------|
| `norca.client.allocs.complete`                | Number of complete allocations                                    | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.allocated`           | Total CPU resources allocated by the task across all cores        | MHz         | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.system`              | Total CPU resources consumed by the task in system space          | Percentage  | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.throttled_periods`   | Total number of CPU periods that the task was throttled           | Integer     | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.throttled_time`      | Total time that the task was throttled                            | Nanoseconds | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.total_percent`       | Total CPU resources consumed by the task across all cores         | Percentage  | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.total_ticks`         | CPU ticks consumed by the process in the last collection interval | Integer     | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.total_ticks_count`   | Total CPU ticks consumed by the task since startup                | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.cpu.user`                | Total CPU resources consumed by the task in the user space        | Percentage  | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.failed`                  | Number of failed allocations                                      | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.allocated`        | Amount of memory allocated by the task                            | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.cache`            | Amount of memory cached by the task                               | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.kernel_max_usage` | Maximum amount of memory ever used by the kernel for this task    | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.kernel_usage`     | Amount of memory used by the kernel for this task                 | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.max_allocated`    | Maximum amount of oversubscription memory allocated by the task   | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.max_usage`        | Maximum amount of memory ever used by the task                    | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.rss`              | Amount of RSS memory consumed by the task                         | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.swap`             | Amount of memory swapped by the task                              | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.memory.usage`            | Total amount of memory used by the task                           | Bytes       | Gauge   | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.oom_killed`              | Number of oom-killed allocations                                  | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.restart`                 | Number of task restarts                                           | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |
| `norca.client.allocs.running`                 | Number of running allocations                                     | Integer     | Counter | alloc_id, host, job, namespace, task, task_group |

## Data Migration Metrics

(Norca) The client of a new allocation emits these metrics when it moves the
data of the previous allocation of another node
([`ephemeral_disk { migrate = true }`][migrate]), whether allocation metrics
are enabled or not. The labels name the new allocation. The label `path` is
`direct` or `relay`.

| Metric                                  | Description                                                                                          | Unit         | Type    | Labels                                       |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------- | ------------ | ------- | -------------------------------------------- |
| `norca.client.allocs.migrate.bytes`     | Bytes of the snapshot of the previous allocation that a migration received                           | Bytes        | Counter | alloc_id, host, job, namespace, task_group, path |
| `norca.client.allocs.migrate.duration`  | Time a migration took, from the first attempt to the data in the new allocation                      | Milliseconds | Summary | alloc_id, host, job, namespace, task_group, path |
| `norca.client.allocs.migrate.failed`    | Number of migrations that failed (after all their attempts); the new allocation started without data | Integer      | Counter | alloc_id, host, job, namespace, task_group, path |

The client of the previous allocation, which sends the data, emits
`norca.client.allocations.snapshot` (Milliseconds, Summary, label host): the
time it took to send a snapshot of an allocation to its replacement, refused
requests included.

## Rebalancer Metrics

(Norca) The [rebalancer](/docs/features/rebalancer) emits these metrics on the
leader, while it is enabled. In `dry_run` the fragmentation and the duration of
the pass are emitted, and the counters of the drains are not incremented.

| Metric                            | Description                                                                                                         | Unit         | Type    | Labels                  |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------- | ------------ | ------- | ----------------------- |
| `norca.rebalancer.fragmentation`  | Fragmentation of the free capacity of the schedulable nodes of a node pool in a datacenter: the larger of the CPU and the memory value, from 0 (all free capacity on one node) to 1 | Ratio        | Gauge   | node_pool, datacenter   |
| `norca.rebalancer.drains_started` | Number of rebalance drains that were started                                                                        | Integer      | Counter |                         |
| `norca.rebalancer.drains_canceled` | Number of rebalance drains that were canceled (a blocked evaluation, `drain_timeout`)                              | Integer      | Counter |                         |
| `norca.rebalancer.drains_restored` | Number of nodes made eligible again after a completed rebalance drain                                              | Integer      | Counter |                         |
| `norca.rebalancer.reconcile`      | Time one pass of the rebalancer took                                                                                | Milliseconds | Timer   |                         |

## Resync Metrics

(Norca) A client that survived a restore into a new cluster resyncs itself; see
[disaster recovery](/docs/operations/backup-restore#join-the-other-servers-and-the-clients).
The server metrics are emitted by the leader, the client metrics by each client
that resyncs.

| Metric                              | Description                                                                                                            | Unit         | Type    | Labels                              |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ------------ | ------- | ----------------------------------- |
| `norca.server.node_resync.marks`    | Number of resync marks the leader committed                                                                            | Integer      | Counter | host, reason (`lineage` or `index`) |
| `norca.server.node_resync.open`     | Number of nodes with an open mark of a client that resyncs itself (marks that wait for a manual reset are not counted) | Integer      | Gauge   | host                                |
| `norca.server.restore.mark_pending` | 1 while the restore mark of a restore is not yet applied, so that no resync starts; otherwise 0                        | Integer      | Gauge   | host                                |
| `norca.client.resync.total`         | Number of resyncs the client completed                                                                                 | Integer      | Counter | host                                |
| `norca.client.resync.duration`      | Time elapsed for a resync of the client, from the start to the registration with the new cluster history               | Milliseconds | Summary | host                                |

## Job Summary Metrics

Job summary metrics are emitted by the Norca leader server.

| Metric                             | Description                              | Unit    | Type  | Labels                           |
| ---------------------------------- | ---------------------------------------- | ------- | ----- | -------------------------------- |
| `norca.server.job_summary.complete` | Number of complete allocations for a job | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.failed`   | Number of failed allocations for a job   | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.lost`     | Number of lost allocations for a job     | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.unknown`  | Number of unknown allocations for a job  | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.queued`   | Number of queued allocations for a job   | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.running`  | Number of running allocations for a job  | Integer | Gauge | host, job, namespace, task_group |
| `norca.server.job_summary.starting` | Number of starting allocations for a job | Integer | Gauge | host, job, namespace, task_group |

## Job Status Metrics

Job status metrics are emitted by the Norca leader server.

| Metric                           | Description            | Unit    | Type  | Labels |
| -------------------------------- | ---------------------- | ------- | ----- | ------ |
| `norca.server.job_status.dead`    | Number of dead jobs    | Integer | Gauge | host   |
| `norca.server.job_status.pending` | Number of pending jobs | Integer | Gauge | host   |
| `norca.server.job_status.running` | Number of running jobs | Integer | Gauge | host   |

## Server Metrics

The following table includes metrics for overall cluster health in addition to
those listed in [Key Metrics](#key-metrics) above.

| Metric                                               | Description                                                                    | Unit                 | Type    | Labels                                                  |
|------------------------------------------------------|--------------------------------------------------------------------------------|----------------------|---------|---------------------------------------------------------|
| `norca.memberlist.gossip`                            | Time elapsed to broadcast gossip messages                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.bootstrap`                          | Time elapsed for `ACL.Bootstrap` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.delete_policies`                    | Time elapsed for `ACL.DeletePolicies` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.delete_tokens`                      | Time elapsed for `ACL.DeleteTokens` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.get_policies`                       | Time elapsed for `ACL.GetPolicies` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.get_policy`                         | Time elapsed for `ACL.GetPolicy` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.get_token`                          | Time elapsed for `ACL.GetToken` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.get_tokens`                         | Time elapsed for `ACL.GetTokens` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.list_policies`                      | Time elapsed for `ACL.ListPolicies` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.list_tokens`                        | Time elapsed for `ACL.ListTokens` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.resolve_token`                      | Time elapsed for `ACL.ResolveToken` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.upsert_policies`                    | Time elapsed for `ACL.UpsertPolicies` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.acl.upsert_tokens`                      | Time elapsed for `ACL.UpsertTokens` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.exec`                             | Time elapsed to establish alloc exec                                           | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.get_alloc`                        | Time elapsed for `Alloc.GetAlloc` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.get_allocs`                       | Time elapsed for `Alloc.GetAllocs` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.list`                             | Time elapsed for `Alloc.List` RPC call                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.move`                             | (Norca) Time elapsed for `Alloc.Move` RPC call, a [move of one allocation](/docs/commands/alloc/move) | Milliseconds | Summary | host |
| `norca.server.alloc.snapshot`                         | (Norca) Time a server relayed the data of an allocation to its replacement (`Allocations.Snapshot`), from the request to the end of the stream | Milliseconds | Summary | host |
| `norca.server.alloc.stop`                             | Time elapsed for `Alloc.Stop` RPC call                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.alloc.update_desired_transition`        | Time elapsed for `Alloc.UpdateDesiredTransition` RPC call                      | Milliseconds         | Summary | host                                                    |
| `norca.server.blocked_evals.cpu`                      | Amount of CPU shares requested by blocked evals. A task group counts once for each datacenter and node class that it could not be placed on, so the sum can be more than it asks for | Integer              | Gauge   | datacenter, host, node_class                            |
| `norca.server.blocked_evals.memory`                   | Amount of memory requested by blocked evals, counted like `blocked_evals.cpu` | Integer              | Gauge   | datacenter, host, node_class                            |
| `norca.server.blocked_evals.job.cpu`                  | Amount of CPU shares requested by blocked evals of a job                       | Integer              | Gauge   | host, job, namespace                                    |
| `norca.server.blocked_evals.job.memory`               | Amount of memory requested by blocked evals of a job                           | Integer              | Gauge   | host, job, namespace                                    |
| `norca.server.blocked_evals.total_blocked`            | Count of evals in the blocked state for any reason (cluster resource exhaustion or quota limits) | Integer | Gauge | host |
| `norca.server.blocked_evals.total_escaped`            | Count of evals that have escaped computed node classes. This indicates a scheduler optimization was skipped and is not usually a source of concern. | Integer | Gauge | host |
| `norca.server.blocked_evals.total_quota_limit`        | Count of blocked evals due to quota limits (the resources for these jobs are *not* counted in other blocked_evals metrics, except for `total_blocked`) | Integer | Gauge | host |
| `norca.server.broker.batch_ready`                     | Count of batch evals ready to be scheduled                                     | Integer              | Gauge   | host                                                    |
| `norca.server.broker.batch_unacked`                   | Count of unacknowledged batch evals                                            | Integer              | Gauge   | host                                                    |
| `norca.server.broker.eval_waiting`                    | Time until a delayed evaluation is enqueued                                    | Seconds              | Gauge   | eval_id, job, namespace                                 |
| `norca.server.broker.service_ready`                   | Count of service evals ready to be scheduled                                   | Integer              | Gauge   | host                                                    |
| `norca.server.broker.service_unacked`                 | Count of unacknowledged service evals                                          | Integer              | Gauge   | host                                                    |
| `norca.server.broker.system_ready`                    | Count of system evals ready to be scheduled                                    | Integer              | Gauge   | host                                                    |
| `norca.server.broker.system_unacked`                  | Count of unacknowledged system evals                                           | Integer              | Gauge   | host                                                    |
| `norca.server.broker.total_ready`                     | Count of evals in the ready state                                              | Integer              | Gauge   | host                                                    |
| `norca.server.broker.total_waiting`                   | Count of evals waiting to be enqueued                                          | Integer              | Gauge   | host                                                    |
| `norca.server.client.batch_deregister`                | Time elapsed for `Node.BatchDeregister` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.client.deregister`                      | Time elapsed for `Node.Deregister` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.client.derive_si_token`                 | Time elapsed for `Node.DeriveSIToken` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.client.derive_vault_token`              | Time elapsed for `Node.DeriveVaultToken` RPC call                              | Milliseconds         | Summary | host                                                    |
| `norca.server.client.emit_events`                     | Time elapsed for `Node.EmitEvents` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.client.evaluate`                        | Time elapsed for `Node.Evaluate` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.client.get_allocs`                      | Time elapsed for `Node.GetAllocs` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.client.get_client_allocs`               | Time elapsed for `Node.GetClientAllocs` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.client.get_node`                        | Time elapsed for `Node.GetNode` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.client.list`                            | Time elapsed for `Node.List` RPC call                                          | Milliseconds         | Summary | host                                                    |
| `norca.server.client.register`                        | Time elapsed for `Node.Register` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.client_stats.stats`                     | Time elapsed for `ClientStats.Stats` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.client.update_alloc`                    | Time elapsed for `Node.UpdateAlloc` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.client.update_drain`                    | Time elapsed for `Node.UpdateDrain` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.client.update_eligibility`              | Time elapsed for `Node.UpdateEligibility` RPC call                             | Milliseconds         | Summary | host                                                    |
| `norca.server.client.update_status`                   | Time elapsed for `Node.UpdateStatus` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.client_allocations.garbage_collect_all` | Time elapsed for `ClientAllocations.GarbageCollectAll` RPC call                | Milliseconds         | Summary | host                                                    |
| `norca.server.client_allocations.garbage_collect`     | Time elapsed for `ClientAllocations.GarbageCollect` RPC call                   | Milliseconds         | Summary | host                                                    |
| `norca.server.client_allocations.restart`             | Time elapsed for `ClientAllocations.Restart` RPC call                          | Milliseconds         | Summary | host                                                    |
| `norca.server.client_allocations.signal`              | Time elapsed for `ClientAllocations.Signal` RPC call                           | Milliseconds         | Summary | host                                                    |
| `norca.server.client_allocations.stats`               | Time elapsed for `ClientAllocations.Stats` RPC call                            | Milliseconds         | Summary | host                                                    |
| `norca.server.client_csi_controller.attach_volume`    | Time elapsed for `Controller.AttachVolume` RPC call                            | Milliseconds         | Summary | host                                                    |
| `norca.server.client_csi_controller.detach_volume`    | Time elapsed for `Controller.DetachVolume` RPC call                            | Milliseconds         | Summary | host                                                    |
| `norca.server.client_csi_controller.validate_volume`  | Time elapsed for `Controller.ValidateVolume` RPC call                          | Milliseconds         | Summary | host                                                    |
| `norca.server.client_csi_node.detach_volume`          | Time elapsed for `Node.DetachVolume` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.allocations`                 | Time elapsed for `Deployment.Allocations` RPC call                             | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.cancel`                      | Time elapsed for `Deployment.Cancel` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.fail`                        | Time elapsed for `Deployment.Fail` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.get_deployment`              | Time elapsed for `Deployment.GetDeployment` RPC call                           | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.list`                        | Time elapsed for `Deployment.List` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.pause`                       | Time elapsed for `Deployment.Pause` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.promote`                     | Time elapsed for `Deployment.Promote` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.reap`                        | Time elapsed for `Deployment.Reap` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.run`                         | Time elapsed for `Deployment.Run` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.deployment.set_alloc_health`            | Time elapsed for `Deployment.SetAllocHealth` RPC call                          | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.ack`                               | Time elapsed for `Eval.Ack` RPC call                                           | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.allocations`                       | Time elapsed for `Eval.Allocations` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.create`                            | Time elapsed for `Eval.Create` RPC call                                        | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.dequeue`                           | Time elapsed for `Eval.Dequeue` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.get_eval`                          | Time elapsed for `Eval.GetEval` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.list`                              | Time elapsed for `Eval.List` RPC call                                          | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.nack`                              | Time elapsed for `Eval.Nack` RPC call                                          | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.reap`                              | Time elapsed for `Eval.Reap` RPC call                                          | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.reblock`                           | Time elapsed for `Eval.Reblock` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.eval.update`                            | Time elapsed for `Eval.Update` RPC call                                        | Milliseconds         | Summary | host                                                    |
| `norca.server.file_system.list`                       | Time elapsed for `FileSystem.List` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.file_system.logs`                       | Time elapsed to establish `FileSystem.Logs` RPC                                | Milliseconds         | Summary | host                                                    |
| `norca.server.file_system.stat`                       | Time elapsed for `FileSystem.Stat` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.file_system.stream`                     | Time elapsed to establish `FileSystem.Stream` RPC                              | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.alloc_client_update`                | Time elapsed to apply `AllocClientUpdate` raft entry                           | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.alloc_update_desired_transition`    | Time elapsed to apply `AllocUpdateDesiredTransition` raft entry                | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_acl_policy_delete`            | Time elapsed to apply `ApplyACLPolicyDelete` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_acl_policy_upsert`            | Time elapsed to apply `ApplyACLPolicyUpsert` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_acl_token_bootstrap`          | Time elapsed to apply `ApplyACLTokenBootstrap` raft entry                      | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_acl_token_delete`             | Time elapsed to apply `ApplyACLTokenDelete` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_acl_token_upsert`             | Time elapsed to apply `ApplyACLTokenUpsert` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_csi_plugin_delete`            | Time elapsed to apply `ApplyCSIPluginDelete` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_csi_volume_batch_claim`       | Time elapsed to apply `ApplyCSIVolumeBatchClaim` raft entry                    | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_csi_volume_claim`             | Time elapsed to apply `ApplyCSIVolumeClaim` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_csi_volume_deregister`        | Time elapsed to apply `ApplyCSIVolumeDeregister` raft entry                    | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_csi_volume_register`          | Time elapsed to apply `ApplyCSIVolumeRegister` raft entry                      | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_deployment_alloc_health`      | Time elapsed to apply `ApplyDeploymentAllocHealth` raft entry                  | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_deployment_delete`            | Time elapsed to apply `ApplyDeploymentDelete` raft entry                       | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_deployment_promotion`         | Time elapsed to apply `ApplyDeploymentPromotion` raft entry                    | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_deployment_status_update`     | Time elapsed to apply `ApplyDeploymentStatusUpdate` raft entry                 | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_job_stability`                | Time elapsed to apply `ApplyJobStability` raft entry                           | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_namespace_delete`             | Time elapsed to apply `ApplyNamespaceDelete` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_namespace_upsert`             | Time elapsed to apply `ApplyNamespaceUpsert` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_node_pool_upsert`             | Time elapsed to apply `ApplyNodePoolUpsert` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_node_pool_delete`             | Time elapsed to apply `ApplyNodePoolDelete` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_plan_results`                 | Time elapsed to apply `ApplyPlanResults` raft entry                            | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_rigger_operation_write`       | (Norca) Time elapsed to apply `RiggerOperationWrite` raft entry                | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.apply_scheduler_config`             | Time elapsed to apply `ApplySchedulerConfig` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.autopilot`                          | Time elapsed to apply `Autopilot` raft entry                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.batch_deregister_job`               | Time elapsed to apply `BatchDeregisterJob` raft entry                          | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.batch_deregister_node`              | Time elapsed to apply `BatchDeregisterNode` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.batch_node_drain_update`            | Time elapsed to apply `BatchNodeDrainUpdate` raft entry                        | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.cluster_meta`                       | Time elapsed to apply `ClusterMeta` raft entry                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.delete_eval`                        | Time elapsed to apply `DeleteEval` raft entry                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.deregister_job`                     | Time elapsed to apply `DeregisterJob` raft entry                               | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.deregister_node`                    | Time elapsed to apply `DeregisterNode` raft entry                              | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.deregister_si_accessor`             | Time elapsed to apply `DeregisterSITokenAccessor` raft entry                   | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.deregister_vault_accessor`          | Time elapsed to apply `DeregisterVaultAccessor` raft entry                     | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.node_drain_update`                  | Time elapsed to apply `NodeDrainUpdate` raft entry                             | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.node_eligibility_update`            | Time elapsed to apply `NodeEligibilityUpdate` raft entry                       | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.node_resync`                        | (Norca) Time elapsed to apply `NodeResyncRequest` raft entry                   | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.node_status_update`                 | Time elapsed to apply `NodeStatusUpdate` raft entry                            | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.persist`                            | Time elapsed to apply `Persist` raft entry                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.register_job`                       | Time elapsed to apply `RegisterJob` raft entry                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.register_node`                      | Time elapsed to apply `RegisterNode` raft entry                                | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.update_eval`                        | Time elapsed to apply `UpdateEval` raft entry                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.upsert_node_events`                 | Time elapsed to apply `UpsertNodeEvents` raft entry                            | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.upsert_scaling_event`               | Time elapsed to apply `UpsertScalingEvent` raft entry                          | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.upsert_si_accessor`                 | Time elapsed to apply `UpsertSITokenAccessors` raft entry                      | Milliseconds         | Summary | host                                                    |
| `norca.server.fsm.upsert_vault_accessor`              | Time elapsed to apply `UpsertVaultAccessor` raft entry                         | Milliseconds         | Summary | host                                                    |
| `norca.server.job.allocations`                        | Time elapsed for `Job.Allocations` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.job.batch_deregister`                   | Time elapsed for `Job.BatchDeregister` RPC call                                | Milliseconds         | Summary | host                                                    |
| `norca.server.job.deployments`                        | Time elapsed for `Job.Deployments` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.job.deregister`                         | Time elapsed for `Job.Deregister` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.job.dispatch`                           | Time elapsed for `Job.Dispatch` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.job.evaluate`                           | Time elapsed for `Job.Evaluate` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.job.evaluations`                        | Time elapsed for `Job.Evaluations` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.job.get_job_versions`                   | Time elapsed for `Job.GetJobVersions` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.job.get_job`                            | Time elapsed for `Job.GetJob` RPC call                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.job.latest_deployment`                  | Time elapsed for `Job.LatestDeployment` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.job.list`                               | Time elapsed for `Job.List` RPC call                                           | Milliseconds         | Summary | host                                                    |
| `norca.server.job.plan`                               | Time elapsed for `Job.Plan` RPC call                                           | Milliseconds         | Summary | host                                                    |
| `norca.server.job.register`                           | Time elapsed for `Job.Register` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.job.revert`                             | Time elapsed for `Job.Revert` RPC call                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.job.scale_status`                       | Time elapsed for `Job.ScaleStatus` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.job.scale`                              | Time elapsed for `Job.Scale` RPC call                                          | Milliseconds         | Summary | host                                                    |
| `norca.server.job.stable`                             | Time elapsed for `Job.Stable` RPC call                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.job.validate`                           | Time elapsed for `Job.Validate` RPC call                                       | Milliseconds         | Summary | host                                                    |
| `norca.server.job_summary.get_job_summary`            | Time elapsed for `Job.Summary` RPC call                                        | Milliseconds         | Summary | host                                                    |
| `norca.server.leader.barrier`                         | Time elapsed to establish a raft barrier during leader transition              | Milliseconds         | Summary | host                                                    |
| `norca.server.leader.pass_panics`                     | (Norca) Passes of background loops of the leader that ended with a panic. The loop goes on; the log of the server has the stack. Report it as a bug | Integer              | Counter | loop                                                    |
| `norca.server.leader.reconcileMember`                 | Time elapsed to reconcile a serf peer with state store                         | Milliseconds         | Summary | host                                                    |
| `norca.server.leader.reconcile`                       | Time elapsed to reconcile all serf peers with state store                      | Milliseconds         | Summary | host                                                    |
| `norca.server.metrics_store.damaged_files`            | Files of the [metrics store](/docs/configuration/metrics_store#crashes-and-full-disks), or parts of them, that could not be read | Integer              | Count   | database (`main` or `hosts`)                            |
| `norca.server.metrics_store.flush_errors`             | Partitions of the metrics store that could not be written to disk; they stay in memory and are tried again | Integer              | Count   | database (`main` or `hosts`)                            |
| `norca.server.metrics_store.remove_errors`            | Files of the metrics store that could not be removed                           | Integer              | Count   | database (`main` or `hosts`)                            |
| `norca.server.metrics_store.wal_errors`               | Failed writes to the write-ahead log of the metrics store; the points stay in memory | Integer              | Count   | database (`main` or `hosts`)                            |
| `norca.server.mtls.ca.prepared`                       | (Norca) 1 while the region has a prepared native mTLS CA that is not active yet, else 0. Set by the leader | Integer              | Gauge   | host                                                    |
| `norca.server.mtls.link_ca.expiry_seconds`            | (Norca) Seconds left of the installed link intermediate of [region links](/docs/networking/region-links#the-link-ca). Set by the leader on every pass of its CA loop; a server that loses the leadership sets it to 0, so alert on the maximum over the servers of the region | Seconds              | Gauge   | host                                                    |
| `norca.server.namespace.delete_namespaces`            | Time elapsed for `Namespace.DeleteNamespaces`                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.namespace.get_namespace`                | Time elapsed for `Namespace.GetNamespace`                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.namespace.get_namespaces`               | Time elapsed for `Namespace.GetNamespaces`                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.namespace.list_namespace`               | Time elapsed for `Namespace.ListNamespaces`                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.namespace.upsert_namespaces`            | Time elapsed for `Namespace.UpsertNamespaces`                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.list`                         | Time elapsed for `NodePool.List` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.list_jobs`                    | Time elapsed for `NodePool.ListJobs` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.list_nodes`                   | Time elapsed for `NodePool.ListNodes` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.get_node_pool`                | Time elapsed for `NodePool.GetNodePool` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.upsert_node_pools`            | Time elapsed for `NodePool.UpsertNodePools` RPC call                           | Milliseconds         | Summary | host                                                    |
| `norca.server.node_pool.delete_node_pools`            | Time elapsed for `NodePool.DeleteNodePools` RPC call                           | Milliseconds         | Summary | host                                                    |
| `norca.server.periodic.force`                         | Time elapsed for `Periodic.Force` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.plan.apply`                             | Time elapsed to apply a plan                                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.plan.evaluate`                          | Time elapsed to evaluate a plan                                                | Milliseconds         | Summary | host                                                    |
| `norca.server.plan.node_rejected`                     | Number of times a node has had a plan rejected                                 | Integer              | Counter | host, node_id                                           |
| `norca.server.plan.rejection_tracker.node_score`      | Number of times a node has had a plan rejected within the tracker window       | Integer              | Gauge   | host, node_id                                           |
| `norca.server.plan.queue_depth`                       | Count of evals in the plan queue                                               | Integer              | Gauge   | host                                                    |
| `norca.server.plan.submit`                            | Time elapsed for `Plan.Submit` RPC call                                        | Milliseconds         | Summary | host                                                    |
| `norca.server.plan.wait_for_index`                    | Time elapsed that planner waits for the raft index of the plan to be processed | Milliseconds         | Summary | host                                                    |
| `norca.server.plugin.delete`                          | Time elapsed for `CSIPlugin.Delete` RPC call                                   | Milliseconds         | Summary | host                                                    |
| `norca.server.plugin.get`                             | Time elapsed for `CSIPlugin.Get` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.plugin.list`                            | Time elapsed for `CSIPlugin.List` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.scaling.get_policy`                     | Time elapsed for `Scaling.GetPolicy` RPC call                                  | Milliseconds         | Summary | host                                                    |
| `norca.server.scaling.list_policies`                  | Time elapsed for `Scaling.ListPolicies` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.search.prefix_search`                   | Time elapsed for `Search.PrefixSearch` RPC call                                | Milliseconds         | Summary | host                                                    |
| `norca.server.vault.create_token`                     | Time elapsed to create Vault token                                             | Milliseconds         | Summary | host                                                    |
| `norca.server.vault.distributed_tokens_revoked`       | Count of revoked tokens                                                        | Integer              | Gauge   | host                                                    |
| `norca.server.vault.lookup_token`                     | Time elapsed to lookup Vault token                                             | Milliseconds         | Summary | host                                                    |
| `norca.server.vault.renew_failed`                     | Count of failed attempts to renew Vault token                                  | Integer              | Gauge   | host                                                    |
| `norca.server.vault.renew`                            | Time elapsed to renew Vault token                                              | Milliseconds         | Summary | host                                                    |
| `norca.server.vault.revoke_tokens`                    | Time elapsed to revoke Vault tokens                                            | Milliseconds         | Summary | host                                                    |
| `norca.server.vault.token_last_renewal`               | Time since last successful Vault token renewal                                 | Milliseconds         | Gauge   | host                                                    |
| `norca.server.vault.token_next_renewal`               | Time until next Vault token renewal attempt                                    | Milliseconds         | Gauge   | host                                                    |
| `norca.server.vault.token_ttl`                        | Time to live for Vault token                                                   | Milliseconds         | Gauge   | host                                                    |
| `norca.server.vault.undistributed_tokens_abandoned`   | Count of abandoned tokens                                                      | Integer              | Gauge   | host                                                    |
| `norca.server.volume.claim`                           | Time elapsed for `CSIVolume.Claim` RPC call                                    | Milliseconds         | Summary | host                                                    |
| `norca.server.volume.deregister`                      | Time elapsed for `CSIVolume.Deregister` RPC call                               | Milliseconds         | Summary | host                                                    |
| `norca.server.volume.get`                             | Time elapsed for `CSIVolume.Get` RPC call                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.volume.list`                            | Time elapsed for `CSIVolume.List` RPC call                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.volume.register`                        | Time elapsed for `CSIVolume.Register` RPC call                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.volume.unpublish`                       | Time elapsed for `CSIVolume.Unpublish` RPC call                                | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.create_eval`                     | Time elapsed for worker to create an eval                                      | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.dequeue_eval`                    | Time elapsed for worker to dequeue an eval                                     | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.invoke_scheduler.<type>`         | Time elapsed for worker to invoke the scheduler of the type (`service`, `batch`, `system`, `sysbatch`, `_core`) | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.send_ack`                        | Time elapsed for worker to send acknowledgement                                | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.submit_plan`                     | Time elapsed for worker to submit plan                                         | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.update_eval`                     | Time elapsed for worker to submit updated eval                                 | Milliseconds         | Summary | host                                                    |
| `norca.server.worker.wait_for_index`                  | Time elapsed that worker waits for the raft index of the eval to be processed  | Milliseconds         | Summary | host                                                    |
| `norca.raft.appliedIndex`                            | Current index applied to FSM                                                   | Integer              | Gauge   | host                                                    |
| `norca.raft.barrier`                                 | Count of blocking raft API calls                                               | Integer              | Counter | host                                                    |
| `norca.raft.commitNumLogs`                           | Count of logs enqueued                                                         | Integer              | Gauge   | host                                                    |
| `norca.raft.commitTime`                              | Time elapsed to commit writes                                                  | Milliseconds         | Summary | host                                                    |
| `norca.raft.fsm.apply`                               | Time elapsed to apply write to FSM                                             | Milliseconds         | Summary | host                                                    |
| `norca.raft.fsm.enqueue`                             | Time elapsed to enqueue write to FSM                                           | Milliseconds         | Summary | host                                                    |
| `norca.raft.lastIndex`                               | Most recent index seen                                                         | Integer              | Gauge   | host                                                    |
| `norca.raft.leader.dispatchLog`                      | Time elapsed to write log, mark in flight, and start replication               | Milliseconds         | Summary | host                                                    |
| `norca.raft.leader.dispatchNumLogs`                  | Count of logs dispatched                                                       | Integer              | Gauge   | host                                                    |
| `norca.raft.replication.appendEntries`               | Raft transaction commit time                                                   | ms / Raft Log Append | Timer   |                                                         |
| `norca.raft.state.candidate`                         | Count of entering candidate state                                              | Integer              | Gauge   | host                                                    |
| `norca.raft.state.follower`                          | Count of entering follower state                                               | Integer              | Gauge   | host                                                    |
| `norca.raft.state.leader`                            | Count of entering leader state                                                 | Integer              | Gauge   | host                                                    |
| `norca.raft.transition.heartbeat_timeout`            | Count of failing to heartbeat and starting election                            | Integer              | Gauge   | host                                                    |
| `norca.raft.transition.leader_lease_timeout`         | Count of stepping down as leader after losing quorum                           | Integer              | Gauge   | host                                                    |
| `norca.runtime.free_count`                           | Count of objects freed from heap by go runtime GC                              | Integer              | Gauge   | host                                                    |
| `norca.runtime.gc_pause_ns`                          | Go runtime GC pause times                                                      | Nanoseconds          | Summary | host                                                    |
| `norca.runtime.sys_bytes`                            | Go runtime GC metadata size                                                    | # of bytes           | Gauge   | host                                                    |
| `norca.runtime.total_gc_pause_ns`                    | Total elapsed go runtime GC pause times                                        | Nanoseconds          | Gauge   | host                                                    |
| `norca.runtime.total_gc_runs`                        | Count of go runtime GC runs                                                    | Integer              | Gauge   | host                                                    |
| `norca.serf.queue.Event`                             | Count of memberlist events received                                            | Integer              | Summary | host                                                    |
| `norca.serf.queue.Intent`                            | Count of memberlist changes                                                    | Integer              | Summary | host                                                    |
| `norca.serf.queue.Query`                             | Count of memberlist queries                                                    | Integer              | Summary | host                                                    |
| `norca.scheduler.allocs.rescheduled.attempted`       | Count of attempts to reschedule an allocation                                  | Integer              | Count   | alloc_id, job, namespace, task_group                    |
| `norca.scheduler.allocs.rescheduled.limit`           | Maximum number of attempts to reschedule an allocation                         | Integer              | Count   | alloc_id, job, namespace, task_group                    |
| `norca.scheduler.allocs.rescheduled.wait_until`      | Time that a rescheduled allocation will be delayed                             | Float                | Gauge   | alloc_id, job, namespace, task_group, follow_up_eval_id |
| `norca.state.snapshotIndex`                          | Current snapshot index                                                         | Integer              | Gauge   | host                                                    |
| `norca.server.secrets.audit_errors`                    | Failures of the audit file of the secret store: `write` is a record that could not be written (the request is refused), `rotate` is a rotation that failed (the records go on into the current file) | Integer              | Counter | host, operation                                         |

## Badger Metrics

The Badger databases of an agent report their shape every 10 seconds: the raft
log of a server as `norca.badger.raft.*`, the client state as
`norca.badger.client.*` (shown as `<db>` below).

| Metric                                  | Description                                                        | Unit         | Type    |
| --------------------------------------- | ------------------------------------------------------------------ | ------------ | ------- |
| `norca.badger.<db>.lsm_bytes`           | Size of the LSM tree                                               | Bytes        | Gauge   |
| `norca.badger.<db>.vlog_bytes`          | Size of the value log                                              | Bytes        | Gauge   |
| `norca.badger.<db>.level<N>_tables`     | Number of tables on level N; level 0 close to the stall threshold means writes are about to stall | Integer | Gauge |
| `norca.badger.<db>.vlog_gc`             | Time of a value log garbage collection run                         | Milliseconds | Summary |
| `norca.badger.raft.store_logs`          | Time to store a batch of raft log entries (one sync)               | Milliseconds | Summary |
| `norca.badger.raft.delete_range`        | Time to delete a range of raft log entries after a snapshot        | Milliseconds | Summary |
| `norca.badger.raft.reclaim_blocked`     | Time for which writes waited while the space of deleted entries was made free | Milliseconds | Summary |

A server with `raft_store = "boltdb"` and a client with the BoltDB state store
report no metrics of these databases.

## Agent Metrics

Agent metrics are emitted by all Norca agents running in either client or server mode.

| Metric                                    | Description                                           | Unit        | Type    |
| ----------------------------------------- | ----------------------------------------------------- | ----------- | ------- |
| `norca.agent.http.exceeded`               | Count of HTTP connections exceeding concurrency limit | Integer     | Counter |
| `norca.agent.otlp.export_errors`          | Count of failed OTLP exports; label `signal`: `metrics`, `traces`, `logs` or `events` ([Logging](/docs/operations/logging#export-failures), [Event export](/docs/operations/event-export#failures)) | Integer | Counter |
| `norca.agent.otlp.dropped`                | Count of spans and log records dropped before or during the export; labels `signal`: `traces` or `logs`, `reason`: `queue_full`, `export_failed` or (logs only) `setup_queue_full` (see [Tracing](/docs/operations/tracing#export), [Logging](/docs/operations/logging#export-over-otlp)) | Integer | Counter |
| `norca.agent.state_disk.free_bytes`       | Free bytes on the disk of the state directory; label `part`: `server` or `client` (see [`data_dir`](/docs/configuration#free-disk-space)) | Bytes | Gauge |
| `norca.http.rate_limited`                 | Count of HTTP API requests refused by the rate limit; label `kind`: `read` or `write` | Integer | Counter |

[tagged-metrics]: /docs/operations/metrics-reference#tagged-metrics
[sticky]: /docs/job-specification/ephemeral_disk#sticky
[migrate]: /docs/job-specification/ephemeral_disk#migrate
