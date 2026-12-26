---
title: "NodeGroup"
linkTitle: "NodeGroup"
weight: 1
description: "Reference of the cluster-scoped kind norca.io/NodeGroup: the fields of the spec, the status, the rules and what writes what."
---

A `NodeGroup` is a [custom object](/docs/features/operator-framework/object-kinds) of the kind
`norca.io/NodeGroup`. It is **cluster-scoped** (it has no namespace) and local to the region.
The core registers the kind when a server becomes leader; its definition cannot be changed or
deleted through the API. Objects are managed with `norca object apply`, `get`, `list`, `delete`,
`events` and `scale`, and need an [object rule](/docs/features/operator-framework/object-kinds)
of the kind in the ACL of the token.

See [Node scaling](/docs/features/node-scaling) for how the groups are used.

## Spec

Fields marked *operator* are used by the operator that creates the machines
([how it runs](/docs/features/node-scaling#how-the-operator-runs)); the autoscaler does not read them.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `pool` | string, required | | The node pool of the nodes of the group. Cannot be changed. |
| `datacenter` | string, required | | The datacenter of the nodes. Cannot be changed. |
| `node_class` | string | | Only nodes of this class belong to the group. Cannot be changed. |
| `enabled` | bool | `true` | A disabled group is left alone. |
| `enforce` | bool | `false` | `false`: decisions are dry runs (events only). `true`: they are written to `replicas`. |
| `engine` | `builtin` or `external` | `builtin` | `external`: an external autoscaler owns the group; the built-in one leaves it alone. |
| `replicas` | integer | | The scale: the number of nodes of the provider the group should have, at most `max`. Written by the autoscaler, by a person or tool (`norca object scale`). Below the minimum it is [raised](#the-minimum-and-replicas). |
| `min` | integer, at least 1 | `1` | The fewest nodes, [machines of your own](/docs/features/node-scaling#your-own-machines) that stand by for the group included. |
| `max` | integer, at least 1, required | | The most nodes of the provider. |
| `schedule` | map of windows | | Recurring windows that change `min`, `max` and the headroom for a time, see [scheduled windows](#scheduled-windows). |
| `priority` | integer | `0` | For the `priority` expander: lower is tried first. |
| `weight` | integer, at least 1 | `1` | The share of the group in its pool: for the `weighted` expander, the [balance](/docs/configuration/autoscaler#scale-down) of the scale down and the [reserve](/docs/configuration/autoscaler#reserve-for-the-loss-of-a-datacenter) for the loss of a datacenter. |
| `headroom_nodes` | integer | `0` | Keep this many whole nodes ready without work on them, see [the headroom](/docs/configuration/autoscaler#headroom). |
| `headroom_percent` | number, 0 to 100 | | Keep free capacity worth this share of the nodes of the group, wherever it is on them. With `headroom_nodes` set too, both are kept. |
| `spill` | bool | `false` | Let work of a job that may run in any node pool (`node_pool = "all"`) grow this group, whatever its pool is. |
| `provider` | string | | The `NodeProvider` that creates the nodes. Required unless `engine` is `external`. *operator* |
| `group` | string | | The provider's name of the zone or group. *operator* |
| `network` | CIDR | | The range of the nodes. *operator* |
| `node.capacity` | `cpu` (MHz), `memory`, `disk` (MB) | | The size of one node, for groups whose provider does not report it. Used to size requests. |
| `node.reserved` | `cpu`, `memory`, `disk` | | Reserved by the agent: allocatable is capacity less reserved. |
| `node.meta`, `node.attributes` | map of strings | | The meta and attributes a new node will have. *operator* |
| `node.parameters` | object | | Parameters for the provider (machine size, image). *operator* |
| `rolling` | object | | Replacement of nodes: `mode` (`auto` or `paused`), `generation`, `max_node_age`, `max_unavailable` (at least 1), `max_surge`, `jitter`. *operator* |
| `repair` | object | | Replacement of nodes that are down: `enabled` (`true`), `after` (`15m`) and `retry_after` (`1h`, from `10m` to `24h`), see [the repair of nodes](#the-repair-of-nodes). *operator* |
| `deletion` | object | | `policy` (`drain`, `orphan` or `terminate`) and `drain_timeout`. *operator* |
| `edge` | object | | `min_shutdown_delay` (30 seconds by default): an instance behind a load balancer with a shorter `shutdown_delay` raises `ShortShutdownDelay` when its node leaves. *operator* |
| `join` | object | | `deadline` (`15m`), `slow_after` (`5m`), `max_failures` (3), `retry_after` (`1h`, from `10m` to `24h`) and `resume_generation`, see [the join of the nodes](#the-join-of-the-nodes), and `key_store` (`file`, `tpm` or `auto`: where the nodes keep their keys, [in the TPM](#keys-in-the-tpm) or in a file; unset, the operator's `join_key_store`). *operator* |
| `policy.evaluation_interval` | duration | server default | How often the checks run. |
| `policy.cooldown` | duration | server default | The wait after a change, for the checks, the headroom and the scale down. A raise takes the whole time too, as a node takes minutes to join. |
| `policy.check` | map of checks | | Checks on the group, see below. They only raise the scale. |
| `policy.scale_down` | object | | Lowers the scale; without it the autoscaler never does. `unneeded_for` (`10m`), `delay_after_add` (`10m`), `utilization_below` (percent, `40`), see [scale down](/docs/features/node-scaling#scale-down); `selector` (`least_busy` or `empty`) and `drain_deadline` *operator*. |

Durations are written as numbers with `s`, `m`, `h` or `d`: `30s`, `15m`, `1h30m`, `45d`.

### The minimum and `replicas`

**A node group has at least one node**, which shows what its machines are. `min` and `max` below 1 are
refused, also in a window. A 0 that is stored already is read as 1, and the group can still be written.

**The autoscaler raises `replicas` to the minimum at its next look**, without work and without waiting for
the cooldown. So `replicas = 0` written by hand becomes 1 again. With `enforce = false` it only reports
this, as every decision. To have no node at all, delete the group.

**A group without `replicas`** gets no instance until the autoscaler writes the number, and none is
removed; the message of the condition `Provisioned` says so. **With `enforce = true` and the autoscaler
of the servers switched off (`autoscaler { enabled = false }`) nobody writes it, so the group stays
empty** until you set it with `norca object scale`. With `enforce = false` or `engine = "external"` a
missing `replicas` is `min`.

`replicas` counts the nodes of the provider only. When machines of your own stand by for the group,
they are taken off the minimum: with `min = 1` and one such node, `replicas` is 0.
`policy.scale_down` lowers a group to the same number, never further.

### Checks

`policy.check` is a map from the name of a check to its settings. It has the same meaning as a
`check` of a task group policy:

| Field | Meaning |
| --- | --- |
| `source` | The source of the metric, for example `norca` (the cluster gauges). |
| `query` | The query of the source, for example `cluster.cpu_allocated`. |
| `query_window` | The range of the query. |
| `query_max_age` | How old the newest point of the query may be, `5m` by default: an older one is no value. A value below 3 evaluation intervals is raised to that. It has no effect on the source `norca`. |
| `metric_scope` | `instance` (the default) or `group`: [what the value is about](/docs/features/autoscaler#what-a-value-is-about), with the nodes of the group as its instances. Leave it out for the source `norca`, whose scope is known: such a check fails, and the status of the policy says why. |
| `strategy` | Exactly one strategy with its settings: `strategy "target-value" { target = 70 }`. |
| `on_error` | `fail` or `ignore`. With `ignore`, the default, a check without a value is left out, and the others still raise the group. |

### Scheduled windows

`schedule` is a map from the name of a window to its settings. While a window is active, its `min`
raises the minimum of the group, its `max` lowers the maximum, and its headroom **takes the place** of
that of the group, also when it is smaller. A window needs at least one of the four:

| Field | Meaning |
| --- | --- |
| `start` | When the window opens: a cron expression of five fields (minute, hour, day of month, month, day of week), in UTC. Required. |
| `end` | When it closes, a cron expression. Exactly one of `end` and `duration`. |
| `duration` | How long it stays open after each `start`, for example `12h` or `2d`. |
| `min` | The minimum of the group while the window is open: at least 1, at most `max` of the group. |
| `max` | The maximum of the group while the window is open: at least 1, and at least `min` of the group. |
| `headroom_nodes` | The nodes that stand ready while the window is open, 0 for none. |
| `headroom_percent` | The share of free capacity while the window is open, 0 for none. |

```hcl
spec {
  min = 1
  max = 8

  # On weekdays, 07:00 to 19:00 UTC: at least 4 nodes, and 2 empty ones beside the work.
  schedule "business-hours" {
    start          = "0 7 * * 1-5"
    duration       = "12h"
    min            = 4
    headroom_nodes = 2
  }

  # Every night, 22:00 to 06:00 UTC: at most 2 nodes.
  schedule "night" {
    start = "0 22 * * *"
    end   = "0 6 * * *"
    max   = 2
  }
}
```

The bounds of the moment hold for every decision of the autoscaler:

- **A group below the minimum of a window** is raised to it at the start of the window, without
  blocked work and without waiting for the cooldown.
- **A group above the maximum of a window** is lowered a node at a time, whatever its use and
  whether it has a `policy.scale_down` block, **but only by nodes whose work has another place**: a
  node goes the way of a [scale down](/docs/features/node-scaling#scale-down) (the operator drains
  it), the next one when the group has all its nodes again. Not while nodes join or go, and not
  while the operator holds the scale down (`ScaleDownBlocked`). The group stays above the maximum
  while no node may go; `ScaleDownHeld` or `ScaleDownBlocked` says why.
- **More headroom in a window** is bought at its start, after the cooldown of the group. At its end the
  empty nodes beyond the headroom go one after the other, whatever the use of the other nodes is. That
  needs a `policy.scale_down` block: without it they stay.
- **Blocked work, the headroom and the checks** do not raise the group above the maximum of a
  window, and the scale down by use does not lower it below the minimum.

**When windows overlap, the largest `min`, the smallest `max` and the largest headroom hold; when that
`min` is above that `max`, the `max` holds.** A window whose `start` or `end` cannot be read is left out (the leader logs
it once) and the others still hold. The reason of a `Scaled` event names the windows, for example
`maximum 2 (schedule "night": max 2)`. Outside every window, the values of the group hold.

See [more nodes at certain times](/docs/features/node-scaling#more-nodes-at-certain-times) for an
example and for choosing the hours.

## Status

| Field | Written by | Meaning |
| --- | --- | --- |
| `status.replicas` | operator | Nodes of the group that are ready. Without it the autoscaler reads the ready nodes from the cluster gauges. |
| `status.joining`, `status.failed` | operator | Nodes asked for and not joined yet, and failed. Joining nodes count as capacity for the blocked work. `joining` includes the instances of a request [the provider does not list yet](#instances-the-provider-does-not-list-yet). |
| `status.allocatable`, `status.capacity` | operator | The size of one node (`cpu`, `memory`, `disk`). Without `allocatable` the size comes from `spec.node`. `disk` is optional: when neither says it, the disk rules out no work, and a `DiskUnknown` event says so. |
| `status.supports` | operator | The fields of the autoscaler that the operator follows. Without `scaleDownNodes` in it the autoscaler checks only the node that the operator would take first, and lowers the scale only when that one may go. |
| `status.decision` | autoscaler | What the last raise of the scale was made for, kept until the group has that many ready nodes (or its scale is set below it): `time`, `replicas`, `previous`, `base` (after several raises in a row, the scale before the first one), `check` (`blocked-demand` or `headroom`), `reason`, `evaluations` (the IDs of the blocked evaluations, at most 50) and `work` (`namespace`, `job`, `group` and `count` of the blocked work, at most 20). Not written for a dry run. |
| `status.raisedFor` | autoscaler | The task groups that the group was raised for and that are still blocked, at most 100: `namespace`, `job`, `group`, and `stuck` when the group is [given up for this task group](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take). `unblocked` is since when the work is not blocked any more; the entry goes 10 minutes later. The other fields are for the autoscaler. |
| `status.refusal` | autoscaler | Written once nodes that the group asked for have not been made for 2 minutes: `since` (when that began: its provider refuses them, its operator does not answer, or they have not joined in their time), `ended` (when that was over), `reason`, `ready` (how many nodes were ready) and `template` (a short sum of the provider and the node block). For 10 minutes after `ended` other groups get blocked work first. The field goes when nodes come, when the template or the provider changes, and after that time. |
| `status.waits` | autoscaler | Since when something is so that the autoscaler waits for. A new leader goes on with it: `unneeded`, the group has a node too many (see `unneeded_for`), and `unready`, fewer than half of its nodes are ready. `index` is the index of the state when it was written. Written when a wait has lasted 2 minutes and when it ends, not in between. |
| `status.noPlaceFor` | autoscaler | The work that [found no place on a new node](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take), the latest 100: the size of an allocation (`cpu`, `memory`, `disk`) and `tried`, when a node was last added for it again (in seconds since 1970). `asks` and `nodes` are short sums of what the work asks for and of what makes a node of the group. It names no job, as it holds for all work that asks for the same. |
| `status.repair` | operator | The last replacement that was made while [half or more of the nodes were down](#when-all-nodes-are-down): `request`, the number of the last request before it, `revision`, the template with `rolling.generation`, and `failed`, since when it has failed. Gone when the replacement is ready. |
| `status.scaleDownNodes` | autoscaler | The nodes that may go for the scale `replicas`: `nodes` (`id` and `name`), at most 3, and the `time` of the check. The operator takes one of them. It counts for 10 minutes; after that, any node may go for which the servers find another place. |
| `status.nodes` | operator | One entry per instance of the provider: `instance`, `state` (`creating`, `running`, `deleting`, `failed`), `request`, `created` (the time that the provider reports), `seen` until its node joined (when the operator saw it first, by its own clock), a `reason` when it failed, `node` and `ready` once its node joined, `slow` while it joins after `join.slow_after`, and `removing` (the phase) for the instance a scale down removes. |
| `status.lastRequest` | operator | The number of the last request to the provider. A request ID is `<region>/<group>/<number>`; the provider creates nothing more for an ID it has seen. |
| `status.pendingRequests` | operator | The requests the provider answered whose instances its listing has not all shown: `number`, `count` (the instances the request made), `at` (when it was made, the last time), `asks` (how many times it was made), `asked` (the largest number of instances it was made for or answered with: its instances have the [names](#the-names-of-the-instances) `<base>-<number>-1` to `<base>-<number>-<asked>`), `listed` (the IDs of its instances a listing has shown) and `listedNames` (the names of those instances: a request made again does not name them). Gone when there is none. See [instances the provider does not list yet](#instances-the-provider-does-not-list-yet). |
| `status.join` | operator | The join failures in a row: `failures`, `lastFailure`, the template (`revision`) and resume generation (`resumed`) they count for, `since`, the time of the last failure or of the last instance that was tried after the group had stopped, and `try`, the number of that request. |
| `status.strayNodes` | operator | Nodes of the group without an instance: `node`, `name`, `instance` and `kind`: `gone` (down, what is left of a deleted instance) or `foreign` (ready, without a machine the operator asked for; made ineligible). |
| `status.madeIneligible` | operator | The nodes the operator made ineligible because their instance was not known: `node`, `name` and `at` (when). Only these are [made eligible again](#the-join-of-the-nodes), once the listing shows their instance. Gone when there is none. |
| `status.removal` | operator | The instance a scale down removes: `instance`, `name`, `node`, `selector`, `phase` (`leaving`, `draining`, `settling`, `deleting`, `deleted`), `started`, `settleUntil` for an empty node, and `held` for a node that was out of service by hand when it was taken ([a node drained by hand](#a-node-drained-by-hand)). `before` names the task groups with work on the node that ran less than their `count` when the drain began, with the numbers of the instances that were `free` and of those that `waited` for a place; the operator compares it after the drain. Another operator instance goes on with it. |
| `status.scaleDown` | operator | The vetoes of the scale down in a row: `vetoes`, `retryAfter`, `reason` (`NoCandidate` or `DrainStuck`), `message`. Gone after a scale down that worked. |
| `status.deletion` | operator | While a deleted group is kept by the finalizer of the operator: the `policy` being applied, `deleted` (when each instance was deleted, by its name) and `waiting` (what the deletion waits for, also the instances of a request the provider does not list yet), `notDrained` (by the ID of the node, the nodes that take no new work and are not drained yet, and `why`), `workLeft` (by the ID of the node, the allocations that a drain stopped and that have no other place) and `before` (by the ID of the node, as in `status.removal`). See [the deletion of a group](#the-deletion-of-a-group). |
| `status.rollout` | operator | The rolling replacement: `replacing` (per node being replaced: `instance`, `name`, `node`, `nodeName`, `reason` (`marked`, `revision`, `generation`, `age`, `expiry`), `surge`, `drain`, `phase` (`surging`, `leaving`, `emptying`, `draining`, `deleted`), `since`, `started`, `expires`, its hard limit, and `held` and `before` as in `status.removal`), `outdated` (the names of the outdated nodes not replaced yet), `backoff` (`vetoes`, `retryAfter`, `reason`, `message`), `warned` (the nodes that raised the warning of their hard limit), `took` (how long the last replacement took) and `workLeft` (the nodes that are not replaced because their work has no other place, with their `allocs`). |
| `status.conditions` | operator, `ScaleDownHeld` by the autoscaler | `ProviderAvailable` (`False` with `UnknownProvider`, `ProviderUnavailable`, `UnknownGroup` or `InvalidProvider`), `Provisioned` (`False` with `Quota`, `NoCapacity`, `Invalid` or `ProviderError` when the provider can't create the instances, `JoinFailing`, or `NotListed` while the provider does not list the instances of a request that was made again), `JoinFailing` (`True` [while the group has stopped](#when-the-nodes-do-not-join): with `TooManyFailures`, the message names the time of the next try, with `WaitingForJoin` while an instance still joins, with `RetryDue` when the next one is tried as soon as the group needs it), `ForeignNode` (`True` while a ready node of the group runs without an instance), `ScaleDownBlocked` (`True` when no node of the group may go; `retryAfter` is the time, RFC 3339, before which the autoscaler does not lower the scale again), `ScaleDownHeld` (`True` with `NoOtherPlace` while the group is not lowered because the work of its nodes has no other place; the message says why, without the name of a node or a job), `DeletionBlocked` (`True` with `DrainTimeout` when the deletion of the group has waited longer than `deletion.drain_timeout`), `Rolling` (`True` with `Replacing` while nodes are replaced; `False` with `UpToDate`, or with `Waiting`, `BackedOff`, `Paused` or `DryRun` when outdated nodes are not replaced), `RollBlocked` (`True` while a backed off replacement has a node close to its hard age limit, with the reason of the backoff and `retryAfter`, and as long as the work of a node to replace has no other place: with `NoOtherPlace` when the node was not drained for it, with `DrainStuck` when a drain stopped the work or left it running; the message names the node, the allocations and the reason), `RollBehind` (`True` with `Behind` when the replacements, `max_unavailable` at a time, would not reach every node before its hard age limit; `False` with `OnTime`, or `NotRolling` with `enforce = false` or `rolling.mode = "paused"`), `RepairHeld` (`True` while half or more of the group are [down](#when-all-nodes-are-down): with `TooManyDown` while they are replaced one at a time, with `ReplacementFailed` when the last replacement did not join or is down too, the message names the time of the next one, with `NotReplaced` when none can be replaced), and `NetworkCovered` (`True` when `network` is inside the cluster ranges the deployer publishes, `False` when the firewall of the servers would not let the nodes in, `Unknown` with `NetworkUnchecked` when the ranges are not published or `NoNetwork` when the group names none). |

## The join of the nodes

An instance whose node has not joined by `join.deadline` (15 minutes by default), or that the
provider reports as failed, is deleted, and counts as a join failure. (A replacement
[while most nodes are down](#when-all-nodes-are-down) is kept longer.) **After `join.max_failures`
(3) failures in a row the group stops asking for instances (`JoinFailing`)**, so a template that
does not work does not create and delete many machines. From then on it
[tries one at a time](#when-the-nodes-do-not-join). A node that joins ends the row.

`join.deadline` and `join.slow_after` count from when the operator saw the instance first (`seen` in
`status.nodes`), by its own clock, so the clock of the provider does not matter.

**Nodes on their way hold the work that they were asked for** for `join.deadline` and 5 minutes at
most. When the operator of the group is gone and they have not joined by then, other groups take the
work.

**A node still joining after `join.slow_after`** (5 minutes) is marked `slow` in `status.nodes`, and
`JoinSlow` tells it. (How the times go with the others:
[how the times fit together](/docs/features/node-scaling#how-the-times-fit-together).) It no longer
counts in `status.joining`:

- **Work that got nodes in the group gets no others** while nodes of the group are slow, and the slow
  ones count for the headroom. So machines that take long do not make the group grow again and again.
- **New work gets nodes of its own**, as it cannot count on the slow ones.
- While the [repair is held](#when-all-nodes-are-down), where a replacement can stay slow for hours, the
  first point ends as soon as a node that was added for the work has joined.

### When the nodes do not join

A group with `JoinFailing` **tries one instance again `join.retry_after` after the last failure**: 1 hour
by default, from `10m` to `24h`. Another value is refused. So a group comes back by itself when what its
nodes share is mended without a change of the group: an image under the same name, a network, the
servers that were away.

```hcl
join {
  deadline     = "15m"   # the default
  max_failures = 3       # the default
  retry_after  = "10m"   # from the last failure to the next try
}
```

A group needs three nodes more at 12:00, and none of them has joined at 12:15 (`join.deadline`): it stops.
One instance is tried at 12:25. When it has not joined at 12:40, it is deleted, and the next one is tried
at 12:50, and so on. When one joins, `JoinFailing` ends, and the group asks for the rest at once.

- **To start it at once**, change the template (`spec.node`, `provider` or `group`) or raise
  `join.resume_generation`. The row of failures begins anew then: the group asks for all it needs.
  Instances of the template before say nothing about the new one: they are deleted when they do not
  join, but neither their failure nor their join counts.
- **There is one machine at most that may not join.** None is tried while another instance still joins.
  Only while the [repair is held](#when-all-nodes-are-down) there can be more: those that were asked for
  before the group stopped are kept, as they may join when the other nodes come back.
- **A short time finds the end of a fault sooner, and makes more machines in vain.** A try comes each
  `retry_after` plus `join.deadline`. While no machine can join, the default of `1h` makes about 20 a day,
  `10m` some 58 a day, and `24h` one a day. A machine that the provider reports as failed at once shortens
  this to `retry_after`.
- **It goes on for as long as the group is short of `replicas`.** The autoscaler lowers `replicas` again
  when nothing needs the nodes any more: the job is gone, or another group took the work. It does not go
  below the scale that a person set. So lower `replicas` yourself, or set `enabled = false`, for a
  group with a scale of yours that should not try.
- **The group is the last choice for work meanwhile,** also when the time to the next try is over. Another
  group that can take the work gets all of it. Work that no other group can take, the minimum and the
  headroom raise `replicas` by the nodes that they need, once and not at each try. When several groups
  are stopped, [they take turns](/docs/configuration/autoscaler#blocked-work) for that work.
- **A group that has all its nodes tries none.** When the time is over it has the reason `RetryDue`, and one
  instance is tried as soon as something raises `replicas`. This is so too when only its [rolling
  replacement](#the-rolling-replacement-of-nodes) failed.
- **Nodes that are down have their own time.** While the [repair is held](#when-all-nodes-are-down) and has made a
  replacement, that is the one machine on trial, and `repair.retry_after` counts.
- The rolling replacement of nodes does not start while `JoinFailing` is `True`.

The event `JoinRetried` tells of each try, and `JoinFailing` of each failure with the time of the next one.

The events of the operator in the log of the group: `InstancesRequested`, `InstancesNotListed`, `CreateFailed`,
`NodeJoined`, `JoinSlow`, `JoinTimeout`, `InstanceFailed`, `JoinFailing`, `JoinRetried`, `NodeWithoutInstance`,
`ForeignNode`, `NodeIneligible`, `NodeEligible`, `NetworkNotCovered`, of the
[repair](#the-repair-of-nodes) `NodeRepaired`, `RepairHeld` and `ReplacementDeleted`, of the scale down `ScaleDown`,
`InstanceDeleted`, `ScaleDownBlocked`, `DrainStuck`, `NodeNotEmpty` and `ScaleDownCanceled`, of the
rolling replacement `Replacing`, `InstanceDeleted`, `Replaced`, `ReplacementCanceled`,
`ReplacementFailed`, `DrainStuck`, `WorkStopped` and `WouldReplace`, of an edge node `LeavingTraffic`, `TrafficLeft`,
`LeaveTimeout` and `ShortShutdownDelay`, of the deletion of the group `Deleting`, `DrainStarted`, `InstanceDeleted`, `DeletionFailed` and
`DeletionBlocked`, and of the [node certificates](#nodes-that-make-their-own-keys)
`CertificateIssued`, `CertificateRenewed` and `RenewalRefused`.

### The names of the instances

The operator names every instance `<base>-<number>-<i>`: the base, which says the region and the
group, the number of the request and the place of the instance in it. The name is a host name of at
most 63 characters, and the node registers with it in its meta (`norca.instance`). **Two groups,
and two regions that share a group of a provider, never name a machine the same:**

- **The plain base is `<region>-<group>`:** the instances of `workers-dc1` in the region `eu` are
  `eu-workers-dc1-3-1`, `eu-workers-dc1-3-2`, and so on; in the default region `global` an
  instance of `workers` is `global-workers-1-2`. It is used when the region is lower case letters
  and digits without a dash, the group name is a host name (lower case letters, digits and
  dashes), and the two with their dash have at most 39 characters and do not end in a dash and 8
  hex digits.
- **Any other pair gets a mark:** the region and the group are made host names (lower case, a dash
  for every other character), joined with a dash, cut to 30 characters, and followed by `-` and
  the first 8 hex digits of the SHA-256 of the region, a zero byte and the group name. The first
  instance of `Edge_Pool` in `eu` is `eu-edge-pool-c26f0640-1-1`. **A region with a dash always
  gets the mark**, because the plain base would not say where the region ends: `workers` in
  `eu-west` gives `eu-west-workers-55cfcdb7-1-1`.

A node with the marks of the group (`norca.node_group`, `norca.instance`) whose instance the provider
does not have is reported once: down, it is what is left of a deleted instance; ready, it is
**foreign** (a bootstrap that left through the user data, for example) and is made ineligible for
new work. A second ready node with the name of an instance that has one is foreign too. Nodes without
the marks, installed by hand, are left alone. The instances of the requests in
`status.pendingRequests` are instances the provider has, also before its listing shows them: see
[instances the provider does not list yet](#instances-the-provider-does-not-list-yet).

**The operator undoes only an ineligibility of its own.** A node it made ineligible because its
instance was not known (the status write after a create was lost, for example, or the request was
dropped from the status before the listing showed its instances) is kept in
`status.madeIneligible`. **It is made eligible again once the listing shows its instance, the
instance is live (`creating` or `running`) and was created before the node was made ineligible**:
the listing was behind, and the node was the node of an instance all along. The event is
`NodeEligible` (`node eu-workers-dc2-7-1 is eligible again: the provider lists its instance
eu-workers-dc2-7-1, which it did not when the node was made ineligible`). While its instance is only
that of a request in `status.pendingRequests`, the node waits. The operator never makes eligible
again:

- a node that was ineligible already when the operator found it,
- a second ready node with the name of an instance,
- a node that is being drained,
- a node that had the name before the instance was created: the creation time the provider reports
  for the instance is not before the time the node was made ineligible, or the provider reports
  none.

## Instances the provider does not list yet

The listing of a platform can show a new instance later than the answer to the request that
created it. **The operator keeps each request the provider answered in `status.pendingRequests`
until a listing has shown all of its instances, and those not shown yet count as instances of the
group and in `status.joining` for a grace time**, so a listing that lags behind a create brings no
second request for the same machines. The grace time is the flag `-list-grace` of the operator
(2 minutes by default, at least 1 second). An instance counts once: the listing is matched with a
request by the request ID of the instances, and an instance a listing has shown stays in `listed`,
so one that is deleted later is not waited for again. While instances are awaited, the message of
`Provisioned` says how many (`2 instances for a scale of 2; 2 of them are asked for and not in the
listing of the provider yet`).

- **A scale raised during the grace time** brings a new request, for the difference only.
- **A scale lowered during the grace time** brings no request, and no removal of a node that has
  joined starts: the awaited instances are above the scale too, and they
  [go first](#the-removal-of-nodes) once the listing shows them.

**A machine can boot, and its node join, before the listing shows its instance.** While a request
is in `status.pendingRequests` (within the grace time, and past it while the request is made
again), a node that carries the name of one of its instances is the node of that instance, not a
[node without an instance](#the-join-of-the-nodes): it is not reported as foreign and stays
eligible. With the [join endpoint](#nodes-that-make-their-own-keys) the join record of such an
instance is kept too, so the certificate of its node renews. Only the names of the request count
(as many as `asked`): a node with another name of the group, and a second ready node with a name of
the request, are foreign. Once the request is dropped from the status, its names are handled like
any other. The same holds, with the join endpoint, for an instance whose request the status lost
(the status write after the create was lost): its [join record](#nodes-that-make-their-own-keys)
stands in for the status, for the grace time after the join. Without the join endpoint such a node
is foreign for one look, and is made eligible again when the listing shows its instance.

**When the grace time has passed and the group is short of its scale, the request is made again
with the same ID**: a provider that has the instances answers with them and creates nothing. The
answer says what the request made, and the grace time starts again for those of its instances the
listing does not show. The operator records the warning event `InstancesNotListed` (`provider
"hetzner-eu" did not list 2 instances of request eu/workers-dc2/7 in 2m1s; the request was made
again with the same ID and answered with 2 instances`), and `Provisioned` is `False` with
`NotListed` (`provider "hetzner-eu" does not list 2 instances of request eu/workers-dc2/7, made 2
times, the last time at 2026-11-06T10:44:01Z`) until the listing shows them. When the group is not
short by then (its scale was lowered meanwhile), the request is dropped from the status and not
made again.

**The request made again names only the instances no listing has shown, and no more of them than
the group is short of.** An instance the operator saw listed and deleted since (a scale down, a
join failure, a repair, a replacement) is not asked for again, also when the provider has no
instance of the request left and would make everything the request names.

- **A record that does not name every listed instance** (in `listedNames`) is not made again: it
  is dropped, and what is missing is asked for in a new request.
- **With the [join endpoint](#nodes-that-make-their-own-keys), an instance whose node has joined
  is not named either.** When only such instances are left, no request is made: while their nodes
  are ready the grace time starts again (`InstancesNotListed`, `Provisioned` `NotListed`),
  otherwise the request is dropped.

A group that is deleted meanwhile waits for these instances too, and makes no request again: see
[the deletion of a group](#the-deletion-of-a-group).

**Set `-list-grace` above the lag of the listing of the slowest provider.** The
`nodescaler-operator` module does not set it: add the flag to the arguments of the job to change it.

## Nodes that make their own keys

By default the bootstrap of a node carries its key and its certificate (60 days), signed by the
node CA of the region: the key travels through the provider and the user data of the machine, and
the node is replaced before the certificate expires. When the operator serves its **join endpoint**
(`join_enabled` of the `nodescaler-operator` module, or `-join-listen`), **the key never leaves the
node**:

1. The bootstrap carries the cluster CA, the agent configuration, the join endpoints and a
   **one-time token**, no key and no certificate. The machines need `norca-join` (the item
   `join_binary` of the bootstrap, `/usr/local/bin/norca-join` by default). The install script of
   the deployer puts it, the agent and its unit onto the image or onto the machine at its first
   boot: see [Machines of the node scaling operator](/docs/deployer/node-scaling-machines), which
   also lists what the bootstrap writes in both modes and where the keys are.
2. On the machine, `norca-join` makes the key, sends a certificate request with the token to the
   endpoint, and receives its certificate (7 days by default, `join_validity`). Then it starts the
   agent.
3. At two thirds of its life it renews the certificate, with the current one as its client
   certificate, and sends the agent `SIGHUP`: the agent loads the new pair and keeps its
   connections.

The endpoint proves itself with a certificate of the node CA whose only name is a URI no node
certificate carries, so a node cannot pose as the endpoint. **A token is used once, and only the
latest certificate of an instance renews it**: a copy of an older one is refused, with a
`RenewalRefused` warning in the log of the group. **A renewal must bring a new key**: a request for
the key of the current certificate is refused the same way. Every join and renewal is an event
(`CertificateIssued`, `CertificateRenewed`).

**Bound to the addresses of the instance.** The operator writes the addresses the provider reports
for an instance into the record of its join, and **the endpoint accepts the join and the renewals
only from one of them**: the source address of the connection, no forwarding header. A request from
another address is refused (`403`) with a `JoinAddressRefused` warning in the log of the group: it
may be a stolen token or key; a refused join does not use the token. The token is issued before the
machine exists, so a first join waits (the endpoint answers `503`, `norca-join` tries again a few
seconds later) until the operator has recorded what the provider reports. Addresses once known are
not cleared when a provider stops reporting them. A provider that reports no addresses has no
binding.

**A request made again keeps the tokens of the first time.** When the operator makes a request
again with the same ID (a lost answer of a create, or
[instances the listing did not show](#instances-the-provider-does-not-list-yet) within the grace
time), the provider answers with the machines it made the first time, which were started with the
tokens of that time. So the new token of an instance does not void the tokens the same request
issued for it before: **they stay valid beside the new one, each until its own expiry** (a token is
valid for `join.deadline` and 5 minutes, and a new token does not extend an earlier one; at most 16
earlier tokens are kept, the oldest is dropped first). **Whichever of them a machine has, it joins
once**: the join voids every token of the instance, and a used token is never valid again. An
instance of the request that has joined gets no token and is not named in the repeated request, and
its join record is not written, so its renewals go on. A token issued for the same instance name by
another request voids every token issued for the name before. **A join record belongs to its
group:** a token for the name asked for by another group is refused while the record is in use (its
instance has joined, or one of its tokens is valid). The record is left as it is, and the group
that asked shows `Provisioned` `False` with `NoBootstrap` and the event `BootstrapFailed`. Only a
record nothing can use any more is replaced by another group.

**The record of an instance is dropped when the instance is gone**: neither the listing of the
provider nor a request in `status.pendingRequests` names it. Then a record whose instance has
joined goes at the next look, and one whose tokens were never used goes once they have expired.
One case is kept apart: **the record of an instance that has joined, issued for a request the status does not know**
(its number is above `status.lastRequest`, because the status write after the create was lost),
**stays for the grace time of the listing (`-list-grace`) after the join**. The record says that
the instance is one of the group, so the certificate of its node renews and its node is not
reported as a [node without an instance](#the-join-of-the-nodes). A later look writes the request
into `status.pendingRequests`; if neither that nor a listing names the instance by the end of the
grace time, the record is dropped. The records of a group deleted with its instances go with it:
see [the deletion of a group](#the-deletion-of-a-group).

> [!WARNING]
> **A proxy, a load balancer or NAT in front of the endpoint that changes the source address
> would refuse every node**: there turn the check off with `join_check_address = false` (or
> `-join-check-address=false`), for example for `join_urls` behind such a load balancer.

### Keys in the TPM

A node can keep its key in the TPM 2.0 of its machine instead of a file. The operator sets it for
all groups with `join_key_store` of the module (`-join-key-store`), a group for its nodes with
`join.key_store`, which wins:

| Value | The key of the node |
| --- | --- |
| `file` (default) | A PEM key file (`EC PRIVATE KEY`), readable by root only. |
| `tpm` | Made in the TPM and never leaves it. A machine without a usable TPM does not join: `norca-join` fails before it uses the token, and the instance fails at the join deadline like any node that does not join. |
| `auto` | In the TPM where the machine has one (`/dev/tpmrm0`), otherwise in a file. |

With the TPM the key is an ECDSA P-256 key under the storage key of the owner hierarchy, and the
TPM signs the certificate request, the client certificate of each renewal and the TLS handshakes
of the agent. The key file at the usual place (`client-key.pem`) is then a TSS2 key file
(`-----BEGIN TSS2 PRIVATE KEY-----`, the format of the tpm2 providers of OpenSSL): **a blob that
only this TPM can load, useless on another machine or in a copy of the disk.** Each renewal makes a
new key in the TPM and replaces the file; keys are loaded only while in use, so no persistent
handle or NV space of the TPM is used.

- **Linux only.** On other systems `tpm` fails and `auto` uses a file.
- **The machine needs a TPM 2.0** with the resource manager device `/dev/tpmrm0`: on clouds a
  virtual TPM (Google Shielded VM, Azure Trusted Launch, AWS NitroTPM), on hardware the firmware
  TPM turned on. The owner hierarchy must have no password (the default). `norca-join` and the
  agent run as root in their units and need read and write access to `/dev/tpmrm0`; no TPM tools
  are needed on the machine.
- The agent loads the TSS2 key file itself and checks at its start and at each `SIGHUP` that the
  TPM can load it. The certificate of the agent works as before for RPC, the HTTP API and the
  migration of ephemeral disks.
- The node reports where it keeps its key; the events of a key in the TPM say so
  (`CertificateIssued`: "joined with its own key (key in its TPM)"). **This is what the node says,
  not a proof: the endpoint does not attest the TPM.**
- A machine without a TPM keeps its key in a file with `auto`. Nodes of the docker provider have
  no TPM of their own: see [a container node is not a machine](/docs/deployer/node-scaling-machines#a-container-node-is-not-a-machine).

Such a node has the meta `norca.identity = "join"` and no `norca.cert_expires`: it is **not
replaced for its age** (an explicit `rolling.max_node_age` still applies), and the other reasons of
a rolling replacement are unchanged. **Without a known endpoint the operator asks for no instance**
(`Provisioned` is `False` with `NoBootstrap`). The endpoints are the stable URLs of `join_urls`
(a DNS name or a load balancer), or the instances of the service `<job>-join`; a node learns the
endpoints of the moment at each renewal, so give stable URLs where the operator moves often. The
nodes must reach the port of the endpoint (`join_port`, 8490). The module checks the service with
`GET /v1/health` over https: `200` while the endpoint can issue certificates (the node CA is
readable), `503` with the reason otherwise. The node CA issued the certificate of the endpoint, so
the check does not verify it (`tls_skip_verify`).

## The removal of nodes

When the group has more instances than `spec.replicas`, the operator removes one at a time:

1. An instance whose node has not joined goes first, at once: nothing runs on it. While instances
   of a request are [not in the listing of the provider yet](#instances-the-provider-does-not-list-yet),
   no node is chosen for the grace time: they go first once the listing shows them.
2. Otherwise a node is chosen by `policy.scale_down.selector`:
   - `least_busy` (the default): the node with the fewest allocations (the oldest of them on a tie)
     is drained with `drain_deadline` (15 minutes by default), with the built-in drainer, so the
     [disruption budgets](/docs/features/disruption-budget) apply. **A node goes only when the
     servers find another place for its work.** The operator asks them for the nodes in its order
     ([drain plan](/docs/api/nodes#read-drain-plan)), up to five for each try, whoever lowered the
     scale. When the autoscaler did, the node is one of `status.scaleDownNodes`. An allocation that
     failed and waits for its reschedule delay counts as work of its node, unless the node could not
     take it any more either.
   - `empty`: only a node without allocations. Those of `system` jobs do not count, and end with the
     node; a running allocation of a `sysbatch` job keeps it. The node is made ineligible, looked at
     again after 10 seconds, and removed only if it is still empty; work that arrived meanwhile
     keeps it (`NodeNotEmpty`). Nothing is ever drained, for work that must not be interrupted.
   - **With both, an allocation that failed and waits for its
     [reschedule delay](/docs/job-specification/reschedule#reschedule-parameters) counts as work that needs a
     place.** Without another one the node stays until the allocation is placed again or its job is
     stopped, and `ScaleDownBlocked` names it when no other node may go.
3. A node with the meta `norca.scale.protect = "true"` is never chosen.
4. When the drain is complete and nothing that was told to stop still runs, or when the node is still
   empty, the instance is deleted; its node, once down, is purged. The allocations of `system` jobs
   are stopped last and waited for, so that they can write their last logs and release their volumes.
   **A node that does not answer is waited for until 5 minutes after `drain_deadline`**, counted from
   the start of the drain. The instance can be gone before a replacement has read the data of
   [`ephemeral_disk { migrate = true }`](/docs/job-specification/ephemeral_disk#migrate)
   from the node: data not read by then is lost. Protect the nodes of such jobs.

**A place can be lost after the answer of the servers.** A drain stops an allocation at its deadline
also without another place, so the instance is not deleted while such work waits: after a minute the
node is given back, the work starts on it again as a new allocation, and `DrainStuck` names it. What
the drain moved stays where it is. Batch work that ended at the drain and that the servers do not run
again does not hold its node.

When no node may go, nothing is drained: the condition `ScaleDownBlocked` names the work and the
reason, with a `retryAfter` time (10 minutes, doubled with each veto in a row, at most 6 hours), and
the autoscaler sets the scale back. A drain
that has not finished 5 minutes after its deadline is stopped and the node made eligible again,
unless it was [drained by hand](#a-node-drained-by-hand) before (`DrainStuck`), with the same wait: **no instance is deleted with an unfinished drain.** A raise of the
scale before the instance is deleted keeps the node (`ScaleDownCanceled`).

**A group that is held** (`ScaleDownHeld` or `ScaleDownBlocked`) has work that fits no other node. Give
the work another place (room, or a wider constraint), or move the job. `ScaleDownHeld` names no node,
allocation or job, as who may read node groups may have no right to read those: the log of the leader
names them (`a node group is not lowered`). To remove a certain node all
the same, stop its work and [drain it by hand](#a-node-drained-by-hand). Lowering `replicas` by hand
does not go past the check.

The operator reads the jobs of the allocations on a node, so its ACL policy needs `read-job` in
every namespace (the `nodescaler-operator` module has it). Work in a namespace without it holds a
node too, but is only counted, not named. A node behind a load balancer leaves it
before its drain: see [edge nodes](#edge-nodes).

### Give a drain a deadline

> [!WARNING]
> **Give every drain a deadline, also one by hand** (`norca node drain -enable -deadline 1h`, not
> `-no-deadline`).

When the servers look for a place for the work of a node, the work that is still on nodes that drain
gets its places first. A drain without a deadline does not end while its work has no other place, so
this work is looked at again with every node. A lot of it takes the servers longer than the 10 seconds
that an answer may take, and then this holds for **all node groups of the region**:

- The autoscaler lowers no group whose nodes all have work. The condition `ScaleDownHeld` says that the
  places for the work of a node were not found in 10 seconds.
- The operator drains no node with work: a scale down and a deletion wait, and a replacement is given up after
  5 minutes (`DrainNotChecked`). The events `ScaleDownFailed`, `ReplacementFailed` and `DeletionFailed`
  name the node.

**What to do:** find the nodes that have drained for long (the column `Drain` of
[`norca node status`](/docs/commands/node/status)). Give their work a place, stop it, or end the drain
with `norca node drain -disable <id>`.

### A node drained by hand

A node of a group can be drained like any other (`norca node drain -enable`, or made ineligible
with `norca node eligibility -disable`). The operator and the autoscaler see it differently:

- **The operator still counts it.** It goes by the status of the node (`ready`), not by its
  eligibility: the node stays in `status.replicas`, its instance is not replaced, and no instance is
  asked for in its place.
- **The autoscaler does not count its capacity.** The cluster gauges leave ineligible nodes out
  (`nodes_ready`, allocated and used capacity), and the nodes on their way are taken from
  `status.joining`, so the drained node is neither capacity nor a node on its way. When its work
  cannot be placed elsewhere, or the headroom of the group is used up, the autoscaler raises the
  scale and the operator adds a node; otherwise nothing happens.
- **A scale down takes it first.** It is empty, so it is the least busy node (and an empty one for
  the selector `empty`): when the scale goes down, its instance is the one deleted.

> [!NOTE]
> **To keep a node through maintenance, put `norca.scale.protect = "true"` on it before the drain**
> (`norca node meta apply -node-id <id> norca.scale.protect=true`), and remove the mark when it is
> back in service; a protected node is never chosen for a scale down or a replacement.

A scale down or a rolling replacement may still choose a node drained by hand (with `least_busy`
it drains it again, with `empty` it keeps it ineligible). It records that the node was out of
service when it took it (`held` in `status.removal` or `status.rollout.replacing`). If it stops
before the instance is deleted (the scale raised again, a refused or late new node, a stuck or
stopped drain), it gives the node back as it found it: it stops only its own drain and leaves the
node ineligible, and its event says so (`... stays ineligible, as it was out of service by hand
when it was taken`). **Make the node eligible again by hand when the maintenance is over.** A node the
operator took while it was in service is made eligible again, as before.

## Edge nodes

A node that runs an instance of a service exposed through a load balancer (a `norca.io/LoadBalancer`
object whose `spec.service` the instance registers) leaves the traffic before it is drained, in a
scale down, a rolling replacement and the deletion of a group:

1. The node gets no new work and is marked with the meta `norca.lb.leaving = "true"` (phase `leaving`).
2. The [LoadBalancer operator](/docs/features/operator-framework/loadbalancer-providers) drops the
   instances on a marked node from the targets, and lists the node in `status.leavingNodes` once
   its provider applied that.
3. When every such load balancer lists the node, the node is drained; the `shutdown_delay` of the
   task covers what the platform of the load balancer still needs (its health checks). A load
   balancer that has not dropped the node by the drain deadline does not hold it up
   (`LeaveTimeout`).

**A node whose client does not answer holds the others up.** The mark is written on the node itself, and
the servers see it some seconds later. Until then the operator looks at no other node of the same
deletion or replacement, as its work would be promised the same place. A node that counts as ready but
does not answer never gets the mark, so the others wait until `policy.scale_down.drain_deadline` is
over and that node is drained without it. The deletion of a group can therefore take one
`drain_deadline` for each such node. To go on sooner, switch the machine off: a deletion removes the
instance of a node that is down at once. Or set `deletion.policy` to `terminate`, which waits for no node
to leave.

A node that stays after all (a scale down cancelled by a raise of the scale, a stuck drain, a
cancelled replacement) loses the mark and gets the traffic back. An instance behind a load balancer
whose `shutdown_delay` is below `edge.min_shutdown_delay` raises `ShortShutdownDelay`: its proxy
may stop before the platform stops sending to it. The operator needs read on `norca.io/LoadBalancer`
in every namespace (the `nodescaler-operator` module has it); without the kind, or
without the right to read it, nodes are drained without waiting.

## The repair of nodes

A node can be down while its machine runs: the machine hangs, its agent died,
its network is gone. Such a node is neither ready nor joining, so nothing would
replace it, it would hold a place under `max` for good, and the autoscaler does
not lower a group whose scale differs from its ready nodes.

**The operator deletes the instance of a node that has been down for
`repair.after`** (15 minutes by default). The group is then one short of its
scale and asks for a new instance; the node of the deleted one is purged. The
event `NodeRepaired` tells it.

```hcl
repair {
  enabled     = true    # the default
  after       = "15m"   # the default
  retry_after = "1h"    # the default, see below
}
```

- **While half or more of the nodes of the group are down, at least two, only one
  is replaced at a time**, see [when all nodes are down](#when-all-nodes-are-down).
  One node down is never too many: the only node of a group is repaired as always.
- A node with the meta `norca.scale.protect = "true"` is never replaced.
- **A machine that takes longer to boot than `repair.after` is replaced when it only restarts.** See
  [machines that boot slowly](/docs/features/node-scaling#machines-that-boot-slowly).
- `enabled = false` leaves nodes that are down alone.

### When all nodes are down

When half or more of the nodes are down, it can be what they share that failed (the datacenter, the
network to the servers), and new machines would fare no better. So **the operator replaces one node, the
one that has been down the longest, after `repair.after`, and the next one only when the replacement is
ready**:

- **An outage costs one machine at a time.** Nodes that are really dead come back one after the other.
- **The repair does not change `replicas`.** Work buys no node beside those that are being replaced; what
  it needs beyond them is bought once a node is ready.
- **Before `repair.after` a group that still has a ready node grows for the work that the others lost.**
  Two of four full nodes go down: `replicas` goes from 4 to 6, as the two keep their place until they are
  repaired. When they are back it goes down again only by the rules of `policy.scale_down`.
- **Work waits for at least `repair.after` and the join of one node.** Keep a second group in another
  datacenter for work that cannot wait that long.

The condition `RepairHeld` is `True` meanwhile, and its reason says how it goes:

| Reason | Meaning | What to do |
| --- | --- | --- |
| `TooManyDown` | The nodes are replaced one at a time. | Nothing. |
| `ReplacementFailed` | The last replacement did not join by `join.deadline`, failed, or is down too. The message names the time of the next one. | Look for what the nodes share. When the machines are wrong, mend the image, then change the template or raise `rolling.generation`: that starts the next one at once. |
| `NotReplaced` | None can be replaced: the nodes are protected, the group asks for no instance (`JoinFailing` until its next try, or `replicas` is not set), or the provider does not delete them. | Take the mark `norca.scale.protect` off, or see the other conditions. |

A `RepairHeld` event tells when it begins, and when a replacement failed.

**The next try after a failed replacement** is made `repair.retry_after` later: 1 hour by default, from
`10m` to `24h`. Another value is refused. For example, a datacenter whose network is often away for a few
minutes, and whose nodes should be back soon after a longer cut:

```hcl
repair {
  after       = "20m"   # a node is down for so long before it is replaced
  retry_after = "10m"   # from a replacement that failed to the next one
}
```

All nodes are down from 12:00. The first replacement is made at 12:20. When it has not joined at 12:35
(`join.deadline`, 15 minutes), it has failed, and the next one is made at 12:45, then at 13:10, and so on.

- **There is one failed machine at most.** It is kept until the next try, as it can join when the network
  is back, and is deleted then (`ReplacementDeleted`). When enough of the others are back before that, it
  has `join.deadline` once more.
- **A short time finds the end of an outage sooner, and makes more machines in vain.** A try comes each
  `retry_after` plus `join.deadline`. While no machine can join, `10m` makes one about each 25 minutes,
  some 58 a day, and the default of `1h` about 20 a day. A long time suits a provider that bills each
  machine for a full hour.
- **`repair.retry_after` is only for the replacement of nodes that are down.** A group that grows and whose
  nodes do not join has `join.retry_after`, see [when the nodes do not join](#when-the-nodes-do-not-join).
- **`JoinFailing` does not stop the next try.** The first replacement waits for `join.retry_after` then. A
  replacement that joins ends `JoinFailing`. One that only did not join in time does not count as a join
  failure; one that the provider reports as failed does.
- A replacement that joined, went down and has the meta `norca.scale.protect = "true"` is kept: there is
  no next try until the mark is gone.

With `repair.enabled = false` nothing is replaced, and work waits until a node is back.

## The rolling replacement of nodes

A node the operator created is replaced when it is **outdated**:

| Reason | When |
| --- | --- |
| `marked` | It has the meta `norca.scale.replace = "true"` (`norca node meta apply -node-id <id> norca.scale.replace=true`). |
| `revision` | Its revision (the meta `norca.node_group_revision`) is not the one of the template: `provider`, `group` and `spec.node`. Changing `spec.node` (a new image, for example) replaces every node. |
| `generation` | Its generation (the meta `norca.node_group_generation`) is below `rolling.generation`. Raising it replaces every node with the same template. |
| `age` | It is older than its soft limit: `rolling.max_node_age` less a fixed jitter of up to `rolling.jitter` (15%) from a hash of its name, so nodes created together are not all due on one day. Without `max_node_age` the limit is three quarters of the life of its certificate (45 of 60 days); a node that [renews its own certificate](#nodes-that-make-their-own-keys) has no such limit. |
| `expiry` | Its certificate expires within a twelfth of its life (55 of 60 days): the hard limit. The expiry is in the meta `norca.cert_expires`, which a node that renews its own certificate does not have. |

**A node with `norca.scale.protect = "true"` is not replaced.** At most `rolling.max_unavailable` nodes
(1) are replaced at a time, those at their hard limit first, then the oldest, and none while the
group grows, shrinks or its nodes fail to join.

### Machines that change without the template

The operator and the autoscaler know the machines of a group by its spec only. **A change that is not
in `provider`, `group` or `spec.node` is not noticed:** an image that was built again under the same
name, or a client configuration that the machine reads from elsewhere. The nodes that run stay as they
are, and the autoscaler goes by what they showed: a group that was
[given up for work](/docs/configuration/autoscaler#work-that-a-new-node-does-not-take) stays so, and work
that all these nodes refuse gets no node.

**Raise `rolling.generation` after such a change:**

```hcl
rolling {
  generation = 2
}
```

The operator replaces every node of the group, and the autoscaler tries the group again for the work
that it was given up for.

### How a node is replaced

> [!NOTE]
> The meta of a node is written on the node itself: `norca node meta apply` goes to the server that
> holds the connection of the node, and that server writes it. When that server cannot be reached for
> a moment (around a restart of the servers, for example), **the command fails with an RPC error and
> nothing is changed; a script that marks nodes tries again.** `norca node meta read -node-id <id>` shows
> whether the mark is there.

With `rolling.max_surge` at 1 or more (the default), **the new node comes first**: the old node gets
no new work and no longer counts in the scale, so the operator asks for one more instance. When the
new node is ready, the old one is emptied, its instance deleted and the node purged once down. At
most `max_surge` replacements go ahead this way at a time, so the group has at most `max` +
`max_surge` instances; the others (with `max_unavailable` above `max_surge`), and every one with
`max_surge = 0`, empty the old node first and replace it once its instance is deleted, and the
capacity dips meanwhile. The maximum of the pool (`max_nodes` in the server's `node_scaling`) is not
checked for the new nodes of a replacement: the operator does not know it. Emptied means drained with `policy.scale_down.drain_deadline`, except for a
node outdated only by its age, or of a group with the selector `empty`: it gets no new work and goes
when its work has ended. That has no limit in time; the message of the condition `Rolling` names the
allocations that it waits for. One that was told to stop and does not is waited for until 5 minutes
after `drain_deadline`. A node at its hard limit is always drained.

**The old node is drained only when its work has another place.** The operator asks the servers once
the new node is ready, since that one may be the place.

- **After a minute without a place the old node is given back**, and the replacements are backed off as
  after a new node that did not come. The group goes back to its scale without this node: the new
  node, or another one, goes. `RollBlocked` names the node, the allocations and the reason. A drain that
  left work without a place after all ends the same way (`DrainStuck`).
- The servers are asked again every 10 minutes, and **the node is replaced when a place comes up**, after
  the backoff. It is also tried when the work is gone, the template changes or `rolling.generation` is
  raised. The other outdated nodes are replaced meanwhile.
- When the servers cannot be asked for 5 minutes, the node is given back too (`ReplacementCanceled`, with
  the reason `DrainNotChecked` in `status.rollout.backoff`). Servers that are only busy with other
  questions are asked again for as long as it takes.
- **At its hard limit the node goes with the work that is left**, and the event `WorkStopped` names it: its
  certificate ends anyway.
- With `max_surge = 0` work that the drain stopped does not hold the old node: the new node, which may
  take it, comes after.

**A replacement is not scaling**: `spec.replicas` does not change, `status.replicas` counts the nodes that
stay, and no scale down starts during it. When the provider refuses the new node (quota, capacity),
or the new node has not joined by `join.deadline` and 5 minutes, the old node is made eligible again
(one [drained by hand](#a-node-drained-by-hand) before stays ineligible) and the replacements are backed off (10 minutes, doubled each time, at most 6 hours); a node at its
hard limit is then replaced remove first, and so is a node at its soft age limit when the group
keeps a headroom of a node or more (`headroom_nodes`, or `headroom_percent` of the scale rounded
down): the spare capacity takes its work while it empties. At most as many nodes are removed first
at a time as the headroom holds, those removed first already counted, whatever `max_unavailable`:
while the provider refuses, their new instances may not come, and the group stays that many nodes
short until it accepts again. Where a window of `schedule` sets a smaller headroom, the smaller one
counts here at all times. When a node of a backed off rollout is a
week (or an eighth of its life) from its hard limit, the condition `RollBlocked` says why.

A node not being replaced a week (or an eighth of its life) before its hard limit raises a
`Rolling` warning, once: it is drained at the limit. The operator also plays the queue ahead: the
nodes with a hard limit in the order of their limits, each no sooner than its soft limit,
`max_unavailable` at a time, each taking as long as the last replacement took
(`status.rollout.took`; before the first, `join.slow_after` and the drain deadline). When a node
would be done after its hard limit, the condition `RollBehind` turns `True` and a `RollBehind`
warning names the first one, early enough to raise `max_unavailable`.

- `rolling.mode = "paused"` starts no replacement except at the hard limit, and lets the one in
  progress finish.
- With `enforce = false` nothing is replaced: the outdated nodes are listed in
  `status.rollout.outdated` and in a `WouldReplace` event.

> [!NOTE]
> `status.rollout` stays after a rollout: it keeps `took` and `warned`. **A tool that waits for a rollout
> to end waits until `status.rollout.replacing` and `status.rollout.outdated` are empty** (and the
> condition `Rolling` is `False`), not until `status.rollout` is gone.

## The deletion of a group

The operator puts its finalizer, `norca.io/nodescaler`, on a group before it asks for its first
instance, so `norca object delete` only marks the group, and the autoscaler leaves it alone. The
instances are then dealt with by `deletion.policy`:

- `drain` (the default): all nodes of the group take no new work at once. **A node is drained when its
  work has another place**, with `policy.scale_down.drain_deadline`, and the instance is deleted once
  the drain is complete. Work without another place runs on and holds the instance:
  `status.deletion.waiting` names the allocations and the reason, and the node is drained when a place
  comes up or the job is stopped. An instance whose node has not joined, or is down, is deleted at once.
  Until the group is gone, work that has to be placed again needs a node outside the group. The servers
  are asked for one node after the other, and count the work of the nodes that go already, so two
  nodes are not promised the same place. [Edge nodes](#edge-nodes) that do not answer hold this up.
  **Work that waits for a full quota has no place on any node.** When a drain stopped such work,
  `status.deletion.waiting` names it and the quota: raise the quota, lower the count of work that it
  covers, or set the policy to `terminate`.
- `terminate`: every instance is deleted at once; the allocations of its node are placed again
  when the node goes down.
- `orphan`: the instances stay, with the labels of the group, and only the object goes.

The node of a deleted instance is purged once it is down (if it stays up for 15 minutes, it is left
as it is), and then the finalizer is removed and the object goes. What the deletion waits for is in
`status.deletion`. When it has waited longer than `deletion.drain_timeout` (1 hour by default), the
condition `DeletionBlocked` names it; the deletion goes on waiting until a person sets
`deletion.policy` to `terminate` or `orphan` (the spec of a group being deleted can still be
changed), which the operator applies at once.

**With `drain` and `terminate` the deletion also waits for the instances the provider does not list
yet.** The instances of a request in `status.pendingRequests` that
[the listing has not shown](#instances-the-provider-does-not-list-yet) are instances of the group
too: the deletion waits for them for the grace time `-list-grace`, counted from when the request
was made (the last time), and drains or deletes each when the listing shows it. Meanwhile
`status.deletion.waiting` names the request and until when (`2 instances of request
eu/workers-dc2/7 that provider "hetzner-eu" does not list yet (until 2026-11-06T10:46:01Z)`). The
deletion also waits, for the grace time after the join, for an instance that has joined and whose
request the status does not know (its [join record](#nodes-that-make-their-own-keys) says it is one
of the group); `status.deletion.waiting` names the instance and until when. The
join records of the group are dropped only when nothing is waited for any more. **A deleted group
makes no request again**: after the grace time the instances count as not there, the group goes
with a warning in the log of the operator, and a machine that turns up later is an orphan. With
`orphan` the deletion waits for nothing.

**A group that is the dependent of another object**
([owners](/docs/features/operator-framework/lifecycle#owners-and-garbage-collection))
is deleted with that owner only for a caller with `write` on `norca.io/NodeGroup` (and who is its
manager, if `managed_by` names one); otherwise the deletion of the owner is refused with `403`.
A group written as a dependent after its owner was deleted stays and gets the event
`DependentKept`. This holds for every `deletion.policy` of the group, `orphan` too.

An instance of a group that is gone (deleted with `orphan`, or whose finalizer was removed by force)
is an **orphan**. The leader of the operator looks for them every `-orphan-sweep` (5 minutes; the
variable `orphan_sweep` of the module) and deletes an orphan without a node once
it is older than `-orphan-after` (15 minutes; `orphan_after`), counted from when the sweep saw it
first; a new leader of the operator begins to count again. **An orphan that runs a node is left as it is** and reported with an
`OrphanedInstance` event in the log of its `NodeProvider`; it is deleted only when the operator runs
with `-delete-orphans` (the variable `delete_orphans` of the module). The metrics endpoint of the
operator counts them by provider: `norca_nodescaler_orphaned_instances` (the orphans the last sweep
left) and `norca_nodescaler_orphans_deleted_total`. Adding the finalizer and
writing the events of a provider need `manage-finalizers` on `NodeGroup` and `write-events` on
`NodeProvider`; the `nodescaler-operator` module grants both.

## A group of a fixed size

A group can keep a set number of machines that run for as long as nodes installed by hand do. The
nodes have to [make their own keys](#nodes-that-make-their-own-keys) (the join endpoint on), and
every reason for the operator to remove a node has to be closed:

```hcl
kind = "norca.io/NodeGroup"
name = "fixed-dc-a"

spec {
  pool       = "default"
  datacenter = "dc-a"
  provider   = "hetzner-eu"
  min        = 2
  max        = 2
  replicas   = 2
  enforce    = true

  node {
    meta = { "norca.scale.protect" = "true" }
  }

  rolling {
    mode = "paused"
  }

  deletion {
    policy = "orphan"
  }
}
```

| A node would go when | Closed by |
| --- | --- |
| the autoscaler lowers the scale | `min = max = replicas`; without `policy.scale_down` it never lowers it anyway. |
| it reaches its age | Nodes that make their own keys have no age limit. A node whose bootstrap carries its key has a 60-day certificate and is always replaced, so this mode cannot keep a node. Leave `rolling.max_node_age` unset. |
| the template (`spec.node`) or `rolling.generation` changes | `norca.scale.protect = "true"` on the node, and `rolling.mode = "paused"`. |
| the group is deleted | `deletion.policy = "orphan"`: the instances stay. |

The operator still keeps the count: when the provider loses an instance, it asks for a new one. **A
node that has joined is never deleted for its join**; only an instance that does not join by
`join.deadline`, or that the provider reports as failed, is.

- **The join endpoint has to stay reachable.** A node renews its certificate (7 days by default,
  `join_validity`) at two thirds of its life, so an endpoint that is down for longer than the rest
  of the certificate (about two days) leaves the node without one. Give stable `join_urls`, and a
  longer `join_validity` where the endpoint may be away longer.
- **Put the mark in the template before the first machine.** Adding `norca.scale.protect` to the
  `spec.node` of a running group is itself a change of the template, and replaces the nodes that do
  not have the mark yet. On running nodes, set it by hand:
  `norca node meta apply -node-id <id> norca.scale.protect=true`.
- **A new template does not reach the running machines.** To move them to a new image, set
  `rolling.mode = "auto"`, then remove the mark of one node at a time: the operator replaces it (a
  paused group replaces nothing, not even a node marked with `norca.scale.replace`), the new node
  gets the mark from the template, and the others stay as long as they have theirs. Set the mode
  back to `paused` at the end.
- **`enforce = false` is not the same.** The machines are created, but nothing is ever replaced,
  and a node whose bootstrap carried its key runs until its certificate expires.

A machine that the operator should not manage at all is installed by hand: a node without the marks
of a group is left alone.

## In the web UI

- **Clients:** a node the operator created has the badge **Autoscaled**, and its state from its
  group: **Removing** (a scale down), **Replacing**, **Outdated** (the rollout will replace it),
  **Slow join**, and **Unverified** for a node with the marks of a group that does not list it.
  The filter **Node Group** shows the nodes of a group, with the number of instances still joining.
- **A client:** the card **Node group** links the group, and shows the instance, the template
  revision and the rolling generation the node was created with, the expiry of its certificate, and
  when it is replaced by its age (the soft limit with the jitter of the node, and the hard limit).
- **The object of a group** (Objects, `norca.io/NodeGroup`): the scale and the counts, the instances
  of the provider with their nodes (an instance that is still joining is listed before its node is
  in the client list), the scale down in progress, the rolling replacement, the deletion and the
  nodes without an instance.

The badges and the filter come from the status of the groups; a token that can't read the
`NodeGroup` objects sees none.

## Rules

The kind refuses an object when:

- `min` or `max`, of the group or of a window, is below 1;
- `min` is greater than `max`;
- `replicas` is greater than `max`;
- `provider` is not set and `engine` is not `external`;
- `pool`, `datacenter` or `node_class` is changed;
- a window of `schedule` has no `start`, both or neither of `end` and `duration`, none of `min`, `max`,
  `headroom_nodes` and `headroom_percent`, a `min` above its `max` or above the `max` of the group, or
  a `max` below the `min` of the group;
- a duration, a CIDR, a share or an enum value is not in the form above, a nested block has an
  unknown field, or a check has no strategy or more than one.

The status is written by the operator and by the autoscaler, and **a status write replaces the
whole status**: a writer reads the object, changes its own fields and writes it back with the index
it read (the `CAS` of the status write), so neither removes the fields of the other.

## Events

`norca object events norca.io/NodeGroup <name>` shows the log of a group, oldest first:
`Scaled` when the scale was changed (with the reason and the previous count), `ScalingDryRun`
for a dry run, `DiskUnknown` (once) when the disk of its nodes is not known, and the events of the
operator (see [the join of the nodes](#the-join-of-the-nodes)).

## Example

```hcl
kind = "norca.io/NodeGroup"
name = "edge-dc-a"

spec {
  pool       = "edge"
  datacenter = "dc-a"
  min        = 1
  max        = 4
  replicas   = 1
  provider   = "hetzner-eu"
  enforce    = true

  node {
    capacity {
      cpu    = 2000
      memory = 4096
      disk   = 20000
    }
  }

  policy {
    cooldown = "10m"

    check "allocated" {
      source = "norca"
      query  = "cluster.memory_allocated"
      strategy "target-value" { target = 60 }
    }
  }
}
```
