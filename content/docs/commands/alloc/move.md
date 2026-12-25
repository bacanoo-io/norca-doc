---
title: "Command: alloc move"
linkTitle: "alloc move"
description: "The alloc move command moves one running allocation to another node or datacenter, after a check that the scheduler can place it there."
---

The `alloc move` command (Norca) moves one running allocation to another node or
datacenter. The servers first check, with the checks of the scheduler, that the
replacement can be placed there. **When it cannot, the move is refused and the
allocation keeps running.** Otherwise the allocation is stopped like a migration
of a node drain, and its replacement is sent to the target. **The allocation does not
wait for a healthy replacement**: a group with `count = 1` is interrupted until the
replacement runs.

| You want to | Use |
| --- | --- |
| Move one allocation to a place you name, or away from its node | `norca alloc move` |
| Stop an allocation and have it placed anywhere, without a check and without regard to its disruption budget | [`norca alloc stop`](/docs/commands/alloc/stop) |
| Move all the work off one node | [`norca operator rebalancer move`](/docs/commands/operator/rebalancer/move) or [`norca node drain`](/docs/commands/node/drain) |

- **The target is not reserved.** When other work takes it before the replacement
  is placed, the replacement goes to another node, which can be the one it came
  from. **When no node has room any more, the allocation is stopped and its
  replacement waits until there is room.** The command says so and exits with `1`.
- **The [disruption budget](/docs/features/disruption-budget) of the group
  applies**, also with `-force`.
