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
autoscaler (`target-value`, `threshold`, `fixed-value`, `pass-through`,
`backlog`), reads metrics from the CPU and memory usage that clients push to the
servers, from Prometheus, or from external APM plugins, and changes the `count`
of the group through the same internal path as `norca job scale`.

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
   bounded pool of workers; the policies with the same external sources and strategies
   have one of their own, so that a slow source delays no other policy. An evaluation is skipped when the job is stopped or
   missing, the policy is outside its `schedule`, or the group is in its
   cooldown or suspended. While a deployment of the job is active the group is
   scaled up and not down (`scale_during_deployment`, `up_only` by default). Otherwise every check queries its
   metric and runs its strategy; when checks disagree, the action that keeps the
   most capacity wins (see [checks](/docs/features/autoscaler/reference/concepts/policy-eval/checks)).
4. **Coordination.** A scale up is capped at what still fits into the
   [namespace quota](/docs/features/quotas): the autoscaler scales to the quota
   ceiling instead of the desired count and publishes a `ScalingQuotaCapped`
   event when the ceiling or the quota changes, and once an hour while they stay the
   same. The ceiling is the number of allocations the group has, at most its
   count, plus the number that still fits into the quota. A cluster-wide token
   bucket limits the number of scaling actions, and a group that changes direction
   three times within 10 minutes is suspended for 15 minutes and gets an error
   scaling event.
