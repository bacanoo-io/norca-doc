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
  error, the fragmentation of every node pool in every datacenter, the drains it
  planned, the running rebalance drains with who asked for them, the nodes in
  their [cooldown](/docs/features/rebalancer#the-guards), and the units and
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
the plans and the reasons) to any token with `operator:read`, and the
[`Rebalance` event topic](/docs/api/events) shows the same to `node:read`.

## Options

- `-json`: Output the status in JSON format: the
  [status of the API](/docs/api/operator/rebalancer#read-the-rebalancer-status).
- `-verbose`: Show every skip of the last pass. Without it the command shows the
  first 20 and the line `<n> more skips; -verbose shows all`.

## Output

The sections come in this order; an empty one prints `None`, and a node is
shown by its name, or by its ID when it has none.

- **Rebalancer:** `Mode`, `Server` (the leader), `Scope`, `Interval`,
  `Max Concurrent Drains`, `Last Pass` (the time, its age and how long it took;
  `No pass yet` before the first pass) and `Last Error` when the pass, or the
  loop before any pass, failed.
- **Fragmentation:** per node pool and datacenter, the fragmentation of the free
  CPU and memory and the larger of the two (`F`), with three decimals. A pass
  of the `supervising` mode measures nothing.
- **Plans:** the drains the pass chose, best first: the fragmentation before and
  after, the utilization of the node and the number of allocations.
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
- **Skips:** `Pool`, `Datacenter`, `Node` (empty for a skip of a whole unit),
  `Kind` and `Reason`. The server keeps at most 1000 skips of a pass; a pass with
  more adds the line `<n> skips not kept by the server`.

## Examples

An active rebalancer that started a drain in its last pass:

```shell-session
$ norca operator rebalancer status
Rebalancer
Mode                  = active
Server                = norca-1.global
Scope                 = datacenter
Interval              = 5m0s
Max Concurrent Drains = 1
Last Pass             = 2026-12-21T10:05:00Z (1m10s ago), took 18ms

Fragmentation
Node Pool  Datacenter  CPU    Memory  F
default    dc1         0.652  0.598   0.652
default    dc2         0.231  0.310   0.310

Plans
Node      Pool     Datacenter  Fragmentation   Utilization  Allocations
client-4  default  dc1         0.652 -> 0.531  0.210        3

Rebalance Drains
Node      Started               Requested By  Reason
client-4  2026-12-21T10:05:00Z  rebalancer    pool default, datacenter dc1, fragmentation 0.652 -> 0.531, utilization 0.21, 3 allocations

Cooldowns
Node      Until                 Last Drain By  Backed Off
client-2  2026-12-21T13:40:12Z  rebalancer     yes
client-4  2026-12-21T16:05:00Z  rebalancer     no

Skips
Pool     Datacenter  Node      Kind             Reason
default  dc1         client-1  utilization      utilization 0.62 above max_candidate_utilization 0.40
default  dc1         client-2  cooldown         not a candidate: in cooldown until 2026-12-21T13:40:12Z
default  dc2                   below_threshold  fragmentation 0.310 below threshold 0.500
```

A disabled rebalancer that supervises the drain of a manual move:

```shell-session
$ norca operator rebalancer status
Rebalancer
Mode                  = supervising
Server                = norca-1.global
Scope                 = datacenter
Interval              = 5m0s
Max Concurrent Drains = 1
Last Pass             = 2026-12-21T11:20:00Z (40s ago), took 3ms

Fragmentation
None

Plans
None

Rebalance Drains
Node      Started               Requested By                          Reason
client-3  2026-12-21T11:16:41Z  7c1a5d2e-0b4f-4f43-9a51-3f0f9c2d6b10  pool default, datacenter dc1, fragmentation 0.441 -> 0.302, utilization 0.35, 2 allocations

Cooldowns
Node      Until                 Last Drain By  Backed Off
client-3  2026-12-21T17:16:41Z  rebalancer     no

Skips
None
```

The status in JSON:

```shell-session
$ norca operator rebalancer status -json
```
