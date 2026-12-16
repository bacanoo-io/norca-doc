---
title: "How Rigger fits together"
linkTitle: "How it fits together"
weight: 1
description: "The parts of Rigger and how they build on each other: the rigger program and norca rigger, Rigger on the servers, the global registry, the Norca registry and other registries, modules, stacks, releases and the objects a release creates."
---

Rigger has four layers: **where modules come from**, **who fetches and evaluates them**, **what is
installed**, and **the objects an install creates**.

![The parts of Rigger: sources, who evaluates, what is installed, the objects of a release](../images/rigger-overview.svg)

## Sources: where modules and stacks come from

A module or a stack is named by its **source** (see [registries and sources](/docs/rigger/registries)
for every form):

- **The global registry** is an index, the git repository
  [norca-global-registry](https://github.com/bacanoo-io/norca-global-registry). It holds no code: for
  each listed version of a module or stack it names the repository, tag and commit of its author,
  its tree digest and its signatures. It also holds the namespaces, their signing keys and the
  advisories (warnings and blocked versions). `source = "norca/nats"` is the module `nats` of the
  namespace `norca` there.
- **Registry repositories** are git repositories with `modules/<name>` and `stacks/<name>`
  directories; a version is the tag `<name>/v<version>` (`v<version>` in a repository of one
  module). The [Norca registry](/docs/rigger/norca-registry),
  [bacanoo-io/norca-registry](https://github.com/bacanoo-io/norca-registry), is such a repository:
  the operations modules of a Norca cluster, listed in the global registry as `norca/<name>`. A
  repository of your own works the same way, listed in the global registry or not.
- **Other sources:** `oci://<host>/<repository>` (an OCI registry, tagged by version), a directory,
  and **bundles**, archives that carry the modules of a stack into a network that can't reach their
  repositories. Rigger has no built-in modules: `redis`, for example, is `norca/redis` of the global
  registry.

## Who fetches, verifies and evaluates

**Rigger evaluates a module into a list of resources** (jobs, policies, Variables, ...) with the
metadata of the module (name, version, source, commit, digest, signatures, requirements). **Only the
servers evaluate for a cluster**; the client resolves and packs:

| | The client: `norca rigger`, the deployer, the GitOps operator | Rigger on the servers |
| --- | --- | --- |
| Does | resolves a stack in a directory and fetches every source it uses, verifies digests, signatures and the lock file, and packs it | evaluates the package and checks every source it records; fetches a published stack or a module by name itself |
| Reads | Every kind of source, on the machine it runs on | For a package nothing: its sources are in it. By name: the [registries of the cluster](/docs/api/rigger-registries) at their last sync (`global` among them) and imported bundles |
| Credentials | Its own user's: [`rigger login`](/docs/commands/rigger/login), `RIGGER_GIT_*`, `RIGGER_OCI_*`, the ssh agent | The Variable that the `authSecret` of a registry names, used only for a caller who may read it |
| Cache | `RIGGER_CACHE_DIR`, else `rigger` in the user's cache directory | `<data_dir>/server/rigger/cache` of each server, bounded by the [`rigger` block](/docs/configuration/rigger) |
| Evaluates in | nothing for a cluster; `rigger stack render` evaluates the same package offline | A [process of its own](#the-process-of-the-evaluations) per operation, bounded in memory and time |
| A stack apply | follows the operation | An [operation](/docs/api/rigger-stacks#operations) on the leader, with its log on the system bus |

**The resources go through the [release API](/docs/api/releases) with the caller's token.** Admission,
quotas and ACLs hold for every resource, and the servers record the release. Rigger never writes a job
or a policy behind the release API's back. Every release the servers evaluate is admitted as
`serverRendered`, with the sources they checked in `release.sources`
([the sources admission sees](/docs/api/rigger-stacks#the-sources-admission-sees)).

**Two tools, one purpose each.** The `rigger` program is the authoring tool: it validates, tests,
renders, formats, vendors, signs and publishes, has the generators (`rigger generate examples`,
`rigger operator init`) and `rigger completion`, and changes no cluster. `norca rigger` is the
operations client: it has the same authoring commands but the generators, and it alone runs the
commands that read or change a cluster. See [the authoring tool and the
servers](/docs/rigger/lifecycle#the-authoring-tool-and-the-servers).

### The process of the evaluations

**The servers evaluate the modules and stacks of other people, so they do it in a process of their own.**
The server that runs an operation (the leader) starts the `norca` binary again as a hidden command for it,
sends it every evaluation of the operation, and ends it with the operation. The operations are a plan, an
apply, a destroy and the status of a stack, and an install. What the language can't bound, the stack and
the memory of a process, is bounded by that process:

```mermaid
flowchart LR
    Op["Operation on the leader<br/>(stack plan, apply, destroy, status; install)"] -->|"each evaluation"| Child["Process of the evaluations<br/>stack: 1/8 of the memory, 8 to 256 MiB<br/>memory: rigger.evaluation_max_memory (Linux)"]
    Child -->|"resources, values"| Op
    Op -->|"after rigger.evaluation_max_time"| Kill["kill the process"]
    Child -.->|"stack overflow, out of memory"| End["the process ends:<br/>the operation fails, the server goes on"]
```

- **A stack overflow, an allocation past the memory, or an evaluation past the time ends the process, and
  the operation fails with the cause** (`the evaluation process ended: ...`, see
  [troubleshooting](/docs/rigger/troubleshooting#the-process-of-the-evaluations)). The leader keeps its
  leadership, and the next operation starts a new process.
- **The limits** are `rigger.evaluation_max_memory` (1 GiB, enforced on Linux) and
  `rigger.evaluation_max_time` (60 seconds per evaluation) of the
  [`rigger` block](/docs/configuration/rigger#the-process-of-the-evaluations); the steps
  (`rigger.evaluation_max_steps`) and the 30 seconds of the engine hold inside the process as everywhere.
- **The process refuses what the server refuses**: it has the same decoders of resources, the same check of
  the resources the cluster takes, and the same kinds.
- **A client can ask** how the servers evaluate: [`GET /v1/rigger/info`](/docs/api/rigger-info) reports the
  mode `process` and the limits. The GitOps controller of `norca-deployer` sends an unsigned stack only to
  such servers.
- The validations, tests and forms the servers evaluate outside these operations stay in the server's
  process.

## What is installed

- **A module** is installed as **one release**: `norca rigger install <dir|source> --name <release>`,
  or one `module` block of a stack. Installing it again with other values or another version is an
  upgrade of the same release.
- **A stack** installs **one release per `module` block**, one for its plain job and resource files,
  and those of its parts, in the order of their references, and **owns** them: it upgrades them on the
  next apply, removes those it no longer has with `--prune`, and uninstalls them all with
  `stack destroy`. See [one fleet, many regions](/docs/rigger/fleet) for a stack per region with a
  shared part.
- **A release** is an object of the kind `rigger.norca.io/Release` in the namespace of the install,
  with an immutable revision per install, upgrade or rollback
  (`rigger.norca.io/ReleaseRevision`, named `<release>.<n>`). See
  [releases on the servers](/docs/rigger/releases).

## The objects of a release

A release applies its resources in a fixed order and deletes them in the reverse order:

| Order | File of a module | Object |
| --- | --- | --- |
| 1 | `<name>.scheduler.hcl` | Scheduler configuration of the region (the fields it sets) |
| 2 | `<name>.autopilot.hcl` | Autopilot configuration of the region (the fields it sets) |
| 3 | `<name>.quota.hcl` | Quota |
| 4 | `<name>.pool.hcl` | Node pool |
| 5 | `<name>.namespace.hcl` | Namespace |
| 6 | `<name>.acl.hcl` | ACL policy |
| 7 | `<name>.role.hcl` | ACL role |
| 8 | `<name>.auth.hcl` | ACL auth method |
| 9 | `<name>.binding.hcl` | ACL binding rule |
| 10 | `<name>.admin-network.hcl` | Admin network policy |
| 11 | `<name>.network.hcl` | Network policy |
| 12 | `<name>.intention.hcl` | Service intention |
| 13 | `<name>.var.hcl` | Variable |
| 14 | `<name>.kv.hcl` | Key of the built-in Consul KV |
| 15 | `<name>.volume.hcl` | CSI volume (registered, never created) |
| 16 | `<name>.kind.hcl` | Object kind |
| 17 | `<name>.admission.hcl` | Admission policy |
| 18 | `<name>.external.hcl` | External service |
| 19 | `<name>.object.hcl` | Custom object |
| 20 | `<name>.norca.hcl` | Job (hook jobs too, at their phase) |

Jobs carry the marks of their release (`pack.release`, `pack.release_namespace`), custom objects an
owner reference to it; a release deletes what it owns itself. One module can therefore install an
application with its namespace and policies, or an operator with its object kind, its controller
and the ACL policy bound to it.

A few kinds differ from the others. **The scheduler and the autopilot configuration** exist once in a
region: a release owns only the fields its file sets, and nothing is written when one leaves the
release. **A key of the Consul KV** is a key of the built-in KV that the Consul-compatible API of the
clients serves, labelled with the key rather than the file name; it keeps the backend it was written
to, and one created only is left to the application after it exists. **A CSI volume** is registered,
never created: the storage exists already, and its plugin runs before, from another release. See
[resource files](/docs/rigger/module-language#resource-files).

## One path through a stack

```shell
# Offline: what the region eu would get, from the same package the servers evaluate.
rigger stack render ./platform --region eu -f values/prod.vars.hcl

# The client packs the stack; the leader evaluates and applies it as an operation.
norca rigger stack apply ./platform -f values/prod.vars.hcl
```

The CLI, the web UI, GitOps and the deployer's workbook take the same path: the same package gives the
same plan wherever it was started. The apply follows the log of the operation; Ctrl-C cancels it
before its next release. See [lifecycle](/docs/rigger/lifecycle).
