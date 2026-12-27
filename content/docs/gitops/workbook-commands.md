---
aliases:
  - /docs/gitops/tree-commands
title: "Workbook commands"
linkTitle: "Workbook commands"
weight: 8
description: "Reference of norca-deployer workbook: init, validate, build, graph, plan, apply, status, diff, runs, test, cancel, rollback, destroy, import, connect test, fmt, convert, rekey, watch, sync, pause and resume, with their flags, exit codes, JSON formats and saved plans."
---

`norca-deployer workbook <command>` works on a [platform workbook](/docs/gitops/platform-workbook). The commands that
read only files work offline; the others talk to one region of the cluster.

## Overview

| Command | What it does |
| --- | --- |
| `workbook init [-d DIR]` | Writes `workbook.hcl`, `README.md`, `.gitattributes`, `.gitignore`, and a startup configuration template (mode `0600`) |
| `workbook validate [--rigger] [--changed-since REF] [--format json]` | Checks the workbook offline: paths, names, kinds, manifest, written stacks, value forms, HCL syntax |
| `workbook build --out DIR` | Writes the stacks the workbook is applied as, to read or to validate |
| `workbook graph [--format text\|dot\|mermaid]` | The order of the stacks and, per written stack, which releases wait for which; from the files |
| `workbook plan [--detailed-exitcode] [--format json] [--out FILE] [--full]` | The servers' plan of every stack that changed since their last apply, and what is blocked; `--full` plans every stack; `--out` saves it |
| `workbook apply [PLAN_FILE] [...] [--full] [--adopt]` | Plans, shows the plans, asks, and applies the stacks in order; with `PLAN_FILE` applies a saved plan |
| `workbook status [--versions] [--format json] [--addr A]` | The releases of each stack, their revision, status and drift, the last operation, orphan releases, and the versions; with `--addr`, the state of a running `workbook watch` |
| `workbook diff [--detailed-exitcode]` | Only the drift of the releases (2 with `--detailed-exitcode` when a release drifted) |
| `workbook runs` | The operations of the workbook's stacks, the newest first |
| `workbook test` | Runs the test hooks of every release of the workbook's stacks (exit code 1 when one failed) |
| `workbook cancel` | Cancels the running operation of each stack; the servers stop it before its next release |
| `workbook rollback --stack S [--release R] [--revision N] [--yes]` | Re-applies an earlier revision of the releases of one stack (by default the one before the deployed one) |
| `workbook destroy --stack S [--stack-namespace NS] [--yes]` | Uninstalls every release of one stack; never part of a plan or an apply |
| `workbook import [--kind K]` | Writes the live objects of the region as the files of the workbook |
| `workbook connect test [--wait D] [--no-cache]` | Probes how each region is reached through its placement and remembers it |
| `workbook fmt [--check]` | Formats the HCL files of the workbook (whitespace only); `--check` writes nothing and exits with 2 when a file would change |
| `workbook convert --to hcl\|yaml` | Rewrites the manifest (`workbook.hcl` or `workbook.yaml`) in the other format; never a native Norca file; comments are not carried over |
| `workbook rekey --old-key-file F\|--old-key-env N --new-key-file F\|--new-key-env N [--dry-run]` | Encrypts every `!enc:` value of the workbook again with a new key, in place; all or nothing |
| `workbook watch [--mode plan-only] [--listen A] [--no-poll]` | The watcher: the workbook binding of the `watch` block, applied continuously ([workbook watch](/docs/gitops/workbook-watch)) |
| `workbook sync [--addr A]` | A run of the running watcher now |
| `workbook pause [--addr A] [--reason R]`, `workbook resume [--addr A]` | Stop and start the applies of the watcher; without `--addr`, in the binding status in the cluster |

## Common flags

Every workbook command that reads a workbook takes:

| Flag | Default | Description |
| --- | --- | --- |
| `-d`, `--dir` | `cluster-config` | The root of the workbook |
| `--config` | `NORCA_DEPLOYER_WORKBOOK_CONFIG`, then `./norca-workbook.hcl` if there | The [startup configuration](/docs/gitops/platform-workbook#the-startup-configuration) |
| `--region` | the only region of the startup configuration | The region the stacks go to |
| `--key-file` | `values.key_file` | The key of the workbook's encrypted values; never the master key of the node plan |
| `--values-dir` | `values.dir` | The directory `@path` values are read from |
| `--values-env` | `values.env` | The environment variables `!env:` values may read (names or patterns) |
| `--deploy-plan` | | A node plan of `norca-deployer apply`: an ACL policy, secret, Variable, namespace (also `norca-system`, which `apply` always creates) or stack it has is an error in the workbook |

The commands that talk to the cluster (`plan`, `apply`, `status`, `diff`, `runs`, `test`, `cancel`,
`rollback`, `destroy`, `import`, `connect test`) also take:

| Flag | Description |
| --- | --- |
| `--server` | The API (default: the region's address, `NORCA_ADDR`, then `http://127.0.0.1:4646`) |
| `--norca-token-env` | The variable with the token (default: the region's token, then `NORCA_TOKEN`); overrides the scoped tokens |
| `--norca-ca-cert`, `--norca-insecure-skip-tls-verify` | The TLS of the API |
| `--placement`, `--proxy` | How the region is reached, for this run ([placement](/docs/gitops/placement-and-proxies)) |
| `--stack S`, `--namespace NS` | Only these stacks, or the stacks of these namespace directories (`workbook-ns-<ns>`); whole stacks, in the order of the workbook. In `plan` and `apply` they may also name the stack of a namespace directory that is gone: its release is planned for removal (applied with `--prune`) |
| `--kind K` | Only stacks whose plans change these kinds (identifiers and groups); others are blocked |
| `--prune`, `--prune-jobs`, `--prune-data` | Allow deletes, and the deletes of jobs (purged) and of Variables, CSI volumes (deregistered), keys of the Consul KV and the secrets of a deleted namespace |
| `--on-failure rollback\|stop`, `--rollback-scope release\|run` | The failure policy ([when a stack fails](/docs/gitops/platform-workbook#when-a-stack-fails)); they change what is sent |
| `--format text\|json` | The output |

The global flags `--secret-key` and `--secret-key-file` give the master key, for an encrypted `token` or
`password` of the startup configuration.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Done; with `plan --detailed-exitcode`: nothing to change |
| 1 | An error |
| 2 | A command line the program could not use; with `plan --detailed-exitcode`: changes pending; with `diff --detailed-exitcode`: a release drifted; with `fmt --check`: a file would change |
| 3 | The run is blocked: a guard, mixed versions, or a stale saved plan |
| 4 | A rollback after a failure failed |

## JSON formats

`--format json` writes a document with a schema name:

| Output | Schema |
| --- | --- |
| `workbook plan` | `norca.io/workbook/plan/v1`: a stack not sent has `not_sent`, one sent for a reason `send_reason` |
| `workbook status` | `norca.io/workbook/status/v1` |
| `workbook validate` | `norca.io/workbook/validate/v1` |
| `workbook test` | `norca.io/workbook/test/v1` |
| `workbook diff` | `norca.io/workbook/diff/v1` |
| `workbook runs` | `norca.io/workbook/runs/v1` |
| a saved plan (`--out`) | `norca.io/workbook/savedplan/v1` |

## init

```shell
norca-deployer workbook init -d cluster-config --name acme-prod --config norca-workbook.hcl
```

Writes the skeleton of a new workbook: `workbook.hcl`, `README.md`, `.gitattributes`, `.gitignore`, and the
startup configuration template (`--config`, default `./norca-workbook.hcl`, mode `0600`, outside the workbook). It
refuses a directory that has a manifest already and never overwrites a file. `--name` is the name of the
workbook (default: its directory's name).

## validate

```shell
norca-deployer workbook validate -d cluster-config
norca-deployer workbook validate -d cluster-config --rigger                    # also evaluate each built stack
norca-deployer workbook validate -d cluster-config --changed-since origin/main --format json
```

Checks the workbook **offline**: paths, names, kinds, the manifest, written stacks, value forms, HCL syntax,
the size of each namespace, and, with `--deploy-plan`, the objects a node plan claims too.

- `--rigger` also evaluates each built stack with the Rigger library of the deployer, as `rigger stack
  validate` does (no `rigger` program is needed), with each of its value files and the values of the run
  over them; the sources of the stacks are fetched as for an apply. Offline, this checks the structure of
  the stacks only: the servers check their jobs at `workbook plan`.
- `--changed-since REF` also lists the files changed since a Git ref, by the stacks and kinds they change
  (`modules/<name>/` counts for every written stack that uses it, the manifest and `_ignore.hcl` for every
  stack, and a changed file of a lower
  [layer](/docs/gitops/platform-workbook#layers-one-fleet-many-regions) counts as the workbook's): the
  summary of a pull request.

```text
$ norca-deployer workbook validate -d cluster-config
Workbook example is valid: 3 stacks (workbook-shared, workbook-ns-apps, web-settings)
```

## build and graph

```shell
norca-deployer workbook build -d cluster-config --out /tmp/stacks
norca-deployer workbook graph -d cluster-config --format mermaid
```

`workbook build` writes the stacks the workbook is applied as. For the [example workbook](/docs/gitops/examples#the-example-workbook):

```text
/tmp/stacks/
├── workbook-shared/
│   ├── stack.hcl
│   └── modules/workbook-shared/         # metadata.hcl and the files of shared/
├── workbook-ns-apps/
│   ├── stack.hcl                   # rigger { name = "workbook-ns-apps", namespace = "apps" }, module "workbook-apps" (atomic)
│   ├── secrets.hcl                 # secret "api/db": resolved values as sensitive variables
│   ├── variables.hcl
│   └── modules/workbook-apps/          # metadata.hcl and the files of namespaces/apps/
└── web-settings/                   # the written stack, with modules/settings copied in
```

A secret's resolved value is never written there: `secrets.hcl` reads it from a sensitive variable
(`var.workbook_secret_1`), and only the request carries its value.

`workbook graph` shows the order from the files, without a cluster: `text` (default), `dot` or `mermaid`.
For the example workbook:

```text
1. workbook-shared
   - workbook-shared
2. workbook-ns-apps
   - workbook-apps
3. web-settings
   - settings
```

```mermaid
flowchart LR
  subgraph workbook_shared__["1. workbook-shared"]
    workbook_shared__workbook_shared["workbook-shared"]
  end
  subgraph workbook_ns_apps__["2. workbook-ns-apps"]
    workbook_ns_apps__workbook_apps["workbook-apps"]
  end
  subgraph web_settings__["3. web-settings"]
    web_settings__settings["settings"]
  end
  workbook_shared__ -.-> workbook_ns_apps__
  workbook_ns_apps__ -.-> web_settings__
```

## plan

```shell
norca-deployer workbook plan -d cluster-config
norca-deployer workbook plan -d cluster-config --detailed-exitcode --format json --out plan.json
norca-deployer workbook plan -d cluster-config --namespace apps --prune
norca-deployer workbook plan -d cluster-config --full
```

The servers plan every stack that changed since their last apply (with the plan token of the region, if there
is one), and the guards say what an apply would block. Nothing is written. With `--detailed-exitcode`: 0
nothing to change, 2 changes pending, 3 blocked.

- **A stack the servers answer unchanged is not sent**: the plan shows it as `unchanged (not sent)`, and it
  is in sync. A stack sent for a reason shows it (`sent: its values changed since its last apply`). See
  [how the workbook is applied](/docs/gitops/platform-workbook#how-the-workbook-is-applied).
- **`--full`** plans every stack without asking the servers.
- **A token that may only read** (the plan token of a region) gets no answer from the check: every stack
  is sent and planned, as with `--full`. The check answers only a token that may apply.

> [!NOTE]
> Without `--full`, `workbook plan` does not report drift. Use `workbook diff`, or `--full`.

A plan compares only what its token may read. **A change the token could not compare** is shown as an update
with the reason under it, and kept in the JSON plan:

```text
  ~ release workbook-shared  upgrade
    ~ acl-policy       shop-dev
        not checked: the token may not read acl-policy
```

It says nothing about the object, only that the token could not see it; an apply with a token that may write it
either makes the change or is refused for it ([tokens](/docs/gitops/platform-workbook#tokens-on-the-servers)).

## apply

```shell
norca-deployer workbook apply -d cluster-config
norca-deployer workbook apply -d cluster-config --stack workbook-shared
norca-deployer workbook apply -d cluster-config --prune --prune-jobs --yes
norca-deployer workbook apply -d cluster-config plan.json
```

| Flag | Description |
| --- | --- |
| `PLAN_FILE` | Apply a [saved plan](#saved-plans) |
| `--yes` | Apply without asking |
| `--yes-really` | Apply a run of more changes than `limits.max_changes` |
| `--prune`, `--prune-jobs`, `--prune-data` | Allow deletes |
| `--test` | Run the release tests after each stack's operation (as `limits.test = "after-apply"`) |
| `--allow-mixed-versions` | Apply although the servers of the region run different `major.minor` versions |
| `--max-plan-age D` | How old a saved plan may be (default `24h`) |
| `--replan` | With `PLAN_FILE`: show the plan made now against the saved one, apply nothing |
| `--full` | Send every stack, without asking the servers which changed; sets a drifted object back |
| `--adopt` | Take over, for this run, the objects nobody owns and the releases of another owner ([objects nobody owns](/docs/gitops/platform-workbook#objects-nobody-owns)); the plan marks each take-over `(takes over ...)` |

`workbook apply` plans every stack, checks the guards, shows the plans, asks, and applies the stacks one at a
time in the order of the workbook. It does not stop for a change window or a `freeze` file, which belong to the
controller; it warns about a `freeze` file.

## Saved plans

`workbook plan --out plan.json` saves the plan: a hash of the built stacks, the versions of the program and of the
servers, the prune flags, `--full`, the time, per stack the changes the servers planned, and the stacks the
servers' check had not sent (`not_sent`). **No secret value is in it.**

`workbook apply plan.json` makes the plan again and applies it, without asking, only when it is the same: the
same workbook, region and changes, the same `major.minor` versions, flags no wider, and not older than
`--max-plan-age` (24 hours). Otherwise it names the differences as a **stale plan** (exit code 3). The plan of
each stack's apply is compared with the saved one again. `--replan` only says whether the saved plan still
holds.

- **A stack the saved plan did not send** was approved as changing nothing: planned now, it may only keep what
  it has.
- **`workbook apply plan.json` plans as the plan was made**, with `--full` when it was made with it. A `--full`
  on its command line that differs is a usage error.

A pull request flow:

```mermaid
sequenceDiagram
    participant PR as Pull request CI
    participant M as Merge job
    participant S as Norca servers
    PR->>PR: workbook validate --changed-since origin/main
    PR->>S: workbook plan --detailed-exitcode --format json --out plan.json
    S-->>PR: plans (exit 0, 2 or 3)
    PR->>PR: post the summary, keep plan.json as an artifact
    M->>S: workbook apply plan.json
    S-->>M: the same plan: applied, else stale (exit 3)
```

## status, diff and runs

```shell
norca-deployer workbook status -d cluster-config --versions
norca-deployer workbook diff -d cluster-config --detailed-exitcode
norca-deployer workbook runs -d cluster-config
```

- `workbook status` shows the releases of each stack with their revision, status and drift, the stack's last
  operation, **orphan releases** (releases of a generated stack whose namespace directory was removed; an apply with
  `--prune` uninstalls them), how the last probe reached the
  region, and with `--versions` the versions of the servers against `requires`. With `--addr :9096` it shows
  the state of a running `workbook watch` instead (`--format json`: the answer of `/v1/workbook/status`).
- `workbook diff` shows only the drift.
- `workbook runs` lists the operations of the workbook's stacks, the newest first.

## test and cancel

```shell
norca-deployer workbook test -d cluster-config            # exit 1 when a test failed
norca-deployer workbook cancel -d cluster-config --stack workbook-ns-apps
```

## rollback and destroy

```shell
norca-deployer workbook rollback -d cluster-config --stack workbook-ns-apps                  # the revision before the deployed one
norca-deployer workbook rollback -d cluster-config --stack web-settings --release settings --revision 3 --yes
norca-deployer workbook destroy -d cluster-config --stack web-settings
norca-deployer workbook destroy -d cluster-config --stack old-stack --stack-namespace web --yes   # a written stack whose directory is gone
```

- `workbook rollback` re-applies an earlier revision of the releases of one stack: `--release` narrows it to one
  release, `--revision` names the revision (default: the one before the deployed one).
- `workbook destroy` uninstalls every release of one stack, after listing them and asking. It is never part of a
  plan or an apply. `--stack-namespace` gives the namespace of a written stack whose directory is gone.

## import

```shell
norca-deployer workbook import -d cluster-config
norca-deployer workbook import -d cluster-config --kind variable
norca-deployer workbook import -d cluster-config --kind scheduler-config,autopilot-config
norca-deployer workbook import -d cluster-config --kind kv-entry --kv-namespace default --kv-path consul/kv
norca-deployer workbook apply -d cluster-config --adopt     # the imported objects belong to no release yet
```

| Flag | Meaning |
| --- | --- |
| `--kind K` | Only these kinds; Variables, the scheduler and autopilot configuration and `kv-entry` only when named |
| `--kv-namespace NS` | The namespace of the Consul KV key space `--kind kv-entry` imports (default `default`) |
| `--kv-path P` | Its Variables path (default `consul/kv`) |
| `--kv-backend B` | Its backend: `auto` (default), `bus` or `variables` |

Writes the live objects of the region as the files of the workbook: Variables, the scheduler and autopilot
configuration and the keys of the Consul KV only when `--kind` names them. The namespace `norca-system`, which
`norca-deployer apply` creates for the operator modules, and the `default` namespace itself are left out; the
jobs and Variables of `default` are written under `namespaces/default/`. See
[Taking over an existing platform](/docs/gitops/platform-workbook#taking-over-an-existing-platform).

## connect test

```shell
norca-deployer workbook connect test --region eu-1 --wait 90s --format json
```

Probes each region (or `--region`) through its placement, read-only, and remembers the result in
`placement.json` of the user's cache directory (`--no-cache` writes nothing); see
[Placement and proxies](/docs/gitops/placement-and-proxies#probing-the-connection). A probe that failed
exits with 1.

## fmt, convert and rekey

```shell
norca-deployer workbook fmt -d cluster-config --check          # exit 2 when a file would change
norca-deployer workbook convert -d cluster-config --to yaml     # workbook.hcl to workbook.yaml
norca-deployer workbook rekey -d cluster-config --old-key-file workbook.key --new-key-file workbook-2027.key --dry-run
```

- `workbook fmt` formats the HCL files of the workbook; it changes whitespace only.
- `workbook convert --to hcl|yaml` rewrites the manifest in the other format. It never touches a native Norca file
  (a job file stays HCL); comments are not carried over. `--to-version` is for a later format version.
- `workbook rekey` encrypts every `!enc:` value of the workbook again with a new key, in place; all or nothing: a value
  the old key does not open stops it before anything is written. `--dry-run` writes nothing and counts the
  values.

## watch, sync, pause and resume

```shell
norca-deployer workbook watch --config norca-workbook.hcl --mode plan-only
norca-deployer workbook status --addr :9096
norca-deployer workbook sync --addr :9096
norca-deployer workbook pause --addr :9096 --reason "INC-4711"
norca-deployer workbook resume --addr :9096
norca-deployer workbook pause --config norca-workbook.hcl --reason "watcher is down"   # in the status in the cluster
```

See [Workbook watch](/docs/gitops/workbook-watch). The commands that talk to a running watcher take `--addr`
(default `:9096` for `sync`) and `--api-token-env` (default `NORCA_WORKBOOK_API_TOKEN`).
