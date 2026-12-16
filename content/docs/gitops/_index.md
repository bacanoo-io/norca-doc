---
title: "GitOps"
linkTitle: "GitOps"
description: "GitOps in Norca: Rigger stacks applied from Git repositories by the deployer's GitOps controller, and the platform workbook, which keeps the objects of a running platform in a workbook, a directory of files. How it works, configuration, the daemon and the watcher, status, drift, change windows, security, a runbook and troubleshooting."
weight: 9
aliases: ["/docs/deployer/gitops/"]
---

**GitOps** in Norca means that what runs in a cluster is described in a Git repository, and a controller
makes the cluster match the repository: every commit is fetched, checked, planned and applied, and every
difference between the cluster and the last applied commit is found. The controller is part of
[`norca-deployer`](/docs/deployer), the installer and lifecycle tool of Norca clusters. The work itself is
done by [Rigger](/docs/rigger) on the servers: the deployer sends a stack, the servers plan it and apply
it as an **operation**, and the releases it creates are owned, versioned and checked for drift by the
servers' release engine.

**Where the controller runs** is your choice: as `norca-deployer` on a machine you keep (the daemon or the
watcher), or **inside the cluster** as [the GitOps operator](/docs/gitops/operator), `norca-gitops`, which runs
the same engine for `Binding` objects, with leader election and the secrets of each namespace.

The deployer keeps **no state of its own**: what a repository holds is read into memory and never
stored on disk, and what the controller knows between two runs (the last commit applied, the failures,
a pause) is kept in the cluster.

## Two forms

| | Stack bindings | Platform workbook |
| --- | --- | --- |
| **What is in Git** | One [Rigger stack](/docs/rigger/writing-a-stack) per binding: a directory with `stack.hcl`, its own modules and a lock file | A workbook: a directory of plain object files: namespaces, quotas, node pools, ACL, network and admission policies, object kinds, jobs, Variables, CSI volumes, secrets, external services, objects, the scheduler and autopilot configuration, keys of the built-in Consul KV, and stacks written by hand |
| **Who writes it** | A team that packages its application as Rigger modules | A platform team that keeps the objects of a running platform, with one directory per namespace |
| **How it is applied** | The stack as it is | The deployer builds the workbook into stacks (`workbook-cluster`, `workbook-ns-<ns>`, and the written ones) and applies them in order, sending only those that changed |
| **By hand** | `norca-deployer gitops run` | `norca-deployer workbook plan`, `workbook apply` |
| **Continuously** | `norca-deployer gitops daemon` | `norca-deployer workbook watch`, or a workbook binding of `gitops daemon` |
| **Read more** | [Stack bindings](/docs/gitops/stack-bindings) | [Platform workbook](/docs/gitops/platform-workbook), [workbook watch](/docs/gitops/workbook-watch) |

Both share one engine: a **binding** names a repository, a branch or tag and a directory, and a **run**
of a binding fetches, verifies, plans and applies. A workbook binding is a binding whose directory is the
root of a workbook.

**When to use which.** A stack binding fits an application that is a stack already, or a published stack
of a registry. The platform workbook fits the objects that every platform has and that are not packaged:
the namespaces, their quotas and policies, the Variables and secrets of the teams, and the jobs that
are written as plain job files. Both can run side by side; they must not claim the same object.

```mermaid
flowchart LR
    subgraph Git["Git host: Forgejo, Gitea, GitHub, GitLab"]
        Repo["Repository<br/>stack directory or workbook"]
    end
    subgraph Deployer["norca-deployer"]
        Run["gitops run<br/>workbook plan / workbook apply"]
        Daemon["gitops daemon<br/>workbook watch"]
    end
    subgraph Cluster["Norca servers"]
        Plan["Stack plan"]
        Op["Operation<br/>rigger.norca.io/Operation"]
        Rel["Releases<br/>rigger.norca.io/Release"]
        Status["Binding status<br/>Variable gitops/name/status"]
    end
    Repo -- "webhook (HMAC)" --> Daemon
    Daemon -- "poll the head" --> Repo
    Run -- "fetch into memory" --> Repo
    Daemon -- "fetch into memory" --> Repo
    Run --> Plan
    Daemon --> Plan
    Plan --> Op
    Op --> Rel
    Daemon <--> Status
```

## In a few commands

A stack from a repository, once:

```shell
export NORCA_ADDR=https://10.0.0.11:4646 NORCA_TOKEN=... GIT_TOKEN=...
norca-deployer gitops run \
  --provider forgejo --url https://git.example.com/acme/platform-env.git \
  --branch main --subpath stacks/platform --token-env GIT_TOKEN \
  --verify-key-file keys/ops.asc --namespace platform
```

The same stack on every push and poll, from the bindings of a deployment plan:

```shell
NORCA_GITOPS_API_TOKEN=... norca-deployer -c cluster-deploy.hcl gitops daemon --addr :9095
norca-deployer -c cluster-deploy.hcl gitops status
```

A platform workbook, by hand and then continuously:

```shell
norca-deployer workbook init -d cluster-config
norca-deployer workbook validate -d cluster-config
norca-deployer workbook plan -d cluster-config
norca-deployer workbook apply -d cluster-config
norca-deployer workbook watch --config norca-workbook.hcl --mode plan-only
```

## The guarantees

