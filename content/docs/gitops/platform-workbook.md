---
aliases:
  - /docs/gitops/platform-tree
title: "Platform workbook"
linkTitle: "Platform workbook"
weight: 7
description: "norca-deployer workbook keeps the objects of a running platform in a workbook, a directory of files: the layout and the kinds of files, layers of a fleet and _ignore.hcl, the manifest, the startup configuration, values and secrets, how the workbook is built into Rigger stacks and applied, objects taken over with --adopt, the guards and limits, versions, failures, importing a live platform, and tokens."
---

`norca-deployer workbook` manages the objects of a running Norca platform from a **workbook**, a directory usually in a
Git repository: namespaces, quotas, node pools, the ACL kinds, network policies and intentions, admission
policies, object kinds, jobs, Variables, CSI volumes, secrets, external services, objects, the scheduler and
autopilot configuration of the region, keys of the built-in Consul KV, and Rigger stacks written by hand. The workbook is applied as
[Rigger](/docs/rigger) stacks: the deployer turns each part of the workbook into a stack and sends it to the
servers, and the release engine of the servers applies it, **owns what it created, and finds drift**. The
deployer keeps no state.

```shell
norca-deployer workbook init -d cluster-config        # the skeleton and a startup configuration template
norca-deployer workbook validate -d cluster-config    # offline: paths, names, kinds, values, HCL
norca-deployer workbook plan -d cluster-config        # the servers' plan of every stack
norca-deployer workbook apply -d cluster-config       # plan, show, ask, apply in order
```

