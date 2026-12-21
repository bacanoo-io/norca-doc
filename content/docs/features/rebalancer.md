---
title: "Rebalancer"
linkTitle: "Rebalancer"
weight: 53
description: "A subsystem of the leader that drains an underused node of a fragmented node pool so that its allocations move to other nodes and the free capacity gathers on fewer nodes. Off by default; a job opts in per task group."
---

## What and why

Over time the allocations of a node pool spread thin: every node keeps a small
part of its capacity free, but no node has room for a large allocation. The pool
is **fragmented**, although the sum of its free capacity would be enough. Nothing
moves a running allocation on its own, so the free capacity stays scattered until
an operator drains nodes by hand.

The **rebalancer** is a subsystem of the leader server that does this carefully.
At every interval it measures the fragmentation of each node pool in each
datacenter. When a pool is over the threshold, it picks the least used node
whose allocations all fit on the other nodes, and drains it with the ordinary
node drain. The drain moves the allocations under their `migrate` strategy and
the [disruption budget](/docs/features/disruption-budget); the replacements go
to the nodes that already hold most of the work, and the drained node is left
empty. An empty node is then free for a large allocation, or, with
`after_drain = "ineligible"`, it takes no new work and stays empty for an
operator to remove.

**The rebalancer is off by default, and a job takes part only when it opts in.**
Its [status](#status) shows what it measured and decided in its last pass, and
an operator can [move the work off one node by hand](#moving-a-node-by-hand)
with the same checks and the same drain, also while the rebalancer is off. Each
decision is published on the [`Rebalance` event topic](#events), and the
[metrics](#metrics) count the drains. Moving a single allocation by hand comes in
a later release.

## The modes

| Setting | What the rebalancer does |
| --- | --- |
| `enabled = false` (default) | Plans and starts nothing. It still supervises and restores the drains it started, by a pass before it was turned off or by a [manual move](#moving-a-node-by-hand), until none is left; then it does not run, reads nothing and publishes nothing. |
| `enabled = true` | Measures the pools every `interval`, plans, starts, supervises and restores drains, and publishes events and metrics. |
| `enabled = true`, `dry_run = true` | Measures, plans and decides as above, logs every decision and publishes the events with `DryRun` set, but **writes nothing at all**: no drain is started, canceled or restored. |

The settings are on the [`rebalancer` block](/docs/configuration/rebalancer) of
the server configuration. Start with `dry_run = true` and read the events before
you let it drain.

## Opting in

The rebalancer only moves allocations of **service jobs whose task group opts
in** with [`migrate { rebalance = true }`](/docs/job-specification/migrate#rebalance).
The setting is `false` by default and can be given on the job or on the group.

A node is a **candidate** for a drain only when every allocation on it that the
rebalancer would move belongs to such a group. One allocation of a job that has
not opted in keeps the node out. [`rebalance_scope`](/docs/job-specification/migrate#rebalance_scope)
narrows where the replacements of a group may go.

## The guards

The rebalancer drains a node only when none of these stops it. Each of them
shows up as a reason in a `RebalanceSkipped` event.

- **Protection.** A node whose [meta](/docs/configuration/client#meta) has
  `norca.rebalance.protect = "true"` is never drained by the rebalancer.
  **Protecting a node while a rebalance drain of it runs cancels that drain at
  the next pass**: the node becomes eligible again, and `RebalanceCanceled` comes
  with the reason `node protected: norca.rebalance.protect = "true"` (kind
  `protected`). Only the meta at the pass counts: protection removed again before
  the pass cancels nothing. A drain an operator took over is never canceled by
  the rebalancer.
- **Cooldown.** After a drain of the rebalancer **or of an operator**, a node is
  left alone for [`node_cooldown`](/docs/configuration/rebalancer#node_cooldown)
  (6 hours by default), counted from the start of that drain. An operator is any
  caller but the node itself: a token, the node scaler, a workload identity, or
  no identity with ACLs off. A rebalance drain that an operator
  [took over](#taking-over-a-drain) keeps its start and counts; a later drain of
  an operator starts a new cooldown. The cooldown runs while the drain runs too,
  and a canceled drain counts like a completed one. The rebalancer reads only the
  last drain of the node, `LastDrain`.
- **The node's own shutdown drain does not count.** A client with
  [`drain_on_shutdown`](/docs/configuration/client#drain_on_shutdown-block)
  drains itself with its own secret, and the servers mark that drain with the
  accessor `node:<node ID>`, with ACLs on and off; no caller can set the mark.
  Such a drain neither starts nor ends a cooldown: when it follows a counted
  drain, the cooldown still runs from the start of that drain, which the node's
  drain carries as `LastDrain.CountedStartedAt` (`Counted Start` in
  [`norca node status -verbose`](/docs/commands/node/status)). The mark is given
  only when the node is not draining, or when its current drain is already its
  own: a shutdown while another drain runs does not make that drain the node's
  own, and it keeps counting from its start. Anyone else who updates the node's
  own drain takes it over, and from then on it counts as a drain of an operator.
- **Budgets.** The drain moves the allocations under the `migrate` block and the
  disruption budget of their groups, as every drain does. A node does not become
  a candidate when its utilization is over
  [`max_candidate_utilization`](/docs/configuration/rebalancer#max_candidate_utilization),
  when an allocation would fill another node over
  [`max_target_utilization`](/docs/configuration/rebalancer#max_target_utilization),
  or when the drain would not lower the fragmentation by at least
  [`min_improvement`](/docs/configuration/rebalancer#min_improvement).
  [`max_concurrent_drains`](/docs/configuration/rebalancer#max_concurrent_drains)
  limits the drains of the region, whoever started them: a drain of an operator
  counts.
- **Never forced.** The drain it starts has no deadline (`Deadline = 0`) and
  leaves the system jobs on the node (`IgnoreSystemJobs`). It is never a forced
  drain. Instead the rebalancer cancels a drain that runs longer than
  [`drain_timeout`](/docs/configuration/rebalancer#drain_timeout).
- **Pins.** An allocation that is tied to its node keeps the node out: a group
  with static ports, devices, host volumes, or a sticky ephemeral disk that does
  not migrate; a CSI volume with single-node access or with topology; a
  `distinct_hosts` or `distinct_property` constraint; a required
  [`separate`](/docs/job-specification/separate) or
  [`colocate`](/docs/job-specification/colocate) rule; an allocation whose client
  status is `unknown`. So does a running sysbatch allocation, and a job with an
  active deployment. The event gives the node and the reason.
- **Not a pool it may touch.** A pool is skipped when it is not in
  [`node_pools`](/docs/configuration/rebalancer#node_pools) (if the list is not
  empty), when it has fewer schedulable nodes than
  [`min_pool_nodes`](/docs/configuration/rebalancer#min_pool_nodes), when it uses
  the `spread` scheduler algorithm, or when a node of the unit is already
  draining.
- **Node groups are skipped.** A pool and datacenter that an enabled
  [node group](/docs/features/node-scaling/nodegroup) covers is left to node
  scaling. The rebalancer does not touch it.
- **Concurrency.** A rebalance drain starts only while fewer than
  `max_concurrent_drains` nodes of the region drain, and a plan over the limit is
  a skip, not an error.

Every skip has a **kind** besides its reason, such as `utilization` or
`cooldown` (see [the kinds](#reason-kinds)). The reason carries the numbers of
the pass, a utilization or a fragmentation, and changes with them; the kind does
not. A skip is published when it is new: when the pass before had no skip of
the same kind for the same pool, datacenter and node. So a skip whose numbers
change at every pass is published once. It is published again **when its kind
changes**, after a reload that changes the configuration, and after a new
leader takes over. The [status](#status) always holds the reason of the last
pass.
Events are not replayed after a leader change, so a subscriber reconnects to the
new leader and misses what the old one published.

The servers check every write of the rebalancer against the node as it is when
the write applies. A node that started draining, became ineligible or was
protected between the measurement and the start, a drain that completed or was
taken over before its cancel, and a node whose eligibility an operator changed
before its restore are skips as well, with the reason, and **never an error**:
the rebalancer writes nothing for them.

## The life of one rebalance

One pass of the rebalancer runs on the leader at every `interval` (the first
one an interval after it starts), in this order.

1. **Supervise.** For every running rebalance drain, of a pass or of a manual
   move: if the node is protected, if
   [`cancel_on_blocked_evals`](/docs/configuration/rebalancer#cancel_on_blocked_evals)
   is on and there is a blocked evaluation, created after the drain started, of
   a job other than a system or sysbatch job that has an allocation on the node,
   or if the drain runs past `drain_timeout`, the rebalancer cancels it (the node
   becomes eligible again) and publishes `RebalanceCanceled` with the reason of
   the first of the three that applies, in this order. An allocation counts
   while it is not terminal, or when it stopped after the drain started; one
   that left the node before the drain does not.
2. **Restore.** For a node whose rebalance drain completed and that is
   ineligible, with `after_drain = "eligible"`, the rebalancer makes the node
   eligible again and publishes `RebalanceRestored`. See
   [restoring eligibility](#restoring-eligibility).
3. **Measure and plan.** For every node pool and datacenter it computes the
   fragmentation of the free CPU and the free memory of the schedulable nodes,
   per dimension: the share of the free capacity that is not on the node with the
   most. 0 means all the free capacity is on one node. The larger of the two is
   the number of the gauge. A unit under
   [`fragmentation_threshold`](/docs/configuration/rebalancer#fragmentation_threshold)
   is skipped. In the others, the candidates are tried from the least used one:
   the planner places each allocation of the node on the node that is left with
   the least memory, then the least CPU, and accepts the first drain that
   passes the checks of the guards. It publishes `RebalancePlanned`.
4. **Start.** The best plans, those with the largest improvement first, start
   while `max_concurrent_drains` allows. The rebalancer starts the drain with
   the identity `rebalancer` and publishes `RebalanceStarted`.

With `enabled = false` a pass does only the first two steps: it supervises and
restores, and measures, plans and starts nothing.

The drain it starts carries meta that stays on the node as the last drain:

| Meta key | Value |
| --- | --- |
| `norca.rebalance` | `true`: the drain belongs to the rebalancer |
| `norca.rebalance.reason` | The pool, the datacenter, the fragmentation before and after, the utilization and the number of allocations |
| `norca.rebalance.fragmentation` | For example `0.652->0.531` |
| `norca.rebalance.scope` | `datacenter` or `region` |
| `norca.rebalance.cancel_reason` | Set when the rebalancer cancels the drain: why |
| `norca.rebalance.requested_by` | Set on the drain of a [manual move](#moving-a-node-by-hand): who asked for it, the accessor ID of the token, `alloc:<allocation ID>` for a workload identity, or `anonymous` without an identity |

The drain itself is the ordinary one, so the `Node` events of the drain are
published as for a drain of an operator.

### The identity

The rebalancer acts as the built-in identity `rebalancer`, which exists only on
the current leader and holds a single permission, `node { policy = "write" }`.
It cannot write an allocation, a job or anything else. The drain is recorded
with this identity as its author, so the rebalancer finds its own drains by it.
The `rebalancer` identity is reserved: a node cannot register with it as its ID.

### Taking over a drain

An operator who changes a drain the rebalancer started, with
[`norca node drain`](/docs/commands/node/drain), **takes that drain over**. From
then on it is the operator's: the drain carries the operator's accessor and
loses its `norca.rebalance.*` meta, and the rebalancer no longer supervises,
cancels or restores it. It keeps its start, so the node's
[cooldown](#the-guards) still runs from it. This holds for the drain of a manual
move too.

### Restoring eligibility

A completed drain leaves the node ineligible. With `after_drain = "eligible"`
(the default) the rebalancer makes the node eligible again, so that it can take
work, but only when it can be sure that no one else changed the node meanwhile:

- the node events must still reach back to the start of the drain: they hold the
  start of the drain and its completion, and
- **an operator's change of the eligibility since the drain started always
  wins**: with one in the events the node is not restored. The servers check
  this again when the restore is written, so a change that the operator makes
  while the pass runs wins as well.

Otherwise the node stays ineligible. The `RebalanceSkipped` event of the node and
the reason in it say why. With `after_drain = "ineligible"` the node stays
ineligible, and an operator makes it eligible.

## The datacenter scope and the placement hint

With the default `scope = "datacenter"` the rebalancer plans inside one
datacenter at a time: it moves work to the nodes of the same datacenter, so the
free capacity gathers where it was. With `scope = "region"` it plans over the
nodes of all the datacenters of the region that the jobs allow. A group can
narrow this with `rebalance_scope = "datacenter"`.

To make the scheduler keep its word, the drain carries a **placement hint**:

- **Who sets it.** The node drainer writes the hint, only for a drain that the
  rebalancer started, only when the scope applies to the allocation (the scope of
  the rebalancer is the datacenter, or the group narrows it). It sets
  `DesiredTransition.MigrateDatacenter` to the datacenter of the drained node,
  next to `Migrate`. **A drain of an operator never gets a hint.** The
  rebalancer itself writes no allocation.
- **What it does.** The scheduler places the replacement of that allocation only
  on a node of that datacenter. A node of another datacenter that would do is
  filtered out, and the placement failure says `migrate hint: datacenter <name>`.
- **When it is blocked.** If no node of the datacenter can take the replacement,
  the allocation stays stopped, as in any drain; there is no fallback to another
  datacenter. With `cancel_on_blocked_evals` on, the rebalancer cancels the
  drain at the next pass after the evaluation is blocked, so other migrations
  of the drain may stop before the cancel. The placement that the blocked
  evaluation makes later is the scheduler's own and **is not bound by the hint**.

## What the rebalancer takes into account

One pass, and what each step reads:

```mermaid
flowchart TD
  PASS(["Every interval, on the leader"]) --> SUP["Supervise the running rebalance drains<br/>reads: the node meta (protection), the blocked<br/>evaluations of the jobs on the node, drain_timeout"]
  SUP -->|"protected, a blocked evaluation<br/>or past drain_timeout"| CANCEL(["RebalanceCanceled:<br/>the drain is canceled"])
  SUP --> RESTORE["Restore the completed drains<br/>reads: after_drain, the node events<br/>since the drain started (the restore check)"]
  RESTORE -->|"the check passes"| RESTORED(["RebalanceRestored:<br/>the node is eligible again"])
  RESTORE --> ON{"enabled?"}
  ON -->|"no: supervising only"| DONE(["End of the pass"])
  ON -->|"yes"| UNIT["Units: pool x datacenter, or the pool<br/>with scope = region<br/>reads: the nodes, scope"]
  UNIT --> USKIP{"Unit skipped?<br/>reads: node_pools, min_pool_nodes,<br/>the scheduler algorithm of the pool,<br/>node groups, draining nodes of the unit"}
  USKIP -->|"yes"| SKIP["RebalanceSkipped<br/>with the kind and the reason"]
  USKIP -->|"no"| THRESHOLD{"Fragmentation at or above<br/>fragmentation_threshold?<br/>reads: the free CPU and memory"}
  THRESHOLD -->|"no"| SKIP
  THRESHOLD -->|"yes"| CAND{"Candidate? the least used first<br/>reads: protection, the cooldown, deployments,<br/>sysbatch, pins, the opt-in,<br/>max_candidate_utilization"}
  CAND -->|"no"| SKIP
  CAND -->|"yes"| SIM["Simulate the drain by CPU and memory<br/>reads: max_target_utilization, the datacenters<br/>of the jobs, rebalance_scope"]
  SIM -->|"an allocation fits nowhere:<br/>the next candidate"| SKIP
  SIM --> ACCEPT{"Accepted?<br/>reads: min_improvement,<br/>no dimension grows"}
  ACCEPT -->|"no: the next candidate"| SKIP
  ACCEPT -->|"yes"| PLANNED["RebalancePlanned"]
  PLANNED --> SLOT{"Plans best first:<br/>a free slot?<br/>reads: max_concurrent_drains,<br/>every draining node of the region"}
  SLOT -->|"no"| SKIP
  SLOT -->|"yes, not in dry_run"| DRAIN(["RebalanceStarted: a drain as rebalancer,<br/>no deadline, the system jobs stay"])
  DRAIN --> SCHED["The drainer and the scheduler<br/>reads: migrate, the disruption budget,<br/>the datacenter hint, constraints,<br/>affinities, spread, quotas"]
```

**Checked by the rebalancer.** A [manual move](#moving-a-node-by-hand) skips the
checks marked *(not for a move)*, because the operator named the node.

- The node pools: a pool not in `node_pools` (when the list is not empty) is
  skipped *(not for a move)*.
- `min_pool_nodes`: a pool with fewer schedulable nodes in the unit is skipped
  *(not for a move)*.
- A pool on the `spread` scheduler algorithm is skipped *(not for a move)*.
- A pool and datacenter covered by an enabled node group of the
  [node scaler](/docs/features/node-scaling) is skipped *(not for a move)*.
- `max_concurrent_drains` counts every draining node of the region, whoever
  drains it: an operator, the node scaler, a client's `drain_on_shutdown`.
- No drain starts in a unit where another node already drains.
- `fragmentation_threshold`: a unit below it is skipped *(not for a move)*.
- The candidate is schedulable: ready, eligible and not draining.
- Protection: `norca.rebalance.protect = "true"` in the node meta.
- The cooldown after a drain of the rebalancer or an operator *(not for a
  move)*.
- The utilization caps: `max_candidate_utilization` of the candidate *(not for a
  move)*, and `max_target_utilization` of every node that takes an allocation.
- The pins: static ports, devices, host volumes, a sticky `ephemeral_disk`
  without `migrate`, CSI volumes with single-node access or with topology,
  `distinct_hosts` and `distinct_property`, a required `separate` or `colocate`
  rule, and an allocation whose client status is `unknown`.
- The opt-in, `migrate { rebalance = true }`, in the version of the job the
  allocation runs and in its current version.
- Active or waiting deployments: the latest deployment of a job on the node is
  pending, initializing, running or paused.
- A sysbatch allocation on the node.
- With the region scope, the `datacenters` of the job: an allocation moves only
  to a datacenter its job allows, and only within the node's datacenter when the
  group sets `rebalance_scope = "datacenter"`.
- The acceptance: the drain lowers the fragmentation by at least
  `min_improvement` (not with `after_drain = "ineligible"`), and the
  fragmentation of no dimension grows *(not for a move)*.
- While a drain runs: protection, the blocked evaluation and `drain_timeout`.
- After the drain: the restore check, before the node is made eligible again.

**Applied by the drain and the scheduler, not by the rebalancer.** The drain is
the ordinary node drain, and the scheduler places the replacements:

- the `migrate` block of the group: `max_parallel`, and the health checks the
  replacements must pass;
- the [disruption budget](/docs/features/disruption-budget) of the group;
- the [approval gate](/docs/job-specification/gate): a replacement placed while a
  new version of the job waits for approval keeps the version of the allocation
  it replaces;
- [quotas](/docs/features/quotas);
- the real placement, with the constraints, the affinities, the spread and their
  weights.

The datacenter hint is the only placement constraint a rebalance drain adds; the
drainer sets it from the scope of the drain or the group's `rebalance_scope`
([above](#the-datacenter-scope-and-the-placement-hint)).

**Not weighed.**

- **The affinity and spread weights, and the scoring of the scheduler.** The
  simulation fits CPU and memory only, so a replacement can land on another node
  than the simulation assumed, and a drain can undo the placement that a weighted
  affinity or spread chose. A later release plans to weigh the scoring.
- Priorities and preemption.
- The [job autoscaler](/docs/features/autoscaler).
- Other jobs' blocked evaluations. With `cancel_on_blocked_evals`, a drain is
  canceled when a job (not a system or sysbatch job) with an allocation on the
  node that concerns the drain gets a blocked evaluation created after the drain
  started, for example a scale up of a moved job that no longer fits. A blocked
  evaluation of any other job does not cancel it.

## Status

The leader keeps the status of the rebalancer: its mode, its **live**
configuration and its last pass.
[`norca operator rebalancer status`](/docs/commands/operator/rebalancer/status)
shows it, and [`GET /v1/operator/rebalancer`](/docs/api/operator/rebalancer)
returns it; both need `operator:read`. The
[web UI](/docs/features/web-ui) shows it as a card on the Servers page.

| Mode | When |
| --- | --- |
| `off` | `enabled = false`, and nothing runs. |
| `supervising` | `enabled = false`, and the loop runs only to supervise and restore drains of the rebalancer. It stops by itself when none is left. |
| `dry_run` | `enabled = true`, `dry_run = true`. |
| `active` | `enabled = true`, `dry_run = false`. |

The last pass holds what that pass saw: when it ran, how long it took and its
error; the fragmentation of each node pool in each datacenter; the plans; the
running rebalance drains with `RequestedBy` for those of manual moves; the nodes
in their cooldown, with the accessor of their last drain and whether the
rebalancer backed off from its own drain; and the skips, with their kind and
reason (up to 1000). The configuration is the one in effect now, so after a
reload it can differ from the settings of the last pass, whose `DryRun`,
`Supervising` and `Scope` are kept with it.

**The status does not block**: a request ignores the index of a blocking query,
so a client polls it. The status lives in the memory of the leader, and after a
change of leader it shows the passes of the new one.

## Moving a node by hand

[`norca operator rebalancer move -node <id>`](/docs/commands/operator/rebalancer/move)
(or [`PUT /v1/operator/rebalancer/move`](/docs/api/operator/rebalancer#move-a-node))
asks the leader's rebalancer to move the work off one node. It needs
`node:write`, and no setting: it works with `enabled = false`.

1. **The check.** The rebalancer checks the node as a pass checks a candidate,
   and the concurrency of the drains, and simulates where the allocations go.
   It skips the checks that pick a node for a pass: the cooldown, the threshold,
   `max_candidate_utilization`, the acceptance and the skips of a whole unit
   ([the list](#what-the-rebalancer-takes-into-account)). `-scope` sets the
   scope for this move. Under `dry_run = true` a move is refused unless it is a
   dry run. A move never runs during a pass.
2. **The answer.** A refusal comes back with its kind and its reason, a dry run
   with the plan; neither writes anything. Otherwise the rebalancer starts the
   drain with its identity `rebalancer` and the meta of a pass, plus
   `norca.rebalance.requested_by`, and the command returns.
3. **Supervision.** From then on the drain is the rebalancer's, as a drain of
   its loop: it is canceled when the node gets protected, on a blocked
   evaluation or after `drain_timeout`, and the node is restored after the drain.
   **With `enabled = false` the rebalancer runs in the `supervising` mode** while
   such a drain exists: each pass supervises and restores only, and plans,
   measures and starts nothing. The loop stops by itself when no drain of the
   rebalancer is left, neither running nor waiting for its restore; under
   `dry_run = true` a restore never happens, so a drain that waits for one keeps
   no loop running. A new leader looks for such drains once, so a drain survives
   a change of leader; so does a reload into `enabled = false`, which also covers
   drains a pass started before the reload.
4. **The record.** Each request publishes events on the `Rebalance` topic with
   `RequestedBy`: a refusal a `RebalanceSkipped`, a dry run a `RebalancePlanned`
   with `DryRun`, a start a `RebalancePlanned` and a `RebalanceStarted`. They are
   never held back as repeated. The audit log has `Operator.RebalancerMove` with
   the caller, and the drain as the `Node.UpdateDrain` of `rebalancer`. A request
   that fails with an error (a bad request, an unknown node, not the leader)
   publishes nothing and is only audited.

A move whose write times out has an unknown outcome: the command fails, and
the drain may still start. The rebalancer then keeps supervising, also with
`enabled = false`, until it has read the state after the write could have
applied. A retry by hand while that drain runs is refused with `node_draining`;
check the status or `norca node status` first.

## Events

Every decision is published on the `Rebalance` [event
topic](/docs/api/events#additional-topics). The events are not written to Raft:
the leader that runs the rebalancer publishes them, so a subscription served by a
follower sees none of them. Subscribing needs `node:read`, as for the `Node` topic.

| Type | When |
| --- | --- |
| `RebalancePlanned` | The planner chose a drain, or a manual move was planned (a dry run, or before its start). |
| `RebalanceSkipped` | A pool or a node was left alone, or a manual move was refused; the `Reason` says why and `ReasonKind` gives its kind. A skip of a pass is published when a skip of a new kind appears for a pool, datacenter and node. |
| `RebalanceStarted` | A rebalance drain was started, by a pass or a manual move. Not in `dry_run`. |
| `RebalanceCanceled` | A rebalance drain was canceled; the `Reason` is the protection of the node (`node protected: norca.rebalance.protect = "true"`), a blocked evaluation of a job (`blocked evaluation of job <namespace>/<job>`) or `drain_timeout <duration> exceeded`, with the kinds `protected`, `blocked_evaluation` and `drain_timeout`. Not in `dry_run`. |
| `RebalanceRestored` | A node was made eligible after its completed rebalance drain. Not in `dry_run`. |

The payload is a `RebalanceEvent`; see the
[event types](/docs/api/events#additional-event-types) for its fields. With
`dry_run` every decision event has `DryRun` set, and the rebalancer writes
nothing. A cancel or a restore that would have happened shows up as a
`RebalanceSkipped` event with the reason `not canceled in dry_run: <reason>` or
`not restored in dry_run`.

The events of a [manual move](#moving-a-node-by-hand) carry `RequestedBy`, who
asked for it, and are never held back as repeated: each refusal, dry run or
start publishes its events. A request that fails with an error publishes none.
The events of the loop have an empty `RequestedBy`, also when they cancel or
restore the drain of a manual move.

### Reason kinds

`ReasonKind` is set on `RebalanceSkipped` and `RebalanceCanceled`, and on the
skips of the [status](#status). It is the stable part of the reason: write
alerts and filters against it, not against the text.

| Kind | Reason |
| --- | --- |
| `node_pools` | The pool is not in `node_pools`. |
| `min_pool_nodes` | The unit has fewer schedulable nodes than `min_pool_nodes`. |
| `spread` | The pool uses the `spread` scheduler algorithm. |
| `node_group` | A node group covers the pool and datacenter. |
| `unit_draining` | Another node of the unit drains. |
| `below_threshold` | The fragmentation of the unit is below `fragmentation_threshold`. |
| `protected` | The node is protected: a skip, a refused move, or the cancel of a running drain. |
| `cooldown` | The node is in its cooldown. |
| `deployment` | A job on the node has an active deployment. |
| `sysbatch` | A sysbatch allocation runs on the node. |
| `pinned` | An allocation is tied to the node. |
| `not_opted_in` | An allocation is of a group that did not opt in. |
| `utilization` | The node is used above `max_candidate_utilization`. |
| `no_allocation` | The node has no allocation to move. |
| `no_fit` | An allocation fits no other node. |
| `low_improvement` | The drain would not lower the fragmentation by `min_improvement`. |
| `would_grow` | The drain would make the fragmentation of a dimension grow. |
| `not_in_unit` | The node is not one of the unit. |
| `max_concurrent_drains` | `max_concurrent_drains` is reached. |
| `restore_operator` | Not restored: the eligibility changed since the drain started. |
| `restore_no_completion` | Not restored: the node events no longer cover the drain. |
| `restore_changed` | Not restored: the node changed since the pass read it. |
| `dry_run_restore` | Not restored in `dry_run`. |
| `dry_run_cancel` | Not canceled in `dry_run`. |
| `start_changed` | Not started: the node changed since the pass read it. |
| `cancel_changed` | Not canceled: the drain completed or changed since the pass read it. |
| `blocked_evaluation` | Canceled: a blocked evaluation of a job on the node. |
| `drain_timeout` | Canceled: the drain ran past `drain_timeout`. |
| `node_not_ready` | A manual move: the node is not ready. |
| `node_draining` | A manual move: the node is draining. |
| `node_ineligible` | A manual move: the node is ineligible. |
| `dry_run_config` | A manual move: the rebalancer runs with `dry_run = true`, and the move is not a dry run. |

## Metrics

The leader emits the metrics of the family `norca.rebalancer.*`; see the
[metrics reference](/docs/operations/metrics-reference#rebalancer-metrics). A
drain of a manual move counts in `norca.rebalancer.drains_started`. A pass with
`enabled = false` sets no fragmentation gauge.

## Limits and status

- The rebalancer measures CPU and memory only, and does not weigh the scoring of
  the scheduler ([what it takes into account](#what-the-rebalancer-takes-into-account)).
- It moves allocations of service jobs only, and only of groups that opted in.
- It drains one node at a time per unit, and at most `max_concurrent_drains` in
  the region.
- The [status](#status), its command and API, and the
  [manual move of a node](#moving-a-node-by-hand) are available. Moving a single
  allocation by hand comes in a later release.
- The web UI shows the status and the origin of a drain, and starts no move.
