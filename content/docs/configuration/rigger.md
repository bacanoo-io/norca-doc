---
title: "rigger Block"
linkTitle: "rigger"
description: "The \"rigger\" block of the server bounds what a server writes into its Rigger cache of one fetched commit of a git repository: the size of its tree, the size of one file and the number of its files."
---

**Placement:** `server -> rigger`

In a plan of the deployer, the block is [`rigger.server`](/docs/deployer/configuration#riggerserver), written to every server.

The `rigger` block bounds what a server fetches for **Rigger**, the package manager. A server fetches
the git repositories that its users name: a [registry](/docs/api/rigger-registries) that is synced, and
the modules and stacks of an [install](/docs/api/rigger-install) or a
[stack](/docs/api/rigger-stacks). It writes the tree of the commit it reads into its Rigger cache
(`[data_dir]/server/rigger/cache`). A tree is small in a repository and may be large on the disk: a
file of zeros of many gigabytes packs into kilobytes, and a tree may name millions of files. The block
bounds **one fetched commit**, what one clone or fetch writes into **the mirror of a repository**,
**the steps of one evaluation** of a module or a stack, and **the memory and the time of the process** a
server evaluates the modules and stacks of an operation in.

```hcl
server {
  enabled = true

  rigger {
    fetch_tree_max_bytes   = "1GiB"
    fetch_file_max_bytes   = "128MiB"
    fetch_tree_max_files   = 100000
    fetch_mirror_max_bytes = "1GiB"
    evaluation_max_steps   = 1000000
    evaluation_max_memory  = "1GiB"
    evaluation_max_time    = "60s"
  }
}
```

## `rigger` Parameters

- `fetch_tree_max_bytes` `(string: "1GiB")` - The most that the files of the tree of one fetched commit
  may have together.

- `fetch_file_max_bytes` `(string: "128MiB")` - The most that one file of the tree may have.

- `fetch_tree_max_files` `(int: 100000)` - The most files that the tree may have.

- `fetch_mirror_max_bytes` `(string: "1GiB")` - The most that one clone or fetch may write into the
  mirror of a repository (its history).

- `evaluation_max_steps` `(int: 1000000)` - The most steps of one evaluation of a module or a stack: a
  call of a function, an item that a function returns or that a `for` expression or a splat iterates
  over. An evaluation past it fails with "it took more than 1000000 steps, the limit of the engine (the
  setting rigger.evaluation_max_steps of the server configuration)". The time limit of an evaluation
  (30 seconds) holds besides.

- `evaluation_max_memory` `(string: "1GiB")` - The memory of the process that evaluates the modules and
  stacks of an operation ([below](#the-process-of-the-evaluations)), **on Linux only**. An evaluation past
  it ends the process, and the operation fails with "the evaluation process ended: out of memory: the
  evaluation needed more than 1.0 GiB (rigger.evaluation_max_memory of the server configuration)". An
  eighth of it, at least 8 MiB and at most 256 MiB, is the stack of the process, on every system.

- `evaluation_max_time` `(string: "60s")` - How long one evaluation in that process may take before the
  server kills the process. The operation fails with "the evaluation process ended: it was killed after the
  time limit of 1m0s (rigger.evaluation_max_time of the server configuration)".

The four sizes are strings with a unit (`"512MiB"`, `"2GiB"`) or a plain number of bytes;
`evaluation_max_time` is a duration with a unit (`"90s"`, `"2m"`). A setting that is left out or is `0`
uses its default. A negative value, a size that does not parse, or a duration without a unit is a
configuration error: the agent does not start, and `norca config validate` reports the same error.

## The process of the evaluations

**A server evaluates the modules and stacks of an operation in a process of its own**: the `norca` binary
run again as a hidden command, which is not for users. The operations are a plan, an apply, a destroy and
the status of a stack, and an install (with or without its plan). One process serves one operation and
ends with it; the next operation starts a new one.

- **A stack overflow, or an allocation past the memory, ends that process, not the server.** The
  operation fails and names the cause; the leader, its Raft term and the other operations go on.
- **On Linux the process bounds its memory itself** before it reads its first request: `GOMEMLIMIT` is
  `evaluation_max_memory`, and its address space (`RLIMIT_AS`) is what it has when it starts plus
  `evaluation_max_memory`, because a Go binary reserves address space it does not use. On other systems
  the memory is not bounded; the time and the stack are. `GET /v1/rigger/info` reports which
  ([`MemoryEnforced`](/docs/api/rigger-info)).
- **The time runs per evaluation**, from the request to the first byte of its answer: a process that waits
  for the next evaluation of its operation is not killed. The engine of Rigger stops an evaluation after
  30 seconds by itself, so with the defaults that limit comes first; `evaluation_max_time` holds for what
  the engine can't stop, such as the work inside one step.
- **A process that can't be started fails the operation.** The server never evaluates in its own process
  instead.
- The validations, tests and forms the servers evaluate outside these operations (reading a version of a
  module or a stack for an install form, for example) stay in the server's process. `rigger stack render`
  and `rigger module render` evaluate on the machine they run on.

## What happens at a limit

**A commit past a limit is not written into the cache.** The sync or the install that asked for it
fails with `the tree of the commit is past a limit of the fetcher` and the limit that was passed (for a
file, its name and size), naming the setting that raises it. A mirror past its limit is not kept
either. A registry whose sync fails this way gets the phase `Error` with that message
and keeps what its last good sync found.

- **The defaults are tighter than those of the `rigger` program** (4 GiB a tree, 1 GiB a file,
  1,000,000 files). The program fetches what its own user names, into the cache of that user. A server
  fetches what other people name, into the data directory that also holds the state of the cluster,
  and runs several fetches at a time.
- **Each server has its own cache**, so set the block on every server. Any server may become the leader,
  which runs the operations, so set the evaluation limits on every server too.
- **A change needs a restart of the servers.** The servers read the block when they start; a reload
  (`SIGHUP`) does not apply it.
- **The fetch limits are for git sources**: the servers read no OCI source.
- When several configuration files are merged, a later file sets the limits it names and keeps the
  others.
