---
title: "Built-in autoscaler"
linkTitle: "Autoscaler"
weight: 10
description: "Horizontal scaling of task groups by a subsystem of the leader server, with typed scaling policies that are validated when a job is submitted."
---

## What and why

In Nomad v1.6.5 scaling is split between two systems: the servers store the
`scaling` block of a task group and execute scaling requests, while a separately
deployed autoscaler agent reads the policies, queries metrics, decides and calls
the scaling API. The policy itself is an opaque document that the servers never
look at, so a mistyped strategy or a bad query is accepted by `job run` and only
shows up later in the autoscaler's log. The external agent also needs its own
deployment, high availability, ACL token and monitoring.

Norca moves the evaluation into the servers. The **built-in autoscaler** is a
subsystem of the leader server, like the deployment watcher or the drainer: it
starts when a server becomes leader and stops when it loses leadership. It
evaluates the scaling policies of task groups with the strategies of the
autoscaler (`target-value`, `threshold`, `fixed-value`, `pass-through`), reads
metrics from the CPU and memory usage that clients push to the servers, from
Prometheus, or from external APM plugins, and changes the `count` of the group
through the same internal path as `norca job scale`.

The `scaling` block becomes a **typed policy**: the servers parse it, fill in
defaults and validate it when the job is planned or submitted, so `norca job
plan` already reports an unknown strategy, a missing `target` or a too short
`evaluation_interval`. The autoscaler knows about deployments and namespace
quotas, protects the cluster with a rate limit and an oscillation guard, and
publishes every decision on the `Scaling` topic of the event stream.

