---
title: "Tree commands"
linkTitle: "Tree commands"
weight: 8
description: "Reference of norca-deployer tree: init, validate, build, graph, plan, apply, status, diff, runs, test, cancel, rollback, destroy, import, connect test, fmt, convert, rekey, watch, sync, pause and resume, with their flags, exit codes, JSON formats and saved plans."
---

`norca-deployer tree <command>` works on a [platform tree](/docs/gitops/platform-tree). The commands that
read only files work offline; the others talk to one region of the cluster.

## Overview

| Command | What it does |
| --- | --- |
| `tree init [-d DIR]` | Writes `tree.hcl`, `README.md`, `.gitattributes`, `.gitignore`, and a startup configuration template (mode `0600`) |
| `tree validate [--rigger] [--changed-since REF] [--format json]` | Checks the tree offline: paths, names, kinds, manifest, written stacks, value forms, HCL syntax |
| `tree build --out DIR` | Writes the stacks the tree is applied as, to read or to validate |
| `tree graph [--format text\|dot\|mermaid]` | The order of the stacks and, per written stack, which releases wait for which; from the files |
| `tree plan [--detailed-exitcode] [--format json] [--out FILE]` | The servers' plan of every stack and what is blocked; `--out` saves it |
| `tree apply [PLAN_FILE] [...]` | Plans, shows the plans, asks, and applies the stacks in order; with `PLAN_FILE` applies a saved plan |
| `tree status [--versions] [--format json] [--addr A]` | The releases of each stack, their revision, status and drift, the last operation, orphan releases, and the versions; with `--addr`, the state of a running `tree watch` |
| `tree diff [--detailed-exitcode]` | Only the drift of the releases (2 with `--detailed-exitcode` when a release drifted) |
| `tree runs` | The operations of the tree's stacks, the newest first |
| `tree test` | Runs the test hooks of every release of the tree's stacks (exit code 1 when one failed) |
| `tree cancel` | Cancels the running operation of each stack; the servers stop it before its next release |
| `tree rollback --stack S [--release R] [--revision N] [--yes]` | Re-applies an earlier revision of the releases of one stack (by default the one before the deployed one) |
| `tree destroy --stack S [--stack-namespace NS] [--yes]` | Uninstalls every release of one stack; never part of a plan or an apply |
| `tree import [--kind K]` | Writes the live objects of the region as the files of the tree |
| `tree connect test [--wait D] [--no-cache]` | Probes how each region is reached through its placement and remembers it |
| `tree fmt [--check]` | Formats the HCL files of the tree (whitespace only); `--check` writes nothing and exits with 2 when a file would change |
| `tree convert --to hcl\|yaml` | Rewrites the manifest (`tree.hcl` or `tree.yaml`) in the other format; never a native Norca file; comments are not carried over |
| `tree rekey --old-key-file F\|--old-key-env N --new-key-file F\|--new-key-env N [--dry-run]` | Encrypts every `!enc:` value of the tree again with a new key, in place; all or nothing |
| `tree watch [--mode plan-only] [--listen A] [--no-poll]` | The watcher: the tree binding of the `watch` block, applied continuously ([tree watch](/docs/gitops/tree-watch)) |
| `tree sync [--addr A]` | A run of the running watcher now |
| `tree pause [--addr A] [--reason R]`, `tree resume [--addr A]` | Stop and start the applies of the watcher; without `--addr`, in the binding status in the cluster |

## Common flags

Every tree command that reads a tree takes:

