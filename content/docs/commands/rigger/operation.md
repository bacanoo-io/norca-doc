---
title: "Command: rigger operation"
linkTitle: "rigger operation"
description: "The rigger operation command follows, cancels and shows an apply or a destroy of a stack that the servers run."
---

The `rigger operation` command reaches an **operation**: an apply or a destroy of a stack that the
servers run (`norca rigger stack apply`, `norca rigger stack destroy`, a GitOps run, the web UI, or a
request of the [stacks API](/docs/api/rigger-stacks#operations)). **`norca rigger` only.**

## Usage

```plaintext
norca rigger operation follow <name> [--namespace ns]
norca rigger operation cancel <name> [--namespace ns]
norca rigger operation status <name> [--namespace ns] [--json]
```

| Command | What it does |
| --- | --- |
| `operation follow` | Follows the log of the operation until it ends. Ctrl-C cancels the operation before its next release; a second Ctrl-C leaves it running. |
| `operation cancel` | Asks the servers to stop the operation before its next release. |
| `operation status` | Shows the operation: its phase, `Running`, then `Succeeded`, `Failed`, `Cancelled` or `Interrupted`. An operation that a change of the leader cut short ends `Interrupted`; apply the stack again. |

## Operation Options

- `--namespace`: The namespace of the stack of the operation. Defaults to `NORCA_NAMESPACE`, else
  `default`.

- `--region`: The region of the operation. Defaults to the region of the cluster.

- `--json`: `status`: write the operation as JSON.

**Following a log tries a failed read again**: a read with no answer, or with a 429 or 5xx (an election
of the leader, a proxy), is tried again for up to 2 minutes. A refusal (404, 403), or a read that failed
for 2 minutes, ends the command with `lost the operation <name>: ...` (exit code 1) and the command
that follows the operation again, which runs on:

```plaintext
norca rigger operation follow shop-20261122-140938-a847 --namespace shop
```

## Examples

```shell
$ norca rigger operation follow shop-20261122-140938-a847
$ norca rigger operation cancel shop-20261122-140938-a847
```