- **The [rebalancer](/docs/features/rebalancer) is not needed.** The move works
  while it is off or in `dry_run`, the group needs no
  [opt-in](/docs/job-specification/migrate#rebalance), and none of the settings of
  the rebalancer applies: the protection of a node, its cooldown,
  `max_target_utilization` and `max_score_loss` do not refuse a move.
- The [`shutdown_delay`](/docs/job-specification/group#shutdown_delay) of the group
  and its tasks is always honored.

## Usage

```plaintext
norca alloc move [options] <allocation>
```

The argument is the ID of the allocation or a prefix of it that matches one
allocation only. Without `-node` and `-datacenter` the servers choose another node
of the datacenter the allocation runs in: the one the scheduler scores highest.

The command follows the evaluation of the move until the replacement is placed. It
does not wait until the replacement runs. It is safe to stop the command with
`ctrl-c`: the move goes on.

When ACLs are enabled, this command requires a token with the `alloc-lifecycle`
and `read-job` capabilities for the allocation's namespace. The `node:read`
capability is needed only for a prefix of a node ID in `-node`, and to check the
datacenter when the scheduler chose another node than the servers expected.

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the Agent's local region.

- `-namespace=<namespace>`: The target namespace for queries and actions bound
  to a namespace. Overrides the `NORCA_NAMESPACE` environment variable if set.
  If set to `'*'`, subcommands which support this functionality query all
  namespaces authorized to user. Defaults to the "default" namespace.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. This can be used in cases where
  the usual terminal detection fails. Alternatively, `NORCA_CLI_FORCE_COLOR`
  may be set. This option has no effect if `-no-color` is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. If both `-ca-cert` and `-ca-path` are
  specified, `-ca-cert` is used. Overrides the `NORCA_CAPATH` environment
  variable if set.

- `-client-cert=<path>`: Path to a PEM encoded client certificate for TLS
  authentication to the Norca server. Must also specify `-client-key`. Overrides
  the `NORCA_CLIENT_CERT` environment variable if set.

- `-client-key=<path>`: Path to an unencrypted PEM encoded private key matching
  the client certificate from `-client-cert`. Overrides the `NORCA_CLIENT_KEY`
  environment variable if set.

- `-tls-server-name=<value>`: The server name to use as the SNI host when connecting
  via TLS. Overrides the `NORCA_TLS_SERVER_NAME` environment variable if set.

- `-tls-skip-verify`: Do not verify TLS certificate. This is highly not
  recommended. Verification will also be skipped if `NORCA_SKIP_VERIFY` is set.

- `-token`: The SecretID of an ACL token to use to authenticate API requests with.
  Overrides the `NORCA_TOKEN` environment variable if set.

## Move Options

- `-node=<node ID>`: The node to move the allocation to. A prefix of the ID is
  enough.

- `-datacenter=<datacenter>`: The datacenter to move the allocation to. The
  scheduler chooses the node when it places the replacement. For the datacenter the
  allocation runs in already, the servers choose another node of it during the check,
  as without a target. Cannot be used with `-node`.

- `-dry-run`: Only check the move and show its target. Nothing is changed. **The
  disruption budget is not checked**: it is when the move is written.

- `-force`: Accept what the move loses or changes: data of the allocation that
  stays on its node, a batch job that starts over, and a replacement that runs
  another version of the job. The move is refused without it, with the reasons.
  **It accepts no other refusal**, see [the table](#why-a-move-is-refused).

- `-detach`: Return once the move is written, instead of following it. The ID of
  its evaluation is printed, which can be used with the
  [`eval status`](/docs/commands/eval/status) command.

- `-json`: Output the result and the replacement as one JSON document. The
  replacement is `null` with `-detach`, for a dry run and for a refused move. The
  exit codes stay, and messages go to standard error.

## Why a move is refused

A refusal names its kind and its reason, and nothing was changed. The exit code is
`2`.

| Kind | Meaning | What you can do |
| --- | --- | --- |
| `not_running` | The allocation has stopped or ended. | Nothing: there is nothing to move. |
| `already_moving` | The allocation is marked to move already, by a node drain, an eviction or another move. It keeps the target it got first. | Wait. If it does not stop, `norca alloc stop <allocation>` starts its evaluation again. |
| `client_unknown` | The servers do not know what the client does: the client status is `unknown`, or the node is down, disconnected or gone. A second copy of the allocation could run. | Wait until the client is back or the allocation is lost. |
| `job_type` | A `system` or `sysbatch` job runs on every node that fits it. | Nothing. |
| `no_placement` | The job places no replacement: it is stopped or gone, or the group is gone or has a `count` of 0. | Nothing. |
| `deployment` | The job is being deployed, has canaries that are not promoted, or waits for an [approval](/docs/job-specification/gate). | Finish the deployment first. |
| `blocked_group` | The group waits for room already, with a blocked evaluation. The scheduler would stop the allocation and not try its replacement. | Make room for the group, or lower its `count`. |
| `same_node` | `-node` names the node the allocation runs on. | Name another node. |
| `no_fit` | The replacement does not fit on the node, or on no (other) node of the datacenter. The reason is that of the scheduler: resources, constraints, ports, volumes, rules between jobs, quota, or a node that takes no work. | Read the reason, and choose another target. |
| `version_change` | The replacement would run another version of the job than the allocation does. This shows also for a moment after a new version was registered. | `-force`, or let the job be deployed. |
| `data_loss` | Data of the allocation stays on its node: the group has host volumes, or a sticky [`ephemeral_disk`](/docs/job-specification/ephemeral_disk) that does not migrate. | `-force`, when the data may stay behind. |
| `batch_restart` | The replacement of a batch job starts over. With [`interrupted = "fail"`](/docs/job-specification/reschedule#work-that-must-not-run-twice) there is none: the move ends the work. | `-force`, when it may. |
| `disruption_budget` | The disruption budget of the group does not allow it now. | Try again when more allocations of the group are healthy. `-force` does not help. |
| `changed` | Between the check and the write the job was stopped or got a new version, or the target node drains, is ineligible or is gone. | Run the command again. |

- **A place that only preemption would free is no place**: the check refuses it with
  `no_fit`.
- **A CSI volume with the access mode `single-node-multi-writer` keeps its
  allocation in place**, also when no other allocation uses it: every other node is
  refused with `no_fit` while the volume is claimed.
- **`Not checked`** in the output lists what the servers cannot know: whether the
  target reaches a CSI volume that has requested topologies only, because the
  storage provider returned none. Check it yourself before you move.
- **The check and the write are two steps.** The write looks at the job, the target node
  and the budget again. It does not look again at whether the group became blocked
  or a client was lost in between.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The replacement is on the node or in the datacenter that was asked for, or, without a target, on another node of its datacenter. With `-dry-run`: the move would be accepted. With `-detach`: the move was written. |
| `1` | An error, or the move was written and did not end where it should (below). |
| `2` | The move was refused, and nothing was changed. |

After a move that was written, exit code `1` comes with one of these texts on
standard error, each after `Allocation <ID>`:

| Text | What happened | What to do |
| --- | --- | --- |
| `moved, but not to the target: placed on <node>` | Other work took the target first. A group with a sticky disk often lands on the node it came from. | Move the replacement again, by its new ID. |
| `stopped, but not placed: evaluation <ID> is blocked` | No node has room any more. | The replacement is placed as soon as there is room; see [`eval status`](/docs/commands/eval/status). |
| `stopped, but no replacement was found within 30s.` | The scheduler has not placed it yet. | Look at the job with [`job status`](/docs/commands/job/status). |
| `still runs on <node> and is not marked any more: ...` | An update of the job at the same time took the mark of the move back. Nothing was moved. | Move it again. |
| `still runs on <node>: it is marked to move, but did not stop within 30s.` | The evaluation of the move has not done its work. | Look at the evaluation with `eval status`. |
| `what became of the move is not known, because the server that answers is behind the move.` | The move was written, but the server the command asks does not have it yet. | Look at the allocation with [`alloc status`](/docs/commands/alloc/status). |

The text `The move was written, but what became of it could not be read: <error>` names
no allocation at its start: reading the state failed until the wait was over. Look at the
allocation with `alloc status`.

When the replacement could not be placed in the step that stopped the allocation,
the command adds that the data of the ephemeral disk did not move with it.

> [!IMPORTANT]
> **After some errors the outcome of the move is unknown**, for example when the
> leader changes during the write. The command then says
> `The move may have been written all the same.` and exits with `1`. Check the
> allocation with [`norca alloc status`](/docs/commands/alloc/status) before you try
> again.

## Events and audit

- Every request that is decided publishes one event on the
  [`Rebalance` topic](/docs/features/rebalancer#events), with `RequestedBy`:
  `RebalanceAllocMoved` for a move that was written, `RebalanceSkipped` with the
  `ReasonKind` for a refusal, and `RebalancePlanned` with `DryRun` for a dry run. A
  request that fails with an error publishes none.
- A move also publishes `AllocationEvicted`, as an eviction does.
- The [audit log](/docs/operations/audit-log) records every request as `Alloc.Move`.

## Examples

Check a move without changing anything:

```shell-session
$ norca alloc move -dry-run -node 1264651d eea2bb53
Dry run, nothing was changed. The allocation can move:
Allocation = eea2bb53
Job        = web, group api, namespace default
From       = client-5 (89c8de55), datacenter dc2
To         = client-3 (1264651d), datacenter dc1
Score      = 0.00 -> 0.00
```

`Score` is what the scheduler gives the allocation for the preferences of its job,
such as an affinity, on its node and on the target
([what it means](/docs/configuration/rebalancer#what-max_score_loss-means)). A loss
is shown and never refuses the move.

Move the allocation to the node, here in another datacenter:

```shell-session
$ norca alloc move -node 1264651d eea2bb53
Allocation = eea2bb53
Job        = web, group api, namespace default
From       = client-5 (89c8de55), datacenter dc2
To         = client-3 (1264651d), datacenter dc1
Score      = 0.00 -> 0.00
Evaluation = 78cc745b-caa5-48c6-a048-03a42d06294c
==> 2026-12-22T12:26:10+01:00: Monitoring evaluation "78cc745b"
    2026-12-22T12:26:10+01:00: Evaluation triggered by job "web"
    2026-12-22T12:26:11+01:00: Evaluation within deployment: "a20f5f2a"
    2026-12-22T12:26:11+01:00: Allocation "2ca4bb1d" created: node "1264651d", group "api"
    2026-12-22T12:26:11+01:00: Evaluation status changed: "pending" -> "complete"
==> 2026-12-22T12:26:11+01:00: Evaluation "78cc745b" finished with status "complete"
==> 2026-12-22T12:26:11+01:00: Monitoring deployment "a20f5f2a"

2026-12-22T12:26:11+01:00
ID          = a20f5f2a
Job ID      = web
Job Version = 0
Status      = successful
Description = Deployment completed successfully

Deployed
Task Group  Desired  Placed  Healthy  Unhealthy  Progress Deadline
api         1        1       1        0          2026-12-22T12:35:06+01:00
Allocation eea2bb53 moved: its replacement 2ca4bb1d is placed on client-3 (1264651d)
```

The deployment is that of the job version. It can be an older one that was complete
before the move.

A move that would leave data behind is refused, with exit code `2`. The text says what
`-force` would accept:

```plaintext
Refused to move allocation e2f7b0ce: the data of the allocation stays on node client-3: the group has host volumes (data_loss)
Nothing was changed.
-force would accept:
  * the data of the allocation stays on node client-3: the group has host volumes
```

The port of the group is in use on the target; `-force` does not help:

```plaintext
Refused to move allocation 14ba8120: the allocation does not fit node client-4: network: reserved port collision http=18080 (no_fit)
Nothing was changed.
```

The disruption budget does not allow the move, with or without `-force`:

```plaintext
Refused to move allocation 57ff6411: disruption budget exceeded: task group "api" has 2 healthy allocations and requires 2 (disruption_budget)
Nothing was changed.
```

Move an allocation to another datacenter, with the result as JSON:

```shell-session
$ norca alloc move -json -datacenter dc2 48fa9a1c-5cf8-3d28-2ca7-8e61675fff7c
{
    "Replacement": {
        "AllocID": "eea2bb53-15f9-84d1-78a5-f899fa7f0554",
        "NodeID": "89c8de55-2900-6088-1cdb-b744b8be1eaf",
        "NodeName": "client-5"
    },
    "Result": {
        "AllocID": "48fa9a1c-5cf8-3d28-2ca7-8e61675fff7c",
        "Datacenter": "dc1",
        "DryRun": false,
        "EvalID": "6a15c20c-e04c-f831-811d-a97a634c4462",
        "Forced": false,
        "Group": "api",
        "HintDatacenter": "dc2",
        "HintNodeID": "",
        "JobID": "web",
        "Moved": true,
        "Namespace": "default",
        "NodeID": "a8cf2aa7-2a13-6320-842d-e11ce8919390",
        "NodeName": "client-4",
        "Refusal": "",
        "RefusalKind": "",
        "RequestedBy": "b1ed4990-7f02-174a-3788-72a5d50ea4c9",
        "ScoreAfter": 0.0,
        "ScoreBefore": 0.0,
        "Scored": true,
        "TargetDatacenter": "dc2",
        "TargetNodeID": "89c8de55-2900-6088-1cdb-b744b8be1eaf",
        "TargetNodeName": "client-5",
        "Unchecked": null,
        "Warnings": null
    }
}
```

The fields of `Result` are those of the
[API](/docs/api/allocations#move-allocation). With `-datacenter` the node in
`TargetNodeID` is only the best one at the moment of the check; `Replacement` has the
node the scheduler chose.

A move that was accepted, but whose target was taken by another move before the
replacement was placed. The job allows only these two nodes, and the one the allocation
came from is not eligible any more, so no node is left and the command exits with `1`:

```plaintext
Allocation = ab8a182b
Job        = proxy, group haproxy, namespace default
From       = client-4 (a8cf2aa7), datacenter dc1
To         = client-2 (7ed44fb8), datacenter dc1
Score      = 0.00 -> 0.00
Evaluation = 7b4e46bb-e3e6-0dd2-8cda-423c626c7ec2
==> 2026-12-22T12:28:28+01:00: Monitoring evaluation "7b4e46bb"
    2026-12-22T12:28:28+01:00: Evaluation triggered by job "proxy"
    2026-12-22T12:28:29+01:00: Evaluation within deployment: "dd4ddc14"
    2026-12-22T12:28:29+01:00: Evaluation status changed: "pending" -> "complete"
==> 2026-12-22T12:28:29+01:00: Evaluation "7b4e46bb" finished with status "complete" but failed to place all allocations:
    2026-12-22T12:28:29+01:00: Task Group "haproxy" (failed to place 1 allocation):
      * Constraint "${node.unique.name} regexp ^(client-4|client-2)$": 1 nodes excluded by filter
      * Resources exhausted on 1 nodes
      * Dimension "network: reserved port collision http=18080" exhausted on 1 nodes
    2026-12-22T12:28:29+01:00: Evaluation "5a160b0e" waiting for additional capacity to place remainder
==> 2026-12-22T12:28:29+01:00: Monitoring deployment "dd4ddc14"

2026-12-22T12:28:29+01:00
ID          = dd4ddc14
Job ID      = proxy
Job Version = 0
Status      = successful
Description = Deployment completed successfully

Deployed
Task Group  Desired  Placed  Healthy  Unhealthy  Progress Deadline
haproxy     1        1       1        0          2026-12-22T12:38:22+01:00
Allocation ab8a182b stopped, but not placed: evaluation 5a160b0e is blocked
```

**The last line counts.** The successful deployment above it is the one that placed the
old allocation. The replacement is placed as soon as there is room.
