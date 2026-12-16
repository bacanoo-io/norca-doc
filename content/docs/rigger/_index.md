---
title: "Rigger"
linkTitle: "Rigger"
description: "Rigger, the package manager of Norca: modules written in typed HCL, stacks of modules with a lock file, registries, signatures and server-side releases. How it works, how to write and publish modules, the language, one fleet over many regions, versions, permissions and troubleshooting."
weight: 9
---

**Rigger** is the package manager of Norca. It installs **modules**, packages written in typed HCL
that hold jobs together with the namespaces, quotas, node pools, ACL kinds, network policies,
Variables, keys of the Consul KV, CSI volumes, object kinds, admission policies, external services,
custom objects and operator configuration that belong to them, and **stacks**,
the modules of a region with their values, wired together through their outputs and pinned in a
lock file. Every install is a **release**: the servers apply its resources in a fixed order,
record a revision, and can upgrade, roll back, test, check for drift and uninstall it.

Rigger is part of Norca, in two tools. **`norca rigger`** in the `norca` binary is the operations
client: it has every command, and alone the commands that talk to a cluster. The **`rigger`** program
is the authoring tool: validate, test, render, format, vendor, sign and publish, plus the generators,
without a cluster. **The servers of a cluster evaluate every module and stack they install**: a stack
`norca rigger` sends as a package with its sources, and what they fetch by name for the web UI and
the [install API](/docs/api/rigger-install). One stack per region can share a fleet layer: see
[one fleet, many regions](/docs/rigger/fleet).

![The parts of Rigger: sources, who evaluates, what is installed, the objects of a release](images/rigger-overview.svg)

## In five commands

```shell
norca rigger search nats                       # the global registry, without a cluster
norca rigger show norca/nats                   # versions, signers, variables, outputs
norca rigger install norca/nats --version "~> 2.0" --name nats --namespace apps
norca rigger release status nats --namespace apps
norca rigger release rollback nats --namespace apps
```

A module of your own, from its directory:

```shell
norca rigger module validate ./web             # without a cluster: files, examples, jobs decoded
norca rigger module test ./web                 # tests/*.riggertest.hcl
norca rigger install ./web --name shop -f values.vars.hcl
```

Several modules as a stack:

```shell
norca rigger stack sync ./platform             # resolve versions, verify, write rigger.lock.hcl
norca rigger stack plan ./platform -f values/prod.vars.hcl
norca rigger stack apply ./platform -f values/prod.vars.hcl
```

## The parts at a glance

| Part | What it is | Read more |
| --- | --- | --- |
| **Module** | A directory of HCL files named after what they hold: `metadata.hcl`, `variables.hcl`, `<name>.norca.hcl` (a job), `<name>.acl.hcl` (an ACL policy), ..., `outputs.hcl`, `tests/`. | [Writing a module](/docs/rigger/writing-a-module), [module language](/docs/rigger/module-language) |
| **Stack** | A directory with `stack.hcl`: the modules of a region with their values, references between them, parts, plain job and resource files, a lock file. | [Writing a stack](/docs/rigger/writing-a-stack), [stack language](/docs/rigger/stack-language) |
| **Release** | One install of a module: a `rigger.norca.io/Release` object with revisions, applied by the servers. | [Lifecycle](/docs/rigger/lifecycle), [releases on the servers](/docs/rigger/releases) |
| **Registry** | Where versions come from: the global registry (an index), git registry repositories such as the [Norca registry](/docs/rigger/norca-registry), OCI repositories, directories, bundles. | [Registries and sources](/docs/rigger/registries) |
| **Lock file** | `rigger.lock.hcl` of a stack: the version, commit, tree digest and signers of each module. | [Versions and lock files](/docs/rigger/versions) |
| **Keys and signatures** | Cosign-format keys; a signature of the tree digest of a version in `.rigger-signatures/`; the `trust` of a stack. | [Publishing and signing](/docs/rigger/publishing) |

## Pages in this section

{{< cards >}}
  {{< card link="/docs/rigger/architecture" title="How it fits together" subtitle="The authoring tool and the servers, registries and sources, modules, stacks, releases and the objects they make." >}}
  {{< card link="/docs/rigger/writing-a-module" title="Writing a module" subtitle="From the scaffold to a published, signed version, step by step." >}}
  {{< card link="/docs/rigger/writing-a-stack" title="Writing a stack" subtitle="Several modules, references between them, values, secrets, the lock file." >}}
  {{< card link="/docs/rigger/module-language" title="Module language" subtitle="Every file, block and attribute of a module." >}}
  {{< card link="/docs/rigger/stack-language" title="Stack language" subtitle="stack.hcl, parts, plain files, secrets, values files, the lock file." >}}
  {{< card link="/docs/rigger/fleet" title="One fleet, many regions" subtitle="A fleet layer and a stack or workbook per region." >}}
  {{< card link="/docs/rigger/expressions-and-functions" title="Expressions and functions" subtitle="References, functions, encoders, runtime references." >}}
  {{< card link="/docs/rigger/versions" title="Versions and lock files" subtitle="Tags, constraints and ~>, the lock file, upgrades." >}}
  {{< card link="/docs/rigger/lifecycle" title="Lifecycle" subtitle="Install, upgrade, rollback, uninstall, destroy, drift, taking over; the authoring tool and the servers." >}}
  {{< card link="/docs/rigger/releases" title="Releases on the servers" subtitle="The release object, the order of an apply, atomic mode, hooks, ownership." >}}
  {{< card link="/docs/rigger/registries" title="Registries and sources" subtitle="The global registry, git and OCI sources, registries of the cluster, bundles." >}}
  {{< card link="/docs/rigger/publishing" title="Publishing and signing" subtitle="Keys, signatures, tags, trust, getting listed in the global registry." >}}
  {{< card link="/docs/rigger/norca-registry" title="Norca registry" subtitle="The operations modules of a Norca cluster." >}}
  {{< card link="/docs/rigger/configuration" title="Configuration and limits" subtitle="The rigger program and norca rigger, the servers, the /v1/rigger API, limits." >}}
  {{< card link="/docs/rigger/permissions" title="Permissions" subtitle="The ACL rights each operation needs." >}}
  {{< card link="/docs/rigger/troubleshooting" title="Troubleshooting" subtitle="Common errors and what to do, offline use." >}}
  {{< card link="/docs/rigger/glossary" title="Glossary and FAQ" subtitle="The terms of Rigger, and common questions." >}}
{{< /cards >}}

## Elsewhere

- **Command reference:** [`norca rigger`](/docs/commands/rigger) and its subcommands.
- **HTTP API:** [Releases](/docs/api/releases), [Rigger Installs](/docs/api/rigger-install),
  [Rigger Stacks](/docs/api/rigger-stacks), [Rigger Registries](/docs/api/rigger-registries).
- **Web UI:** the **Packages** page, with its catalog and install form
  ([Rigger catalog](/docs/features/packages/rigger-catalog)).
- **Deployer:** a deployment plan applies a stack after the cluster is up
  ([Rigger stacks of the deployer](/docs/deployer/rigger)).
- **GitOps:** stacks applied from Git repositories by the deployer's GitOps controller, and the
  platform workbook, which keeps the objects of a running platform in a directory of files and applies them as
  stacks ([GitOps](/docs/gitops)).
- **Feature overview:** [Package management](/docs/features/packages).