A workbook is applied by hand with these commands, continuously from Git with
[`workbook watch`](/docs/gitops/workbook-watch) or a workbook binding of the GitOps daemon, or as the last stage of a
node plan's `apply` ([below](#next-to-a-node-plan)). The [runbook](/docs/gitops/runbook) takes a platform
under a workbook step by step, and the [examples](/docs/gitops/examples#the-example-workbook) have a complete workbook.

## The layout

```text
cluster-config/
├── workbook.hcl                      # the manifest: name, format version, stack order
├── shared/                       # the objects outside the namespaces: the stack workbook-shared
│   ├── namespaces/apps.namespace.hcl
│   ├── quotas/apps.quota.hcl
│   ├── node-pools/gpu.pool.hcl
│   ├── network-policies/no-metadata.admin-network.hcl
│   ├── acl/policies/developer.acl.hcl
│   ├── acl/roles/developer.role.hcl
│   ├── acl/auth-methods/sso.auth.hcl
│   ├── acl/binding-rules/developers.binding.hcl
│   ├── admission-policies/no-latest.admission.hcl
│   ├── object-kinds/database.kind.hcl
│   ├── operator/default.scheduler.hcl
│   └── operator/default.autopilot.hcl
├── namespaces/                   # one directory per namespace: the stack workbook-ns-<ns>
│   └── apps/
│       ├── jobs/api.norca.hcl
│       ├── variables/api-config.var.hcl
│       ├── services/billing.external.hcl
│       ├── objects/orders-db.object.hcl
│       ├── network-policies/api-ingress.network.hcl
│       ├── intentions/web-to-api.intention.hcl
│       ├── volumes/data.volume.hcl
│       └── secrets/api/db.hcl    # a secret of the stack: items, never in plain text
├── kv/                           # keys of the built-in Consul KV (in workbook-shared)
│   ├── _kv.hcl                   # the key space and the prefixes the workbook manages
│   └── app/config/db.json        # the key app/config/db.json, its value the content of the file
├── stacks/                       # Rigger stacks written by hand
│   └── data/
│       ├── stack.hcl
│       ├── variables.hcl
│       └── values/default.vars.hcl
└── modules/                      # local Rigger modules the written stacks share
    └── postgres/
```

- **The extension decides the kind**; the directory below `shared/` or `namespaces/<ns>/` only sorts.
- **A `global/` or `cluster/` directory is refused**, with the request to rename it to `shared/`: they are the
  names earlier formats of the workbook used for these objects.
- **One object per file.** The file name before the extension is the name of the object.
- Files and directories whose names start with `_` or `.` are left out (drafts). Inside the directory of a
  written stack or module (`stacks/<name>/`, `modules/<name>/`) only those with `.` are: a
  `files/_helpers.tpl` is one of its files, as Rigger reads it.
- A **namespace directory name** is lower case letters, digits and `-`, at most 51 characters, so that its
  stack `workbook-ns-<ns>` is a valid stack name (63 characters at most).
- **The paths are checked before any file is read:** no symbolic link, no two paths that differ only by
  case, no character or name Windows refuses (`<>:"|?*`, a trailing dot or space, `CON`, `NUL`, ...), at
  most 240 characters. A workbook checked out on Windows, macOS or Linux is the same workbook.
- **A node pool** is in the format of `norca node pool apply`. It leaves the workbook only after its nodes and
  jobs have left it (the servers refuse to delete a pool in use); the built-in pools `all` and `default` can't
  be in a workbook.
- **Network policies** are in the format of `norca network-policy apply` (`-admin` for the admin ones) and are
  stored per region. **An intention** has no name in Norca: the release knows it by its namespace, source
  namespace, source and destination, so a change of one of them creates a new intention and then deletes the
  old one; its action and description change in place.
- **A CSI volume** is a `volume "<name>"` block holding what `norca volume register` reads (named by its `id`,
  else the label). It is **registered, never created**: the storage exists already (`external_id`), and its
  plugin must be running when the stack is applied, so the plugin job belongs to another stack applied before
  (`stack_order`) or to the cluster's own setup; a plan of a volume whose plugin is not registered fails.
  **Removing the file deregisters the volume and leaves the data in the storage**; it needs `--prune-data`, as a
  Variable does, and the servers refuse it while allocations use the volume (never forced). The values of its
  `secrets` block may be [value forms](#the-secrets-of-a-csi-volume).
- **The scheduler and the autopilot configuration** (`operator/<name>.scheduler.hcl` with a `scheduler_config`
  block, `operator/<name>.autopilot.hcl` with an `autopilot_config` block, both without a label, the fields of
  `norca operator scheduler` and `norca operator autopilot`) exist once per region. **The workbook owns the fields
  its file sets**; the others keep their values and are not compared. One workbook at most may hold each (the
  servers refuse a second owner in the region); **removing the file leaves the values as they are**, and the plan
  says so with a warning. The autopilot configuration holds the standby settings (`target_voters`,
  `standby_failover_after`, `standby_cooldown`), so a change of it changes how the servers fail over.
- **Keys of the built-in Consul KV** are the files below `kv/` ([below](#consul-kv)).
- **`_ignore.hcl`** is read only at the root of the workbook ([layers](#layers-one-fleet-many-regions)); one
  in another directory is refused, so that it is not taken for a draft.

### Kinds and groups

| Kind identifier | Extension | Where | In the groups |
| --- | --- | --- | --- |
| `namespace` | `.namespace.hcl` | `shared/` | `foundation`, `all` |
| `quota` | `.quota.hcl` | `shared/` | `foundation`, `all` |
| `node-pool` | `.pool.hcl` | `shared/` | `foundation`, `all` |
| `admin-network-policy` | `.admin-network.hcl` | `shared/` | `network`, `foundation`, `all` |
| `acl-policy` | `.acl.hcl` | `shared/` | `acl`, `foundation`, `all` |
| `acl-role` | `.role.hcl` | `shared/` | `acl`, `foundation`, `all` |
| `acl-auth-method` | `.auth.hcl` | `shared/` | `acl`, `foundation`, `all` |
| `acl-binding-rule` | `.binding.hcl` | `shared/` | `acl`, `foundation`, `all` |
| `admission-policy` | `.admission.hcl` | `shared/` | `foundation`, `all` |
| `object-kind` | `.kind.hcl` | `shared/` | `foundation`, `all` |
| `scheduler-config` | `.scheduler.hcl` | `shared/` | `foundation`, `all` |
| `autopilot-config` | `.autopilot.hcl` | `shared/` | `foundation`, `all` |
| `job` | `.norca.hcl` | `namespaces/<ns>/` | `all` |
| `variable` | `.var.hcl` | `namespaces/<ns>/` | `data`, `foundation`, `all` |
| `volume` | `.volume.hcl` | `namespaces/<ns>/` | `data`, `foundation`, `all` |
| `external-service` | `.external.hcl` | `namespaces/<ns>/` | `foundation`, `all` |
| `custom-object` | `.object.hcl` | `namespaces/<ns>/` | `all` |
| `network-policy` | `.network.hcl` | `namespaces/<ns>/` | `network`, `foundation`, `all` |
| `service-intention` | `.intention.hcl` | `namespaces/<ns>/` | `foundation`, `all` |
| `secret` | `<path>.hcl` below `namespaces/<ns>/secrets/` | `namespaces/<ns>/` | `data`, `foundation`, `all` |
| `kv-entry` | any file below `kv/`, or an `entry` block of `kv/_kv.hcl` | `kv/` | `data`, `foundation`, `all` |

The kind identifiers and groups are the words of `limits.kinds`, `--kind`, and the `auto_apply` and `heal` of a
workbook binding. An unknown word is an error. A file of a kind that does not belong where it is (a job in
`shared/`) is refused.

The content of each file is what a [Rigger module](/docs/rigger/module-language) takes for that kind: a
job file is a plain job specification, a namespace file a `namespace` block, and so on. A job in
`namespaces/apps/` sets no namespace: the path gives it. The files below `kv/` are the exception: their
content is the value of a key.

### Consul KV

`kv/` holds keys of the **built-in** Consul KV of Norca: the KV that the
[Consul-compatible API](/docs/features/service-discovery/consul-compatible-api) of the clients
(`consul_compat`) keeps on the servers, in the bucket of the system bus (backend `bus`) or in Variables
(backend `variables`). An external NATS and a real Consul are not supported. The keys are resources of the
release `workbook-shared` (kind `kv-entry`, applied right after the Variables, so a job finds its keys); they
need Norca servers whose Rigger has the kind.

```hcl {filename="kv/_kv.hcl"}
namespace             = "default"    # the key space: the namespace and the Variables path of the clients'
path                  = "consul/kv"  # kv block (these are its defaults)
backend               = "auto"       # auto (bus when the servers run a system bus, else variables) | bus | variables
trim_trailing_newline = true         # remove one final newline from a file (editors add it)

prefix "app/" {
  mode = "sync"                      # the workbook's value wins: a change by hand is drift
}

prefix "feature/" {
  mode = "create-only"               # created once, then left to the applications: never drift
}

entry "feature/dark-mode" {          # a value without a file
  value = "false"
  flags = 0                          # variables backend only
}
```

- **The path below `kv/` is the key, the content of the file the value** (any bytes). A key is letters,
  digits and `. _ / -`, without a leading `/` or a `..` segment. A key with a segment that starts with `_` or
  `.`, or that ends with `/`, can't be a file: write it as an `entry` block.
- **Every key is under a declared `prefix`**; the longest one gives its mode. A key outside every prefix is
  refused, so a stray file never becomes a key.
- **The workbook owns its keys one by one**, as Variables: a key removed from `kv/` is deleted by the next
  apply with `--prune` and `--prune-data`. A key the workbook never applied is never read, written or deleted,
  also below a managed prefix, so an application may keep its own keys next to them.
- **One key space per workbook**; its `path` follows the rule of the clients' `kv` block (letters, digits and
  `- _ ~ /`, at most 64 characters), and it must be the one of the clients that read the keys (clients with the same
  `namespace` and `path` share their keys). `auto` resolves as the clients' `auto` does; name the backend when
  the clients name theirs. A key keeps the backend it was first written to: the servers refuse an apply that
  would move it to the other store.
- **Limits**, checked before anything is sent: a value of at most 512 KiB (64 KiB on `variables`), no `flags`
  on `bus`. The servers check them again in their plan.
- **Not a secret store**: a file whose whole content is an encrypted value (`!enc:...`) is decrypted by the
  deployer and sent as a value of the request, in no file of the stack; but it is stored in the key and in the
  revisions of the release in clear, readable by whoever may read the key. Secrets belong in `secrets/`. A key
  whose name looks like a secret (`password`, `secret`, `token`) in plain text is warned about.
- The rights are the Variables rules of the key's path: `write` and `read` on `<path>/<key>` in the
  namespace, `destroy` to delete; a plan needs `read`.

## Layers: one fleet, many regions

Every region is its own cluster with its own workbook. What all regions share is kept once, in a **fleet**
directory that the workbook of each region takes as a lower **layer**:

```text
platform/workbook/
├── fleet/                        # what every region has: no manifest of its own
│   ├── shared/acl/policies/dev.acl.hcl
│   ├── shared/quotas/apps.quota.hcl
│   └── namespaces/apps/jobs/api.norca.hcl
└── regions/
    ├── eu/
    │   ├── workbook.hcl          # layers = ["../../fleet", "."]
    │   ├── _ignore.hcl           # what eu leaves out of the fleet
    │   └── shared/quotas/apps.quota.hcl    # eu's own quota wins over the fleet's
    └── us/
        └── workbook.hcl
```

```hcl {filename="regions/eu/workbook.hcl"}
workbook {
  name    = "eu"
  version = "norca.io/workbook/v1alpha1"
}

layers = ["../../fleet", "."]
```

- **`layers` are directories relative to the workbook**, written with `/`, the lowest first. The last is
  `"."`, the workbook's own directory, and only the last. Each is named once.
- **A later layer wins per file**: the files of all layers are merged by their path below the layer, and a
  path a later layer has replaces the earlier one whole (files are not merged inside). The merged files are
  then read as one workbook, with every rule of this page.
- **Only the manifest of the root counts.** A layer with a `workbook.hcl` (or `.yaml`) of its own is refused,
  and so is one with an `_ignore.hcl`. A path that is a file in one layer and a directory in another is
  refused, and so are two paths of two layers that differ only by case, naming both layers. A layer with no
  files is warned about.
- **A layer stays in the repository.** For a binding that is the fetched repository: the daemon fetches the
  workbook's `subpath`, reads its manifest and fetches the layers too, at the same commit. For the workbook
  commands it is the Git checkout the workbook is in (the nearest directory with `.git`), and for the
  `workbook` line of a node plan the directory of the plan. A layer that leaves it is refused:
  `layers: ../../../fleet is outside the repository`. Outside a Git checkout the layers stay in the
  workbook's own directory.
- **No symbolic link in a layer's path**: `layers: ../../fleet is a symbolic link (the workbook has none)`.
  A link on the way to the workbook itself is followed.
- **A change of a layer is a change of the workbook.** A commit that changes only the fleet runs the binding
  of every region, and `workbook validate --changed-since REF` lists the changed files of the lower layers
  too (`../../fleet/namespaces/apps/jobs/api.norca.hcl`), except those a later layer has itself or
  `_ignore.hcl` leaves out.
- **One workbook binding serves every region** with `subpath = "workbook/regions/${region}"`
  ([workbook watch](/docs/gitops/workbook-watch)); its stacks are built for the same region.

### `_ignore.hcl`

A region leaves out what it does not want of the fleet in `_ignore.hcl` at the root of its workbook:

```hcl {filename="regions/eu/_ignore.hcl"}
paths = [
  "shared/quotas/apps.quota.hcl",   # one file
  "namespaces/legacy/",             # a directory and everything below it
]
```

- An entry is an exact path below the root of the workbook, or a directory ending in `/`. No globs, no
  `..`, never the manifest, each once.
- **It applies first**, to the files of all layers (also a workbook without layers): a path it leaves out is
  not read and not checked, so a file of the fleet that a region leaves out can't fail the region. An entry
  that matches nothing is warned about: `_ignore.hcl: shared/x.hcl is in no layer`.

> [!IMPORTANT]
> A file left out is a file removed. An object the workbook applied before is left over, and the next apply
> with `--prune` (and `--prune-jobs`, `--prune-data` for its kind) deletes it, as for a deleted file. A
> namespace directory left out whole is a stack gone, planned as such.

The Rigger side of a fleet, a stack per region with a shared part, is on
[one fleet, many regions](/docs/rigger/fleet).

## The manifest

```hcl
workbook {
  name        = "acme-prod"
  version     = "norca.io/workbook/v1alpha1"
  environment = "prod" # optional: shown in the plan and its JSON, changes nothing
}

# Stacks applied right after workbook-shared, in this order; the others follow by name.
stack_order = ["workbook-ns-platform", "data"]

# Optional: the versions the files were written for, checked before every run.
requires {
  norca    = ">=0.3.0 <0.5.0"
  deployer = ">=0.9.0"
}

# Optional: the lower layers whose files the workbook takes, the workbook itself last.
layers = ["../../fleet", "."]
```

- `workbook.hcl` (or `workbook.yaml`; one of them) holds only **what the files mean**. How the program reaches the
  cluster and what it may do is in the [startup configuration](#the-startup-configuration), outside the
  workbook, so that **a commit can never widen it**.
- `workbook.name` is lower case letters, digits and `-`, at most 63 characters. `workbook.version` is
  `norca.io/workbook/v1alpha1`, the only format this release reads.
- `workbook.namespace` is the namespace of the stack `workbook-shared` and can only be `default` for now.
- `stack_order` names stacks of the workbook, each once; `workbook-shared` is always first and is not named.
- `layers` takes the files of lower layers ([layers](#layers-one-fleet-many-regions)).

## The startup configuration

The workbook commands read `--config FILE`, else the file `NORCA_DEPLOYER_WORKBOOK_CONFIG` names, else
`./norca-workbook.hcl` when it exists. Flags win over the file. `workbook init` writes a commented template with mode
`0600`. A configuration inside the workbook, or one that others may read, is warned about.

```hcl
region "eu-1" {
  address   = "https://10.0.0.11:4646"
  token_env = "NORCA_TOKEN" # or token_file, or token (which may be encrypted, !enc:...)
  ca_cert   = "certs/ca.pem"

  # Values of the written stacks, over their values/default.vars.hcl.
  values = {
    replicas = 3
  }

  # A token used only for the stacks it names (names or patterns of path.Match).
  scoped_token "apps" {
    token_env = "NORCA_TOKEN_APPS"
    stacks    = ["workbook-ns-app-*"]
  }

  # A token for the reads of plans and statuses.
  scoped_token "readonly" {
    token_env = "NORCA_TOKEN_READ"
    for       = ["plan"]
  }
}

# Registries the servers sync before the plans.
sync_registries = ["global"]

values {
  key_file = "workbook.key" # the workbook's own key for !enc: values
  dir      = "values"   # where @path values are read from
  env      = ["APP_*"]  # the environment variables !env: values may read
}

limits {
  kinds          = ["foundation", "job"] # the kinds a run may change
  prune          = false                 # refuse --prune
  max_changes    = 50                    # a larger run needs --yes-really
  on_failure     = "rollback"            # rollback (generated stacks atomic) or stop
  rollback_scope = "release"             # release or run
  test           = "off"                 # off or after-apply
}
```

| Block | Key | Description |
| --- | --- | --- |
| `region "<name>"` | `address` | The API of the region |
| | `token_env`, `token_file`, `token` | The token of the region; `token` may be `!enc:` (decrypted with the master key) |
| | `ca_cert`, `insecure_skip_tls_verify` | The TLS of the API |
| | `values` | Values of the written stacks |
| | `scoped_token "<name>"` | `token_env`, `token_file` or `token`, and `stacks` (names or patterns) or `for = ["plan"]` |
| | `placement` | How this region is reached ([placement](/docs/gitops/placement-and-proxies)) |
| (top level) | `sync_registries` | Registries the servers sync before the plans |
| `values` | `key_file`, `dir`, `env` | The settings of the [value forms](#values-and-secrets) |
| `limits` | `kinds`, `prune`, `max_changes`, `on_failure`, `rollback_scope`, `test` | What a run may do ([guards](#guards-and-limits)) |
| `placement`, `proxy "<name>"`, `git` | | Where the tool runs and its proxies ([placement](/docs/gitops/placement-and-proxies)) |
| `watch` | | The workbook binding of `workbook watch` ([workbook watch](/docs/gitops/workbook-watch)) |

- **Several regions** mean one `region` block each, and one run per region (`--region`). With one block,
  `--region` can be left out.
- **Tokens.** A stack is planned and applied with **the most specific scoped token that names it** (a name
  wins over a pattern), else with the token of its region. A plan uses the `for = ["plan"]` token when there is
  one. `--norca-token-env` overrides them all. Without any, `NORCA_TOKEN` is used. A token that is named and
  gives nothing (an empty variable, a file that can't be read) blocks the stack: **a stack is never applied
  with another token**.
- **The key** of the workbook's encrypted values (`values.key_file`, `--key-file`) is never the master key of the
  node plan: a value encrypted for the plan does not decrypt in the workbook. An encrypted `token` of the
  configuration is the operator's credential and is decrypted with the master key (`--secret-key`,
  `--secret-key-file`).

## Values and secrets

A file below `namespaces/<ns>/secrets/` is a **secret of the stack** of that namespace; its path below
`secrets/` is the path of the secret:

```hcl
# namespaces/apps/secrets/api/db.hcl
items = {
  user     = "api"
  password = "!enc:v1:aes-gcm:..." # decrypted with values.key_file
  ca       = "@certs/ca.pem"       # read from values.dir
  token    = "!env:APP_DB_TOKEN"   # an allowed environment variable
  session  = "!generate:session"   # made once by the servers and kept
}

overwrite = false
```

| Form | Value | Needs |
| --- | --- | --- |
| plain text | the text | nothing |
| `!enc:v1:...` | decrypted with the workbook's key | `values.key_file` or `--key-file` |
| `@path` | the content of a file, at most 1 MiB, relative to the values directory | `values.dir` or `--values-dir` |
| `!env:NAME` | an environment variable whose name `values.env` allows (names or patterns) | `values.env` or `--values-env` |
| `!generate:name` | a random value the servers create once for the stack and keep | nothing |

- **No form reaches more than the operator gave the process on purpose.** A workbook comes from a commit, so
  whoever can push decides which forms its files use: a file is read only below the values directory, an
  environment variable only when its name is allowed, and no form is resolved without the setting that
  enables it. The program's own credentials (`NORCA_TOKEN`, `NORCA_WORKBOOK_API_TOKEN`,
  `NORCA_GITOPS_API_TOKEN`, `NORCA_DEPLOYER_SECRET_KEY`, `CONSUL_HTTP_TOKEN`, `VAULT_TOKEN`) are never read,
  whatever `values.env` says.
- **A resolved value travels only in the values of the request**, as a sensitive variable of the stack. It is
  never written to the files of the stack, and it is removed from the errors the servers answer, from the plans
  and from the output.
- The same forms work in the values of written stacks; a variable read with a form must be declared
  `sensitive = true`.
- A secret is created **once**, before any release, and left as it is on a later apply, unless
  `overwrite = true` (then its items are written at every apply); see the
  [secrets of a stack](/docs/rigger/stack-language#secretshcl). A stack never deletes a secret, so a secret
  file removed from the workbook leaves the secret in the store.
- `workbook rekey` encrypts every `!enc:` value of the workbook again with a new key ([workbook commands](/docs/gitops/workbook-commands)).

### The client secret of an auth method

The `oidc_client_secret` of an OIDC auth method takes the same forms, so the secret of the provider stays out
of the workbook:

```hcl
# shared/acl/auth-methods/sso.auth.hcl
auth_method "sso" {
  type          = "OIDC"
  max_token_ttl = "8h"

  config {
    oidc_discovery_url = "https://sso.example.com"
    oidc_client_id     = "norca"
    oidc_client_secret = "!env:APP_OIDC_CLIENT_SECRET"
  }
}
```

- The deployer resolves it and hands it to the stack, and from there to its module, as a sensitive value. The
  servers apply it and **never store it in a release**: it is in no plan, revision or answer, and an apply
  without it keeps the secret the servers have ([auth methods in a module](/docs/rigger/module-language#resource-files)).
- A client secret in plain text is taken with a warning, as it is in the workbook already; `!generate:` is
  refused, as the servers can't make the secret of a provider.
- A **binding rule** has no name in Norca: the release knows it by its auth method, bind type, bind name and
  selector. A change of one of them creates a new rule and then deletes the old one, so a login always finds a
  rule; a change of the description is made in place.

### The secrets of a CSI volume

The values of the `secrets` block of a volume take the same forms:

```hcl
# namespaces/apps/volumes/data.volume.hcl
volume "data" {
  type        = "csi"
  plugin_id   = "nfs"
  external_id = "share-01"

  capability {
    access_mode     = "multi-node-multi-writer"
    attachment_mode = "file-system"
  }

  secrets {
    password = "!env:APP_NFS_PASSWORD"
  }
}
```

- The deployer resolves them and hands them to the module as sensitive values, like the client secret of an auth
  method. The servers apply them and **keep them out of the revisions of the release**; an apply without them
  keeps the secrets the volume has.
- A value in plain text is taken with a warning; `!generate:` is refused, as the servers can't make the secret of
  a storage system.
- Written as an attribute (`secrets = { ... }`), the secrets are taken only in plain text, with a warning; a value
  form there is an error that asks for the block.

## How the workbook is applied

| Part of the workbook | Becomes | Namespace of the stack | Releases |
| --- | --- | --- | --- |
| `shared/` | the stack `workbook-shared` | `default` | one release `workbook-shared` |
| `kv/` | resources of the stack `workbook-shared` | `default` | the release `workbook-shared` |
| `namespaces/<ns>/` | the stack `workbook-ns-<ns>` | `<ns>` | one release `workbook-<ns>` |
| `stacks/<name>/` | that stack, as written | its `rigger` block | its module blocks |
| `modules/<name>/` | copied into each written stack that uses it | – | – |

```mermaid
flowchart LR
    subgraph Workbook["cluster-config/"]
        G["shared/"]
        N1["namespaces/apps/"]
        N2["namespaces/web/"]
        W["stacks/web-settings/"]
        M["modules/settings/"]
    end
    subgraph Stacks["Stacks, in order"]
        SG["1. workbook-shared"]
        SN1["2. workbook-ns-apps<br/>(stack_order)"]
        SN2["3. workbook-ns-web"]
        SW["4. web-settings"]
    end
    subgraph Releases["Releases on the servers"]
        RG["workbook-shared<br/>namespace default"]
        RN1["workbook-apps<br/>namespace apps"]
        RN2["workbook-web<br/>namespace web"]
        RW["settings<br/>namespace web"]
    end
    G --> SG --> RG
    N1 --> SN1 --> RN1
    N2 --> SN2 --> RN2
    W --> SW --> RW
    M -. "copied into" .-> SW
```

- **Order.** `workbook-shared` first, then the stacks of `stack_order`, then the other `workbook-ns-*` stacks by name,
  then the other written stacks by name. **One stack at a time: the first stack that fails stops the run.**
  `workbook graph` shows the order, and per written stack which releases wait for which.
- **Only the stacks that changed.** Before the plans, the run asks the servers in one
  [check](/docs/api/rigger-stacks#check-which-stacks-changed) which of its stacks changed since their last
  apply. A stack they answer unchanged is neither sent nor planned: the plan shows it as
  `unchanged (not sent)`, and it is in sync. A stack they have sent for a reason shows it
  (`sent: its values changed since its last apply`). `--full` plans every stack without asking; servers
  without the check have every stack sent, with a warning.

  > [!NOTE]
  > Without `--full`, `workbook plan` does not report drift: use `workbook diff`, or `--full` (and
  > `workbook apply --full` to set a drifted object back).

- **Generated stacks.** The files of a directory become one module; the deployer writes its `stack.hcl` and
  `metadata.hcl`. The region of the stack is the region of the run. `workbook build --out DIR` writes them, to read
  or to validate.
- **Written stacks** are sent as they are. The directory name is the stack's name and must be the `name` of its
  `rigger` block. Its namespace is the block's `namespace` (default `default`), its region the block's `region`,
  which must be the region of the run; a block without one is of the region of the run. A module used as `source = "./modules/<name>"` that
  the stack does not have is copied from the workbook's `modules/`; a module in both places is an error.
- **Values of a written stack** are its `values/default.vars.hcl`, then the `values` of the region block for
  the variables the stack declares; a later source wins per variable. A value of the region that no written
  stack declares is warned about.
- **Reserved names.** The stacks `workbook-shared` and `workbook-ns-*` and the releases `workbook-*` are the deployer's;
  a written stack that uses one is refused.
- **Its region.** The stacks are built for the region of the run: the region block, the binding's `region`, else the
  region of the servers it runs against, read before the fetch (`GET /v1/regions`). Every region is its own
  cluster.

### Objects nobody owns: `--adopt` {#objects-nobody-owns}

**An object that exists and that no release owns is taken over only with `--adopt`.** Made by hand, left by an
uninstall, or created by `norca-deployer apply` of a node plan, it is in the plan as one the release takes over.
The servers refuse the apply of its stack (HTTP 409, with their reason, which the run shows as it is) unless the
run gives `--adopt`.

- **The plan shows every take-over.** The text plan writes `(takes over: no release)` after the change of such an
  object, `(takes over: <namespace>/<release>)` after a resource of another release, and
  `(takes over <owner>)` after the line of a release another stack owns; the JSON plan has
  `"owner": "(no release)"`.

  ```text
  ~ release workbook-apps  upgrade (takes over the stack production/other)
    ~ namespace        apps (takes over: no release)
    ~ job              api (takes over: web/workbook-web)
  ```

- **`workbook apply --adopt`**, `gitops run --adopt` of a workbook binding, or **`norca-deployer apply --adopt`**
  for the `workbook` block of a node plan. The same flag takes over a release another stack or tool owns.
- **The refusal names the flag of the command that ran**: it ends with a line such as
  `take it over with norca-deployer apply --adopt, for this run only`.
- **`--adopt` is of one run**: no binding, `Binding` object or saved plan keeps it, and `workbook apply plan.json`
  takes it from its own command line. A binding never takes an object over by itself.
- **The objects Norca makes itself need none**: the namespaces `default` and `norca-system`, the node pools `all`
  and `default`, the scheduler and the autopilot configuration. Nor does **a node pool the servers made for a
  client** (a client that joined with a `node_pool` that did not exist) while it has no description, meta or
  scheduler configuration.
- A refused stack is not recorded as applied, so the next run sends it again without `--full`.
- **A fresh cluster.** The namespaces, node pools and ACL policies that `norca-deployer apply` of the node plan
  created belong to no release. When `shared/` declares them, the first workbook run needs `--adopt` once. When
  the refused object is one the node plan declares (a run of a binding of the plan, or the `workbook` block of
  the plan), the refusal ends with the line
  `run once with --adopt: the plan created these objects before the workbook declared them`, or, after the line
  that names the flag, `the plan created these objects before the workbook declared them, so no release owns
  them yet`.

See [taking over](/docs/rigger/lifecycle#taking-over-adopt) for the rule of the servers.

### Deletes are the servers'

- **Every release names its stack as its owner.** A file removed from `namespaces/apps/` is a resource removed
  from the release `workbook-apps`, deleted by the next apply with `--prune`.
- **A namespace directory removed altogether** leaves its release behind: the plan shows it as `remove`, and an
  apply with `--prune` uninstalls it, also one narrowed with `--namespace <ns>` (or `--stack workbook-ns-<ns>`)
  alone.
- **A key removed from `kv/`** is deleted with `--prune` and `--prune-data`, also a key of a `create-only`
  prefix.
- **A namespace removed** (its file in `shared/namespaces/` and its directory below `namespaces/`) goes in one
  apply with `--prune` (and `--prune-jobs`, `--prune-data` for its jobs, Variables and CSI volumes): the stack of the
  directory is uninstalled first, before `workbook-shared`, which then deletes the namespace. The ended operations
  of the stack go with the namespace; a running one keeps it.
- **A written stack directory removed** leaves its releases installed: the servers do not know that the stack
  is gone. Retire it with `workbook destroy --stack S` (or remove its module blocks and apply with `--prune`),
  then delete the directory.
- **A secret block removed** leaves the secret in the store: a stack never deletes a secret.

## Guards and limits

**Every stack is planned before any is applied.** Nothing is applied when the run is **blocked**:

- the delete of a resource needs `--prune`; the delete of a job (which purges it) also `--prune-jobs`, and of
  a Variable, a CSI volume (deregistered, its data left in the storage) or a key of the Consul KV also
  `--prune-data`, as does the delete of a namespace that has secrets or secret engines: they go with it, and
  [nothing brings them back](/docs/commands/namespace/delete). This holds for the resources of a release that is
  removed as a whole;
- the namespace `default` and the ACL policy `anonymous` are never deleted by a workbook;
- a stack whose plan changes a kind outside `limits.kinds` or `--kind` (kind identifiers or groups);
- more changes than `limits.max_changes` (default 50), unless `--yes-really`;
- `--prune` when `limits.prune = false`.

```mermaid
flowchart TD
    Plans["Plans of every stack"] --> Del{"A delete?"}
    Del -- "without --prune" --> Block["Blocked, exit code 3"]
    Del -- "a job without --prune-jobs,<br/>a Variable, a volume, a KV key or<br/>a namespace with secrets<br/>without --prune-data" --> Block
    Del -- "default namespace or<br/>anonymous policy" --> Block
    Del -- "no, or allowed" --> Kinds{"Only kinds of<br/>limits.kinds and --kind?"}
    Kinds -- "no" --> Block
    Kinds -- "yes" --> Count{"At most max_changes,<br/>or --yes-really?"}
    Count -- "no" --> Block
    Count -- "yes" --> Ask["Show the plans, ask (or --yes)"]
    Ask --> Apply["Apply the stacks in order;<br/>each stack's plan passes the guards again"]
```

The plan the apply of each stack is made of passes the same guards again.

**The warnings of the servers** are shown under their release in the plan (`warning: ...`) and carried as
`warnings` in its JSON: for example `scheduler-config "region" leaves the release: nothing is written, its values
stay as they are`, or a quota still in use.

**The size of a namespace.** A namespace directory is one release (`workbook-<ns>`), and Norca takes **at most 256
resources in one release**: a namespace directory holds at most 256 objects (one per file: jobs, Variables,
CSI volumes, external services, objects, network policies, intentions; the secret manifests of `secrets/` are not counted, they are secrets of the
stack). The compressed content of a release revision is also bounded, by about 224 KiB, which very large job
files can reach before the count. `validate`, `build`, `plan` and `apply` refuse a larger namespace before
anything is sent:

```text
the stack workbook-ns-apps has 257 objects, and its release workbook-apps can hold at most 256: move some of them into a written stack (stacks/)
```

That is far more than a team usually keeps in one namespace (a plan of 250 jobs takes the servers about
0.2 s). For more, put a group of objects (an application, a team's services) into a written stack below
`stacks/`, whose modules are releases of their own. `shared/` is one release too (`workbook-shared`), with the
same limit.

**A delete and a create of the same kind in one release** are noted as a possible rename: the plan carries no
content to compare, and the delete still needs its flags.

### Versions

Before the plans, the deployer reads the agent of the endpoint and the servers of the region (it needs
`agent:read` and `node:read`; a token without them skips the check with a warning, unless the workbook has a
`requires` block):

- an endpoint that answers for another region than the run's is an error;
- the `requires` block of `workbook.hcl` must hold for every server of the region (`norca`) and for this program
  (`deployer`; a build without a version is not checked). A range is written as `">=0.3.0 <0.5.0"`; a
  prerelease counts as its version;
- servers on different `major.minor` versions mean an upgrade runs: `plan` warns, `apply` is blocked unless
  `--allow-mixed-versions`; a workbook binding retries later.

`workbook status --versions` shows the versions of the region.

### When a stack fails

- **`--on-failure rollback`** (default, `limits.on_failure`): the generated stacks are applied **atomic**, so the
  servers restore a failed release to what it was. `stop`: the release stays as far as it got. Written stacks
  are sent with their own settings.
- **`--rollback-scope release`** (default, `limits.rollback_scope`): the run stops, the stacks applied before
  stay. `run`: the releases the run upgraded before the failure are rolled back to the revisions they had
  before the run, newest first. A release the run installed stays installed, and the output says so. The list
  is kept in memory only: if the deployer itself stops, the next run simply goes forward.
- **`--test`** or `limits.test = "after-apply"`: after each stack's operation succeeded, the test hooks of the
  releases it installed or upgraded run; a failed test fails the run, and with `on_failure = rollback` those
  releases are rolled back (with scope `run`, the earlier ones too). A release without test hooks passes.
- **A rollback that fails** ends the run with exit code 4. The next `plan` shows the live state against the
  workbook.

## Taking over an existing platform

`workbook import` reads the live objects of the region and writes them as the plain files of the workbook:

```shell
norca-deployer workbook init -d cluster-config
norca-deployer workbook import -d cluster-config                   # everything but Variables and the operator configurations
norca-deployer workbook import -d cluster-config --kind variable   # Variables, on request
norca-deployer workbook import -d cluster-config --kind scheduler-config,autopilot-config
norca-deployer workbook import -d cluster-config --kind kv-entry --kv-namespace default --kv-path consul/kv
norca-deployer workbook plan -d cluster-config
norca-deployer workbook apply -d cluster-config --adopt   # the imported objects belong to no release yet
```

- Namespaces, quotas, node pools, ACL policies, roles, auth methods and binding rules, admin network policies,
  network policies, service intentions, admission policies, object kinds, CSI volumes, external services and
  objects are written from the API, in the form a module of Rigger takes them; jobs from the HCL source the servers keep of
  them (a job submitted as JSON, through the API without its source, or installed by a release of Rigger, which
  keeps no source, is listed and left for you to write).
- A quota is written in the file format of `norca quota init`, an external service in the one of `norca service
  apply`, a node pool in the one of `norca node pool apply` and the two network policy kinds in the one of
  `norca network-policy apply`. A quota with cores, disk, networks or devices in a region limit, and a node pool
  or a network policy whose meta or selector has a key that is no name of an attribute, is left out with the
  reason.
- A name that a resource file can't have (upper case, spaces, dots) gets a file of its label and keeps its name
  in a `name` attribute. A binding rule and an intention have no name in Norca: a binding rule's file is named
  after its auth method and bind name, an intention's after its source and destination (`web-to-db`, `any` for
  `*`), with `-2`, `-3` when two would have one name. The built-in node pools `all` and `default` are never
  written.
- **The client secret of an auth method is never written into a file**, although a management token can read
  it. Its file reads it from the environment: `oidc_client_secret = "!env:NORCA_AUTH_<METHOD>_CLIENT_SECRET"` (the
  name of the method in upper case, other characters `_`), and the import warns with the name of the variable.
  Set it where the deployer runs and allow it in `values.env` of the startup configuration
  (`env = ["NORCA_AUTH_*"]`), or the apply refuses the value.
- **Nor are the secrets of a CSI volume**: the servers never return them, so a volume is written without a
  `secrets` block, with a warning; the servers keep the secrets it has, since a release that sends a volume
  without secrets leaves them as they are. For the workbook to own them, add the block with each value read from
  the environment, e.g. `token = "!env:NORCA_VOLUME_<NAMESPACE>_<ID>_TOKEN"` (`env = ["NORCA_VOLUME_*"]`). A
  volume is written as `namespaces/<ns>/volumes/<id>.volume.hcl`, a `volume "<id>"` block with what `norca volume register` reads, its
  capacity in binary units (`10GiB`).
- **The scheduler and the autopilot configuration** are written (`shared/operator/default.scheduler.hcl` and
  `default.autopilot.hcl`) only with `--kind scheduler-config` or `autopilot-config`, with every field (the autopilot options Norca refuses left out),
  because a file of them makes the workbook own each field it sets. Remove the fields the workbook should leave
  alone before the first apply. The two switches an operator sets by hand, `reject_job_registration` and
  `pause_eval_broker`, are never written, on or off: the file leaves them as they are. A switch that is on gets a
  warning.
- An object kind is written as `shared/object-kinds/<kind>-<group>.kind.hcl` with `name = "<Kind>"`; one with
  webhooks is left for you to write (its URLs and certificates). The kinds of Norca and its operators
  (`norca.io`, `*.norca.io`) and their objects are never written. An object is written as
  `namespaces/<ns>/objects/<name>.object.hcl` (`kind = "<group>/<Kind>"`, `labels`, `spec`); an object a
  controller manages (`managed_by`, owners), an object of a cluster kind and an external service of the kind
  `alias` are left out with the reason. A name that a resource file can't have (upper case, dots) is left out
  too.
- **Variables are imported only with `--kind variable`**: their items are written in plain text, so move the
  secret ones into `secrets/` of their namespace before the workbook goes into Git.
- **The keys of the built-in Consul KV** only with `--kind kv-entry`, from the key space `--kv-namespace`,
  `--kv-path` and `--kv-backend` (defaults `default`, `consul/kv`, `auto`): an application may keep run-time
  state in its keys, and an imported key becomes the workbook's. Each key is a file below `kv/` (with one more
  final newline, which the load removes), and `kv/_kv.hcl` gets the key space and a `sync` prefix per first
  segment. A key that can't be a file, or that has flags, becomes an `entry` block when its value is text
  without control characters or `${` and `%{`. A key a release owns, a key outside the key rule and a binary
  value neither form holds are left out with the reason; keys that look like secrets are warned about.
- An object a release owns is of its stack and is left out, as is the `default` namespace itself (it is built
  in); the jobs and Variables in it are written under `namespaces/default/` like those of any namespace. **The
  namespace `norca-system` is left out** with the reason: `norca-deployer apply` creates it for the operator
  modules. The rules of an ACL policy are written as a heredoc (`rules = <<-EOT`) when one keeps them byte for
  byte. A file that exists is not overwritten. A kind the servers refuse to list (ACLs off) is left out with the
  answer.
- **The first apply takes the objects over, with `--adopt`.** The imported objects exist and no release owns
  them, so the servers refuse the first apply without `--adopt`. A release takes such an object as it is: the
  plan right after an import shows no change to the imported objects except the owner marks. A job gets the
  owner marks of its release (`norca.owner`, `pack.release`) in its meta, which the plan shows; an object of a
  custom kind gets its release as an owner reference (`rigger.norca.io/Release`), which the plan shows as an
  update without a difference. Those are the only changes. An object of another release is never taken over:
  the servers refuse it.

## Next to a node plan

The post-cluster sections of a node plan (`security.acl.policies`, `secrets.bootstrap`, `namespaces`,
`node_pools`, the stack of `rigger`) and a workbook must not claim the same object. `--deploy-plan
cluster-deploy.yaml` on `validate`, `build`, `plan` and `apply` makes such an object an error: an ACL policy, a
secret or Variable path, a namespace (also `norca-system`, which `apply` always creates for the operator modules),
a node pool or a stack name both have. The stacks of the plan's GitOps bindings are in their repositories and are not checked.

A node plan can also apply the workbook as its **last stage**, after the `rigger` section and the GitOps
bindings, through the first server with its management token:

```hcl
workbook {
  path   = "./cluster-config"
  config = "./norca-workbook.hcl" # optional: values block and limits
  prune  = false
}
```

| Key | Default | Description |
| --- | --- | --- |
| `path` | | The root of the workbook (its `workbook.hcl`), relative to the plan; required |
| `config` | | A startup configuration, relative to the plan: its `values` block and `limits` |
| `region` | `metadata.region` | The region of the stacks |
| `mode` | `apply` | `plan-only` plans the stacks and applies nothing |
| `prune` | `false` | Allow deletes |
| `prune_jobs`, `prune_data` | `false` | Also allow the deletes of jobs (purged) and of Variables, CSI volumes, Consul KV keys and the secrets of a deleted namespace, with `prune` |

The same checks run there, before anything is sent.

**The node plan raises the cluster, the workbook keeps it.** `secrets.bootstrap` of the node plan and the
workbook are both supported. The plan's `security.acl.policies`, `namespaces` and `node_pools` still work, but
`norca-deployer validate` warns about each entry and names the workbook file to write it as:

```plaintext
namespaces: apps is written in the plan; write it as shared/namespaces/apps.namespace.hcl of the workbook instead
(moving it there needs --adopt once: the first apply of the workbook takes over what the plan made)
```

- The others are `shared/acl/policies/<name>.acl.hcl` and `shared/node-pools/<name>.pool.hcl`;
  `norca-system`, `default` and the pools `all` and `default` give no warning.
- Objects can move from the plan into the workbook one by one; an object both claim is an error of
  `--deploy-plan`.
- **An object the plan created belongs to no release**, so the first workbook run that declares it needs
  `--adopt` once ([objects nobody owns](#objects-nobody-owns)): `norca-deployer apply --adopt` when the node
  plan's `workbook` block applies the workbook, else `workbook apply --adopt`.

## Tokens on the servers

The servers check the request of each stack in its namespace and write each release with the caller's
token.

| A run that | needs |
| --- | --- |
| applies a stack | object `write` on `rigger.norca.io/Release` and `read` on `rigger.norca.io/Operation` in every namespace its stacks write to, and the rights of the resources its releases hold |
| applies `workbook-shared` | a management token: it writes namespaces and ACL policies |
| plans, or reads a status | `read` on `rigger.norca.io/Release`, and read on what the plan compares |
| plans or applies any stack | `read-secret` in the stack's namespace: every plan and apply reads the generated values of its stack, a secret there |
| plans or applies Variables | a `variables` block in the policy: the `policy` of a namespace rule gives no right on Variables |
| checks versions | `agent:read` and `node:read` |
| applies a written stack with registry modules | `read` on `rigger.norca.io/Registry` |

The [runbook](/docs/gitops/runbook#1-tokens) has example policies of a team's token and of the read token.

**A plan compares only what its token may read.** A change it could not compare is shown as an update with the
reason under it (`not checked: the token may not read acl-policy`, `the token may not write job`): it says
nothing about the object, only that the token could not see it, and an apply with a token that may write it
either makes the change or is refused for it.

See [Security](/docs/gitops/security#tokens) for scoped tokens per team, and
[Permissions of Rigger](/docs/rigger/permissions).

## Not yet

`--keep-going`, the outputs of the stacks after an apply, and the kind support table of the version
preflight. The workbook format is `norca.io/workbook/v1alpha1`: a later release
may change it, with `workbook convert --to-version` to rewrite the manifests.
