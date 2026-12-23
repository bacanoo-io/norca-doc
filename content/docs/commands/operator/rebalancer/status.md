---
title: "Command: operator rebalancer status"
linkTitle: "status"
description: "The operator rebalancer status command displays the mode, the live settings and the last pass of the rebalancer of the region."
weight: 1
---

The `operator rebalancer status` command displays the status of the
[rebalancer](/docs/features/rebalancer) of the region. The leader answers,
whichever agent the command talks to, because only the leader runs the
rebalancer. The status holds:

- the mode (below), the server that answered, and the **live** settings of the
  [`rebalancer` block](/docs/configuration/rebalancer): a reload shows at once,
  before the next pass;
- the last pass, as that pass saw it: when it ran and how long it took, its
  error, the fragmentation of every node pool in every datacenter, the
  [blocked work](#blocked-work) with `trigger = "blocked"`, the drains it
  planned, the running rebalance drains with who asked for them, the nodes in
  their [cooldown](/docs/features/rebalancer#the-guards), the moved allocations
  whose replacement runs in another datacenter, and the units and
  nodes it made no plan for, with the kind and the reason of each skip.

| Mode | Meaning |
| --- | --- |
| `off` | `enabled = false`, and nothing runs. |
| `supervising` | `enabled = false`, but the loop runs to supervise and restore drains the rebalancer started: drains of [manual moves](/docs/commands/operator/rebalancer/move), or drains left from before it was disabled. It plans nothing, and stops by itself when none is left. A new leader and a reload into `enabled = false` look for such drains once, so the mode can show for a moment then too. |
| `dry_run` | `enabled = true` and `dry_run = true`: it decides and publishes, and writes nothing. |
| `active` | `enabled = true`: it plans, starts, supervises and restores drains. |

**The status is a snapshot, and the request does not block**: it ignores the
index of a blocking query. To follow the rebalancer, run the command again, or
read the [`Rebalance` events](/docs/features/rebalancer#events). The last pass
lives in the memory of the leader: after a change of leader the status shows
the passes of the new leader, and `No pass yet` until its first one.

## Usage

```plaintext
norca operator rebalancer status [options]
```

If ACLs are enabled, this command requires a token with the `operator:read`
capability. The status shows the job and allocation IDs of every namespace (in
the plans, the blocked work and the reasons) to any token with `operator:read`, and the
[`Rebalance` event topic](/docs/api/events) shows the same to `node:read`.

## Options

- `-json`: Output the status in JSON format: the
  [status of the API](/docs/api/operator/rebalancer#read-the-rebalancer-status).
- `-verbose`: Show every skip and all blocked work of the last pass, and full
  allocation IDs. Without it the command shows the first 20 of each, and the line
  `<n> more skips; -verbose shows all` or `<n> more works; -verbose shows all`.

## Output

The sections come in this order; an empty one prints `None`, and a node is
shown by its name, or by its ID when it has none.

- **Rebalancer:** `Mode`, `Server` (the leader), `Trigger`
  ([`trigger`](/docs/configuration/rebalancer#trigger)), `Scope`, `Interval`,
  `Max Concurrent Drains`, `Max Score Loss`
  ([`max_score_loss`](/docs/configuration/rebalancer#max_score_loss)),
  `Last Pass` (the time, its age and how long it took;
  `No pass yet` before the first pass) and `Last Error` when the pass, or the
  loop before any pass, failed.
- **Fragmentation:** per node pool and datacenter, the fragmentation of the free
  CPU and memory and the larger of the two (`F`), with three decimals. A pass
  of the `supervising` mode measures nothing.
- **Blocked work:** the task groups that wait for room, and what the pass found out
  about each ([below](#blocked-work)). The section is there only while the live
  `trigger` is `"blocked"`.
- **Plans:** the drains the pass chose, best first: the fragmentation before and
  after, the improvement, the utilization of the node, the score and the number of
  allocations. `Improvement` is by how much the drain makes the largest free block of
  CPU or of memory on one node larger, as a share of the drained node
  ([what it means](/docs/configuration/rebalancer#what-min_improvement-means)). It is
  `0.000` with `after_drain = "ineligible"`.
  `Score` is the change of the
  [scores the scheduler gives the allocations](/docs/configuration/rebalancer#what-max_score_loss-means)
  for their preferences, over all of them, negative for a loss. An allocation
  without a score counts nothing in it, and a change below 0.005 shows as
  `+0.00`; `-json` has the exact value.
- **Rebalance Drains:** the running drains of the rebalancer. `Requested By` is
  who asked for a manual move, `rebalancer` for a drain of the loop.
- **Cooldowns:** the nodes the rebalancer leaves alone until `Until`. `Last Drain
  By` is the accessor of the last drain of the node, as `Started By` of
  [`norca node status -verbose`](/docs/commands/node/status) shows it, and `-`
  without an identity (ACLs off, or the anonymous token). `node:<node ID>` there
  means the node's own shutdown drain came after the drain the cooldown runs
  from, which never starts one itself; the bare node ID means the node shut
  down during that drain, with ACLs on, and with ACLs off too when that drain
  started after the server checked the shutdown drain. `Backed Off` is `yes` when
  the rebalancer canceled its own drain (a blocked evaluation, `drain_timeout` or
  protection).
- **Moved To Another Datacenter:** the allocations a rebalance drain moved whose
  replacement runs in another datacenter: the job as `<namespace>/<job>`, the two
  datacenters and the replacement. An entry stays while the drain runs and for an
  hour after it, or for two intervals when that is longer
  ([what counts](/docs/features/rebalancer#replacements-in-another-datacenter)).
- **Skips:** `Pool`, `Datacenter`, `Node` (`<none>` for a skip of a whole unit),
  `Kind` and `Reason`. The server keeps at most 1000 skips of a pass; a pass with
  more adds the line `<n> skips not kept by the server`.

## Blocked work

With [`trigger = "blocked"`](/docs/configuration/rebalancer#the-trigger-blocked) the
section answers why a job still waits. It has one row for each group with a blocked
evaluation, the highest priority first and then the one that waits longest: the job, the
group, the version and the priority of the job, and since when it waits (when its blocked
evaluation was created; a new version of the job starts anew).

| State | Meaning |
| --- | --- |
| `planned` | A drain is planned for it on `Node`. The reason says whether it started. |
| `held` | `Node` was drained for it already. No other node is drained for it while that drain runs and before `Held Until`. |
| `fits_now` | It fits on `Node` without a drain. That can be any ready and eligible node of the region that its job allows. |
| `fits_drained` | It fits on `Node`, which is drained for other work, beside that work. |
| `no_fit` | No drain makes room for it. The reason counts the checked nodes by what is missing. |
| `not_checked` | The pass did not look for room for it. The reason says why. |

[Why does my job still wait?](/docs/features/rebalancer#why-does-my-job-still-wait)
explains the reasons and tells what to do for each state. A group can be checked for
several pools and datacenters; the row has the first state of the table that applies.
The server keeps the first 200 works and counts the rest:
`<n> works not kept by the server`. `Not looked at in this pass` in place of the table
means that the last pass did not look for blocked work, for example because it ran before
the `trigger` was changed or failed early; `None` means that no work waits.

The next five examples are of a cluster with four nodes in `dc1` and one in `dc2`, a job
`web` with one allocation on each node of `dc1`, and a job `report` that needs more room
than any of them has left. `web` spreads over the nodes, so
[`max_score_loss`](/docs/configuration/rebalancer#the-trigger-blocked) is `1.5`. A drain was
started for the work:

```plaintext
Blocked work
Job             Group  Version  Priority  Since                 State    Node      Held Until  Reason
default/report  build  6        50        2026-12-22T11:36:28Z  planned  client-3  -           the drain was started
```

The next pass, while the drain runs. With `node_cooldown = "1m"` and
`drain_timeout = "5m"` the work is held for 5 minutes from the start of the drain:

```plaintext
Blocked work
Job             Group  Version  Priority  Since                 State  Node      Held Until            Reason
default/report  build  6        50        2026-12-22T11:36:28Z  held   client-3  2026-12-22T11:41:41Z  the drain for it runs

Rebalance Drains
Node      Started               Requested By  Reason
client-3  2026-12-22T11:36:41Z  rebalancer    room for blocked work default/report/build@6, pool default, datacenter dc1, fragmentation 0.750 -> 0.705, improvement 0.31, utilization 0.31, 1 allocations, score -1.50
```

It fits without a drain, on a node of a datacenter that the rebalancer skips because it
has too few nodes:

```plaintext
Blocked work
Job             Group  Version  Priority  Since                 State     Node      Held Until  Reason
default/report  build  4        50        2026-12-22T11:35:25Z  fits_now  client-5  -           it fits on a node without a drain

Skips
Pool     Datacenter  Node    Kind             Reason
default  dc2         <none>  min_pool_nodes   1 schedulable nodes, fewer than min_pool_nodes 3
default  dc1         <none>  no_blocked_work  no blocked work waits for room in this unit
```

No node meets a constraint of the job:

```plaintext
Blocked work
Job             Group  Version  Priority  Since                 State   Node  Held Until  Reason
default/report  build  2        50        2026-12-22T11:33:26Z  no_fit  -     -           4 nodes checked, ${meta.gpu} = true (4)

Skips
Pool     Datacenter  Node      Kind                 Reason
default  dc2         <none>    min_pool_nodes       1 schedulable nodes, fewer than min_pool_nodes 3
default  dc1         client-3  blocked_work_no_fit  default/report group build: ${meta.gpu} = true
default  dc1         client-2  blocked_work_no_fit  default/report group build: ${meta.gpu} = true
default  dc1         client-4  blocked_work_no_fit  default/report group build: ${meta.gpu} = true
default  dc1         client-1  blocked_work_no_fit  default/report group build: ${meta.gpu} = true
```

The waiting job has a lower priority than the one that would have to move:

```plaintext
Blocked work
Job             Group  Version  Priority  Since                 State   Node  Held Until  Reason
default/report  build  3        40        2026-12-22T11:34:27Z  no_fit  -     -           4 nodes checked, its drain would move work of a higher priority (4)

Skips
Pool     Datacenter  Node      Kind                   Reason
default  dc2         <none>    min_pool_nodes         1 schedulable nodes, fewer than min_pool_nodes 3
default  dc1         client-3  blocked_work_priority  default/web has priority 50, above the priority 40 of the blocked work default/report/build@3
default  dc1         client-2  blocked_work_priority  default/web has priority 50, above the priority 40 of the blocked work default/report/build@3
default  dc1         client-4  blocked_work_priority  default/web has priority 50, above the priority 40 of the blocked work default/report/build@3
default  dc1         client-1  blocked_work_priority  default/web has priority 50, above the priority 40 of the blocked work default/report/build@3
```

Another cluster, with one job that is too large and one in a datacenter without nodes, in
a pool that is smaller than `min_pool_nodes`:

```plaintext
Blocked work
Job               Group   Version  Priority  Since                 State        Node  Held Until  Reason
default/big       group1  0        1         2026-12-22T09:28:26Z  not_checked  -     -           unit default/dc1 is skipped: 1 schedulable nodes, fewer than min_pool_nodes 2
default/other-dc  group1  0        1         2026-12-22T09:28:26Z  not_checked  -     -           no ready node is in its node pool and datacenters
```

## Examples

An active rebalancer that started a drain in its last pass:

```shell-session
$ norca operator rebalancer status
Rebalancer
Mode                  = active
Server                = norca-1.global
Trigger               = fragmentation
Scope                 = datacenter
Interval              = 5m0s
Max Concurrent Drains = 1
Max Score Loss        = 0.5
Last Pass             = 2026-12-21T10:05:00Z (1m10s ago), took 18ms

Fragmentation
Node Pool  Datacenter  CPU    Memory  F
default    dc1         0.652  0.598   0.652
default    dc2         0.231  0.310   0.310

Plans
Node      Pool     Datacenter  Fragmentation   Improvement  Utilization  Score  Allocations
client-4  default  dc1         0.652 -> 0.565  0.200        0.210        -0.40  3

Rebalance Drains
Node      Started               Requested By  Reason
client-4  2026-12-21T10:05:00Z  rebalancer    pool default, datacenter dc1, fragmentation 0.652 -> 0.565, improvement 0.20, utilization 0.21, 3 allocations, score -0.40

Cooldowns
Node      Until                 Last Drain By  Backed Off
client-2  2026-12-21T13:40:12Z  rebalancer     yes
client-4  2026-12-21T16:05:00Z  rebalancer     no

Moved To Another Datacenter
None

Skips
Pool     Datacenter  Node      Kind             Reason
default  dc1         client-1  utilization      utilization 0.62 above max_candidate_utilization 0.40
default  dc1         client-2  cooldown         not a candidate: in cooldown until 2026-12-21T13:40:12Z
default  dc1         client-5  score_loss       allocation 1b7d3f5a-9e2c-4a86-b3d0-c8f41e6a2b97 of default/cache group redis would lose 1.00 of its score on node client-6, more than max_score_loss 0.5: node-affinity 1.00 -> 0.00
default  dc2         <none>    below_threshold  fragmentation 0.310 below threshold 0.500
```

A disabled rebalancer that supervises the drain of a manual move:

```shell-session
$ norca operator rebalancer status
Rebalancer
Mode                  = supervising
Server                = norca-1.global
Trigger               = fragmentation
Scope                 = datacenter
Interval              = 5m0s
Max Concurrent Drains = 1
Max Score Loss        = 0.5
Last Pass             = 2026-12-21T11:20:00Z (40s ago), took 3ms

Fragmentation
None

Plans
None

Rebalance Drains
Node      Started               Requested By                          Reason
client-3  2026-12-21T11:16:41Z  7c1a5d2e-0b4f-4f43-9a51-3f0f9c2d6b10  pool default, datacenter dc1, fragmentation 0.583 -> 0.479, improvement 0.25, utilization 0.35, 2 allocations, score -1.00

Cooldowns
Node      Until                 Last Drain By  Backed Off
client-3  2026-12-21T17:16:41Z  rebalancer     no

Moved To Another Datacenter
None

Skips
None
```

With `scope = "region"`, a replacement that left its datacenter shows as:

```plaintext
Moved To Another Datacenter
Allocation  Job          From  To   Replacement
2c9d4b7e    default/web  dc1   dc2  7a41c0d9
```

The status in JSON:

```shell-session
$ norca operator rebalancer status -json
```
