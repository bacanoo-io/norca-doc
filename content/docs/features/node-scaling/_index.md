---
title: "Node scaling"
linkTitle: "Node scaling"
weight: 11
description: "Capacity groups of nodes (NodeGroup objects) whose size the built-in autoscaler decides: for work that cannot be placed, for the headroom you ask for, and by checks on the allocated share of the group."
---

## What and why

The [built-in autoscaler](/docs/features/autoscaler) scales task groups. Node scaling gives it
the other half of the picture: how many **nodes** a node pool needs. A node that is added takes
minutes to start, so a cluster that only grows when work is already waiting makes the work wait; a
cluster that is sized by hand is either too small or too expensive.

Node scaling is built from three parts:

- a **node group** is an object of the kind [`norca.io/NodeGroup`](/docs/features/node-scaling/nodegroup):
  the nodes of one node pool in one datacenter (and, if you want, one node class), with a
  minimum of at least one node, a maximum and a **scale** (`spec.replicas`, the number of nodes it
  should have);
- the **built-in autoscaler** of the leader decides the scale: from the work that cannot be
  placed, from the **headroom** you ask for, and from **checks** on the group, and writes it to
  `spec.replicas`;
- an **operator** creates and deletes the machines to match the scale, through a
  **provider** application for a platform ([`norca.io/NodeProvider`](/docs/features/node-scaling/nodeprovider)).

> [!NOTE]
> **What is available today.** The decisions (the kinds, the policy derived from the objects, the
> trigger on blocked work, the headroom, the expanders, the dry run) and the operator,
> `norca-nodescaler` (the `nodescaler-operator` module), with its provider contract. There is no
> provider for a cloud yet: the node providers that exist are the `mock` and `docker` types of
> `norca-provider`, for tests.
> **Without a provider for your platform the scale is a recommendation**: use it with
> `enforce = false` and read the events, or let your own tooling (or a person, with
> `norca object scale`) act on `spec.replicas`.

## How the scale is decided

Every `NodeGroup` that is enabled and of the built-in engine becomes a scaling policy, derived
from the object each time the objects change. The policy is evaluated like the policy of a task
group, so the checks, the strategies (`target-value`, `threshold`), the evaluation interval, the
cooldown, the rate limit and the oscillation guard are the ones described on the
[autoscaler](/docs/features/autoscaler) page. The target is the object itself: the decision is
written to `spec.replicas` through the scale subresource, and the cooldown is read from the event
log of the object, so a new leader keeps it.