The built-in autoscaler is **on by default**. Policies are assigned to an
*engine*: `builtin` policies are evaluated by the servers, `external` policies
are left to an external autoscaler agent, so both can run side by side. **A
policy that does not set `engine` is a `builtin` one** unless the servers set
another [`default_engine`](/docs/configuration/autoscaler#autoscaler-parameters).

## How it works

```mermaid
flowchart LR
  subgraph clients["Clients"]
    CU["Task group usage<br/>(10s window)"]
  end
  subgraph leader["Leader server"]
    PM["Policy manager<br/>(builtin policies)"]
    UC["Usage collector<br/>(5 min window)"]
    EV["Evaluator<br/>(checks, strategies)"]
    EX["Executor<br/>(quota cap, rate limit,<br/>oscillation guard)"]
  end
  PR["Prometheus or<br/>external APM plugin"]
  CU -- "system bus" --> UC
  PM --> EV
  UC -- "norca.cpu, norca.memory" --> EV
  PR -- "query" --> EV
  EV -- "desired count" --> EX
  EX -- "Job.Scale" --> JC["Group count<br/>(Raft)"]
  EX -- "event" --> ST["Scaling topic"]
  JC -. "new or stopped<br/>allocations" .-> CU
```

1. **Policies.** The policy manager watches the scaling policies in the state
   store. A policy is evaluated by the built-in autoscaler if its engine is
   `builtin` (set in the `scaling` block, or inherited from the server's
   `default_engine`), it is enabled, it has at least one check, and it belongs
   to a task group. A policy without a check only bounds the count of its
   group. Task level scaling policies (`scaling "cpu"`, `scaling "mem"`) are
   not evaluated.
2. **Metrics.** Clients aggregate the CPU and memory usage of their allocations
   per task group and publish it on the
   [system bus](/docs/features/system-bus#task-group-usage); the servers switch
   this on through the heartbeat response when they run the bus, so no client
   setting is needed. The leader keeps the data only in memory, in a fixed ring of time
   buckets per task group. The built-in metrics `norca.cpu`, `norca.memory`,
   `norca.cpu_mhz` and `norca.memory_mb` are served from it without any RPC to
   the clients. The [application values](#application-values) the tasks expose
   travel with the same report; other application metrics come from a
   Prometheus APM or an external APM plugin configured in the server's
   `autoscaler` block.
3. **Evaluation.** Every policy is evaluated at its `evaluation_interval` by a
   bounded pool of workers. An evaluation is skipped when the job is stopped or
   missing, the policy is outside its `schedule`, or the group is in its
   cooldown or suspended. While a deployment of the job is active the group is
   scaled up and not down (`scale_during_deployment`, `up_only` by default). Otherwise every check queries its
   metric and runs its strategy; when checks disagree, the action that keeps the
   most capacity wins (see [checks](/docs/features/autoscaler/reference/concepts/policy-eval/checks)).
4. **Coordination.** A scale up is capped at what still fits into the
   [namespace quota](/docs/features/quotas): the autoscaler scales to the quota
   ceiling instead of the desired count and publishes a `ScalingQuotaCapped`
   event. A cluster-wide token bucket limits the number of scaling actions, and
   a group that changes direction three times within 10 minutes is suspended for
   15 minutes and gets an error scaling event.
5. **Execution.** The decision goes through the internal `Job.Scale` path, which
   records a scaling event (visible with `norca job scaling-events`) and creates
   an evaluation for the scheduler. After a leader change the new leader starts
   with an empty usage collector, restores cooldowns and suspensions from the
   scaling events, and reports "insufficient data" for the built-in metrics
   until one full metrics window has been collected.

**The built-in autoscaler only runs when every server of the region runs a Norca
version that supports it** ([version gate](/docs/introduction/compatibility#version-gate-of-the-norca-features)).

## How a policy decides

A task group has a count that was asked for and a number of allocations that
run. **The two differ while allocations start, wait for capacity, migrate from
a draining node or are being replaced after a node was lost**, and a decision
taken against what happens to run at that moment asks again for what is
already on its way, or takes it back. So a policy decides against the count
that was asked for:

- **The value is laid on the count that was asked for.** A value per instance,
  measured on the instances that ran, is restated as what the asked-for count
  would show for the same load (value x measured / asked for), and the
  strategy runs with the asked-for count. For the usage the clients report
  (`norca.cpu` and the others), "measured" is the average number of running
  allocations over the query window, so a drain inside the window does not
  bend the result; for other sources it is what runs now. Totals (a `sum`
  query, the usage of another group, a `pass-through` value) are used as they
  are.
- **A change is made when the result differs from the count that was asked
  for**, never to ask for the same count again.
- **A group that is not settled is not scaled down.** What it shows is its load
  on fewer instances than it will have, and the capacity is coming (back). The
  hold lasts at most [`settle_timeout`](/docs/configuration/autoscaler#autoscaler-parameters)
  (10 minutes by default). Scale ups are not held: the result already counts
  on the allocations that are on their way.
- **A scale up is not made into a wall.** When allocations of the group have
  waited for capacity for `settle_timeout` and [node scaling](/docs/features/node-scaling)
  says no node is coming for them, the policy is held with the reason
  `capacity`.

Example: six instances carry 50 in-flight requests each, the target is 50. A
node is drained and two allocations stop; the four that stay carry 75 each.
Thirty seconds later the one-minute average of the value is 60, measured on 5
instances on average: 5 x 60 / 50 = 6, the count the group has. Nothing is
done, and the two replacements start in peace.

The gates before anything is measured, and how the checks give one result:

```mermaid
flowchart TD
  START(["Policy is due (evaluation_interval)"]) --> SCH{"Inside the schedule<br/>of the policy?"}
  SCH -->|"no"| H_SCH["Hold: schedule"]
  SCH -->|"yes"| DEP{"Deployment of the job?"}
  DEP -->|"never, or canary not promoted"| H_DEP["Hold: deployment,<br/>canary"]
  DEP -->|"waits for approval"| H_GATE["Hold: gate"]
  DEP -->|"running: up_only<br/>(the default)"| UPONLY["Scale-ups only"]
  DEP -->|"none"| CD{"Cooldown or<br/>oscillation suspension?"}
  UPONLY --> CD
  CD -->|"yes"| H_CD["Hold: cooldown, suspended"]
  CD -->|"no"| TARGET["Read the target: the count asked for,<br/>what runs of it, whether it is settled"]
  TARGET --> CHECKS["Every check: value over its query window,<br/>laid on the count asked for; the strategy votes"]
  CHECKS -->|"no check has a value"| H_ND["Hold: no data"]
  CHECKS --> WIN["Winner: up beats none beats down,<br/>larger count wins; clamp to min and max"]
  WIN --> RESULT(["Result: one count<br/>(second diagram)"])
```

What is done with the result. The two directions are treated differently on
purpose: a lower result waits until the group is settled, a higher one is only
limited by what can be had.

```mermaid
flowchart TD
  RESULT(["Result of the checks: one count<br/>(first diagram)"]) --> CMP{"Result compared with<br/>the count asked for"}
  CMP -->|"equal"| NOOP(["Nothing to do, nothing is called"])
  CMP -->|"lower"| UO{"Scale-ups only?<br/>(deployment, up_only)"}
  UO -->|"yes"| H_DEP["Hold: deployment"]
  UO -->|"no"| SETTLED{"Group settled?<br/>all that was asked for runs, nothing<br/>migrating or being replaced"}
  SETTLED -->|"no, within settle_timeout"| H_SET["Hold: settling"]
  SETTLED -->|"yes, or settle_timeout is over"| GUARD
  CMP -->|"higher"| QUOTA{"Room in the<br/>namespace quota?"}
  QUOTA -->|"none"| H_Q["Hold: quota"]
  QUOTA -->|"some: cut to what fits"| CAPACITY{"Missing allocations blocked<br/>and node scaling cannot help?"}
  QUOTA -->|"enough"| CAPACITY
  CAPACITY -->|"yes, after settle_timeout"| H_CAP["Hold: capacity"]
  CAPACITY -->|"no"| GUARD{"Oscillation guard<br/>and rate limit"}
  GUARD -->|"too many direction changes"| H_OSC["Suspend the target"]
  GUARD -->|"over the rate limit"| H_RL["Hold: rate limit"]
  GUARD -->|"pass"| ACT(["The count is changed<br/>ScalingDecision event, cooldown starts"])
```

Every way out of an evaluation is in the
[status of the policy](/docs/api/scaling-policies#read-the-status-of-a-scaling-policy),
which `norca scaling policy info` prints: the count asked for and what runs,
what each check read and voted for, the result, and why nothing was done. A hold
that lasts [`hold_warn`](/docs/configuration/autoscaler#autoscaler-parameters)
raises a `ScalingHeld` event.

### Scaling and the versions of a job

**Scaling a group is not a new version of the job.** A change of the count, by
a policy, by `norca job scale` or through the API, is made on the version
that runs:

- The allocations that run are left as they are, and the ones that are added
  are placed without a deployment. The version stays the stable one it was,
  with its job file, and scaling does not use up the versions Norca keeps of a
  job. The changes of the count are in the scaling events of the group
  ([`norca job scaling-events`](/docs/commands/job/scaling-events)).
- **A deployment of that version stays what it was.** It is the rollout of the
  version over the allocations the group had when it started. The allocations
  a scale up adds later are not part of it (the deployment records how many,
  as `ScaleAdded` of the task group): it does not wait for them, it is
  complete when its own allocations are, and it can not fail because one of
  them finds no capacity. **The replacement of such an allocation** (a
  migration, a lost node, a rescheduling) **stays outside the deployment too**,
  and none of them takes a place of `max_parallel`.
- **A deployment that failed does not hold them.** No other new allocation is
  placed for a group whose deployment failed, but what scaling asks for is. A
  paused deployment holds them like every placement, until it is resumed.

So a load that grows during a rollout is answered: by default **a policy of
the built-in engine scales its group up during a deployment, and not down**
(`scale_during_deployment = "up_only"`). Nothing is scaled while canaries
wait for promotion. Set `scale_during_deployment = "never"` to hold the count
for the length of every deployment.

A scale by hand and a policy of the external engine are held during a
deployment unless the policy says `up_only`.

**A deployment that waits for approval holds every scaling** (Norca): while the
deployment of a job with an [approval gate](/docs/job-specification/gate)
waits, nothing is scaled, also not up under `up_only`. The policy is held with
the reason `gate` ("the deployment waits for approval"), and a scale by hand is
refused. Scaling is never gated itself: it is no new version of the job. Only a
version that is still marked for approval and holds nothing (`count = 0`) waits
again when it is scaled up.

**A scaling holds for the job it was checked on.** If the job is registered or
scaled again between the check and the write, the scaling is refused (`409`)
and made again on what is stored then; the count, its evaluation and its
scaling event are written together.

**An automatic revert keeps the scaling too.** When a failed deployment is
rolled back ([`auto_revert`](/docs/job-specification/update#auto_revert), or
failing a deployment by hand), the count of a group that an enabled policy
scales stays, brought within the bounds of the policy of the version rolled
back to.

### A new version of the job

**Registering a job again does not undo its scaling.** The count of a task group
that an enabled scaling policy scales, of any engine, is kept when a new
version of the job is registered (brought within the bounds of the new
policy); `norca job plan` shows it so. `norca job run -reset-counts` takes the
count of the job file. A group without an enabled policy in both versions takes
the count of the job file, as it always did.

### A count changed by hand

`norca job scale` on a group that an enabled policy of the built-in engine
scales is carried out, with a warning: the change starts the cooldown of the
policy, and after it the policy decides the count again. Disable the policy or
change its bounds to keep a count.

## Application values

A group scales on **what the application is doing**, not only on its CPU and
memory: the requests in flight, the length of a queue the instance works on, the
sessions it holds. No metrics system is needed. The group declares the values it
exposes in a [`metrics`](/docs/job-specification/metrics) block, the client of
each node reads them from the endpoint of every allocation, and they travel on
the same [usage report](/docs/features/system-bus#task-group-usage) as the CPU
and memory. A check then names the value, and the strategy and every safeguard
of the policy apply as for any other metric.

```hcl
group "api" {
  metrics {
    port    = "http"
    include = ["http_requests_in_flight"]
  }
}
```

**The metric names of a check:** the four built-in values keep their `norca.*`
names and also have a `group.*` name; the values no check could read before
have only a `group.*` name.

| Metric | Value | How the check uses it |
| --- | --- | --- |
| `norca.cpu`, `group.cpu` | CPU used, % of the allocated CPU | per instance |
| `norca.memory`, `group.memory` | memory used, % of the allocated memory | per instance |
| `norca.cpu_mhz`, `group.cpu_mhz` | CPU used, in MHz | per instance |
| `norca.memory_mb`, `group.memory_mb` | memory used, in MiB | per instance |
| `group.cpu_throttled` | % of the time the tasks were throttled by their CPU limit | per instance |
| `group.memory_cache_mb` | page cache, in MiB | per instance |
| `group.oom_kills` | tasks killed for running out of memory, of all allocations, in the window | a total |
| `group.allocs_running` | allocations that run, the mean over the window | a total |
| `group.allocs_queued` | allocations that wait for a placement, the mean over the window | a total |
| `app.<name>`, `group.app.<name>` | the application value `<name>` | per instance |

- **`app.<name>`** is the average of the value over the allocations of the
  group and over the `query_window` of the check, weighted by the reads each
  allocation made. A name is 1 to 64 characters of `a-z`, `0-9` and `_`; only
  the average is read.
- **A value per instance is laid on the count that was asked for**, like the CPU
  (see [how a policy decides](#how-a-policy-decides)): four instances that each
  carry 150 requests in flight, with a target of 50, give `ceil(4 x 150 / 50)`
  = 12, then the bounds of the policy apply. **A total** (a count of the
  allocations, the kills) is used as it is.
- **Another group:** every name takes the suffix `/<group>/<job>@<namespace>`,
  for example `app.checkout_queue/worker/shop@default`. A value of another group
  is used as it is, not laid on this group's count, and the group named is a
  [scaled group](/docs/configuration/metrics_store#application-values-and-scaling-series)
  from then on.
- **A name the group's own `metrics` block does not include is refused** when the
  job is planned, because nothing would report it.

### Several checks

The checks vote as always: the action that keeps the most capacity wins. So
**a CPU check next to an application check is a safety net**: the group scales
on the load the application reports, and it still grows when the CPU runs hot
while the application's own value is low, and shrinks only when no check asks
for more.

```hcl
group "api" {
  count = 2

  network {
    mode = "bridge"
    port "http" {
      to = 8080
    }
  }

  metrics {
    port    = "http"
    include = ["http_requests_in_flight"]
  }

  scaling {
    enabled = true
    min     = 2
    max     = 20

    policy {
      evaluation_interval = "30s"
      cooldown            = "2m"

      check "in_flight" {
        metric   = "app.http_requests_in_flight"
        strategy = "target-value"
        target   = 50
      }

      check "cpu" {
        metric   = "norca.cpu"
        strategy = "target-value"
        target   = 80
      }
    }
  }

  # ...
}
```

### Where the client reads, and a failed read

The client connects to the allocation's own address and port, and never to
another allocation:

- **In `bridge` mode** (and `cni/...`) it reads the address of the allocation on
  its network and the `to` value of the port.
- **In host mode** it reads the address of the node and the port allocated on it.

So an application has to listen on that address; one that listens only on
`127.0.0.1` is not reachable. The limits of a read, the formats and what counts
as a value are in the [`metrics` block](/docs/job-specification/metrics).

**A failed read gives no value, not zero.** An allocation whose endpoint does
not answer in time, answers with an error or sends too much is left out of that
window, and the value is the average of the allocations that did answer. When
no allocation gave a value (a group at count 0, an application that is down),
the check has no data: with `on_check_error = "ignore"` (the default) it is left
out of the evaluation, and the policy is held with the reason `no data` when no
check has a value; with `"fail"` the evaluation ends with an error. **A stopped
endpoint therefore never scales a group down.** The client counts the failures in
`norca.client.app_metrics.read_failed`.

> [!NOTE]
> The values are read for every group with a `metrics` block, and the servers
> keep them for the groups a policy scales. After a leader change the new leader
> fills its window of the values from its
> [metrics store](/docs/configuration/metrics_store#autoscaler); without the
> store it starts with an empty window and the checks report insufficient data
> until one `metrics_window` has been collected, like the CPU. A check with a
> `query_window` longer than `metrics_window` reads the stored values, at the
> resolution of the store.

A client with [`usage { app_metrics = false }`](/docs/configuration/client)
reads nothing; the groups on that node then add no values.

### The combined chart

For a scaled group the task group page of the web UI, and the page of its policy,
show **one chart of what the autoscaler did and why**, from the series of the
[metrics store](/docs/configuration/metrics_store#application-values-and-scaling-series):

- the **desired** and the **running** count as two steps on the left axis;
- the **load** on a second axis: the CPU of the group on the task group page,
  the value of the first check on the policy page (an application value, or
  the CPU or memory);
- the **holds** as bands over the time they lasted, each labelled with its
  reason (`cooldown`, `settling`, `no data`, ...).

Under it the page draws a chart for every application value of the group, with
its average and its maximum. A group that no policy scales shows no overview.
The charts need the metrics store and the `read-job` right in the namespace; they
stay hidden without them. The series behind them are in the
[metrics store API](/docs/api/metrics-store).

## Example

The built-in autoscaler runs on the leader without any configuration, and it
is the default engine: a scaling policy with a check that does not set `engine`
is evaluated by it. To turn it off on the servers:

```hcl {filename="norca.hcl"}
server {
  enabled = true

  autoscaler {
    enabled = false
  }
}
```

Scale a task group between 3 and 6 instances, keeping the average CPU usage near
70% of the reserved CPU (this is the policy of the `test-app` module of the
[deployment examples](/docs/getting-started/examples)):

```hcl
group "web" {
  count = 3

  scaling {
    enabled = true
    engine  = "builtin"
    min     = 3
    max     = 6

    policy {
      evaluation_interval     = "30s"
      cooldown                = "2m"
      scale_during_deployment = "up_only"

      check "cpu" {
        metric   = "norca.cpu"
        strategy = "target-value"
        target   = 70
      }
    }
  }

  # ...
}
```

Observe the policy and the decisions:

```shell
norca scaling policy list -namespace apps
norca scaling policy info -namespace apps <policy ID>
norca job scaling-events -namespace apps test-app
curl -s -N "$NORCA_ADDR/v1/event/stream?topic=Scaling&namespace=apps"
```

A policy that the servers cannot evaluate is rejected at submission:

```plaintext
$ norca job plan web.norca.hcl
Error during plan: ... task group "web": scaling policy invalid: check[cpu]: strategy "target-value": missing required field `target`
```

## Configuration reference

Server configuration, `server { autoscaler { ... } }` (full reference:
[`autoscaler` block](/docs/configuration/autoscaler)):

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `enabled` | bool | `true` | Runs the built-in autoscaler on the leader. |
| `default_engine` | string | `"builtin"` | Engine of policies that do not set `engine`: `builtin` or `external`. |
| `min_eval_interval` | duration | `"10s"` | Lower bound of a policy's `evaluation_interval`. |
| `min_cooldown` | duration | `"10s"` | Lower bound of `cooldown` and `cooldown_on_scale_up`. |
| `default_evaluation_interval` | duration | `"10s"` | Interval of policies that do not set one. |
| `default_cooldown` | duration | `"5m"` | Cooldown of policies that do not set one. |
| `eval_workers` | int | `10` | Policy evaluations that may run in parallel. |
| `rate_limit`, `rate_limit_burst` | float, int | `10`, `50` | Token bucket on scaling actions (per second, burst). |
| `metrics_window`, `client_metrics_interval` | duration | `"5m"`, `"10s"` | Usage window kept by the leader and the client aggregation interval. |
| `plugin_dir` | string | `""` | Directory of external APM and strategy plugin binaries. |
| `apm "<name>"`, `strategy "<name>"` | block | none | Named APM and strategy instances. |

Job specification, `group -> scaling` (full reference:
[`scaling` block](/docs/job-specification/scaling) and
[scaling policies](/docs/features/autoscaler/reference/policy)):

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `engine` | string | server `default_engine` | `builtin` or `external`. |
| `min`, `max`, `enabled` | int, int, bool | count, required, `true` | Bounds of the group count and the switch of the policy. |
| `policy.evaluation_interval`, `policy.cooldown`, `policy.cooldown_on_scale_up` | duration | server defaults | Timing of the evaluation. |
| `policy.on_check_error` | string | `"ignore"` | `fail` or `ignore` errors of checks. |
| `policy.scale_during_deployment` | string | `"up_only"` for the built-in engine | `never` or `up_only`. |
| `policy.check "<name>"` | block | none | Metric (`metric`, or `source` and `query`) and strategy of a check. Without a check the policy only bounds the count. |

The values a group exposes are declared in its
[`metrics` block](/docs/job-specification/metrics); a client reads them unless
[`usage { app_metrics = false }`](/docs/configuration/client) turns it off.

## CLI and API

| Task | CLI | HTTP API |
| --- | --- | --- |
| List policies | [`norca scaling policy list`](/docs/commands/scaling/policy-list) | [`GET /v1/scaling/policies`](/docs/api/scaling-policies#list-scaling-policies) (Norca adds `engine=builtin\|external`) |
| Read a policy | [`norca scaling policy info`](/docs/commands/scaling/policy-info) | [`GET /v1/scaling/policy/:id`](/docs/api/scaling-policies#read-scaling-policy) |
| Why a policy did or did not scale | `norca scaling policy info` (Last Evaluation) | [`GET /v1/scaling/policy/:id/status`](/docs/api/scaling-policies#read-the-status-of-a-scaling-policy) |
| Scaling history of a job | [`norca job scaling-events`](/docs/commands/job/scaling-events) | `GET /v1/job/:job_id/scale` |
| Scale manually | [`norca job scale`](/docs/commands/job/scale) | `POST /v1/job/:job_id/scale` |
| Follow decisions | | [`GET /v1/event/stream?topic=Scaling`](/docs/api/events#norca-extensions) |

Telemetry of the autoscaler is described in
[autoscaler telemetry](/docs/features/autoscaler/reference/telemetry).

## Limits and status

- Available: the leader subsystem, the four built-in strategies, the built-in
  `nomad` metrics pushed by clients, the Prometheus APM, external APM and
  strategy plugins, typed and validated policies, deployment and quota
  awareness, the `Scaling` event topic, scaling of
  [custom objects](/docs/features/autoscaler/reference/plugins/target/nomad#custom-object-target)
  through their scale subresource.
- Only horizontal scaling of task groups (`type = "horizontal"`). Task level
  (vertical) policies are stored but not evaluated, and a task policy with
  `engine = "builtin"` is rejected.
- The number of nodes is scaled by [node scaling](/docs/features/node-scaling),
  not by a policy target: the autoscaler decides the scale of the node groups
  (`norca.io/NodeGroup` objects) and the operator `norca-nodescaler` creates
  and deletes the machines through a provider application. There is no
  provider for a cloud yet (the mock and a docker provider for tests). Target
  plugins such as cloud instance groups do not exist, and external target
  plugins are not loaded.
- The Datadog, InfluxDB and Instana APMs are not built in; they can only be
  used as external plugins.
- The usage window of the leader is not replicated. A new leader fills it from
  its [metrics store](/docs/configuration/metrics_store#autoscaler), so the
  built-in metrics do not wait one `metrics_window` after a leader change.
- **One count and one average cover all datacenters of a group.** Where the
  datacenters must scale apart, use one group per datacenter, each with its own
  policy.
- Available: [application values](#application-values) read from the tasks by
  the clients, with the `group.*` names and the scaling series of the metrics
  store. Values reported by an operator and a strategy for shared backlogs are
  planned, see the
  [application autoscaling plan](/docs/design/application-autoscaling-plan).
- The application values are read from an HTTP endpoint of the allocation; a
  file the task writes, and the statistics of an Envoy sidecar, are not read.
- The `external` engine keeps the Nomad v1.6.5 behavior: an external autoscaler
  agent can list only its own policies with `GET /v1/scaling/policies?engine=external`.

## Design

[Horizontal autoscaling on application metrics](/docs/design/application-autoscaling-plan):
the decision model (what was asked for, what runs, what was measured), the
holds, how the task group scaler and the node scaler depend on each other, and
the application metrics (task metrics built; operator-reported metrics and the
`backlog` strategy planned).

[Development plan: built-in autoscaler](/docs/design/development-plan#target-architecture),
with the [jobspec and data model](/docs/design/development-plan#jobspec-and-data-model),
[metrics](/docs/design/development-plan#metrics),
[coordination](/docs/design/development-plan#coordination-with-other-subsystems)
and [migration](/docs/design/development-plan#compatibility-and-migration)
sections.
