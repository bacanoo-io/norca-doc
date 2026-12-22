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
whose allocations the scheduler could all place on the other nodes, **by the
scheduler's own checks and without giving up more than
[`max_score_loss`](/docs/configuration/rebalancer#max_score_loss) allows**, and drains
it with the ordinary node drain. The drain moves the allocations under their
`migrate` strategy and the
[disruption budget](/docs/features/disruption-budget); the scheduler packs the
replacements onto nodes that already hold work, and the drained node is left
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
  disruption budget of their groups, as every drain does. A node is not drained
  when its utilization is over
  [`max_candidate_utilization`](/docs/configuration/rebalancer#max_candidate_utilization),
  when an allocation would fill another node over
  [`max_target_utilization`](/docs/configuration/rebalancer#max_target_utilization),
  when the drain would not lower the fragmentation by at least
  [`min_improvement`](/docs/configuration/rebalancer#min_improvement), or when it
  would cost an allocation more of its score than
  [`max_score_loss`](/docs/configuration/rebalancer#max_score_loss).
  [`max_concurrent_drains`](/docs/configuration/rebalancer#max_concurrent_drains)
  limits the drains of the region, whoever started them: a drain of an operator
  counts.
- **Never forced.** The drain it starts has no deadline (`Deadline = 0`) and
  leaves the system jobs on the node (`IgnoreSystemJobs`). It is never a forced
  drain. Instead the rebalancer cancels a drain that runs longer than
  [`drain_timeout`](/docs/configuration/rebalancer#drain_timeout).
- **Pins.** An allocation that is tied to its node keeps the node out. These are
  the pins:
  - host volumes, and a sticky ephemeral disk that does not migrate: the data is
    on the node;
  - a CSI volume that the replacement could claim only after the allocation
    stopped: one with a single-node access mode, or a `multi-node-single-writer`
    volume the allocation writes to (a reader of it moves freely);
  - a CSI volume with requested topologies for which the storage provider
    returned none, because nothing says where it can be mounted;
  - the client status `unknown`.
- **Placement rules are no pins.** Static ports, devices, constraints,
  `distinct_hosts`, `distinct_property`, required
  [`separate`](/docs/job-specification/separate) and
  [`colocate`](/docs/job-specification/colocate) rules and the topology of a CSI
  volume are checked on every node the allocation could go to
  ([the planning step](#the-planning-step)). They keep the node out only when no
  other node meets them.
- **Work that is not settled.** A running sysbatch allocation keeps the node out,
  and so does a job with an active deployment, or one that does not place its
  current version yet: canaries that were not promoted, or a version that waits
  at the [approval gate](/docs/job-specification/gate).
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

**The rebalancer looks again before it writes.** The checks of a pass take time,
so it reads the state once more right before each start. A node that is no
candidate any more, or whose allocations, their resources or the versions of
their jobs changed meanwhile, is a skip (`start_changed`). So is a plan when
another node of its unit started to drain (`unit_draining`), or when as many nodes
drain by then as `max_concurrent_drains` allows (`max_concurrent_drains`).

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
   is on and an allocation that the drain stopped has no replacement while an
   evaluation of its job, created after the drain started, is blocked for its
   group, or if the drain runs past `drain_timeout`, the rebalancer cancels it
   (the node becomes eligible again) and publishes `RebalanceCanceled` with the
   reason of the first of the three that applies, in this order. A blocked
   evaluation that gave up because its plans were refused (`max-plan-attempts`)
   does not tell what it could not move: it cancels the drain when its job has an
   allocation on the node, or had one that stopped after the drain started.
   System and sysbatch jobs do not count.
2. **Restore.** For a node whose rebalance drain completed and that is
   ineligible, with `after_drain = "eligible"`, the rebalancer makes the node
   eligible again and publishes `RebalanceRestored`. See
   [restoring eligibility](#restoring-eligibility).
3. **Report changed datacenters.** An allocation the drain moved whose
   replacement runs in another datacenter is in the status, and is published
   once as `RebalanceDatacenterChanged`. See
   [replacements in another datacenter](#replacements-in-another-datacenter).
4. **Measure and plan.** For every node pool and datacenter it computes the
   fragmentation of the free CPU and the free memory of the schedulable nodes,
   per dimension: the share of the free capacity that is not on the node with the
   most. 0 means all the free capacity is on one node. The larger of the two is
   the number of the gauge. A unit under
   [`fragmentation_threshold`](/docs/configuration/rebalancer#fragmentation_threshold)
   is skipped. In the others, the candidates are tried from the least used one:
   the drain of each is [simulated](#the-planning-step), and the first that is
   accepted is the plan of the unit. It publishes `RebalancePlanned`.
5. **Start.** The best plans, those with the largest improvement first, start
   while `max_concurrent_drains` allows. The rebalancer starts the drain with
   the identity `rebalancer` and publishes `RebalanceStarted`.

With `enabled = false` a pass does only the first three steps: it supervises,
restores and reports, and measures, plans and starts nothing.

The drain it starts carries meta that stays on the node as the last drain:

| Meta key | Value |
| --- | --- |
| `norca.rebalance` | `true`: the drain belongs to the rebalancer |
| `norca.rebalance.reason` | The pool, the datacenter, the fragmentation before and after, the utilization, the number of allocations and the change of their score |
| `norca.rebalance.fragmentation` | For example `0.652->0.531` |
| `norca.rebalance.scope` | `datacenter` or `region` |
| `norca.rebalance.cancel_reason` | Set when the rebalancer cancels the drain: why |
| `norca.rebalance.requested_by` | Set on the drain of a [manual move](#moving-a-node-by-hand): who asked for it, the accessor ID of the token, `alloc:<allocation ID>` for a workload identity, or `anonymous` without an identity |

The drain itself is the ordinary one, so the `Node` events of the drain are
published as for a drain of an operator.

### The planning step

The rebalancer simulates the drain of a candidate before it plans it: where would
each allocation go, and what would the move cost it? A first look at CPU and
memory only refuses most candidates cheaply. The others are checked **as the
scheduler checks a placement**, one allocation after the other, the one with the
most memory first:

1. **The targets** are the other schedulable nodes of the unit that the scope
   allows. A node that the allocation would fill over
   [`max_target_utilization`](/docs/configuration/rebalancer#max_target_utilization)
   is left out.
2. **The checks of the scheduler** run on each target, for the replacement: the
   current version of the job with its datacenters, drivers, constraints, ports,
   devices, volumes, network, `distinct_hosts`, `distinct_property`, required
   `separate` and `colocate` rules and [quotas](/docs/features/quotas).
3. **The highest score wins.** Of the nodes that pass, the allocation goes to the
   one the scheduler scores highest; between equal scores, to the fuller one.
   The allocations after it see it there, with its ports and devices taken.
4. **The loss of score** is what the allocation gives up of its own preferences:
   an `affinity`, a `spread`, a node it does not share with others of its group.
   A drain that costs one allocation more than
   [`max_score_loss`](/docs/configuration/rebalancer#what-max_score_loss-means)
   is refused (`score_loss`).

**When an allocation has no target, the node stays as it is** (`no_fit`). The
reason counts the nodes that were checked and names the most frequent reasons
against them, as the scheduler gives them, for example
`allocation <ID> fits no other node: 6 nodes checked, network: reserved port collision http=8080 (4), distinct_hosts (2)`.
After the first look at CPU and memory it says only that the allocation fits no
other node. When the job was stopped or the group scaled to 0, and the allocation
has not stopped yet, it says
`allocation <ID> fits no other node: job <namespace>/<job> places no replacement of it`.

**A required `colocate` rule needs a partner that already runs elsewhere.** The
drain does not move allocations in a fixed order, and of two that leave the node
together the first could wait for the second for good. So a pair that runs
together on one node only is not moved.

**Not every candidate is checked in every pass.** A pass has a limited number of
scheduler checks for each unit, 100000. The candidates it does not get to are
skipped with the kind `simulation_limit` and have their turn in the next passes,
before those that were already checked. This is no fault, and there is nothing to
do.

How long that many checks take depends on the groups. Measured with 1000 nodes:

| Group of the allocation | Time of a check | All checks of a unit |
| --- | --- | --- |
| No spread and no `distinct_property` | about 25 µs | about 3 seconds |
| A `spread` over the node name | about 150 µs | about 15 seconds |
| The spread, and `distinct_property` on the node name | about 200 µs | about 20 seconds |

The time grows with the number of values: a `spread` over 10 racks costs little
more than none. The rebalancer looks after its running drains at the start of a
pass, so a cancel or a restore that falls due while a pass plans waits for the
next one.

**A [manual move](#moving-a-node-by-hand) does not wait for the planning.** A
pass that is still planning stops at the next allocation, the move runs, and the
pass starts over at once with a fresh state. After it stopped twice in a row it
plans to its end, so that many moves cannot keep the rebalancer from planning.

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
  evaluation makes later is the scheduler's own and **is not bound by the hint**,
  nor is it [reported](#replacements-in-another-datacenter) when it changes the
  datacenter.

## What the rebalancer takes into account

One pass, and what each step reads:

```mermaid
flowchart TD
  PASS(["Every interval, on the leader"]) --> SUP["Supervise the running rebalance drains<br/>reads: the node meta (protection), the blocked<br/>evaluations of the jobs on the node, drain_timeout"]
  SUP -->|"protected, a blocked evaluation<br/>or past drain_timeout"| CANCEL(["RebalanceCanceled:<br/>the drain is canceled"])
  SUP --> RESTORE["Restore the completed drains<br/>reads: after_drain, the node events<br/>since the drain started (the restore check)"]
  RESTORE -->|"the check passes"| RESTORED(["RebalanceRestored:<br/>the node is eligible again"])
  RESTORE --> MOVED["Look for replacements in another datacenter<br/>reads: the allocations of the drained nodes,<br/>their replacements"]
  MOVED -->|"a new one"| DCCHANGED(["RebalanceDatacenterChanged"])
  MOVED --> ON{"enabled?"}
  ON -->|"no: supervising only"| DONE(["End of the pass"])
  ON -->|"yes"| UNIT["Units: pool x datacenter, or the pool<br/>with scope = region<br/>reads: the nodes, scope"]
  UNIT --> USKIP{"Unit skipped?<br/>reads: node_pools, min_pool_nodes,<br/>the scheduler algorithm of the pool,<br/>node groups, draining nodes of the unit"}
  USKIP -->|"yes"| SKIP["RebalanceSkipped<br/>with the kind and the reason"]
  USKIP -->|"no"| THRESHOLD{"Fragmentation at or above<br/>fragmentation_threshold?<br/>reads: the free CPU and memory"}
  THRESHOLD -->|"no"| SKIP
  THRESHOLD -->|"yes"| CAND{"Candidate? the least used first<br/>reads: protection, the cooldown, deployments,<br/>sysbatch, pins, the opt-in,<br/>max_candidate_utilization"}
  CAND -->|"no"| SKIP
  CAND -->|"yes"| CHEAP{"Worth it by CPU and memory only?<br/>reads: max_target_utilization, the datacenters<br/>of the jobs, rebalance_scope,<br/>min_improvement, no dimension grows"}
  CHEAP -->|"no: the next candidate"| SKIP
  CHEAP -->|"yes"| LIMIT{"Scheduler checks left<br/>for the unit?"}
  LIMIT -->|"no: in a later pass"| SKIP
  LIMIT -->|"yes"| SIM["Simulate the drain with the checks<br/>and the scores of the scheduler<br/>reads: constraints, ports, devices, volumes,<br/>separate, colocate, quotas, affinity, spread,<br/>max_target_utilization"]
  SIM -->|"an allocation fits nowhere:<br/>the next candidate"| SKIP
  SIM --> ACCEPT{"Accepted?<br/>reads: no dimension grows,<br/>min_improvement, max_score_loss"}
  ACCEPT -->|"no: the next candidate"| SKIP
  ACCEPT -->|"yes"| PLANNED["RebalancePlanned"]
  PLANNED --> SLOT{"Plans best first:<br/>a free slot?<br/>reads: max_concurrent_drains,<br/>every draining node of the region"}
  SLOT -->|"no"| SKIP
  SLOT -->|"yes, not in dry_run"| AGAIN{"Still so?<br/>reads the state again: the node, its<br/>allocations and jobs, the draining nodes"}
  AGAIN -->|"no"| SKIP
  AGAIN -->|"yes"| DRAIN(["RebalanceStarted: a drain as rebalancer,<br/>no deadline, the system jobs stay"])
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
- The pins: host volumes, a sticky `ephemeral_disk` without `migrate`, CSI
  volumes with a single-node access mode, with the only write claim, or with
  requested topologies only, and an allocation whose client status is `unknown`.
- The opt-in, `migrate { rebalance = true }`, in the version of the job the
  allocation runs and in its current version.
- Active or waiting deployments: the latest deployment of a job on the node is
  pending, initializing, running or paused, has canaries of the current version
  that were not promoted, whatever its status, or the current version waits at
  the approval gate.
- A sysbatch allocation on the node.
- **Every check of the scheduler, on every target:** drivers, constraints,
  static ports, devices, the health and the topology of CSI volumes,
  `distinct_hosts` and `distinct_property`, required `separate` and `colocate`
  rules, [quotas](/docs/features/quotas) and the free CPU, memory, disk and
  ports, on the state with the moves of the plan so far.
- **The scores of the scheduler:** affinities, spreads, preferred `separate` and
  `colocate` rules, device affinities and the penalty for sharing a node with
  others of the group. They choose the target, and `max_score_loss` limits what
  an allocation may lose *(the limit: not for a move)*.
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
- the real placement: the scheduler checks and scores the nodes again, on the
  state it finds when the allocation stops.

The datacenter hint is the only placement constraint a rebalance drain adds; the
drainer sets it from the scope of the drain or the group's `rebalance_scope`
([above](#the-datacenter-scope-and-the-placement-hint)).

**What stays approximate.** The plan is a forecast, not a reservation:

- **The node of a replacement can be another one.** The scheduler ranks a random
  part of the nodes and not all of them, so it can choose another node that
  passes the same checks, with another score. The region also goes on between the
  plan and the placement. When nothing fits any more, `cancel_on_blocked_evals`
  takes the drain back.
- **Quotas** are checked for each move by itself. When the current version of a
  job asks for more than its running allocations, several moves of one drain can
  together exceed the quota unseen.
- **CSI volumes per node:** the limit of a CSI plugin does not count the volumes
  of the moves before it in the same plan.
- **Sizes:** `max_target_utilization` and the expected fragmentation use the size
  of the running allocations, not that of a newer version of the job. The checks
  of the scheduler use the new size, so a target always has the room.
- **The change of score** leans to the pessimistic side
  ([how it is measured](/docs/configuration/rebalancer#what-max_score_loss-means)).

**Not checked, not weighed.**

- **The rules of other groups.** A `colocate` or `separate` rule holds for the
  group that has it. When a group that is not on the node has a `colocate` rule
  that selects an allocation the drain moves, the rebalancer does not see that it
  loses its partner. Give the partner no opt-in, or give it the rule as well.
- Priorities and preemption: a replacement that only fits by preempting other
  work does not fit.
- The [job autoscaler](/docs/features/autoscaler).
- Blocked work that the drain did not cause. With `cancel_on_blocked_evals`, a
  drain is canceled when the replacement of an allocation it moved finds no
  place. Another job that waits for room does not cancel it, nor does another
  group of a moved job, nor a scale up of a group whose moved allocations all
  have their replacement.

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
error; the fragmentation of each node pool in each datacenter; the plans, with
the expected moves and the change of their score; the running rebalance drains
with `RequestedBy` for those of manual moves; the nodes in their cooldown, with
the accessor of their last drain and whether the rebalancer backed off from its
own drain; the
[replacements in another datacenter](#replacements-in-another-datacenter); and
the skips, with their kind and reason (up to 1000). The configuration is the one
in effect now, so after a reload it can differ from the settings of the last
pass, whose `DryRun`, `Supervising` and `Scope` are kept with it.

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
   ([the list](#what-the-rebalancer-takes-into-account)). **`max_score_loss` is
   part of the acceptance, so a move is never refused for a loss of score**: it
   shows the score of each allocation before and after. `-scope` sets the
   scope for this move. Under `dry_run = true` a move is refused unless it is a
   dry run. A move never runs during a pass; a pass that is still planning
   [stops for it](#the-planning-step).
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
| `RebalanceDatacenterChanged` | An allocation a rebalance drain moved has its replacement in [another datacenter](#replacements-in-another-datacenter). Also while the rebalancer only supervises. |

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
restore the drain of a manual move, or report a replacement of it.

### Replacements in another datacenter

With the region scope a drain may move an allocation to another datacenter, where
it is further from its data or its callers. **Each pass looks for such
replacements and reports them**: in the [status](#status) as long as they are
recent, and once as a `RebalanceDatacenterChanged` event with the allocation, its
replacement and both datacenters. With the datacenter scope the
[hint](#the-datacenter-scope-and-the-placement-hint) keeps the replacements in the
datacenter of the node, so there is normally nothing to report.

- **Which allocations:** those the drainer marked to migrate, on a node whose last
  drain is the rebalancer's, by a pass or by a manual move. An `alloc stop` or an
  eviction of an allocation on that node sets the same mark, so its replacement is
  reported too.
- **For how long:** while the drain runs, and after its end for one hour or for two
  intervals, whichever is longer.
- **Only the direct replacement counts**, wherever it was moved later. **A
  replacement that a blocked evaluation places later is not reported**: it has no
  link to the allocation it stands in for. After a drain with a blocked
  evaluation, look at the allocations of the job.
- **The datacenters are those the nodes have now**, not those at the time of the
  drain.
- **A change can be missed:**
  - when the last drain of the node is no longer the rebalancer's at the next pass:
    an operator took it over, or another drain started, of an operator or of the
    node itself at its shutdown;
  - when the loop restarted meanwhile: after a reload that shortens the `interval`,
    and so the time above, or with `enabled = false`, when a drain completed just
    before a change of leader or a reload. The loop then finds no drain left to
    supervise and ends without a report;
  - when the replacement or its node was garbage collected.
- **An event can come twice.** A new leader, a reload that changes the
  configuration, and with the rebalancer off a manual move that starts the loop
  again publish every change of the time above once more.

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
| `deployment` | A job on the node has an active deployment, or does not place its current version yet (canaries that were not promoted, or the approval gate). |
| `sysbatch` | A sysbatch allocation runs on the node. |
| `pinned` | An allocation is tied to the node ([the pins](#the-guards)). |
| `not_opted_in` | An allocation is of a group that did not opt in. |
| `utilization` | The node is used above `max_candidate_utilization`. |
| `no_allocation` | The node has no allocation to move. |
| `no_fit` | The scheduler could place an allocation on no other node within `max_target_utilization`; the reason names what stood against it, but not after the first look at CPU and memory only. Also for an allocation that gets no replacement, of a stopped job or a group scaled to 0. |
| `low_improvement` | The drain would not lower the fragmentation by `min_improvement`. |
| `would_grow` | The drain would make the fragmentation of a dimension grow. |
| `score_loss` | An allocation would lose more of its score than [`max_score_loss`](/docs/configuration/rebalancer#what-max_score_loss-means); the reason names the allocation, the target and the part of the score that lost most. |
| `simulation_limit` | Not checked in this pass: the scheduler checks of the unit were used up. The node has its turn in one of the next passes. |
| `not_in_unit` | The node is not one of the unit. |
| `max_concurrent_drains` | `max_concurrent_drains` is reached. |
| `restore_operator` | Not restored: the eligibility changed since the drain started. |
| `restore_no_completion` | Not restored: the node events no longer cover the drain. |
| `restore_changed` | Not restored: the node changed since the pass read it. |
| `dry_run_restore` | Not restored in `dry_run`. |
| `dry_run_cancel` | Not canceled in `dry_run`. |
| `start_changed` | Not started: since the pass read it, the node started draining or is no candidate any more, or its allocations or their jobs changed. |
| `cancel_changed` | Not canceled: the drain completed or changed since the pass read it. |
| `blocked_evaluation` | Canceled: the replacement of a moved allocation finds no place. |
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

- The fragmentation is measured by CPU and memory only. Where the allocations go
  is a forecast with the checks and scores of the scheduler
  ([what stays approximate](#what-the-rebalancer-takes-into-account)).
- It moves allocations of service jobs only, and only of groups that opted in.
- It drains one node at a time per unit, and at most `max_concurrent_drains` in
  the region.
- The [status](#status), its command and API, and the
  [manual move of a node](#moving-a-node-by-hand) are available. Moving a single
  allocation by hand comes in a later release.
- The web UI shows the status and the origin of a drain, and starts no move.