The checks of a group only **raise** its scale; a check that would lower it is ignored. **A group is
lowered by its `scale_down` block alone** (see [Scale down](#scale-down)), which keeps the protections
a scale down of nodes needs.

Besides the checks, three triggers act on the groups. They run every `interval` of the
[`node_scaling`](/docs/configuration/autoscaler#node_scaling-block) block (30 seconds by default).

```mermaid
flowchart TD
  LOOK(["Every node_scaling interval (30s), per region"]) --> WORK["Blocked work: blocked evaluations<br/>waiting for capacity, largest first"]
  LOOK --> DOWN

  subgraph UP["Raising a node group"]
    WORK --> CAND["Candidate groups: datacenter matches the job's<br/>datacenters (names and patterns), pool or spill,<br/>class, node size, distinct constraints"]
    CAND --> HEALTH{"Group healthy?<br/>operator conditions,<br/>a ready node"}
    HEALTH -->|"no machine can be made, its first node is not ready,<br/>or few are ready and another group can take it"| LEFT["Left out"]
    HEALTH -->|"yes"| ONWAY{"Fits a node that is<br/>already on its way?"}
    ONWAY -->|"yes"| PLACED["Counted on that node,<br/>no new node"]
    ONWAY -->|"no"| SPREAD["Where the job wants it first: datacenters<br/>below its spread share, its affinity"]
    SPREAD --> EXP["Expander of the pool:<br/>spread, fill, priority, weighted"]
    EXP --> LIMITS
    AHEAD["Ahead of the work: minimum, headroom,<br/>reserve for a datacenter loss"] --> LIMITS
    LIMITS{"Within the group maximum,<br/>pool max_nodes and max_step?"}
    LIMITS -->|"yes"| RAISE(["spec.replicas raised, status.decision written<br/>the operator creates the machines"])
    LIMITS -->|"no"| NOHELP["Cannot be helped"]
    LEFT --> NOHELP
    NOHELP --> TOLD["ScalingNodeBlocked event<br/>the policy of the task group is held: capacity"]
  end

  subgraph DOWNSG["Lowering a node group"]
    DOWN{"A group unneeded? Its nodes below utilization_below<br/>without one node, or only system jobs on them, or more<br/>empty nodes than the headroom; no blocked<br/>work could use it, for unneeded_for"}
    DOWN -->|"no"| KEEP(["Nothing"])
    DOWN -->|"yes"| PICK["The group furthest above its share of the pool<br/>(balance), else the unneeded group itself"]
    PICK --> PLACE{"Another place for the work<br/>of one of its nodes?"}
    PLACE -->|"no"| HELD(["Scale stays<br/>ScaleDownHeld"])
    PLACE -->|"yes"| VETO{"Operator vetoes?<br/>ScaleDownBlocked"}
    VETO -->|"yes"| BACK["Scale set back,<br/>retry after the veto time"]
    VETO -->|"no"| LOWER(["spec.replicas lowered by one<br/>the operator picks and drains a node"])
    LOWER --> SETTLE["Allocations migrate: the scale downs of their<br/>task groups are held (settling)"]
  end
```

The two ends of the picture are where node scaling meets the policies of the task groups: work
that cannot be helped holds the scale ups of its group (the reason `capacity`), and a node that is
drained leaves the groups on it unsettled, which holds their scale downs until the allocations run
again (see [how a policy decides](/docs/features/autoscaler#how-a-policy-decides)).

### Blocked work

Work that cannot be placed for want of capacity raises the scale of the groups that could take
it, **without waiting for the cooldown of the group**. Only a group with a ready node gets nodes for
work, see [work needs a ready node first](#work-needs-a-ready-node-first).

1. The unplaced allocations are packed, the largest first, into virtual nodes of the size of a node
   of the group (`status.allocatable`, or `spec.node.capacity` less `spec.node.reserved`), without
   the `system` jobs that will run on it. Four allocations of 6 GB on nodes of 8 GB need four
   nodes, not three.
2. Allocations that cannot share a node with their own kind, because of `distinct_hosts` or a port
   by number (a proxy on ports 80 and 443), get a node each, however small they are. The room
   that is left on these nodes is used by other work, also by such work of other jobs.
3. Work that can go to several groups (a job with several datacenters) is split between them by
   the **expander**: `spread` (the group with the fewest nodes, the default), `fill` (the fullest
   group below its maximum), `priority` (the lowest `priority`) or `weighted` (by `weight`). It is
   set for the region and can be overridden for a pool.
4. A `distinct_property` on `${node.datacenter}` or `${node.pool}` is respected: the live
   allocations of the job are counted by the value of their node, a group whose value has no room
   left gets no work, and the work is capped at the room that the groups of a value have together.
5. **Nodes that were asked for and have not joined yet** (`status.joining`) are empty room for the
   work, filled first. The same work is therefore not asked for twice, however the expander
   splits it at the next look, also when
   [the nodes take long](/docs/features/node-scaling/nodegroup#the-join-of-the-nodes).
6. A job of a node pool uses the groups of that pool. A job that may run in **any** pool (`node_pool = "all"`) grows no group by default; the groups with `spill = true` are the ones it may grow, in the datacenters it names. An event says so when no group allows it.
7. A constraint on `${node.class}` leaves out the groups whose class fails it, and so does the
   scheduler: a group whose nodes are all of a class it found ineligible for the work gets none.
8. **Only work that a new node can take is demand.** Its datacenter had no node to try, or a node
   passed every check and only its free resources were short. When every node was filtered out
   for a reason that a new node would have too (an attribute or `meta`, a driver, a device, a
   volume, a network, a `colocate` or `separate` rule), no node is added: the work is unverifiable.
   A group with only [machines of your own](#your-own-machines) still gets its first node.
9. An allocation that reserves cores (`resources.cores`) is sized with the MHz of one core of the
   group's nodes.
10. `spec.replicas` is raised by what is left, within the `max` of the group and the `max_nodes` and
    `max_step` of the pool. The checks of a group keep to the limits of the pool too.

**A group whose new nodes do not take the work they were added for is given up for this work**, and
a `ScalingNodeBlocked` event says so. Another group that can take it is tried, with one node first. See
[work that a new node does not take](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take)
for how long this holds and what to do. Nodes that the provider does not make within 2 minutes are
not asked for again: another group takes the work when one can (see
[blocked work](/docs/configuration/autoscaler#blocked-work)).

The scale of a group is written only when it is still the one the decision was made on; a
decision made on an older scale is made again at the next look.

When the nodes the group has are not known (an operator does not report them and the cluster gauges
cannot be read), **the group is left alone**: without that number the nodes on their way cannot be told
from the ready ones, and the work would be asked for again at every look.

### Work needs a ready node first

**A ready node shows what the machines of a group are**: their size, drivers and devices, and that
they join at all. So work buys nodes only beside one:

| What the group has | What it gets for work that waits |
| --- | --- |
| A ready node of its own | All the nodes that the work needs, up to `max`. |
| No ready node yet, as its first one is on its way | Nothing more than its minimum. The rest follows when the first node is ready. |
| Only nodes that are down | Nothing beside them. The operator replaces one after the other, and work gets more nodes once one is ready. See [when all nodes are down](/docs/features/node-scaling/nodegroup#when-all-nodes-are-down). |
| Only [machines of your own that stand by](#your-own-machines) | One node, in one group, and the rest when it is ready. |
| Ready nodes that all have something broken (a driver, a device, a CSI plugin) | One node to try. It can be none when a machine of your own stands by, see [a broken first node](#a-broken-first-node). |

Until then a `ScalingNodeBlocked` event at the group and the reason at the job say what the work
waits for. **A burst of work on such a group therefore gets its nodes one join later.** Keep a
[base](#a-base-that-is-always-there) where that is too long.

### Headroom

**`headroom_nodes` is the number of whole, empty nodes that stand ready** beside the work, so that new
work starts at once. When work takes one, the next is bought. `headroom_percent` keeps a share of
free capacity, wherever that is on the nodes. A group that sets both keeps both. See
[a base that is always there](#a-base-that-is-always-there) for examples, and
[Headroom](/docs/configuration/autoscaler#headroom) for what counts.

**The headroom of a group looks at its own datacenter.** A pool can also keep a reserve for the loss
of a whole datacenter ([`reserve_datacenter_loss`](/docs/configuration/autoscaler#reserve-for-the-loss-of-a-datacenter),
off by default): every group keeps free the share it would get of the work of another datacenter of
the pool, so the work of a datacenter that is lost is placed at once, without waiting for machines.
For three datacenters that is half more capacity than the work needs.

### Scale down

A group with a `policy.scale_down` block loses one node at a time; **a group without it is never
lowered by the autoscaler.** The scale is lowered by one when, for `unneeded_for` (10 minutes by
default) without a break:

- no blocked work could use the group;
- the group has all its nodes (none joining, none being removed) and is above its `min`;
- its allocated share **without one node of the group** is below `utilization_below` (40% by
  default): three nodes at 20% are 30% on two nodes, so one may go; three nodes at 30% are 45%.
  A group on whose nodes only `system` jobs run may lose a node whatever they take, and so may a
  group with more empty nodes than its headroom. A group with `utilization_below = 0` is never
  lowered for its own use;
- what is left without that node still covers the headroom, and the reserve for the loss of a
  datacenter where the pool keeps one;
- `delay_after_add` (10 minutes by default) has passed since the scale was last raised, and the
  group is not in its cooldown;
- the operator does not hold it (the condition `ScaleDownBlocked`, until its `retryAfter`);
- **the scheduler finds another place for the work of a node of the group.** One allocation that
  cannot move keeps its node, not the group: another node goes. When no node may go, the condition
  `ScaleDownHeld` says why.

One group of a node pool is lowered at a time, and the pool waits while a node of it is being
removed. **The group that gives the node is the one furthest above its share of the pool**, when it
is at least a node above it and may be lowered; otherwise the unneeded group itself (among several,
the one with the most nodes). After a datacenter was lost and came back, the unneeded group is the
returned, empty one: lowering a group that grew instead moves the work back, a node at a time (see
[`balance`](/docs/configuration/autoscaler#scale-down)). With the expanders `fill` and `priority` it is
always the unneeded group. **The decision
is only the number: the operator chooses the node, drains it and deletes its instance.** When no node
of the group may go, the operator sets `ScaleDownBlocked` with a `retryAfter` time, and the
autoscaler sets the scale back to the nodes the group has, so the two do not pull the number up and
down. A new leader goes on with the wait of `unneeded_for`.

**A group with several nodes too many waits for `unneeded_for` once.** The wait goes on while a node
of the group is removed and through the cooldown after it, as long as the group still has one too
many. So the next node goes when the cooldown (5 minutes by default) is over. When the nodes are used
again in between, blocked work needs the group, or the scale is raised, the wait begins again.

### How the times fit together

The defaults fit each other. When you change one, keep these rules:

| Rule | Defaults | Otherwise |
| --- | --- | --- |
| `join.slow_after` is shorter than `join.deadline` | 5 and 15 minutes | A node is given up before it is taken for a slow one. |
| `join.deadline` is not longer than `repair.after` | 15 and 15 minutes | A node that only restarts is replaced, by one that may take longer to join than it was away. |
| [`settle_timeout`](/docs/configuration/autoscaler#autoscaler-parameters) is at least `join.deadline` and 5 minutes | 20 minutes | A task group is scaled down while the node that it waits for is still to join. |
| `cooldown_on_scale_up` of a task group is not longer than its `cooldown`, and that not longer than `unneeded_for` of the node groups | 2, 5 and 10 minutes | Nodes are given back before the count of the task groups has come to rest. |

`join.slow_after` belongs above the time that your machines usually take to join: with less, more
machines are bought for new work than it needs. The
[`progress_deadline`](/docs/job-specification/update#progress_deadline) of a job need not be longer
because of node scaling: it does not end while the job waits for a node that is on its way.

### Machines that boot slowly

Some machines, physical servers for example, take 15 minutes to boot. With the defaults a node that only restarts
can then be taken for dead and replaced, and a new one can be given up before it joins. **Recommended for
machines that take up to about 15 minutes:**

| Setting | Default | Recommended | Where |
| --- | --- | --- | --- |
| `join.slow_after` | 5 minutes | 18 minutes | node group |
| `join.deadline` | 15 minutes | 25 minutes | node group |
| `repair.after` | 15 minutes | 25 minutes | node group |
| `settle_timeout` | 20 minutes | 30 minutes | [`autoscaler`](/docs/configuration/autoscaler#autoscaler-parameters) block of the servers |

In the node group:

```hcl
join {
  slow_after = "18m"
  deadline   = "25m"
}

repair {
  after = "25m"
}
```

- For slower machines raise all four, and keep the rules of the table above.
- **A node that is really dead is replaced later too**, so set this only for the groups with slow machines.
  `settle_timeout` is one for all groups.
- Before a planned restart, [drain the node](/docs/commands/node/drain): its work then runs elsewhere while the
  machine boots.

## A base that is always there

**A node group always has at least one node.** How many nodes are there before any work comes is set
with two fields of the [node group](/docs/features/node-scaling/nodegroup#spec):

| Field | Meaning |
| --- | --- |
| `min` (1 by default) | The nodes that are there at least, with or without work on them. |
| `headroom_nodes` (0 by default) | The nodes that stand ready **and empty**, beside those with work. |

An empty node counts for both. With `min = 1` and `headroom_nodes = 2` a group without work has 2
nodes, and a group whose work fills 5 nodes has 7.

**The price of a headroom is the nodes that stand empty**, all day long. Two ways to pay less: set it
for the [hours that need it](#more-nodes-at-certain-times), or let
[machines that you have anyway](#your-own-machines) be the base.

There are two ways to have a base, alone or together:

| | Your own machines | Machines at the provider |
| --- | --- | --- |
| Who makes them | You install the node and name the groups in its `meta`. | The group makes them as soon as it exists, without waiting for work. |
| Set with | `norca.scale_standby` in the configuration of the client | `min` and `headroom_nodes` of the group |
| Bought nodes while no work waits | None, when your machines cover both numbers | `min`, or the headroom when it is more |
| Removed by the scaling | Never | By `policy.scale_down`, never below `min` |

### Your own machines

A node that no provider made can stand by for node groups. It names them in the
[`meta`](/docs/configuration/client#client-parameters) of its client:

```hcl
client {
  enabled   = true
  node_pool = "workers"

  meta {
    "norca.scale_standby" = "workers-dc-a"
  }
}
```

The group needs no further setting:

```hcl
kind = "norca.io/NodeGroup"
name = "workers-dc-a"

spec {
  pool       = "workers"
  datacenter = "dc-a"
  min        = 1
  max        = 10
  provider   = "hetzner-eu"
  enforce    = true

  policy {
    scale_down {
      unneeded_for = "15m"
    }
  }
}
```

While your node is ready, this group buys nothing. When work comes that has no room there, it buys one
node, and the rest of what the work needs when that node is ready. When the work is gone, the bought
nodes go again.

- **The node must be ready and eligible, and in the node pool and datacenter of the group.** Its class
  and its size are not compared.
- **It counts for `min`, and for the headroom while no work is on it.** It does not count for `max`, nor
  for `max_nodes` of the pool, and `replicas` of the group does not include it.
- **The scaling never drains, replaces or removes it.**
- **The scheduler treats it like any other node of the pool.** Work is not kept off it.
- **When it is down, drained or ineligible, the group buys its minimum** at the next look. When the node
  is back, the bought one goes again, but only after your node was ready for an hour without a break,
  and then by the rules of `scale_down`. Without that block the bought node stays.
- The mark can be set at run time too, with
  [`norca node meta apply`](/docs/commands/node/meta/apply), which needs `node:write`.

**Your node can be another kind of machine than those of the provider.** Work that needs what it does not
have, such as a GPU, buys the first node of the group, and the rest when that one is ready. When the
bought node refuses the work too, for 2 minutes, the group is
[given up for it](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take). No node is bought
for work that no new node can help: it names a certain node, its CSI volume is missing or in use, or it
has a required `colocate` rule.

**Limit:** work with `distinct_hosts` that also needs a device, or has a `distinct_property` on an
attribute, can stop at the first bought node. Your node refuses it for the device and the bought one for
`distinct_hosts`, so nothing shows that a third would help: of three allocations one runs. Set a higher
`min` for such a group.

#### A broken first node

**It stops further ones.** While a machine of your own stands by, the group gets no other node for any
work **for 24 hours**, and then one to try, when the node that it bought

- did not join, or
- is ready, but a driver, a device or a CSI plugin of it is broken, and no node of this template has run
  service or batch work yet. **A node that ran work is no broken image**: the group grows on, though
  something else on that node is broken.

A new template ends it at once, and so does a sound node of the group. After a repaired image under the
same name raise `rolling.generation`. The minimum and the headroom are not held by it. The event at the
group and the reason at the job name the time.

#### One machine for several groups

Separate the names with commas:

```hcl
meta {
  "norca.scale_standby" = "workers-dc-a, batch-dc-a, reports-dc-a"
}
```

**The node counts in full for each group that it names.** With `min = 1` and `headroom_nodes = 1` in each of
the three groups, one machine is the base of all of them, and nothing is bought.

**When work takes the node, it is taken for all of them:** it still counts for the `min` of each group,
but no longer for the headroom, so each of the three groups buys one node to stand by. When the node
goes down, each group buys its minimum. Give the shared node to groups that are rarely busy at the same
time, and use a second one when that is too much.

A name that does not count (there is no such group, the group is in another pool or datacenter, or a
provider made the node) gives one `ScalingNodeBlocked` event that names the group. The other names of the
list count all the same.

### Machines at the provider

Without machines of your own the group makes its base itself:

```hcl
kind = "norca.io/NodeGroup"
name = "workers-dc-a"

spec {
  pool       = "workers"
  datacenter = "dc-a"
  min        = 2
  max        = 10
  provider   = "hetzner-eu"
  enforce    = true

  headroom_nodes = 2

  policy {
    scale_down {
      unneeded_for = "15m"
    }
  }
}
```

The group buys `min` as soon as it exists, and what the headroom needs beyond that when the first node is
ready:

| Work | Nodes |
| --- | --- |
| None | 2, both empty |
| 3 nodes full | 5: 3 with the work, 2 empty |
| None again | back to 2, one node after the other |

### Both together

Your own nodes count first, and the provider fills what is missing. With the group above and one node of
your own that names it:

| Work | Your node | Nodes of the group |
| --- | --- | --- |
| None | 1, empty | 1, empty |
| 3 nodes full | 1, with work | 4: 2 with work, 2 empty |

### More nodes at certain times

A [window](/docs/features/node-scaling/nodegroup#scheduled-windows) of `schedule` sets `min`, `max`,
`headroom_nodes` and `headroom_percent` for a time. **Times are UTC.** This group has one node at night
and at the weekend. During business hours it has at least three nodes, and two empty ones beside the work:

```hcl
spec {
  pool       = "workers"
  datacenter = "dc-a"
  min        = 1
  max        = 10
  provider   = "hetzner-eu"
  enforce    = true

  # Monday to Friday, 05:30 to 17:00 UTC.
  schedule "business-hours" {
    start          = "30 5 * * 1-5"
    end            = "0 17 * * 1-5"
    min            = 3
    headroom_nodes = 2
  }

  policy {
    scale_down {
      unneeded_for = "15m"
    }
  }
}
```

- **Start the window earlier than the work**, as a node takes minutes to join.
- **UTC knows no summer time.** An office that opens at 08:00 in Central Europe opens at 07:00 UTC in
  winter and at 06:00 UTC in summer; the window above starts early enough for both.
- **The end needs `policy.scale_down`.** With it, the nodes that stand empty beyond the headroom go
  one after the other, also when the others are busy. Without it they stay.

The number can also be smaller than that of the group: `headroom_nodes = 0` in a window for the night
turns the standby off.

### What to expect

- **A headroom can lead to a few more purchases.** When a node of another group is removed, the scheduler
  can put its work on a node that stands ready, though a busy node had room too. The group then buys the
  next one. It buys at most as many nodes in this way as left the other groups.
- **A group with only lightly used nodes is not packed onto fewer** when that would take a node from the
  headroom.
- **A broken node is not standby.** It is replaced once. When the newest nodes, twice as many as wanted,
  are all broken, the group buys no more for the headroom until one is ready, and a
  `ScalingNodeBlocked` event says so.

## Dry run

**A group is a *dry run* until you set `enforce = true`.** A decision is then recorded in the event
log of the object (`norca object events norca.io/NodeGroup <name>`, reason `ScalingDryRun`, once
for the same decision) and **`spec.replicas` is not changed.** Run a group this way first and compare
the decisions with what you expect.

## Events and metrics

Decisions and the reasons for not deciding are events of the `Scaling` topic of the
[event stream](/docs/features/event-stream):

| Event | Meaning |
| --- | --- |
| `ScalingDecision` | The scale of a group was changed (`Check` is `blocked-demand`, `headroom`, the name of a check, `scale-down`, or `scale-down-veto` when a vetoed scale down is set back). |
| `ScalingNodeBlocked` | Work is not helped by more nodes: every group that could take it is at its maximum, a limit of the pool, the size of a node is unknown, no group fits, a group has no ready node, a group was given up for the work, or a group waits for nodes that the provider does not make. Also when the nodes for the headroom are all broken, and when a node names a group in `norca.scale_standby` for which it does not count. With the `Direction` `down`: a group is not lowered, because the work of its nodes has no other place. `Reason` says which. |
| `ScalingNodeAllocationTooLarge` | An allocation does not fit an empty node of a group; the job and the group are named. |
| `ScalingNodeUnverifiable` | The work is blocked by a check that cannot be shown to pass on a node that does not exist yet: a constraint on a `meta` key or an attribute, or a reason of the scheduler that a new node would have too (a driver, a device, a volume, a network, a `colocate` or `separate` rule). No node is added for it; the fix is in the job, or a higher `min` where [your own machine](#your-own-machines) differs from those of the group. |

The last three are raised when the reason appears or changes, not at every look. The demand that
cannot be placed is in the [cluster gauges](/docs/configuration/metrics_store) of the metrics store:
`norca.cluster.blocked_cpu_mhz`, `blocked_memory_mb`, `blocked_evals`, `blocked_allocs_exclusive`
and `blocked_unverifiable`, per datacenter and node pool; the allocated share and the ready nodes
per datacenter, node pool and node class are the other cluster gauges. The built-in source
`norca` of the autoscaler serves them to the checks of a group, with the pool, datacenter and
class of the group as defaults:

```hcl
policy {
  check "allocated" {
    source = "norca"
    query  = "cluster.cpu_allocated"
    strategy "target-value" { target = 70 }
  }
}
```

## Example

Two groups of the pool `workers`, in two datacenters, scaled from blocked work and a headroom of
one node. Both are a dry run until you are happy with the decisions:

```hcl
kind = "norca.io/NodeGroup"
name = "workers-dc-a"

spec {
  pool       = "workers"
  datacenter = "dc-a"
  min        = 1
  max        = 10
  replicas   = 3
  provider   = "hetzner-eu"
  enforce    = false

  headroom_nodes = 1

  node {
    capacity {
      cpu    = 4000   # MHz
      memory = 8192   # MB
      disk   = 40000  # MB
    }
    reserved {
      cpu    = 100
      memory = 256
    }
  }
}
```

```shell
$ norca object apply workers-dc-a.hcl
$ norca object events norca.io/NodeGroup workers-dc-a
```

In the server configuration, spread the work between the groups and cap the pool:

```hcl
autoscaler {
  enabled = true

  node_scaling {
    expander = "spread"

    pool "workers" {
      max_nodes = 12
      max_step  = 3
    }
  }
}
```

## How the operator runs

The operator is a [controller](/docs/features/operator-framework/controllers) of the operator
framework, run as a job (the `nodescaler-operator` module), and it follows the
[rules for where a controller runs](/docs/features/operator-framework/controllers#where-to-run-a-controller):

- **One operator per region.** Node groups belong to a region, and so does the operator that
  serves them. Another region has an operator of its own.
- **Two instances, one at work.** The module runs 2 instances on different nodes
  (`count`, with `distinct_hosts`) and, where there are several, in different datacenters (a
  `spread`): when a datacenter is lost, nodes are needed in the others, and an operator that went
  with it would add none until it is placed again. With leader election (`-leader-election`, on by default) only
  the leader reconciles the groups and sweeps the orphans; the other keeps its cache current and
  takes over when the leader is gone. A third instance is one more standby, not more throughput.
- **A deposed leader changes nothing.** A leader that was paused or cut off can still be in the
  middle of a reconcile when the standby takes the lease. Right before every create and delete of
  an instance, every drain, eligibility, purge or meta change of a node, every status write and
  event, and the removal of the finalizer, the operator checks that its lease cannot have passed
  to the other instance (the
  [fence](/docs/features/operator-framework/controllers#fencing-side-effects) of the controller
  SDK); when it can, the call is not made, and nothing of that reconcile reaches the status. **A
  create is idempotent by its request ID** (`<region>/<group>/<number>`, from the status and the
  listed instances): a create asked again, by the same leader after a lost answer or by a new
  leader that read the same status and listing, gets the instances of the first one, not new ones.
  A request the provider answered stays in the status (`status.pendingRequests`) until the listing
  shows its instances, and they count meanwhile, so a listing that lags behind a create brings no
  second request either: see
  [instances the provider does not list yet](/docs/features/node-scaling/nodegroup#instances-the-provider-does-not-list-yet).
- **What is shared out:** the [join endpoint](/docs/features/node-scaling/nodegroup#nodes-that-make-their-own-keys)
  runs on every instance, so the joins and the renewals of the certificates of the nodes are served
  by any of them; the one-time tokens are written check-and-set, so it does not matter which one a
  node reaches.
- **More work on the leader:** `-workers` (2 by default) is how many groups the leader reconciles at
  the same time. One group is never reconciled by two workers at once, so raise it when there are
  many groups. The module does not set it: add the flag to the arguments of the job to change it.
- **Its own namespace, no `raw_exec` nodes.** Like the other
  [operator modules](/docs/rigger/norca-registry#operator-modules), the job runs in the
  namespace of its release (`norca-system`, which must exist) and keeps off nodes with the `raw_exec`
  driver. It reads the Variables under `nodescaler/` (the bootstrap with the key of the node CA,
  the network ranges, the provider tokens) in the namespace of its job unless `variables_namespace`
  names another one, so the deployer must write them there too
  ([`node_scaling.namespace`](/docs/deployer/configuration#node_scaling)).

- **The provider is one instance.** A second one would not be a standby: a registration has one
  endpoint, and the heartbeat of the other instance would hide that the endpoint is dead. What makes
  a provider survive the loss of its node or its datacenter is being placed again, so its job must
  be allowed in at least two datacenters (the `norca-provider` module refuses a single named
  datacenter unless `allow_single_datacenter = true`). Until it runs again, the groups of the
  provider get no blocked work: no machine could be made for them.

**Limits that follow from it:**

- The reconciling of a region does not scale out: it is one process, and adding instances does not
  divide it. What helps a region with many groups is more `-workers` on the leader.
- **Do not run two operators for one region without leader election (`-leader-election=false`).** The
  status writes are check-and-set and the requests to a provider can be repeated, so nothing breaks
  at once, but both would act on the same groups: their writes would conflict and be retried, and
  two of them could decide about the same node during a replacement or a drain. Without leader
  election there is no fence either.
- When the leader is lost, nothing is reconciled until the standby has the lease (20 seconds by
  default); the state is in the objects, the nodes and the provider, so the new leader goes on
  from there.

## Limits

**Each group costs at least one node.** With several groups in a pool, a `max_nodes` below the sum of
their minimums leaves some groups without a node: they are served in the order of their names, and an
event names the limit for the others. Where one machine is enough for several groups, let
[one of your own](#one-machine-for-several-groups) stand by for them.

**Work that found no place on a new node** gets the next one only after a change, and then at most one
in an hour. A new version of the job with another image is not such a change. See
[work that a new node does not take](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take).


**A replaced node can still run its work.** When the network between a datacenter and the servers is cut
for longer than `repair.after`, a node there is replaced though its machine may be running. The servers do
not see the work on it, and the same work can run elsewhere until the machine is deleted. When half or more
of the group is cut off it is one node at most until a replacement is ready. For work that must not run twice, set
[`stop_after_client_disconnect`](/docs/job-specification/group#stop_after_client_disconnect) in its group, so
that the client stops it, or a `repair.after` longer than the cuts that you expect. See
[when all nodes are down](/docs/features/node-scaling/nodegroup#when-all-nodes-are-down).

**The machines of a group are taken to be alike.** The size is one for the whole group, the newest node
stands for the `system` jobs that run on a new one, and the node with the most devices for its devices.
Make one group for each type of machine.

**A machine that changes without the template** is not noticed: raise `rolling.generation`. See
[machines that change without the template](/docs/features/node-scaling/nodegroup#machines-that-change-without-the-template).

**A drain without a deadline can hold the scale down of the region.** See
[give a drain a deadline](/docs/features/node-scaling/nodegroup#give-a-drain-a-deadline).

Further limits:

- The groups of one node pool and datacenter must not overlap: use one group without `node_class`,
  or groups with different classes.
- A job fixed to one datacenter stays blocked until its owner changes the job or raises the group;
  **the scaler never moves work between datacenters.**
- A constraint of a job on `${node.class}` is checked against the `node_class` of each group, the way the scheduler checks it, with `=`, `!=`, `regexp`, `set_contains`, `set_contains_all`, `set_contains_any`, `is_set` and `is_not_set` (the class of a node is always set, even when it is empty). The nodes of a group without `node_class` have no class. Other operators, and a value that is itself a property of a node (`${meta.class}`), cannot be checked ahead of time and are reported like an unverifiable constraint.
- The autoscaler lowers the scale of a group, but choosing, draining and deleting the node is the
  work of the operator; until the operator does it, `spec.replicas` stays below the nodes the group
  has and the pool waits.