5. **Execution.** The decision goes through the internal `Job.Scale` path, which
   records a scaling event (visible with `norca job scaling-events`) and creates
   an evaluation for the scheduler. After a leader change the new leader restores
   cooldowns and suspensions from the scaling events, and fills its usage window
   from its [metrics store](/docs/configuration/metrics_store#autoscaler). When the
   store cannot fill it, the built-in metrics report "insufficient data" until one
   full metrics window has been collected.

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
  query, the usage of another group, a `pass-through` or `backlog` value) are
  used as they are, and so is the value of a check that says so with
  `metric_scope`, see [what a value is about](#what-a-value-is-about).
- **A change is made when the result differs from the count that was asked
  for**, never to ask for the same count again.
- **A group that is not settled is not scaled down.** What it shows is its load
  on fewer instances than it will have, and the capacity is coming (back). The
  hold lasts at most [`settle_timeout`](/docs/configuration/autoscaler#autoscaler-parameters)
  (20 minutes by default). Scale ups are not held: the result already counts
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
  WIN --> MISS{"Lower, and a check has no value,<br/>or one from few allocations?"}
  MISS -->|"yes"| H_FR["Hold: no data,<br/>few reports"]
  MISS -->|"no"| RESULT(["Result: one count<br/>(second diagram)"])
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
what each check read and voted for, the result, and why nothing was done. **A policy that
is due for longer than its interval**, because the evaluations of other policies with the
same sources take long, is held for `waiting`. A policy that changes while it is evaluated
is not scaled by its old version. A hold
that lasts [`hold_warn`](/docs/configuration/autoscaler#autoscaler-parameters)
raises a `ScalingHeld` event.

### What a value is about

The autoscaler knows what its built-in metrics measure. It cannot know it for a
query to another source, or for a value the application reports: `0.4` may be a
load that the instances share or a latency that every request sees.
**`metric_scope` of the check says it:**

- **`"instance"`, the default: a load per instance.** The value is laid on the
  count that was asked for. With 9 asked for and 5 running, a load of 90 per
  instance is taken as 50, because the 4 that are starting will carry their part.
  When no instance runs, such a value says nothing: the check is left out like one
  [without a value](#no-data-and-the-count-held), whatever `on_error` says, so the
  others may raise the count but not lower it.
- **`"group"`: a value about the whole group,** used as measured. A latency of
  0.4 s on 5 instances is not 0.22 s because 4 more were asked for. The value of a
  query to another source also counts when no instance runs. An `app.<name>` value
  does not: the instances report it.

Which one to write depends on the value and on the strategy:

| The value | Strategy | `metric_scope` |
| --- | --- | --- |
| A load per instance: CPU, sessions or requests in flight of one instance | `target-value`, or `threshold` | leave it out |
| A latency, a share of failed requests | `threshold` | `"group"` |
| | `target-value` | leave it out |
| The length of a queue, a lag | `backlog` | makes no difference |
| | `threshold`, to go up in steps | `"group"` |
| A rate or another total over all instances | `backlog`, with what one instance carries as `target` | makes no difference |

- **A total does not fit `target-value`, with either scope.** The strategy
  multiplies the count by the ratio of the value to the target, and a total does
  not fall when there are more instances: a total of 100 with a target of 20 needs
  5 instances, and at 5 `target-value` asks for `5 x 100 / 20` = 25. It gives 5
  only from a count of 0. `backlog` gives 5 from any count. Another way is a query
  that divides the total by the number of instances: that is a load per instance.
- **A latency with `target-value`** is laid on the instances that made it: at twice
  the target, 5 running instances need 10. With 10 asked for, `"group"` would ask
  for 20.

> [!WARNING]
> **With `"group"` a check does not see the instances that are on their way.** While
> they start, or when they never start, the value stays where it is, and the check
> raises the count again after every cooldown. **Only `max` and the cooldown bound
> it.** Example: a latency that needs 4 instances, `delta = 1`, the default cooldown of
> 2 minutes after a scale up, and new instances that never start: 2 become 32 within an
> hour, and then `max`. The default scope stays at 4. So set a `max` the group may really reach,
> and a cooldown (`cooldown_on_scale_up`) longer than an instance takes to start.

The built-in metrics refuse the key, because their scope is known: `norca.*`,
`group.*`, `reported.*`, every query of the usage, and `source = "norca"`. **An
application value (`app.<name>`) takes it**: it is a load per instance unless the
check says `"group"`, for example for a latency the application measures or a
queue that every worker reports the same way. The value of another group
(`/<group>/<job>@<namespace>`) is always used as measured, and refuses the key too.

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
scaling event are written together. **The autoscaler writes a count only over the one
it decided on:** when the count changed in the meantime, for example by
`norca job scale`, the changed count stays, the policy is held with the reason
`changed`, and it decides again on the new count at its next evaluation.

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

**A job that is dispatched or launched periodically writes no scaling policy.**
The `scaling` block of a parameterized or periodic job belongs to the job
itself; a child (one run of the template) has no policy of its own, and the
policy of its parent applies. A child that is stopped or written
again therefore never changes how the group of the parent is scaled.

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
| `group.oom_kills` | tasks killed for running out of memory, of all allocations, in the window; each kill counts once | a total |
| `group.allocs_running` | allocations that run, the mean over the window; the current count with `query_window = "instant"` | a total |
| `group.allocs_queued` | allocations that wait for a placement, the mean over the window; the current count with `query_window = "instant"` | a total |
| `app.<name>`, `group.app.<name>` | the application value `<name>` | per instance, or as measured with [`metric_scope = "group"`](#what-a-value-is-about) |
| `reported.<name>`, `group.reported.<name>` | the value `<name>` an [operator reported](#values-reported-by-an-operator) | as it is |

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
out of the evaluation, and while it is, the other checks may raise the count but
not lower it; with `"fail"` the evaluation ends with an error. **A stopped
endpoint therefore never scales a group down**, whatever another check reads
(see [no data](#no-data-and-the-count-held)). The client counts the failures in
`norca.client.app_metrics.read_failed`, and logs **the first read error of an
allocation, and each new kind of error, at `WARN`**; the same error again is
logged at `DEBUG`.

Two more cases give no value and have a counter of their own. **A name with a
sample that cannot be read** (a malformed line, a `NaN`, a JSON `null`) has no
value for that read, while the other names of the response are taken:
`norca.client.app_metrics.unreadable`. **A read that got none of the 8 read
slots of the client within its interval is skipped:**
`norca.client.app_metrics.read_skipped`. The slots are shared between the jobs,
so the endpoints of one job that hang do not hold up the reads of the others for
longer than one read timeout. The rules are in the
[`metrics` block](/docs/job-specification/metrics#what-the-client-reads).

> [!NOTE]
> The values are read for every group with a `metrics` block, and the servers
> keep them for the groups a policy scales. After a leader change the new leader
> fills its window of the values from its
> [metrics store](/docs/configuration/metrics_store#autoscaler); **a group whose
> usage report for the window in progress has not reached the new leader yet is
> seeded for that window too**, and the live reports add to it. Without the
> store it starts with an empty window and the checks report insufficient data
> until one `metrics_window` has been collected, like the CPU. A usage report
> that reaches the store before the seed is read, but the new leader's collector
> after it, can be counted twice; this is narrow and the window it touches is
> the one in progress. A check with a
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
its average and its maximum, and, under their own heading, one for every
[value an operator reported](#values-reported-by-an-operator). The load on the
page of a policy can be a reported value too: a check on `reported.<name>` draws
the series of that name. **Each history is read on its own:** a value whose
history fails to load shows an error with its name, and the other charts stay.
**The overview of the task group page follows the current policy of the group**,
also after the policy was replaced by a new version of the job, and **the page of
the policy of a custom object shows the series of that object**: the desired,
running and held series the leader recorded for it. A group that no policy scales
shows no overview, and neither does an object without recorded series. The
charts need the metrics store and the `read-job` right in the namespace; they
stay hidden without them. The series behind them are in the
[metrics store API](/docs/api/metrics-store).

## Values reported by an operator

Some of what a group should scale on **is not in its allocations**: the length of
a queue the workers share, the lag of a consumer group, the replication delay of
a database. An operator (a [controller](/docs/features/operator-framework/controllers)
or any program with a token) measures it and **reports it to the servers**; a
check of the group's policy reads it as `reported.<name>`. Every safeguard of the
policy applies, and, unlike a value read from the allocations, **it works at
zero allocations:** the queue fills while no worker runs, and the group scales
from 0.

**There is one way, and only one.** The operator reports, the policy decides:

- **A reported value enters only through the
  [`PUT /v1/metrics/report`](/docs/api/reported-metrics) endpoint.** It is not
  part of the usage report of the clients, and no plugin or source produces one;
  the servers publish it on a subject of the
  [system bus](/docs/features/system-bus#reported-values) that only they can write.
- **Two patterns are not supported:** the operator that scales the group itself
  with the scale API, which skips the quota ceiling, the deployment gate, the
  oscillation protection and the rate limit, and the operator that reports the
  count it wants for a `pass-through` check, which is the same split in disguise.
  The count is always the policy's decision.

### Reporting, and reading

The operator needs a token with the `submit-metrics` capability, which is part of
the namespace policy `write` and **not of `read` or `scale`**. A job that reports
with its workload identity gets it only from a policy bound to the job:

```hcl
# Allow the job "reporter" to report values, and nothing else.
namespace "default" {
  capabilities = ["submit-metrics"]
}
```

```shell
$ norca acl policy apply -namespace default -job reporter reporter reporter.policy.hcl
```

The reporter reports every few seconds; a target accepts one report per second.
This one reads a number from a file, and reports it for the group `w` of the job
`worker`:

```hcl
job "reporter" {
  group "r" {
    task "report" {
      driver = "raw_exec"

      config {
        command = "/bin/sh"
        args = ["-c", <<-EOT
          while true; do
            n=$(cat /tmp/queue-length)
            curl -s --fail-with-body --unix-socket "$NORCA_SECRETS_DIR/api.sock" \
              -H "Authorization: Bearer $NORCA_TOKEN" -X PUT \
              -d "{\"Target\":{\"Job\":\"worker\",\"Group\":\"w\"},\"Values\":{\"queue_depth\":$n}}" \
              http://localhost/v1/metrics/report
            sleep 10
          done
        EOT
        ]
      }

      identity {
        env = true
      }
    }
  }
}
```

A controller written with the [Go SDK](/docs/features/operator-framework/controllers#reporting-values-for-scaling)
calls `ReportMetrics`. The policy of the group names the value:

```hcl
group "w" {
  count = 0

  scaling {
    enabled = true
    min     = 0
    max     = 5

    policy {
      evaluation_interval = "10s"
      on_check_error      = "fail"

      check "queue" {
        metric   = "reported.queue_depth"
        strategy = "target-value"
        target   = 100
      }
    }
  }

  # ...
}
```

- **The names:** `reported.<name>` for the policy's own group, `group.reported.<name>`
  as the same value under the `group.*` forms, and either with the
  `/<group>/<job>@<namespace>` suffix to read the values reported for another
  group. A name is 1 to 64 characters of `a-z`, `0-9` and `_`, **at most 16 per
  group**, and they are separate from the `app.<name>` values, so the origin of a
  value is never in doubt.
- **A value is a gauge:** the state at the time of the report. A check reads
  **the average of the reports taken within its `query_window`**, from the
  reports that are still current. The window is cut to the time to live of the
  value ([below](#how-long-a-value-is-current)), so it is at most that long. A
  value that jumps therefore reaches such a check in steps, over about the
  length of its window.
- **`query_window = "instant"` reads the newest report,** not an average over
  the time to live. Reports that fall into the same time slot of the leader's
  window (a thirtieth of `metrics_window`, 10 seconds by default) are averaged.
- **A value is read until its time to live ends, also when its newest report is
  older than the `query_window`.** A `query_window` of `1m` with a value that
  is reported every 5 minutes (and a time to live of 5 minutes) holds no report
  most of the time; the check then reads the newest report, and no older one.
  So the `query_window` decides how many reports are averaged, not how long a
  value counts. A window that ends before the newest report (a
  `query_window_offset`) is not answered from that report.
- **A reported value is used as it is,** not laid on the count that was asked for
  as a value per instance is. The strategy then does with it what it does with
  any number: `target-value` multiplies the ratio of the value to the target by
  the current count.

### A shared backlog: `backlog` and `target-value`

A shared backlog is a total, not a value per instance, and **`target-value`
overshoots on it**: it multiplies the ratio of the value to the target by the
current count. A shared backlog of 1000 with a target of 100, at a count of 2:

| Strategy | Calculation | Asks for |
| --- | --- | --- |
| [`backlog`](/docs/features/autoscaler/reference/plugins/strategy/backlog) | `ceil(1000 / 100)` | **10** |
| `target-value` | `1000 / 100 x 2` | **20** |

At 20 workers and a backlog of 900, `target-value` asks for 180, and so on up to
`max`. **Use `backlog` for a total that every instance sees whole** (a queue, a
consumer lag), and `target-value` for a value that more instances spread:

```hcl
check "queue" {
  metric = "reported.queue_depth"
  strategy "backlog" {
    target = 100 # items one worker carries
  }
}
```

`backlog` asks for `ceil(value / target)` from any count, **including 0**, so a
queue of 1240 settles the group at 13 and an empty queue takes it back to 0. It
lowers the count only when the load of the instances is below `1 - threshold`
(`0.1` by default), so a backlog that moves a little does not change the count on
every evaluation.

**The count follows a change of the backlog in steps.** The check reads the
average of the reports of its `query_window`, at most one time to live (see
[A reported value](#values-reported-by-an-operator)), so a backlog that jumps to
1240 reaches the strategy as a mean that rises from report to report. The group
may first go to 5, then to 10 and then to 13, each step after the
`cooldown_on_scale_up`; on the way down it goes the same way, each step after the
`cooldown`. **Allow about one `query_window`, at most one time to live, for the
count to settle.** For a faster response, give the check a shorter
`query_window`, or `instant` to read the newest report; a reporter that sends a
shorter `TTL` with its values shortens the window too.

### How long a value is current

A reported value has a **time to live**, from the report that brought it:

- **The report may ask for one** (`TTL`). Without it the value is current for
  **three evaluation intervals of the policy that reads it.**
- **A time to live is capped** at the smaller of
  [`reported_ttl_max`](/docs/configuration/autoscaler#autoscaler-parameters)
  (`5m` by default) and the `metrics_window` of the autoscaler. A report that asks
  for more than `reported_ttl_max` is refused with `400`. A configuration reload
  that changes `reported_ttl_max` counts at once, for the reports a server takes
  and for the checks of the running policies.
- **The clock of the server that took the report is not the leader's.** A report
  taken within 5 seconds of the leader's clock, or ahead of it, counts as taken
  now, so a few seconds of skew do not make a fresh value look expired.
- **The time of a report** is the later of two times: the one the server that
  took it noted, and the one the system bus stored its message at. It is never
  later than the moment the server that reads the message received it. So one
  clock that runs behind does not make the reports look old, and a clock that
  runs ahead does not move a report into the future.
- **A report that is past its time to live when it reaches the leader is left
  out, and that shows.** The leader counts the message in
  `norca.autoscaler.usage.dropped_expired_reported` and logs a warning with the
  server that took it and its age, at most once a minute. A check whose newest
  report was older than the time to live of its policy on arrival says so in
  its error (`the newest report was 40s old when it reached the leader, its
  time to live is 30s`) and is counted in
  `norca.autoscaler.usage.reported_expired_on_arrival`. **When this goes on,
  compare the clocks of the servers.**

### No data, and the count held

**A value that expired is no value, not a zero.** The check has no data, like a
check on any source without a value, and `on_check_error` decides:

- **`fail`:** the evaluation ends with an error. **No scaling happens and the
  count is held:** a reporter that stopped (or a network that lost its reports)
  never scales the group down by itself.
- **`ignore` (the default):** the check is left out of the evaluation. **The other
  checks may raise the count or keep it, but not lower it,** since the check that
  is missing could be the one that needs the instances. A lower result, and a
  policy without any check that has a value, is held with the reason `no data`; the
  message names the check and the error.

The rule holds for a query that failed and for a strategy that failed as well as
for a lack of data, and for all the checks of the policy, whatever their `group`. A
check on a [value per instance](#what-a-value-is-about) has none while no instance
runs; that is no error, so `fail` does not end the evaluation then.
Its limits:

- **A check outside its `schedule` is not missing,** and holds nothing back.
- A `fixed-value` check is held back like any other: it does not lower the count
  while another check has no value.
- **`max` stands above it:** a lower result brings a count above `max` down to
  `max`, and no further.
- The checks of a [node group](/docs/features/node-scaling/nodegroup) never lower
  it; its `scale_down` block does.

> [!WARNING]
> **A query that gives no result when there is nothing to measure keeps the count
> up,** and so does one that gives `NaN`: the whole query fails then. A PromQL query
> of a quantile or a ratio gives `NaN` without traffic, and nothing at all when the
> series do not exist. **End it with `>= 0 or vector(0)`:** `>= 0` drops the `NaN`, and
> `vector(0)` stands in for what is missing. `or vector(0)` alone keeps the `NaN`. The
> query must give one series without labels, as a `sum` or a `histogram_quantile` over
> `by (le)` does; otherwise the 0 is a second series, and the query fails.
>
> **Use `vector(0)` only where an empty result really means idle.** Prometheus also
> gives an empty result when it cannot scrape the application, and `vector(0)` makes
> "no load" of that: the count goes down while the application may be too loaded to
> answer. A 0 that is given only while every target of the job is scraped avoids it:
> `<query> >= 0 or 0 * (min(up{job="api"}) == 1)`. Put the query in parentheses when
> it has an `or`, `and` or `unless` of its own.
>
> **The load of another group** (a built-in metric such as
> `norca.cpu/<group>/<job>@<namespace>`, or its `app.<name>`) has no value while
> that group runs no instance, and no query can give one in its place: the policy does
> not lower its own group until the other one runs again.

A value that is too old is none either: `query_max_age` of the
[check](/docs/features/autoscaler/reference/policy#check-options) says how old the newest
point of a source may be.

A reported value has **no warm-up:** it is valid from its first report, and a
check on it gives no "insufficient data" error while the leader collects a window.
The check that loses its data raises a
[`ScalingCheckNoData`](/docs/api/events) event **once**, when it goes into no
data, and **once more after a leader change**, since the new leader does not know
what the old one told. A check that has no data at its very first evaluation
raises it too, because a reporter that never reports is the case most worth
hearing about. The status of the policy
([`norca scaling policy info`](/docs/commands/scaling/policy-info)) shows the
check as `no data`.

> [!NOTE]
> After a leader change the new leader fills its window of reported values from
> its [metrics store](/docs/configuration/metrics_store#application-values-and-scaling-series).
> A value it takes from the store is current as long as the report that brought
> it asked, counted from the time of that report; the reporter's next report
> replaces it.
>
> **The store keeps the time of a report and its time to live in memory only.**
> A server that has restarted has none until each name reports again. If it
> becomes leader within one report period of a slow reporter (in a rolling
> restart, leadership often moves to a server that has just restarted), a value
> it takes from the store counts the default time to live from the end of its
> interval, not the time to live the report asked for. The check can then have
> **no data for a short time, until the next report.**

### Few reports, and the count held

**The usage of a few allocations does not lower the count.** After a pause of all
reports the first node that reports again would stand for the whole group. So when a
check on the CPU or the memory the clients report, or on an `app.<name>` value, asks for
a lower count, its value must come from at least half of the allocations that ran on
average. Otherwise the policy is held with the reason
`few reports`, and its status says for example
`the count is not lowered: check "cpu" has the usage of 3 of 8 allocations`.

- **The count can still be raised,** and a count above `max` is still lowered to `max`.
- **A group where most allocations never report usage,** such as with a task driver
  without statistics, is not scaled down on its usage.
- **A report with application values and without a measured allocation lifts the hold**
  for the `app.<name>` checks of the group, because it does not say how many allocations
  the values come from. So the first such report after a pause of all reports can lower
  the count by an `app.<name>` check.
- The checks of a [node group](/docs/features/node-scaling/nodegroup) are not affected.

When the hold has lasted for [`hold_warn`](/docs/configuration/autoscaler#autoscaler-parameters),
the leader publishes a `ScalingHeld` event and writes an
[audit record](/docs/operations/audit-log#records-of-the-autoscaler). It does both again
once an hour while the hold lasts, and when it ends. **At most 100 policies are named
within an hour:** first those that were not told yet, then those told longest ago. When
there are more, one audit record an hour gives the number of the held policies. A new
leader tells a hold again, and a hold that ended around the change of the leader has no
end record.

The metrics have the reason too: the counter
[`norca.autoscaler.evaluate.held`](/docs/features/autoscaler/reference/telemetry#policy-metrics)
and the series
[`norca.scaling.held`](/docs/configuration/metrics_store#application-values-and-scaling-series).

### Values reported for a custom object

A policy that scales a
[custom object](/docs/features/autoscaler/reference/plugins/target/nomad#custom-object-target)
can read what the operator knows **about the object itself**, such as the
replication lag of one database. The target of the report is an `Object` and not
a job and a group, in the form `"<group>/<Kind>/<name>"`:

```json
{
  "Namespace": "prod",
  "Target": { "Object": "db.example.com/PostgresCluster/billing" },
  "Values": { "replication_lag_seconds": 3.5 }
}
```

- **The token** needs `submit-metrics` in the namespace, **and `read` on the
  kind of the object** (in the namespace `*` for a cluster-scoped kind). A
  report is refused with `403` before the servers look for the object, so a token
  that cannot read the kind learns nothing about which objects exist.
- **The object must exist:** a missing kind or object is `404`. A target with a
  `Job` or a `Group` next to the `Object` is `400`, like an object of more than
  446 characters or one that is not of the form above, and so is the kind of a
  release (a release and its revisions are written by the release API alone).
- **Names, limits and time to live are those of a task group:** 16 names per
  object, one report per second per object, and the same time to live.
- **In the policy of the object,** `reported.<name>` is **the value reported
  for the object** and `group.reported.<name>` the value reported for the task
  group of the policy. **Neither falls back to the other:** an operator that
  stopped reporting for the object shows as no data, even when the group still
  has a value.

```hcl
scaling {
  min = 1
  max = 7

  policy {
    target "custom-object" {
      kind = "db.example.com/PostgresCluster"
      name = "billing"
    }

    check "lag" {
      metric = "reported.replication_lag_seconds"
      strategy "target-value" {
        target = 5
      }
    }
  }
}
```

The servers store the values as the series
`norca.object.reported.<name>`, with the labels `ns`, `kind` and `name` (the
label `ns` is empty for an object of a cluster-scoped kind). Their
[history](/docs/api/metrics-store#read-history) needs `read` on the kind, like
the report. A new leader takes the values back from the store, so a leader
change does not leave the policy without data.

### Regions

**Regions are independent.** A job belongs to one region, and the `min` and
`max` of its policy are the bounds of that region; no check reads another
region. A backlog that several regions share is handled by the operator, which
**runs in every region and reports to its own region only that region's share**:

- The Go SDK has the helper for it,
  [`ReportMetricsShare`](/docs/features/operator-framework/controllers#a-backlog-shared-by-regions),
  with the weights of the regions as the operator's own configuration. **Every
  region scales within its own bounds** on its own share.
- **There is no takeover of a silent region.** When the operator of a region
  stops reporting, that region has no data: its checks fail with no data, the
  `ScalingCheckNoData` event is raised, and **the count is held** (see
  [no data](#no-data-and-the-count-held)). The other regions do not take over its
  share, since that would need reads across regions.
- There are no jobs that span regions.

### What the servers keep

The servers keep the values of the groups and the objects a policy scales and
drop the others (`norca.server.bus.telemetry.unscaled_values`; the report itself
is accepted, so a reporter may start before its policy). A group or an object
keeps 16 reported names; **at the limit the name whose last value is the oldest
is freed for the new one, if that value is older than the newest window**, for an
object as for a group. A name that cannot be admitted is dropped and counted in
`norca.autoscaler.usage.dropped_reported_names`. The values of a group are
stored as the series `norca.group.reported.<name>` and those of an object as
`norca.object.reported.<name>`, each with an average and a maximum, counting 2
towards `max_series` for each name.

**The limits of reporting are per server:** one report per target per second, and
50 reports per second per identity with a burst of 100. They and the status codes
are in the [API](/docs/api/reported-metrics#limits).

## Other namespaces and the rights they need

A policy may read, and scale, something outside the namespace of its job. **Each
way of doing so needs a right in that other namespace when the job is
registered**, so that a token with `submit-job` in one namespace cannot read or
steer another one through a policy:

- **A check that reads another namespace** needs `read-job` there. It is every
  check whose query ends in the suffix `/<group>/<job>@<namespace>`, in every
  form: the CPU and memory metrics, `app.<name>`, `reported.<name>` and their
  `group.*` forms, and a query of any source. `@*` needs `read-job` by the rules
  of `namespace "*"`.
- **A `target` block of the policy document that names another namespace's
  group** needs `read-job` and `scale-job` there (`submit-job` also counts, as
  for [`norca job scale`](/docs/commands/job/scale)). The block can make an
  engine read and scale that group.
- **A [custom object target](/docs/features/autoscaler/reference/plugins/target/nomad#custom-object-target)
  in another namespace** needs `read-job` there and the scale operation of the
  object (the `write` capability on its kind). **A cluster-scoped kind** needs
  both in `namespace "*"`, whatever namespace the block names. **A target of a
  kind that is not registered is refused** (`400`): register the kind first. A
  [backup restore](/docs/commands/operator/backup/restore) or a release that
  applies a job with such a target needs the kind first as well.
- **The target of a group's policy is the job's own namespace, job and group.**
  The server sets it, whatever a request says, so a client cannot point a group
  policy at the group of another job.

The rights are checked at `Job.Register` and in the same way at the plan (a
plan that only asks for the diff reads and writes nothing, and needs `read-job`
only), at the validation (which reports the refusal as an error of the job) and
at the revert of a job. A refusal is `403`, and **it is the same whether or not the
group, job or object exists** in the other namespace, so it tells nothing about
what is there. Nothing is checked without ACLs or for a management token, and a
job that a dispatch or the periodic launcher derives from a stored job is not
checked again (its parent was). Disabled policies and policies of the external
engine are checked too.

> [!NOTE]
> Known limits of these rights:
>
> - **A right revoked after the registration takes effect at the next
>   registration of the job.** The policy keeps reading what it was allowed to
>   read until then.
> - **When several checks name other namespaces, the error names one of them.**
> - **A query of a source other than `nomad-apm` that ends like a suffix is read
>   as naming that namespace.** A Prometheus query that ends in
>   `/<a>/<b>@<c>` needs `read-job` in `c`; rewrite the query when that is not
>   meant.

### The automatic revert follows the same rights

[`auto_revert`](/docs/job-specification/update#auto_revert) registers the latest
stable version of the job again, without a token. Such a version may have
policies that read another namespace, and the token that steered the revert did
not need rights there. **A token that can steer an automatic revert therefore
needs the scaling rights of the version the revert would go to**, as listed
above, or must be a management token. Otherwise the request is refused with
`403` and the text `the automatic revert of job "<id>" would register version
<n> again`. These requests are checked:

- **`Job.Register` of a version that arms `auto_revert`** (in the `update` block
  of a group or of the job), and `Job.Revert`;
- **`Job.Scale` that starts a deployment of a version with `auto_revert`**: a
  scale up of a group that runs no allocation of that version, for example from
  count 0;
- **`Job.Stable`**, when the current version of the job has `auto_revert` or an
  active deployment of the job has it;
- **`Deployment.Fail`, and `Deployment.SetAllocHealth` that marks an allocation
  unhealthy**, when the deployment or the current version has `auto_revert`;
- **`Deployment.SetAllocHealth` that marks healthy allocations only, and
  `Deployment.Promote`**, which can make the deployment succeed and so mark its
  version stable, which moves the version a revert goes to.

A request that would revert to a version with the spec of the current one is not
refused: such a revert registers nothing. **The scaling of the built-in
autoscaler is not affected**: it scales for policies that were checked when
their version was registered. The
[bound policies](/docs/concepts/workload-identity#changing-a-job-with-associated-policies)
of the job are checked by the same requests, as before.

> [!NOTE]
> Known limits of the revert rights:
>
> - **Two steering requests sent at the same time are each checked on their
>   own.** A token that already holds `submit-job` may get both through.
> - **A deployment approved with `norca deployment run`, and a scale of a group
>   to 0 followed by the scale up of the autoscaler, are not checked.** The
>   revert target was checked when its version was registered.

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
| `eval_workers` | int | `10` | Policy evaluations that may run in parallel, for each set of external sources and strategies. |
| `rate_limit`, `rate_limit_burst` | float, int | `10`, `50` | Token bucket on scaling actions (per second, burst). |
| `metrics_window`, `client_metrics_interval` | duration | `"5m"`, `"10s"` | Usage window kept by the leader and the client aggregation interval. |
| `plugin_dir` | string | `""` | Directory of external APM and strategy plugin binaries. |
| `apm "<name>"`, `strategy "<name>"` | block | none | Named APM and strategy instances. `namespaces` of an `apm` block says [which namespaces may use it](/docs/configuration/autoscaler#apm-block). |

Job specification, `group -> scaling` (full reference:
[`scaling` block](/docs/job-specification/scaling) and
[scaling policies](/docs/features/autoscaler/reference/policy)):

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `engine` | string | server `default_engine` | `builtin` or `external`. |
| `min`, `max`, `enabled` | int, int, bool | count, required, `true` | Bounds of the group count and the switch of the policy. |
| `policy.evaluation_interval`, `policy.cooldown` | duration | server defaults | Timing of the evaluation. |
| `policy.cooldown_on_scale_up` | duration | `"2m"`, at most `cooldown` | The wait after a scale up for the next one. A scale down waits for the whole `cooldown`. |
| `policy.on_check_error` | string | `"ignore"` | `fail` or `ignore` errors of checks. |
| `policy.scale_during_deployment` | string | `"up_only"` for the built-in engine | `never` or `up_only`. |
| `policy.check "<name>"` | block | none | Metric (`metric`, or `source` and `query`) and strategy of a check. Without a check the policy only bounds the count. |

The values a group exposes are declared in its
[`metrics` block](/docs/job-specification/metrics); a client reads them unless
[`usage { app_metrics = false }`](/docs/configuration/client) turns it off.
The values an operator reports are read as `reported.<name>`; the longest time
they stay current is the server setting `reported_ttl_max` (`"5m"`), see
[values reported by an operator](#values-reported-by-an-operator).

## CLI and API

| Task | CLI | HTTP API |
| --- | --- | --- |
| List policies | [`norca scaling policy list`](/docs/commands/scaling/policy-list) | [`GET /v1/scaling/policies`](/docs/api/scaling-policies#list-scaling-policies) (Norca adds `engine=builtin\|external`) |
| Read a policy | [`norca scaling policy info`](/docs/commands/scaling/policy-info) | [`GET /v1/scaling/policy/:id`](/docs/api/scaling-policies#read-scaling-policy) |
| Why a policy did or did not scale | `norca scaling policy info` (Last Evaluation) | [`GET /v1/scaling/policy/:id/status`](/docs/api/scaling-policies#read-the-status-of-a-scaling-policy) |
| Scaling history of a job | [`norca job scaling-events`](/docs/commands/job/scaling-events) | `GET /v1/job/:job_id/scale` |
| Scale manually | [`norca job scale`](/docs/commands/job/scale) | `POST /v1/job/:job_id/scale` |
| Follow decisions | | [`GET /v1/event/stream?topic=Scaling`](/docs/api/events#norca-extensions) |
| Report a value for a task group or a custom object | | [`PUT /v1/metrics/report`](/docs/api/reported-metrics) |

Telemetry of the autoscaler is described in
[autoscaler telemetry](/docs/features/autoscaler/reference/telemetry).

## Limits and status

- Available: the leader subsystem, the five built-in strategies, the built-in
  `nomad` metrics pushed by clients, the Prometheus APM, external APM and
  strategy plugins, typed and validated policies, deployment and quota
  awareness, the `Scaling` event topic, scaling of
  [custom objects](/docs/features/autoscaler/reference/plugins/target/nomad#custom-object-target)
  through their scale subresource.
- Only horizontal scaling of task groups (`type = "horizontal"`). Task level
  (vertical) policies are stored but not evaluated, and a task policy with
  `engine = "builtin"` is rejected.
- A policy with checks cannot scale a job of type `sysbatch`, which runs once on each
  node: it is refused, and `min` and `max` alone are accepted. A policy that scales a
  custom object is accepted too. A policy that is stored already goes on until the next
  submission of its job.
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
  built-in metrics do not wait one `metrics_window` after a leader change, unless
  the store has a gap in that window.
- **One count and one average cover all datacenters of a group.** Where the
  datacenters must scale apart, use one group per datacenter, each with its own
  policy.
- Available: [application values](#application-values) read from the tasks by
  the clients, with the `group.*` names and the scaling series of the metrics
  store.
- Available: [values reported by an operator](#values-reported-by-an-operator)
  for task groups and
  [custom objects](#values-reported-for-a-custom-object), with the
  `ScalingCheckNoData` event, and the
  [`backlog` strategy](#a-shared-backlog-backlog-and-target-value) for shared
  backlogs.
- [Regions](#regions) scale on their own: no check reads another region and a
  silent region is not taken over.
- The application values are read from an HTTP endpoint of the allocation; a
  file the task writes, and the statistics of an Envoy sidecar, are not read.
- The `external` engine keeps the Nomad v1.6.5 behavior: an external autoscaler
  agent can list only its own policies with `GET /v1/scaling/policies?engine=external`.

## Design

[Horizontal autoscaling on application metrics](/docs/design/application-autoscaling-plan):
the decision model (what was asked for, what runs, what was measured), the
holds, how the task group scaler and the node scaler depend on each other, and
the application metrics (task metrics and operator-reported metrics for task
groups and custom objects, the `backlog` strategy and the regions).

[Development plan: built-in autoscaler](/docs/design/development-plan#target-architecture),
with the [jobspec and data model](/docs/design/development-plan#jobspec-and-data-model),
[metrics](/docs/design/development-plan#metrics),
[coordination](/docs/design/development-plan#coordination-with-other-subsystems)
and [migration](/docs/design/development-plan#compatibility-and-migration)
sections.