| Flag | Default | Description |
| --- | --- | --- |
| `-d`, `--dir` | `cluster-config` | The root of the tree |
| `--config` | `NORCA_DEPLOYER_PLATFORM_CONFIG`, then `./norca-tree.hcl` if there | The [startup configuration](/docs/gitops/platform-tree#the-startup-configuration) |
| `--region` | the only region of the startup configuration | The region the stacks go to |
| `--key-file` | `values.key_file` | The key of the tree's encrypted values; never the master key of the node plan |
| `--values-dir` | `values.dir` | The directory `@path` values are read from |
| `--values-env` | `values.env` | The environment variables `!env:` values may read (names or patterns) |
| `--deploy-plan` | | A node plan of `norca-deployer apply`: an ACL policy, secret, Variable or stack it has is an error in the tree |

The commands that talk to the cluster (`plan`, `apply`, `status`, `diff`, `runs`, `test`, `cancel`,
`rollback`, `destroy`, `import`, `connect test`) also take:

| Flag | Description |
| --- | --- |
| `--server` | The API (default: the region's address, `NORCA_ADDR`, then `http://127.0.0.1:4646`) |
| `--norca-token-env` | The variable with the token (default: the region's token, then `NORCA_TOKEN`); overrides the scoped tokens |
| `--norca-ca-cert`, `--norca-insecure-skip-tls-verify` | The TLS of the API |
| `--placement`, `--proxy` | How the region is reached, for this run ([placement](/docs/gitops/placement-and-proxies)) |
| `--stack S`, `--namespace NS` | Only these stacks, or the stacks of these namespace directories (`tree-ns-<ns>`); whole stacks, in the order of the tree |
| `--kind K` | Only stacks whose plans change these kinds (identifiers and groups); others are blocked |
| `--prune`, `--prune-jobs`, `--prune-data` | Allow deletes, and the deletes of jobs (purged) and Variables |
| `--on-failure rollback\|stop`, `--rollback-scope release\|run` | The failure policy ([when a stack fails](/docs/gitops/platform-tree#when-a-stack-fails)); they change what is sent |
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
| `tree plan` | `norca.io/tree/plan/v1` |
| `tree status` | `norca.io/tree/status/v1` |
| `tree validate` | `norca.io/tree/validate/v1` |
| `tree test` | `norca.io/tree/test/v1` |
| `tree diff` | `norca.io/tree/diff/v1` |
| `tree runs` | `norca.io/tree/runs/v1` |
| a saved plan (`--out`) | `norca.io/tree/savedplan/v1` |

## init

```shell
norca-deployer tree init -d cluster-config --name acme-prod --config norca-tree.hcl
```

Writes the skeleton of a new tree: `tree.hcl`, `README.md`, `.gitattributes`, `.gitignore`, and the
startup configuration template (`--config`, default `./norca-tree.hcl`, mode `0600`, outside the tree). It
refuses a directory that has a manifest already and never overwrites a file. `--name` is the name of the
tree (default: its directory's name).

## validate

```shell
norca-deployer tree validate -d cluster-config
norca-deployer tree validate -d cluster-config --rigger                    # also rigger stack validate per stack
norca-deployer tree validate -d cluster-config --changed-since origin/main --format json
```

Checks the tree **offline**: paths, names, kinds, the manifest, written stacks, value forms, HCL syntax,
the size of each namespace, and, with `--deploy-plan`, the objects a node plan claims too.

- `--rigger` runs the installed `rigger stack validate` on each built stack (`--rigger-bin` names the program).
- `--changed-since REF` also lists the files changed since a Git ref, by the stacks and kinds they change
  (`modules/<name>/` counts for every written stack that uses it): the summary of a pull request.

```text
$ norca-deployer tree validate -d cluster-config
Tree example is valid: 3 stacks (tree-global, tree-ns-apps, web-settings)
```

## build and graph

```shell
norca-deployer tree build -d cluster-config --out /tmp/stacks
norca-deployer tree graph -d cluster-config --format mermaid
```

`tree build` writes the stacks the tree is applied as. For the [example tree](/docs/gitops/examples#the-example-tree):

```text
/tmp/stacks/
├── tree-global/
│   ├── stack.hcl
│   └── modules/tree-global/        # metadata.hcl and the files of global/
├── tree-ns-apps/
│   ├── stack.hcl                   # rigger { name = "tree-ns-apps", namespace = "apps" }, module "tree-apps" (atomic)
│   ├── secrets.hcl                 # secret "api/db": resolved values as sensitive variables
│   ├── variables.hcl
│   └── modules/tree-apps/          # metadata.hcl and the files of namespaces/apps/
└── web-settings/                   # the written stack, with modules/settings copied in
```

A secret's resolved value is never written there: `secrets.hcl` reads it from a sensitive variable
(`var.tree_secret_1`), and only the request carries its value.

`tree graph` shows the order from the files, without a cluster: `text` (default), `dot` or `mermaid`.
For the example tree:

```text
1. tree-global
   - tree-global
2. tree-ns-apps
   - tree-apps
3. web-settings
   - settings
```

```mermaid
flowchart LR
  subgraph tree_global__["1. tree-global"]
    tree_global__tree_global["tree-global"]
  end
  subgraph tree_ns_apps__["2. tree-ns-apps"]
    tree_ns_apps__tree_apps["tree-apps"]
  end
  subgraph web_settings__["3. web-settings"]
    web_settings__settings["settings"]
  end
  tree_global__ -.-> tree_ns_apps__
  tree_ns_apps__ -.-> web_settings__
```

## plan

```shell
norca-deployer tree plan -d cluster-config
norca-deployer tree plan -d cluster-config --detailed-exitcode --format json --out plan.json
norca-deployer tree plan -d cluster-config --namespace apps --prune
```

The servers plan every stack (with the plan token of the region, if there is one), and the guards say
what an apply would block. Nothing is written. With `--detailed-exitcode`: 0 nothing to change, 2 changes
pending, 3 blocked.

## apply

```shell
norca-deployer tree apply -d cluster-config
norca-deployer tree apply -d cluster-config --stack tree-global
norca-deployer tree apply -d cluster-config --prune --prune-jobs --yes
norca-deployer tree apply -d cluster-config plan.json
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

`tree apply` plans every stack, checks the guards, shows the plans, asks, and applies the stacks one at a
time in the order of the tree. It does not stop for a change window or a `freeze` file, which belong to the
controller; it warns about a `freeze` file.

## Saved plans

`tree plan --out plan.json` saves the plan: a hash of the built stacks, the versions of the program and of the
servers, the prune flags, the time, and per stack the changes the servers planned. **No secret value is in
it.**

`tree apply plan.json` makes the plan again and applies it, without asking, only when it is the same: the
same tree, region and changes, the same `major.minor` versions, flags no wider, and not older than
`--max-plan-age` (24 hours). Otherwise it names the differences as a **stale plan** (exit code 3). The plan of
each stack's apply is compared with the saved one again. `--replan` only says whether the saved plan still
holds.

A pull request flow:

```mermaid
sequenceDiagram
    participant PR as Pull request CI
    participant M as Merge job
    participant S as Norca servers
    PR->>PR: tree validate --changed-since origin/main
    PR->>S: tree plan --detailed-exitcode --format json --out plan.json
    S-->>PR: plans (exit 0, 2 or 3)
    PR->>PR: post the summary, keep plan.json as an artifact
    M->>S: tree apply plan.json
    S-->>M: the same plan: applied, else stale (exit 3)
```

## status, diff and runs

```shell
norca-deployer tree status -d cluster-config --versions
norca-deployer tree diff -d cluster-config --detailed-exitcode
norca-deployer tree runs -d cluster-config
```

- `tree status` shows the releases of each stack with their revision, status and drift, the stack's last
  operation, **orphan releases** (releases of a generated stack whose namespace directory was removed; an apply with
  `--prune` uninstalls them), how the last probe reached the
  region, and with `--versions` the versions of the servers against `requires`. With `--addr :9096` it shows
  the state of a running `tree watch` instead (`--format json`: the answer of `/v1/tree/status`).
- `tree diff` shows only the drift.
- `tree runs` lists the operations of the tree's stacks, the newest first.

## test and cancel

```shell
norca-deployer tree test -d cluster-config            # exit 1 when a test failed
norca-deployer tree cancel -d cluster-config --stack tree-ns-apps
```

## rollback and destroy

```shell
norca-deployer tree rollback -d cluster-config --stack tree-ns-apps                  # the revision before the deployed one
norca-deployer tree rollback -d cluster-config --stack web-settings --release settings --revision 3 --yes
norca-deployer tree destroy -d cluster-config --stack web-settings
norca-deployer tree destroy -d cluster-config --stack old-stack --stack-namespace web --yes   # a written stack whose directory is gone
```

- `tree rollback` re-applies an earlier revision of the releases of one stack: `--release` narrows it to one
  release, `--revision` names the revision (default: the one before the deployed one).
- `tree destroy` uninstalls every release of one stack, after listing them and asking. It is never part of a
  plan or an apply. `--stack-namespace` gives the namespace of a written stack whose directory is gone.

## import

```shell
norca-deployer tree import -d cluster-config
norca-deployer tree import -d cluster-config --kind variable
```

Writes the live objects of the region as the files of the tree; see
[Taking over an existing platform](/docs/gitops/platform-tree#taking-over-an-existing-platform).

## connect test

```shell
norca-deployer tree connect test --region eu-1 --wait 90s --format json
```

Probes each region (or `--region`) through its placement, read-only, and remembers the result in
`placement.json` of the user's cache directory (`--no-cache` writes nothing); see
[Placement and proxies](/docs/gitops/placement-and-proxies#probing-the-connection). A probe that failed
exits with 1.

## fmt, convert and rekey

```shell
norca-deployer tree fmt -d cluster-config --check          # exit 2 when a file would change
norca-deployer tree convert -d cluster-config --to yaml     # tree.hcl to tree.yaml
norca-deployer tree rekey -d cluster-config --old-key-file tree.key --new-key-file tree-2027.key --dry-run
```

- `tree fmt` formats the HCL files of the tree; it changes whitespace only.
- `tree convert --to hcl|yaml` rewrites the manifest in the other format. It never touches a native Norca file
  (a job file stays HCL); comments are not carried over. `--to-version` is for a later format version.
- `tree rekey` encrypts every `!enc:` value of the tree again with a new key, in place; all or nothing: a value
  the old key does not open stops it before anything is written. `--dry-run` writes nothing and counts the
  values.

## watch, sync, pause and resume

```shell
norca-deployer tree watch --config norca-tree.hcl --mode plan-only
norca-deployer tree status --addr :9096
norca-deployer tree sync --addr :9096
norca-deployer tree pause --addr :9096 --reason "INC-4711"
norca-deployer tree resume --addr :9096
norca-deployer tree pause --config norca-tree.hcl --reason "watcher is down"   # in the status in the cluster
```

See [Tree watch](/docs/gitops/tree-watch). The commands that talk to a running watcher take `--addr`
(default `:9096` for `sync`) and `--api-token-env` (default `NORCA_TREE_API_TOKEN`).
