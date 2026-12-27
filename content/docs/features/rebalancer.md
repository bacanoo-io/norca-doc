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
datacenter. When a pool is over the threshold, and a drain would give it
[a larger free block](#what-makes-a-drain-worth-it) on one node, it picks the least
used node whose allocations the scheduler could all place on the other nodes, **by
the scheduler's own checks and without giving up more than
[`max_score_loss`](/docs/configuration/rebalancer#max_score_loss) allows**, and drains
it with the ordinary node drain. The drain moves the allocations under their
`migrate` strategy and the
[disruption budget](/docs/features/disruption-budget); the scheduler packs the
replacements onto nodes that already hold work, and the drained node is left
empty. An empty node is then free for a large allocation, or, with
`after_drain = "ineligible"`, it takes no new work and stays empty for an
operator to remove.

It can also wait for a reason: with
[`trigger = "blocked"`](/docs/configuration/rebalancer#the-trigger-blocked) it drains
a node only when work that waits for room would then fit on it. See
[room for blocked work](#room-for-blocked-work).

**The rebalancer is off by default, and a job takes part only when it opts in.**
Its [status](#status) shows what it measured and decided in its last pass, and
an operator can [move the work off one node by hand](#moving-a-node-by-hand)
with the same checks and the same drain, also while the rebalancer is off. Each
decision is published on the [`Rebalance` event topic](#events), and the
[metrics](#metrics) count the drains. An operator can also
[move a single allocation](#moving-one-allocation) to a node or a datacenter.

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
  only when the node is not draining, or when its current drain is its own already or
  that of the rebalancer: a shutdown while the drain of an operator runs does not make
  that drain the node's own, and it keeps counting from its start. Anyone else who
  updates the node's own drain takes it over, and from then on it counts as a drain of
  an operator.
- **Budgets.** The drain moves the allocations under the `migrate` block and the
  disruption budget of their groups, as every drain does. A node is not drained
  when its utilization is over
  [`max_candidate_utilization`](/docs/configuration/rebalancer#max_candidate_utilization),
  when an allocation would fill another node over
  [`max_target_utilization`](/docs/configuration/rebalancer#max_target_utilization),
  when the drain would not be [worth it](#what-makes-a-drain-worth-it), or when it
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
- **A group that waits for room itself.** A node that runs an allocation of a group
  that misses another one, with a blocked evaluation, is left alone
  (`blocked_group`): the scheduler would stop the allocation and not try its
  replacement. This holds with both triggers and for a manual move. Other groups of
  the same job do not keep the node out.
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
their jobs changed meanwhile, is a skip (`start_changed`). So is, with
`trigger = "blocked"`, a drain whose work does not wait any more or has room on another
node by then: the reason names that node. So is a plan when
another node of its unit started to drain (`unit_draining`), or when as many nodes
drain by then as `max_concurrent_drains` allows (`max_concurrent_drains`). **With
`dry_run` there is no start and so no second look**: it can show a plan that a real pass
would refuse.

The servers check every write of the rebalancer against the node as it is when
the write applies. A node that started draining, became ineligible or was
protected between the measurement and the start, a drain that completed or was
taken over before its cancel, and a node whose eligibility an operator changed
before its restore are skips as well, with the reason, and **never an error**:
the rebalancer writes nothing for them.

## The life of one rebalance

One pass of the rebalancer runs on the leader at every `interval` (the first
one an interval after it starts), in this order. The first two steps do not depend on
the others: a drain past its `drain_timeout` is canceled, and a node restored, also when
the jobs and allocations of the region cannot be read.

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
   eligible again and publishes `RebalanceRestored`. A node whose client shut down
   during or after the drain waits until the client is back. See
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
   accepted is the plan of the unit. It publishes `RebalancePlanned`. With
   `trigger = "blocked"` the pass measures as well, but
   [blocked work](#room-for-blocked-work) takes the place of the threshold.
5. **Start.** The best plans start while `max_concurrent_drains` allows: those with
   the largest improvement first, and of equal ones that of the least used node. With
   `trigger = "blocked"` the order is that of the work they are for. The rebalancer
   starts the drain with the identity `rebalancer` and publishes `RebalanceStarted`.

With `enabled = false` a pass does only the first three steps: it supervises,
restores and reports, and measures, plans and starts nothing.

The drain it starts carries meta that stays on the node as the last drain:

| Meta key | Value |
| --- | --- |
| `norca.rebalance` | `true`: the drain belongs to the rebalancer |
| `norca.rebalance.reason` | The pool, the datacenter, the fragmentation before and after, the improvement, the utilization, the number of allocations and the change of their score; for blocked work it starts with `room for blocked work <work>` |
| `norca.rebalance.fragmentation` | For example `0.652->0.565` |
| `norca.rebalance.scope` | `datacenter` or `region` |
| `norca.rebalance.blocked_work` | Set with `trigger = "blocked"`: the work the node is drained for, as `<namespace>/<job>/<group>@<version>.<create index of the job>`, with the names escaped as in the path of a URL: `default/etl%2Fdaily/web@0.1234`. The status, the events and the reason show it without the escapes and the index |
| `norca.rebalance.cancel_reason` | Set when the rebalancer cancels the drain: why |
| `norca.rebalance.requested_by` | Set on the drain of a [manual move](#moving-a-node-by-hand): who asked for it, the accessor ID of the token, `alloc:<allocation ID>` for a workload identity, or `anonymous` without an identity |

The drain itself is the ordinary one, so the `Node` events of the drain are
published as for a drain of an operator.

### What makes a drain worth it

A drain moves work, so it has to bring something. What counts is the largest **free
block** of the unit: the most free CPU, and the most free memory, that one node has.
That is the largest allocation the unit could take now.

- **One of the two has to grow** by at least
  [`min_improvement`](/docs/configuration/rebalancer#what-min_improvement-means), as a
  share of the drained node (`low_improvement`). The default `0.1` is a tenth of the
  node, in a pool of 3 nodes as in one of 300.
- **None of the two may shrink** (`would_grow`): moved work must not fill up the node
  with the largest block when nothing makes up for it.

For nodes of one size the improvement is at most the utilization of the least used
node. When one node is empty there is nothing to gain. So the goal is **one large free
block in each unit**, not many: once it is there, the rebalancer leaves the rest of the
unit alone, although its fragmentation may still be high. The fragmentation is a share
of the free capacity of the whole unit, and one drain changes it little in a large one.

> [!IMPORTANT]
> **The size of a pool does not hold the rebalancer back.** With the default settings
> expect drains in each unit that has no nearly empty node, also in one of hundreds of
> nodes, as soon as the jobs on its least used nodes opted in. Set `dry_run = true` first
> and look at the plans in the [status](#status).

With `after_drain = "ineligible"` the drained node leaves the unit, and only the second
rule holds, for the nodes that stay
([what follows from it](/docs/configuration/rebalancer#what-min_improvement-means)).
With `trigger = "blocked"` neither rule holds: the drain is worth it for the work that
gets room. A [manual move](#moving-a-node-by-hand) shows the improvement and is not
refused for it.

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
scheduler checks: 200000 for all units together, and at most 100000 for one. The first
look at CPU and memory counts too: 4000 compared nodes are one check. There is
no setting for the limits. The candidates a pass does not get to are skipped with the kind
`simulation_limit`, and have their turn in the next passes:

- `not simulated: the unit reached its limit of scheduler checks`: the next pass goes
  on with the candidates of the unit that had no turn yet.
- `not simulated: the scheduler checks of the pass are used up`: the units before this
  one used them. The next pass begins with the first unit that got too few, so a node
  can have this skip although its own unit is small.
- `not simulated again: the other units have their turn first`: the node was checked in
  an earlier pass already.

The first two texts go on with `; a later pass simulates the node, and norca operator
rebalancer move -dry-run does it now`.

This is no fault, and there is nothing to do. With very many units a plan can start
some passes later: of 100 units of 50 nodes one pass looks at about 80. The same holds
for a very large unit: with 10000 nodes a pass can reach its limit after one or two
candidates that the scheduler refuses.

How long the checks take depends on the groups. Measured with 1000 nodes:

| Group of the allocation | Time of a check | All checks of a unit |
| --- | --- | --- |
| No spread and no `distinct_property` | about 25 µs | about 3 seconds |
| A `spread` over the node name | about 150 µs | about 15 seconds |
| The spread, and `distinct_property` on the node name | about 200 µs | about 20 seconds |

The time grows with the number of values: a `spread` over 10 racks costs little
more than none. A pass over one unit, measured with 2 CPUs and 10 allocations on each
node:

| Nodes of the unit | The unit has a plan | Every candidate is refused |
| --- | --- | --- |
| 1000 | about 0.5 seconds | about 3.5 seconds |
| 5000 | about 2.5 seconds | about 4.5 seconds |
| 10000 | about 5 seconds | about 5 seconds |

A pass over 5000 nodes in several units, measured with 8 CPUs on a machine with other
load:

| Units of the 5000 nodes | Every unit has a plan | Every candidate is refused |
| --- | --- | --- |
| 5 | about 2.5 seconds | about 8 seconds; about 32 seconds when the groups have a `spread` over the node name |
| 100 | about 2 seconds | about 2 seconds |

The rebalancer looks after its running drains at the start of a pass, so a cancel or a
restore that falls due while a pass plans waits for the next one.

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

**A client that shuts down with
[`drain_on_shutdown`](/docs/configuration/client#drain_on_shutdown-block) takes a
running drain over as well**, and it is the node's own from then on. Here the
rebalancer still [restores the eligibility](#restoring-eligibility) after the client is
back, and the cooldown and the
[hold of the blocked work](#one-drain-for-one-work) stay as they are.

### Restoring eligibility

A completed drain leaves the node ineligible. With `after_drain = "eligible"`
(the default) the rebalancer makes the node eligible again, so that it can take
work. The servers keep in the last drain of the node whether it is to be restored
([`RebalanceRestore`](/docs/api/nodes#read-node)).

- **Any change of the drain or of the eligibility by someone else ends that**, and the
  node stays ineligible (`restore_operator`): an operator wants it so, or the servers
  made the node ineligible because its plans were rejected. This is checked again when the
  restore is written, so a change that comes while the pass runs wins as well.
- **A shutdown of the client does not end it.** When the client shut down with
  `drain_on_shutdown`, during or after the drain, the node is restored once the client is
  back and the node is ready. Until then it is skipped with `restore_client_away`.

The `RebalanceSkipped` event of the node and the reason in it say why a node is not
restored. With `after_drain = "ineligible"` the node stays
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
- **The first mark wins.** An allocation that is marked to move already keeps its
  hint: a drain does not redirect an allocation that an operator
  [moves](#moving-one-allocation), and such a move is refused while a drain moves the
  allocation.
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
  SUP --> RESTORE["Restore the completed drains<br/>reads: after_drain, the last drain of the<br/>nodes (the restore check)"]
  RESTORE -->|"the check passes"| RESTORED(["RebalanceRestored:<br/>the node is eligible again"])
  RESTORE --> MOVED["Look for replacements in another datacenter<br/>reads: the allocations of the drained nodes,<br/>their replacements"]
  MOVED -->|"a new one"| DCCHANGED(["RebalanceDatacenterChanged"])
  MOVED --> ON{"enabled?"}
  ON -->|"no: supervising only"| DONE(["End of the pass"])
  ON -->|"yes"| UNIT["Units: pool x datacenter, or the pool<br/>with scope = region<br/>reads: the nodes, scope"]
  UNIT --> USKIP{"Unit skipped?<br/>reads: node_pools, min_pool_nodes,<br/>the scheduler algorithm of the pool,<br/>node groups, draining nodes of the unit"}
  USKIP -->|"yes"| SKIP["RebalanceSkipped<br/>with the kind and the reason"]
  USKIP -->|"no"| TRIGGER{"trigger?"}
  TRIGGER -->|"fragmentation"| THRESHOLD{"Fragmentation at or above<br/>fragmentation_threshold?<br/>reads: the free CPU and memory"}
  TRIGGER -->|"blocked"| WORK{"Work that waits for room?<br/>reads: the blocked evaluations, what fits now,<br/>the drains started for work before"}
  THRESHOLD -->|"no"| SKIP
  WORK -->|"no"| SKIP
  THRESHOLD -->|"yes"| CAND{"Candidate? the least used first<br/>reads: protection, the cooldown, deployments,<br/>blocked groups, sysbatch, pins, the opt-in,<br/>max_candidate_utilization"}
  WORK -->|"yes"| CAND
  CAND -->|"no"| SKIP
  CAND -->|"yes"| CHEAP{"Worth it by CPU and memory only?<br/>reads: max_target_utilization, the datacenters<br/>of the jobs, rebalance_scope;<br/>fragmentation: min_improvement, no free block shrinks;<br/>blocked: the priorities"}
  CHEAP -->|"no: the next candidate"| SKIP
  CHEAP -->|"yes"| LIMIT{"Scheduler checks left<br/>for the unit and the pass?"}
  LIMIT -->|"no: in a later pass"| SKIP
  LIMIT -->|"yes"| SIM["Simulate the drain with the checks<br/>and the scores of the scheduler<br/>reads: constraints, ports, devices, volumes,<br/>separate, colocate, quotas, affinity, spread,<br/>max_target_utilization"]
  SIM -->|"an allocation fits nowhere:<br/>the next candidate"| SKIP
  SIM --> ACCEPT{"Accepted?<br/>reads: max_score_loss;<br/>fragmentation: min_improvement, no free block shrinks;<br/>blocked: the work fits on the empty node"}
  ACCEPT -->|"no: the next candidate"| SKIP
  ACCEPT -->|"yes"| PLANNED["RebalancePlanned"]
  PLANNED --> SLOT{"Plans best first:<br/>a free slot?<br/>reads: max_concurrent_drains,<br/>every draining node of the region"}
  SLOT -->|"no"| SKIP
  SLOT -->|"yes, not in dry_run"| AGAIN{"Still so?<br/>reads the state again: the node, its allocations<br/>and jobs, the draining nodes, the blocked work"}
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
- `fragmentation_threshold`: a unit below it is skipped *(not for a move, and not with
  `trigger = "blocked"`)*.
- With `trigger = "blocked"`, the [blocked work](#room-for-blocked-work): a unit
  without work that waits for room in it is skipped *(not for a move)*.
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
- A group on the node that misses an allocation and has a blocked evaluation.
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
- The acceptance *(not for a move)*: the drain is
  [worth it](#what-makes-a-drain-worth-it), or, with `trigger = "blocked"`, makes room
  for blocked work whose priority is not lower than that of the work that moves.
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
- Preemption: a replacement that only fits by preempting other work does not fit, and
  neither does blocked work. With `trigger = "fragmentation"` the priorities of the
  jobs do not count either.
- The [job autoscaler](/docs/features/autoscaler).
- For the cancel of a drain: blocked work that the drain did not cause. With
  `cancel_on_blocked_evals`, a drain is canceled when the replacement of an allocation it moved finds no
  place. Another job that waits for room does not cancel it, nor does another
  group of a moved job, nor a scale up of a group whose moved allocations all
  have their replacement.

## Room for blocked work

With `trigger = "fragmentation"`, the default, the rebalancer gathers free capacity
before anyone needs it, and moves work for it also when nothing waits. With
[`trigger = "blocked"`](/docs/configuration/rebalancer#the-trigger-blocked) it drains a
node only for a reason: a task group that the scheduler found no room for, and that
fits on that node once it is empty.

| | `"fragmentation"` | `"blocked"` |
| --- | --- | --- |
| A drain starts | when it makes the largest free block larger | when blocked work then fits on the node |
| Work is moved | also when nothing waits | only when something waits |
| A large job that is submitted | often finds a free block at once | waits for a pass, a drain and the restore of the node |
| Suits | pools where large work comes often and must start fast | pools where it is rare, or where moving work is expensive |

It helps when the pool has the room in total and no single node has it. **It does not
create capacity**: the work of the drained node has to fit on the other nodes, and work
that is too large for an empty node stays blocked.

### How a node is chosen

1. **The work.** The pass reads the blocked evaluations of service and batch jobs.
   Each group that misses an allocation is one *work*, named
   `<namespace>/<job>/<group>@<version>`. The highest
   [priority](/docs/job-specification/job#priority) comes first, then the one that
   waits longest. System and sysbatch jobs do not count.
2. **What needs no drain is left out:** work that fits on a node as it is now, which can be
   any ready and eligible node of the region that its job allows, also one of a pool or
   datacenter the rebalancer skips; work that fits on a node that is being drained for
   other work, beside that work; and work that [got its drain already](#one-drain-for-one-work).
3. **The node.** The candidates are tried from the least used one. The work has to fit
   **on the drained node itself**, by every check of the scheduler: CPU and memory,
   constraints, ports, devices, volumes, `separate` and `colocate` rules and
   [quotas](/docs/features/quotas). Work over its quota gets no drain. The allocations
   of the node have to fit elsewhere, as in every drain.
4. **The priority. Work is never moved for blocked work of a lower priority**; the same
   priority is allowed. What counts is the priority of the current version of each job
   that would move. A node with one allocation of a higher priority is no candidate for
   this work (`blocked_work_priority`). This holds only for this trigger, not for
   `"fragmentation"` and not for a manual move.
5. **The drain** is the one every rebalance drain is. Once it is complete the rebalancer
   makes the node eligible again, and with that the scheduler tries the blocked work
   again.

All the [guards](#the-guards) hold: a job still has to opt in before its allocations are
moved, whatever waits.

### What is not promised

- **Nothing is reserved.** The drained node is open to every job when it is eligible
  again, and other work whose evaluation runs first can take the room.
- **It takes time.** The work waits up to one `interval` for a pass, then for the whole
  drain, with the `migrate` strategy, the disruption budgets and the shutdown delays of
  the groups that move, and then up to one more `interval` until the node is eligible
  again. A shorter `interval` shortens both waits.
- **One drain makes room for one allocation of the group.** A group that misses three
  gets the next drain after the first one is placed on the drained node.
- **Not every node and not every work is looked at in one pass.** A pass checks up to
  10 works for a unit: the first one always, and nine others that change once every
  candidate had its turn without a plan, so each work has its turn. With 1000 nodes and
  10 works a pass gets to about 90 candidates, and to about 25 when each of the jobs has
  1000 allocations. The others wait with `simulation_limit`.
- **Two works can need two steps.** When each of two fits beside the work a node is
  drained for, but not both, the drain for the second starts a pass later.

### One drain for one work

After a drain was started for a work, no other node is drained for the same work: while
that drain runs, and until the longer of
[`node_cooldown`](/docs/configuration/rebalancer#node_cooldown) and
[`drain_timeout`](/docs/configuration/rebalancer#drain_timeout) has passed since its start
(6 hours by default). Without this, work that stays blocked for another reason would
empty one node after the other. The status shows such work as `held`, with the time in
`Held Until`. It ends earlier

- when an allocation of the group is created on the drained node;
- with a new version of the job, which is new work;
- when an operator cancels the drain or [takes it over](#taking-over-a-drain), or drains
  the node again;
- when the node is down, disconnected or gone. A node that comes back in time holds the
  work again.

It does not end when the rebalancer cancels the drain itself, for example at
`drain_timeout`, and not by the node's own shutdown drain, while the drain for the work
runs or after it. A node that is not eligible after its drain still holds the work too: a
second drain would take one more node out. The reason in the status then says so.

The held node itself is not drained again for other work in this time, also when its
cooldown is over: it is skipped with the kind `cooldown` and the reason
`drained for <work>, which still waits`.

> [!IMPORTANT]
> **Canceling the drain by hand does not stop the rebalancer.** The canceled node is in
> its cooldown, but the next pass can choose another node for the same work. To stop it,
> set `enabled = false`, reload the servers, **and then cancel the drain** with
> `norca node drain -disable <node>`: turning the rebalancer off starts no new drain, but
> lets a running one go on. To keep it from single nodes only,
> [protect](#the-guards) them; that cancels their rebalance drain too.

### Why does my job still wait?

`norca operator rebalancer status` lists the
[blocked work](/docs/commands/operator/rebalancer/status) of the last pass with a state
and a reason. The API and the web UI show the same.

| State | What it means | What you can do |
| --- | --- | --- |
| `planned` | A node is chosen for it. The reason says whether its drain started: `the drain was started`, `dry_run: the drain would start`, or why not, such as `max_concurrent_drains reached` or `not started: <namespace>/<job> group <group> fits on node <name> without a drain`. | Wait for the drain, or free a slot. |
| `held` | A node was drained for it already, or its drain runs (`the drain for it runs`). No other node is drained for it before `Held Until`. | See below. |
| `fits_now` | It fits on a node without a drain. That can be any ready and eligible node of the region that its job allows, also one of a pool or datacenter the rebalancer skips. | Mostly nothing: the scheduler places it when its evaluation runs. When it stays so for several passes, see below. |
| `fits_drained` | It fits on a node that is drained for other work, beside that work. | Wait for that drain. |
| `no_fit` | No drain makes room for it now. The reason counts the nodes that were checked by what is missing, for example `4 nodes checked, memory (3), its drain is refused: score_loss (1)`. | See below. |
| `not_checked` | The pass did not look for room for it. The reason says why. | See below. |

**`held`**, by its reason:

- `the drain for it runs`: wait for it. `norca node status` shows what is still on the
  node.
- `the node was drained for it`: the drain is over, and the work still waits. Either the
  scheduler has not placed it yet, or other work took the room.
- `the node was drained for it, but is not eligible`: nothing is placed on the node. Make
  it eligible with `norca node eligibility -enable <node>`, unless someone keeps it out
  on purpose.
- `the drain for it was canceled: <reason>`: the rebalancer gave the drain up. With
  `drain_timeout <duration> exceeded` the allocations did not leave the node in time:
  look at their [disruption budget](/docs/features/disruption-budget), their `migrate`
  block and their shutdown delays, and raise `drain_timeout` when they need that long.
  With `blocked evaluation of job <namespace>/<job>` a moved allocation found no place.
  When the text ends with `; the node is not eligible`, nothing is placed on the node
  either, as above.

To get a node before `Held Until`, [move one by hand](#moving-a-node-by-hand), or lower
`node_cooldown`; the time is never shorter than `drain_timeout`.

**`fits_now` for several passes** means that nothing has woken the blocked evaluation of
the job. The rebalancer does not do it either. Start a new one with
[`norca job eval <job>`](/docs/commands/job/eval) (with `-namespace` for a job outside of
the default namespace). It needs `submit-job`, and `read-job` to follow the evaluation;
without `read-job` add `-detach`, which only prints the ID of the evaluation. What the
command tells at the end:

- `finished with status "complete"`: the job has its allocations.
- `finished with status "complete" but failed to place all allocations:`: the room is gone
  again; the lines after it say what is missing.
- The evaluation stays `pending`: the servers do not process evaluations now, for example
  because the [evaluation broker is paused](/docs/commands/operator/scheduler/set-config).

**`no_fit`**, by its reason:

- `no node of its units may be drained: see the skips`: every node was ruled out before
  the checks of the scheduler. Either it is no candidate, or its allocations do not fit
  on the other nodes by CPU and memory alone. The [skips](#reason-kinds) say why for each
  node. The usual kinds are `not_opted_in`, `utilization` (above
  `max_candidate_utilization`, 0.4 by default), `cooldown` and `no_fit`. With `no_fit`
  the pool is too full to empty a node: it needs more capacity.
- `memory`, `cpu` or another check of the scheduler: the work does not fit even on the
  empty node. Compare what the group asks for with what a node offers.
- `its drain is refused: <kind>`: the work would fit, but the allocations of the node
  would not find a place (`no_fit`) or would lose too much (`score_loss`). `score_loss` is
  the usual one when the groups on the nodes
  [spread over the nodes](/docs/configuration/rebalancer#the-trigger-blocked): the default
  `max_score_loss` refuses the drain when every node with room runs one of the group
  already.
- `its drain would move work of a higher priority`: raise the priority of the waiting
  job, when it is the more important one.
- `<n> nodes wait for a later pass`: not all candidates had their turn yet.
- `not checked in <n> units: <reason>`, at the end: the work could run in more pools and
  datacenters, and these were left out, with the reason of the first.

**`not_checked`**, by its reason:

- `a pass checks only 10 works of a unit, this one in another pass`: its turn comes.
- `not simulated: the scheduler checks of the pass are used up`: other units used them.
  [One of the next passes](#the-planning-step) begins with this one.
- `<work> comes first in its unit`: a unit has one drain at a time.
- `the search of its unit ended with <work>, which gets no drain there: this one in another
  pass`: its turn comes.
- `unit <pool>/<datacenter> is skipped: <reason>`: the pool is not rebalanced now, for
  example because one of its nodes drains or it has fewer nodes than `min_pool_nodes`.
- `no ready node is in its node pool and datacenters`: no drain can help.
- `the scheduler has nothing to place` or `the job does not place its current version
  yet`: the job has all it asks for by now, or waits for a promotion or an approval.
- `a drain moves an allocation of its group`: known once that allocation has its new
  node.

**When the job is not in the list**, it has no blocked evaluation: see
[`norca job status`](/docs/commands/job/status), which shows a blocked placement with its
reasons, or it is a system or sysbatch job. The list keeps the first 200 works.

## Status

The leader keeps the status of the rebalancer: its mode, its **live**
configuration and its last pass.
[`norca operator rebalancer status`](/docs/commands/operator/rebalancer/status)
shows it, and [`GET /v1/operator/rebalancer`](/docs/api/operator/rebalancer)
returns it; both need `operator:read`. The
[web UI](/docs/features/web-ui) shows it as a card on the Servers page.

**Who sees the names of jobs.** The rebalancer works on the whole region, so what it tells
is not limited to the namespaces of a token. The status shows the jobs of every namespace,
with their groups, to any token with `operator:read`: in the plans, the reasons and the
blocked work. The [events](#events) and the meta of a drain on its node
(`norca.rebalance.reason` and `norca.rebalance.blocked_work`) show them to any token with
`node:read`.

| Mode | When |
| --- | --- |
| `off` | `enabled = false`, and nothing runs. |
| `supervising` | `enabled = false`, and the loop runs only to supervise and restore drains of the rebalancer. It stops by itself when none is left. |
| `dry_run` | `enabled = true`, `dry_run = true`. |
| `active` | `enabled = true`, `dry_run = false`. |

The last pass holds what that pass saw: when it ran, how long it took and its
error, with that of each cancel and restore that failed; the fragmentation of each node
pool in each datacenter; the blocked work with its [state](#why-does-my-job-still-wait),
with `trigger = "blocked"`; the plans, with the improvement, the expected moves and the change of their score; the running rebalance
drains
with `RequestedBy` for those of manual moves; the nodes in their cooldown, with
the accessor of their last drain and whether the rebalancer backed off from its
own drain; the
[replacements in another datacenter](#replacements-in-another-datacenter); and
the skips, with their kind and reason (up to 1000). The configuration is the one
in effect now, so after a reload it can differ from the settings of the last
pass, whose `DryRun`, `Supervising` and `Scope` are kept with it.

**The status does not block**: a request ignores the index of a blocking query,
so a client polls it. The status lives in the memory of the leader. After a
change of leader it has no pass until the first one of the new leader.

**A pass that panics does not end the server.** The error of the last pass says so, and
the rebalancer goes on with the next pass. Report it as a bug, with the stack from the log
of the server.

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
   shows the score of each allocation before and after, and the improvement. The
   `trigger` makes no difference for it. `-scope` sets the scope for this move. Under `dry_run = true` a move is refused unless it is a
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
applied. The events and the metric of the start come once the state shows that it
applied. A retry by hand while that drain runs is refused with `node_draining`;
check the status or `norca node status` first.

## Moving one allocation

[`norca alloc move <allocation>`](/docs/commands/alloc/move) (or
[`PUT /v1/allocation/:alloc_id/move`](/docs/api/allocations#move-allocation)) moves a
single allocation to a node (`-node`), to a datacenter (`-datacenter`) or to another node
of its datacenter. It needs `alloc-lifecycle` in the namespace, not `node:write`, so the
owner of a job can use it.

- **It is checked first, with the checks of the scheduler**, and refused with a kind and a
  reason when the replacement would not fit. The allocation then keeps running.
- **It is a move of the operator, not of the rebalancer.** It works with
  `enabled = false` and under `dry_run = true`, needs no opt-in, and neither the
  protection of a node nor its cooldown nor a limit of the
  [`rebalancer` block](/docs/configuration/rebalancer) stops it. It starts no drain and no
  cooldown, and the rebalancer does not supervise it.
- **The [disruption budget](/docs/features/disruption-budget) holds**, also with `-force`.
- **The target is a wish, not a reservation.** The replacement is placed there when the
  room is still free, and on another node otherwise. When no node has room any more, the
  allocation is stopped all the same, and its replacement waits until there is room.
- Its events are on the [`Rebalance` topic](#events), and the audit log has `Alloc.Move`.

The rebalancer can move the allocation again later, when the group opted in and the node
it runs on is chosen for a drain.

## Events

Every decision is published on the `Rebalance` [event
topic](/docs/api/events#additional-topics). The events are not written to Raft:
the leader that runs the rebalancer publishes them, so a subscription served by a
follower sees none of them. Subscribing needs `node:read`, as for the `Node` topic.

| Type | When |
| --- | --- |
| `RebalancePlanned` | The planner chose a drain, a manual move of a node was planned (a dry run, or before its start), or a move of one allocation was checked as a dry run. |
| `RebalanceSkipped` | A pool or a node was left alone, or a manual move of a node or of an allocation was refused; the `Reason` says why and `ReasonKind` gives its kind. A skip of a pass is published when a skip of a new kind appears for a pool, datacenter and node. |
| `RebalanceStarted` | A rebalance drain was started, by a pass or a manual move. Not in `dry_run`. |
| `RebalanceCanceled` | A rebalance drain was canceled; the `Reason` is the protection of the node (`node protected: norca.rebalance.protect = "true"`), a blocked evaluation of a job (`blocked evaluation of job <namespace>/<job>`) or `drain_timeout <duration> exceeded`, with the kinds `protected`, `blocked_evaluation` and `drain_timeout`. Not in `dry_run`. |
| `RebalanceRestored` | A node was made eligible after its completed rebalance drain. Not in `dry_run`. |
| `RebalanceDatacenterChanged` | An allocation a rebalance drain moved has its replacement in [another datacenter](#replacements-in-another-datacenter). Also while the rebalancer only supervises. |
| `RebalanceAllocMoved` | An operator [moved one allocation](#moving-one-allocation): the move was written. Where the replacement was placed is told by the events of the allocation. Also while the rebalancer is off. |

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
  reported too. An allocation moved with
  [`norca alloc move`](/docs/commands/alloc/move) is not: its operator chose the
  datacenter.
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
| `no_blocked_work` | With `trigger = "blocked"`: no blocked work waits for room in the unit, or the drain planned for another unit is enough for it; then the reason names that drain. |
| `protected` | The node is protected: a skip, a refused move, or the cancel of a running drain. |
| `cooldown` | The node is in its cooldown, or it was [drained for blocked work](#one-drain-for-one-work) that still waits. |
| `deployment` | A job on the node has an active deployment, or does not place its current version yet (canaries that were not promoted, or the approval gate). |
| `blocked_group` | A group on the node misses an allocation and has a blocked evaluation: the scheduler would stop its allocation and not try the replacement. Also a refused move of such an allocation. |
| `sysbatch` | A sysbatch allocation runs on the node. |
| `pinned` | An allocation is tied to the node ([the pins](#the-guards)). |
| `not_opted_in` | An allocation is of a group that did not opt in. |
| `utilization` | The node is used above `max_candidate_utilization`. |
| `no_allocation` | The node has no allocation to move. |
| `no_fit` | The scheduler could place an allocation on no other node within `max_target_utilization`; the reason names what stood against it, but not after the first look at CPU and memory only. Also for an allocation that gets no replacement, of a stopped job or a group scaled to 0. |
| `low_improvement` | The drain would not make the largest free block larger by [`min_improvement`](/docs/configuration/rebalancer#what-min_improvement-means). It is checked before the simulation, so such a node may fit nowhere either. |
| `would_grow` | The drain would make a free block smaller: `the largest free block of CPU would shrink` or `the largest free block of memory would shrink`. |
| `blocked_work_priority` | With `trigger = "blocked"`: the node runs work of a higher priority than all the blocked work it could make room for. The reason names both. |
| `blocked_work_no_fit` | With `trigger = "blocked"`: none of the blocked work would fit on the node after its drain. The reason is that of the first work. Also a start that was given up because the room was gone by then. |
| `score_loss` | An allocation would lose more of its score than [`max_score_loss`](/docs/configuration/rebalancer#what-max_score_loss-means); the reason names the allocation, the target and the part of the score that lost most. |
| `simulation_limit` | Not checked in this pass: the scheduler checks of the unit or of the pass [were used up](#the-planning-step), or other units have their turn first. The node has its turn in one of the next passes. |
| `not_in_unit` | The node is not one of the unit. |
| `max_concurrent_drains` | `max_concurrent_drains` is reached. |
| `restore_operator` | Not restored: the eligibility changed since the drain started, by an operator, or by the servers because the plans of the node were rejected. |
| `restore_client_away` | Not restored yet: the client of the node shut down and is not back. |
| `restore_changed` | Not restored: the node changed since the pass read it. |
| `dry_run_restore` | Not restored in `dry_run`. |
| `dry_run_cancel` | Not canceled in `dry_run`. |
| `start_changed` | Not started: since the pass read it, the node started draining or is no candidate any more, its allocations or their jobs changed, or the blocked work it is for does not wait any more, or fits on another node without a drain. |
| `cancel_changed` | Not canceled: the drain completed or changed since the pass read it. |
| `blocked_evaluation` | Canceled: the replacement of a moved allocation finds no place. |
| `drain_timeout` | Canceled: the drain ran past `drain_timeout`. |
| `node_not_ready` | A manual move: the node is not ready. |
| `node_draining` | A manual move: the node is draining. |
| `node_ineligible` | A manual move: the node is ineligible. |
| `dry_run_config` | A manual move: the rebalancer runs with `dry_run = true`, and the move is not a dry run. |

The refusal of a [move of one allocation](#moving-one-allocation) has kinds of its own
besides `deployment`, `blocked_group` and `no_fit`:
[the list](/docs/commands/alloc/move#why-a-move-is-refused).

## Metrics

The leader emits the metrics of the family `norca.rebalancer.*`; see the
[metrics reference](/docs/operations/metrics-reference#rebalancer-metrics). A
drain of a manual move counts in `norca.rebalancer.drains_started`. A pass with
`enabled = false` sets no fragmentation gauge. A move of one allocation is no drain and
does not count.

## Limits and status

- The fragmentation is measured by CPU and memory only. Where the allocations go
  is a forecast with the checks and scores of the scheduler
  ([what stays approximate](#what-the-rebalancer-takes-into-account)).
- It moves allocations of service jobs only, and only of groups that opted in. The
  [blocked work](#room-for-blocked-work) it makes room for can be of batch jobs too, and
  needs no opt-in.
- It works towards one large free block in each unit, not towards as few used nodes as
  possible.
- It drains one node at a time per unit, and at most `max_concurrent_drains` in
  the region.
- Nothing is reserved: neither the target of a move nor the room a drain makes for
  blocked work.
- The web UI shows the status and the origin of a drain, and starts no move.