- **An unsigned commit reaches only servers that evaluate stacks in a process of their own.** With a
  `verify` block the commit or tag must carry a PGP signature of one of its keys. Without one, a binding
  that applies, or that only plans when a webhook or the poll runs it, asks the servers first and sends the
  stack only when they evaluate it in a process of their own, which a stack past its limits ends instead
  of the servers; one run only by hand asks nothing. See [Security](/docs/gitops/security).
- **The servers decide what is in sync**, by comparing the stack with the releases of the cluster. The
  same commit applied twice changes nothing.
- **One operation per stack at a time**, on the servers and in the controller.
- **A failure is not hammered.** Transient failures are retried from 1 to 30 minutes; a rejected commit
  waits for the next one; after `max_failures` failures in a row the binding is `Degraded`. See
  [Status and lifecycle](/docs/gitops/status-and-lifecycle).
- **Applies can be stopped without stopping the watching:** `pause`, a [change window](/docs/gitops/change-windows-and-freeze)
  and a `freeze` file committed to the repository.
- **Drift is found and, when asked for, healed** by setting a drifted release back to its deployed
  revision. See [Drift and heal](/docs/gitops/drift-and-heal).
- **A workbook never deletes without being told:** deletes need `--prune` (and `--prune-jobs`,
  `--prune-data`), and larger runs need `--yes-really`. See [Platform workbook](/docs/gitops/platform-workbook#guards-and-limits).

## Pages in this section

{{< cards >}}
  {{< card link="/docs/gitops/architecture" title="How it works" subtitle="A run step by step: fetch, verify, plan, apply, follow; where the state is kept." >}}
  {{< card link="/docs/gitops/stack-bindings" title="Stack bindings" subtitle="Every key of a binding, the providers, published stacks, gitops run and apply." >}}
  {{< card link="/docs/gitops/daemon" title="The GitOps daemon" subtitle="Webhooks with HMAC, filters, debounce, polling, the API, logs, metrics, notifications." >}}
  {{< card link="/docs/gitops/status-and-lifecycle" title="Status and lifecycle" subtitle="The phases of a binding, retries, Degraded, pause, sync, cancel, rollback, destroy, tests, image updates." >}}
  {{< card link="/docs/gitops/drift-and-heal" title="Drift and heal" subtitle="How drift is found, reported and healed, for stacks and for workbooks." >}}
  {{< card link="/docs/gitops/change-windows-and-freeze" title="Change windows and freeze" subtitle="When a binding may apply, and how to stop it from Git." >}}
  {{< card link="/docs/gitops/platform-workbook" title="Platform workbook" subtitle="The layout, the kinds, the manifest, values and secrets, how a workbook becomes stacks, guards and limits." >}}
  {{< card link="/docs/gitops/workbook-commands" title="Workbook commands" subtitle="Every workbook command with its flags, exit codes and JSON formats." >}}
  {{< card link="/docs/gitops/workbook-watch" title="Workbook watch and workbook bindings" subtitle="A workbook applied continuously: the watch block, its API, the self guard, running it as a Norca job." >}}
  {{< card link="/docs/gitops/operator" title="The GitOps operator" subtitle="norca-gitops: the controller as a job of the cluster, Binding objects, secrets with allowed_urls, the webhook, high availability, --object." >}}
  {{< card link="/docs/gitops/placement-and-proxies" title="Placement and proxies" subtitle="Where the tool runs and how it reaches the API and the Git hosts: HTTP CONNECT, SOCKS5, SSH bastions." >}}
  {{< card link="/docs/gitops/security" title="Security" subtitle="Signed commits and tags, tokens and scoped tokens, webhook secrets, the API token, redaction." >}}
  {{< card link="/docs/gitops/runbook" title="Runbook" subtitle="Bringing a platform under a workbook, step by step from read-only to applying." >}}
  {{< card link="/docs/gitops/examples" title="Examples" subtitle="A complete example workbook, a stack binding per provider, CI checks, the watcher as a Norca job." >}}
  {{< card link="/docs/gitops/troubleshooting" title="Troubleshooting" subtitle="Error messages, their causes and what to do." >}}
  {{< card link="/docs/gitops/glossary" title="Glossary and FAQ" subtitle="The terms of GitOps in Norca, and common questions." >}}
{{< /cards >}}

## Elsewhere

- **Rigger:** stacks, releases, operations and drift on the servers ([Rigger](/docs/rigger),
  [lifecycle](/docs/rigger/lifecycle), [releases on the servers](/docs/rigger/releases)).
- **HTTP API:** the stacks API the controller calls ([Rigger Stacks](/docs/api/rigger-stacks)) and the
  release API ([Releases](/docs/api/releases)).
- **Deployer:** a deployment plan holds the bindings under `rigger.gitops` and can apply a workbook as its last
  stage ([configuration reference](/docs/deployer/configuration#gitops)).

## Not available yet

From the v0.1.0 release of `norca-deployer`:

- the **operator form** of the GitOps controller: bindings as objects of the cluster, leader election and
  high availability. Today the daemon and the watcher are processes you run, one instance each;
- the `layers` of the manifest and the file `_ignore.hcl`, which a workbook refuses rather than ignores.

ACL roles, auth methods and binding rules, node pools, network policies, service intentions, CSI volumes, the
scheduler and autopilot configuration and the keys of the built-in Consul KV (`kv/`) came after v0.1.0, with the
Norca servers whose Rigger has these kinds ([kinds and groups](/docs/gitops/platform-workbook#kinds-and-groups)).
