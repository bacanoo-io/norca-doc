---
title: "Rigger Info HTTP API"
linkTitle: "Rigger Info"
description: "How the servers evaluate the modules and stacks of Rigger: the evaluation mode, the memory and time of the process of the evaluations, the limits of the engine and of the fetcher, and the version of the leader."
---

The servers tell a client **how they evaluate the modules and stacks of Rigger**, the package manager,
and within which limits. A client that sends the servers a stack checks here first whether they evaluate it
in a process of their own: the GitOps controller of `norca-deployer` does, before it sends a stack that no
signature vouches for ([unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks)). The Go client is
`client.Rigger().Info()` in `github.com/bacanoo-io/norca/norca/api`.

## Read the evaluation of the servers

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/info` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Release` in the namespace of the request |

**The leader answers**, because it runs the operations; a follower forwards the request. Each limit is the
one the server applies: the setting of its [`rigger` block](/docs/configuration/rigger), or the default
where none is set.

**The right to read it is the right to plan a stack in the namespace.** A token without object `read` on
`rigger.norca.io/Release` in the namespace of the request, and a request without a token on a cluster with
ACLs, get `403`. The namespace is the `namespace` query parameter or `X-Nomad-Namespace`; the region is the
`region` query parameter.

**Servers before the evaluation in a process of their own have no such path** and answer `404`. A client
that needs the isolated evaluation treats a `404` as "not isolated".

### Parameters

- `namespace` `(string: "default")` - The namespace whose releases the token must be able to read.
- `region` `(string: "")` - The region of the agent, which is the default; another region is refused with
  `400` ([regions](/docs/api#regions)).

### Sample request

```shell
$ curl \
    --header "X-Nomad-Token: $NORCA_TOKEN" \
    "https://localhost:4646/v1/rigger/info?namespace=platform"
```

### Sample response

```json
{
  "Version": "0.3.0",
  "Evaluation": {
    "Mode": "process",
    "MaxMemory": 1073741824,
    "MemoryEnforced": true,
    "MaxTime": 60000000000,
    "EngineMaxTime": 30000000000,
    "MaxSteps": 1000000
  },
  "Fetch": {
    "TreeMaxBytes": 1073741824,
    "FileMaxBytes": 134217728,
    "TreeMaxFiles": 100000,
    "MirrorMaxBytes": 1073741824
  }
}
```

Durations are in nanoseconds, sizes in bytes.

| Field | Meaning |
| --- | --- |
| `Version` | The version of Norca of the leader. |
| `Evaluation.Mode` | `process`: the servers evaluate the modules and stacks of an operation in a process of their own, so a stack overflow or an allocation past the memory of that process fails the operation, not the server. It is the only mode; the field lets a client tell another one apart. |
| `Evaluation.MaxMemory` | `rigger.evaluation_max_memory`: the memory the process of the evaluations may take (default 1 GiB). |
| `Evaluation.MemoryEnforced` | Whether `MaxMemory` holds on the system of the leader: `true` on Linux. Elsewhere only the time and the stack bound the process. |
| `Evaluation.MaxTime` | `rigger.evaluation_max_time`: how long one evaluation may take before the server kills the process (default 60 s). |
| `Evaluation.EngineMaxTime` | The time limit of Rigger itself for one evaluation (30 s, not a setting): past it the engine stops the evaluation with an error of its own and the process goes on. |
| `Evaluation.MaxSteps` | `rigger.evaluation_max_steps`: the steps of one evaluation (default 1,000,000). |
| `Fetch.TreeMaxBytes`, `FileMaxBytes`, `TreeMaxFiles`, `MirrorMaxBytes` | The `rigger.fetch_*` limits: one fetched commit of a git repository, one of its files, its number of files, and what one clone or fetch writes into a mirror. |

**Whichever of `EngineMaxTime` and `MaxTime` is shorter ends an evaluation first.** With the defaults
(30 s against 60 s) it is the engine; `MaxTime` holds for what the engine can't stop, such as the work
inside one step. See [the process of the evaluations](/docs/rigger/architecture#the-process-of-the-evaluations).
