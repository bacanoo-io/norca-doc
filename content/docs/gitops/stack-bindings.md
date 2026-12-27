---
title: "Stack bindings"
linkTitle: "Stack bindings"
weight: 2
description: "A stack binding applies a Rigger stack from a Forgejo, Gitea, GitHub or GitLab repository, or a published stack of a registry: every key of a binding and its policy, the repository settings of each provider, values, registries, gitops run, and bindings on apply."
---

A **stack binding** ties one stack directory of a Git repository, the directory with a `stack.hcl`, to a
namespace and a region of a cluster. Its runs fetch the directory into memory, check its signature, and
have the servers plan and apply the stack (see [How it works](/docs/gitops/architecture)). A binding is
configured in a [deployment plan](/docs/deployer/configuration) of `norca-deployer`, and run three ways:

- once, with [`gitops run`](#gitops-run);
- on every `apply` of the plan ([on apply](#on-apply));
- on every push and poll, by the [GitOps daemon](/docs/gitops/daemon).

## A first binding

```hcl
rigger {
  gitops {
    enabled           = true
    log_buffer_size   = 500
    debounce_duration = "5s"

    binding "platform" {
      namespace = "platform"
      region    = "eu-1"

      forgejo {
        url         = "https://forgejo.internal/acme/platform-env.git"
        branch      = "main"
        subpath     = "stacks/platform"
        auth_secret = "!enc:v1:aes-gcm:..."
        ca_cert_pem = "!file:certs/internal-ca.pem"
      }

      verify {
        public_keys = ["!file:keys/ops.asc"]
      }

      webhook {
        secret_key      = "!enc:v1:aes-gcm:..."
        events          = ["push"]
        filter_branches = ["main"]
      }

      policy {
        mode  = "apply"
        prune = false
      }

      values = {
        replicas = 5
      }
    }
  }
}
```

The repository holds the stack:

```text
platform-env/
└── stacks/
    └── platform/
        ├── stack.hcl          # rigger { name = "platform", namespace = "platform", region = "eu-1" }
        ├── variables.hcl
        ├── rigger.lock.hcl    # written by rigger stack sync
        ├── values/
        │   └── prod.vars.hcl
        └── modules/
            └── web/           # a module of the stack's own
```

**Nothing runs without `enabled = true`.** Bindings are under `rigger.gitops` or a top-level `gitops`
block, in HCL or YAML; a `rigger` section may hold bindings only, without a stack of the plan. A key that a
binding or its `policy` does not have is refused.

The same binding in YAML:

```yaml
rigger:
  gitops:
    enabled: true
    bindings:
      - name: platform
        namespace: platform
        region: eu-1
        forgejo:
          url: https://forgejo.internal/acme/platform-env.git
          branch: main
          subpath: stacks/platform
          auth_secret: "!enc:v1:aes-gcm:..."
        verify:
          public_keys: ["!file:keys/ops.asc"]
        webhook:
          secret_key: "!enc:v1:aes-gcm:..."
          filter_branches: [main]
        policy:
          mode: apply
        values:
          replicas: 5
```

In YAML, quote a value that starts with `!` (`"!enc:..."`, `"!file:..."`): unquoted, YAML reads it as a tag.

## The gitops block

| Key | Default | Description |
| --- | --- | --- |
| `enabled` | `false` | Run the bindings |
| `debounce_duration` | `5s` | Pushes within it become one run of the daemon |
| `log_buffer_size` | `200` | Entries of the in-memory log of the daemon, shared by the bindings |
| `binding "<name>"` (YAML: `bindings[]` with `name`) | | The bindings; each name once |
| `notification "<name>"` (YAML: `notifications[]`) | | Outgoing webhooks of the daemon, see [Notifications](/docs/gitops/daemon#notifications) |

**Both blocks in one plan.** The daemon runs the bindings and the notifications of every enabled block, and
takes `debounce_duration` and `log_buffer_size` from the enabled block that sets them. Two enabled blocks with
different values, or a notification name in both, are an error. A disabled block counts for nothing.

## The keys of a binding

| Key | Default | Description |
| --- | --- | --- |
| `namespace` | `default` | Namespace the stack is sent to: the one of the `rigger` block of its `stack.hcl` |
| `region` | the region of the server asked | Region the stack is sent to: the one of its `rigger` block. It is a check: a run, and `gitops destroy`, whose `region` is not the region of the servers it reaches is refused before anything is fetched or changed, since every region is its own cluster ([Multi-region](/docs/deployer/multi-region)). `validate` warns of a binding of the plan whose `region` is not `metadata.region` |
| `forgejo`, `gitea`, `github`, `gitlab` | | The repository; exactly one of them ([below](#the-repository)) |
| `provider` | the repository block's | `forgejo`, `gitea`, `github` or `gitlab`: the forge API of the binding (the archive of a fetch, the status, the webhook signature). **Any provider goes with any repository block**: the block only gives the URL, the credentials and the other repository settings. It only needs to be set when it differs from the block, such as a Gitea server in a `forgejo` block |
| `values` | | Values of the variables of the stack; they win over `values_files` per variable. `!enc:` values are decrypted; generated values (`!generate:`, `!nkey-seed:`, `!nkey-public:`) are [made by `apply`](#generated-values) |
| `values_files` | | Values files (`*.vars.hcl`) of the fetched subpath, merged in their order; an entry may name `${region}` and end in `?` ([below](#one-repository-for-several-regions)) |
| `sync_registries` | | Registries the servers sync before the plan, in this order; a failed sync stops the run |
| `source`, `version`, `registry` | | A [published stack](#a-published-stack) instead of a repository |
| `verify` | | The keys a commit or tag must be signed with ([Security](/docs/gitops/security#signed-commits-and-tags)) |
| `webhook` | | The pushes that run the binding in the [daemon](/docs/gitops/daemon#webhooks) |
| `policy` | | What a run does ([below](#policy)) |
| `workbook` | | `workbook {}` makes the binding a [workbook binding](/docs/gitops/workbook-watch#workbook-bindings-of-the-gitops-daemon): its `subpath` is the root of a workbook |

A stack names its releases, and sets `atomic` and `max_history` for each module, in its own `stack.hcl`:
a binding has no keys for them.

The name of a binding is the name of its status Variable (`gitops/<name>/status`) and appears in the logs,
the metrics and the notifications.

## The repository

Each provider has a block with the same keys; `github` and `gitlab` add `api_url`, and `gitlab` adds
`project_path`. These two are read from those blocks only, whatever the `provider`.

| Key | Description |
| --- | --- |
| `url` | Repository URL, `http(s)` or SSH. Required. |
| `branch` | The branch to fetch; by default `main` |
| `ref` | One revision to fetch, instead of a branch: the binding is **pinned** to it. Not together with `branch` |
| `subpath` | The directory of the stack (it has the `stack.hcl`); it may not leave the repository. `${region}` in it is the region of the run: `stacks/regions/${region}` fetches `stacks/regions/eu` in region `eu` ([below](#one-repository-for-several-regions)) |
| `auth_secret` | The token of the provider |
| `ssh_private_key`, `known_hosts` | The deploy key of an SSH URL; without `known_hosts`, those of the user apply |
| `ca_cert_pem`, `insecure_skip_verify` | The TLS of the Git host |
| `api_url` (`github`, `gitlab`) | The API of a GitHub Enterprise Server, by default `https://<host>/api/v3`; of a GitLab, by default `https://<host>/api/v4` |
| `project_path` (`gitlab`) | The project, when it differs from the path of the URL |

- **Without `branch`, `ref` or a tag the binding follows `main`**, on every path: the fetch, the poll and the
  webhook filter, whatever the default branch of the repository is. A repository without `main` is an error
  that says to set `branch`.
- **A `ref`** is a full reference name, a branch or a tag, in this order, and a commit only as a whole
  40-digit ID: `ref = "2024"` is the tag or branch `2024`, never a commit whose ID starts so.
- **A binding pinned with `ref`** takes no `webhook.filter_branches`: a push to a branch must not deploy that
  branch in place of the pinned revision ([which pushes run it](/docs/gitops/daemon#webhooks)).
- **A forge under a path prefix.** For a Forgejo or Gitea at `https://<host>/forgejo/<owner>/<repo>.git`, the
  repository is the last two parts of the path and its API is found under the prefix. When the archive API
  fails, the repository is cloned and the run says why (a `FETCH` entry of the log).
- **SSH host keys.** With `known_hosts`, no known_hosts file of the machine is read, and the client asks for the
  key types the lines have for the host. Hashed hosts (`ssh-keyscan -H`) are found, a key under `@revoked` is
  refused, and a `@cert-authority` line trusts no host key (host certificates are not supported).
- **Symbolic links** in the `subpath` are skipped, whether the stack is cloned or read from an archive.
- **The run packs the stack with every source it uses**, as `norca rigger stack apply` does: the stack's
  own modules and parts, which may lie outside the `subpath` anywhere in the repository
  (`../../modules/db`, a fleet layer `../../fleet`), and every module and part its lock file pins, fetched
  by the deployer. The servers fetch nothing for it. See [what is sent](/docs/gitops/architecture#what-is-sent).
- **The credentials of the binding go to its own origin only**: the sources of the stack at another host are
  read anonymously, or with the credentials of the machine
  ([credentials of the sources](/docs/gitops/security#credentials-of-the-sources)).
- **Only a stack that changed is sent.** A run first asks the servers whether the stack changed since their
  last apply ([the check](/docs/api/rigger-stacks#check-which-stacks-changed)); a stack that did not is shown
  as `unchanged (not sent)` and is in sync. A published stack is always sent. `full = true` of the policy,
  or `gitops run --full`, sends it without asking.

**Secrets in the plan.** `!enc:` values are decrypted with the master key of the plan (`--secret-key`,
`--secret-key-file` or `NORCA_DEPLOYER_SECRET_KEY`), and a value that can't be decrypted is an error; a master
key that is named but can't be used stops the command. `!file:` reads a file relative to the plan, for
`ca_cert_pem`, `ssh_private_key`, `known_hosts`, `auth_secret` and `secret_key` (and the `public_keys` of
`verify`). The line break at the end of an `auth_secret` or `secret_key` file is not part of the secret.

{{< tabs >}}

{{< tab name="Forgejo" >}}

```hcl
forgejo {
  url         = "https://forgejo.example.com/acme/platform-env.git"
  branch      = "main"
  subpath     = "stacks/platform"
  auth_secret = "!enc:v1:aes-gcm:..."      # an access token with read on the repository
}
```

{{< /tab >}}

{{< tab name="Gitea" >}}

```hcl
gitea {
  url         = "https://gitea.example.com/acme/platform-env.git"
  branch      = "main"
  subpath     = "stacks/platform"
  auth_secret = "!file:secrets/gitea-token"
  ca_cert_pem = "!file:certs/internal-ca.pem"
}
```

{{< /tab >}}

{{< tab name="GitHub" >}}

```hcl
github {
  url         = "https://github.example.com/acme/platform-env.git"
  api_url     = "https://github.example.com/api/v3"   # GitHub Enterprise Server; leave out for github.com
  branch      = "main"
  subpath     = "stacks/platform"
  auth_secret = "!enc:v1:aes-gcm:..."                 # a fine-grained token with contents: read
}
```

{{< /tab >}}

{{< tab name="GitLab" >}}

```hcl
gitlab {
  url          = "https://gitlab.example.com/platform/envs/acme.git"
  project_path = "platform/envs/acme"                 # only when it differs from the path of the URL
  branch       = "main"
  subpath      = "stacks/platform"
  auth_secret  = "!enc:v1:aes-gcm:..."                # a project access token with read_repository
}
```

{{< /tab >}}

{{< tab name="SSH" >}}

```hcl
forgejo {
  url             = "ssh://git@forgejo.example.com:2222/acme/platform-env.git"
  branch          = "main"
  subpath         = "stacks/platform"
  ssh_private_key = "!file:keys/deploy_ed25519"       # a read-only deploy key
  known_hosts     = "!file:keys/known_hosts"
}
```

{{< /tab >}}

{{< /tabs >}}

### Generated values

The generated forms of the deployer (`!generate:<name>`, `!nkey-seed:<name>`, `!nkey-public:<name>`, see
[item values](/docs/deployer/secrets-and-policies#item-values)) may be used in the `values` of a binding.

- **Only `apply` makes them.** `gitops run` and `gitops daemon` read the values `apply` made from the state
  directory of the plan (decrypted with the master key) and never make one: before the first `apply`, such a
  binding fails with an error that says to run `apply` first.
- **They are refused in the secrets of a binding** (`auth_secret`, `ssh_private_key`, `known_hosts`,
  `ca_cert_pem`, `webhook.secret_key`, `verify.public_keys`): give those with `!enc:` or `!file:`.
- The `watch` block of a workbook has no plan and no state directory: it refuses these forms
  ([workbook watch](/docs/gitops/workbook-watch#workbook-watch)).

## Policy

```hcl
policy {
  mode           = "plan-only"   # apply (default) | plan-only
  prune          = true          # default false
  prune_data     = false         # true: also delete the secrets of a namespace that is deleted
  poll_interval  = "60s"         # default 60s, at least 10s; "off" never
  max_failures   = 3             # failed runs of a commit in a row before Degraded; 0 never
  drift          = "report"      # report (default) | heal
  drift_interval = "5m"          # default 5m, at least 1m; "off" never
  window         = "Mon-Fri 07:00-19:00 Europe/Budapest"   # optional change window
  test           = "after-apply" # off (default) | after-apply
  on_test_failure = "rollback"   # report (default) | rollback; needs test = "after-apply"
  cancel_on_shutdown = false     # default false
  full           = false         # true: send every stack, without asking the servers which changed
}
```

| Key | Default | Description |
| --- | --- | --- |
| `mode` | `apply` | `apply`: the servers apply the stack. `plan-only`: the run stops after the plan and logs it: the releases to install, upgrade and remove, the secrets and the generated values. Without a `verify` block, `apply`, and `plan-only` run by a webhook or the poll, need servers that evaluate stacks in a process of their own ([unsigned stacks](#unsigned-stacks)) |
| `prune` | `false` | Uninstall the releases the stack owns and no longer has. Without it they stay and the plan says so; a stack that differs from the cluster only by such releases is in sync |
| `prune_data` | `false` | With `prune`: a run may also delete the secrets and the secret engines of a namespace that it deletes. Without it such a run fails at the plan, before anything is applied, and names the namespaces. They [can't be restored](/docs/commands/namespace/delete). For a workbook binding it is `--prune-data` of `workbook apply` |
| `poll_interval` | `60s` | How often the daemon looks at the head of the branch or tag; at least `10s`, `off` never |
| `max_failures` | `3` | Failed runs of a commit in a row before the binding is `Degraded`; `0` never |
| `drift` | `report` | `heal`: a binding that applies sets a drifted release back to its deployed revision ([Drift and heal](/docs/gitops/drift-and-heal)) |
| `drift_interval` | `5m` | How often the drift of the releases is looked at; at least `1m`, `off` never |
| `window` | none | A [change window](/docs/gitops/change-windows-and-freeze): outside it a run only plans |
| `test` | `off` | `after-apply` runs the tests of the releases an apply installed or upgraded ([release tests](/docs/gitops/status-and-lifecycle#release-tests)) |
| `on_test_failure` | `report` | `rollback` also rolls the upgraded releases back to their revision before the run |
| `cancel_on_shutdown` | `false` | Cancel the running operation of the binding when the daemon stops |
| `full` | `false` | Send every stack of a run to the servers, which plan it, instead of only those that changed since their last apply |
| `auto_apply`, `heal` | | Keys of a [workbook binding](/docs/gitops/workbook-watch#workbook-bindings-of-the-gitops-daemon) only |

### Unsigned stacks

**A binding with `mode = "apply"`, and a `plan-only` binding that a webhook or the poll runs, need a `verify`
block unless the servers evaluate stacks in a process of their own.** Servers that evaluate the code of a
stack in their own process, to plan it as to apply it, end when a stack exhausts their memory or overflows its
call stack, and running every push would put that within reach of everyone who can push: they are sent only
what a signed commit or tag vouches for. Norca servers that evaluate the modules and stacks of Rigger in
[a process of their own](/docs/rigger/architecture#the-process-of-the-evaluations), with memory and time
limits, lose only that process, and are sent an unsigned stack too.

- **Validation can't know the servers**: `validate` takes such a binding and warns of the rule
  (`[WARN] gitops binding <name>: mode apply needs a verify block with public_keys unless the servers evaluate
  stacks in a process of their own (...), checked when the binding runs`).
- **A run asks the servers of the region** [`GET /v1/rigger/info`](/docs/api/rigger-info), with the token and
  the namespace of the stack, before it sends the stack, and sends it only when they report the evaluation
  mode `process`.
- **Anything else refuses the run, with the reason, and nothing is sent**: servers without that endpoint
  (Norca before the evaluation in a process of its own: HTTP 404), another mode, or a question that fails (no
  answer, no right to read releases in the namespace). The daemon records the reason as the last error of
  the binding, which fails as any run does.
- **The servers of a region are asked once per run**: `apply` asks once for all its bindings, a workbook
  binding once for all its stacks, the daemon once per run of a binding.
- **A run by hand of a `plan-only` binding** (`apply`, `gitops run`, `gitops sync` of the daemon) asks
  nothing: a person chose the commit. A binding with a `verify` block, and a binding of a
  [published stack](#a-published-stack) (its registry signs it), ask nothing either.

See [Security](/docs/gitops/security#signed-commits-and-tags).

## Values, values files and registries

```hcl
binding "shop" {
  namespace       = "shop"
  values_files    = ["values/common.vars.hcl", "values/prod.vars.hcl"]
  values          = { replicas = 5 }        # wins over the files, per variable
  sync_registries = ["global", "acme"]      # synced by the servers before the plan, in this order

  forgejo {
    url     = "https://git.example.com/acme/shop.git"
    subpath = "deploy/stack"
  }

  policy {
    mode          = "plan-only"
    poll_interval = "off"                  # run by hand only (apply, gitops run): asks the servers nothing
  }
}
```

- **`values_files`** are files of the fetched subpath (`*.vars.hcl`), merged in their order; `values` of
  the binding win per variable. A values file holds plain values only, no secrets: those belong in the
  secret store or in a `secret` block of the stack (see [stack language](/docs/rigger/stack-language)).
  - **`${region}`** in an entry is the region of the run: the binding's `region`, else the region of the
    servers. The servers' region is read (`GET /v1/regions`, which needs no token right) before the fetch,
    when the binding names no region and an entry or the `subpath` names it. No other `${...}` is accepted.
  - **An entry that ends in `?` is optional**: a missing file is skipped. Without `?` a missing file fails
    the run.
- **`sync_registries`** has the servers sync these registries before the plan; a sync that fails stops the
  run. Syncing moves what a registry offers, never the versions of the stack: its lock file names them.
- **Outputs.** After an apply the outputs of the stack are logged, the sensitive ones left out, and an output
  `next_steps` is shown as text, as `rigger` does after an install. The binding status keeps them.

### One repository for several regions

**Rigger reads `regions/<region>.vars.hcl` of a stack by itself**, without an entry in `values_files`: the
servers apply it below every value of the run ([values per region](/docs/rigger/stack-language#values-per-region)).
A stack whose `rigger` block names no region is of the region of the servers it is sent to, so the same
repository, bound in the plan of every region, serves them all. It needs no `${region}` for that file. The
placeholder is for values files kept outside that convention, or for making the region file a value of the
run, which then wins over the entries before it:

```hcl
# the same binding in the plan of each region
binding "shop" {
  namespace    = "shop"
  # no region: ${region} is the region of the servers of the plan
  values_files = ["values/prod.vars.hcl", "regions/${region}.vars.hcl?"]

  forgejo {
    url     = "https://git.example.com/apps/shop.git"
    branch  = "main"
    subpath = "stack"
  }
}
```

In region `eu`, `regions/eu.vars.hcl` wins over `values/prod.vars.hcl`; a region without a file of its own
runs with `values/prod.vars.hcl` alone. Without the entry, the region file still applies, but below
`values/prod.vars.hcl`.

The region of the servers is read before the repository is fetched: servers that do not answer fail the run
there, and so does a region that is no region name (letters, digits, `_`, `.` and `-`, not first). An
entry has no empty or `..` element and ends with the file, so it names a file below the subpath whatever the
region is. See [Multi-region](/docs/deployer/multi-region) for the plans of the regions.

**`${region}` in the `subpath` picks a directory per region instead**: one binding, the same in the plan of
every region, fetches `stacks/regions/eu` in region `eu` and `stacks/regions/us` in region `us`. A workbook
binding does so too, for a [workbook per region](/docs/gitops/platform-workbook#layers-one-fleet-many-regions)
(`subpath = "workbook/regions/${region}"`), whose stacks are built for the same region. The region is read as
for the values files, before the fetch; a subpath with another `${...}` or a `..` element is refused when the
plan is checked. A region that has no directory fails the run, as a missing subpath does. See
[one fleet, many regions](/docs/rigger/fleet) for the layout.

## A published stack

A binding with `source` instead of a repository applies a stack **published in a registry**. The servers
fetch it and check its signatures against the trusted keys of the registry, so the binding needs no
`verify` block, even in mode `apply`.

```hcl
binding "data" {
  namespace       = "data"
  source          = "acme/data-platform"   # <namespace>/<name> in the global registry
  version         = "~> 1.2"               # a constraint; default: the newest
  # registry      = "acme"                 # another registry the servers synced: source is then <name>
  sync_registries = ["global"]             # the poll syncs the registry to see new versions
  values          = { tier = "prod" }

  policy {
    mode          = "apply"
    poll_interval = "5m"
  }
}
```

- **What a run applies.** The deployer asks the servers which version the constraint names (the newest
  that meets it in the registry as last synced, `GET /v1/rigger/registry/<registry>/stack`) and sends the
  source with that exact version; plan and apply agree on it. The version takes the place of the commit in
  the status, the log and the notifications.
- **New versions.** The poll resolves the constraint and runs a version the binding has not applied. The
  servers sync no registry by themselves: with the registry in `sync_registries` the poll syncs it first (the
  token then needs to sync registries); without it, a new version is seen after someone syncs the registry
  (`norca rigger registry sync`).
- A published stack has no webhook, no `verify` block, no `values_files` and no `workbook`; `values` give its
  variables. `gitops rollback` takes a version for `--commit`, and by default the version applied before.

See [Publishing and signing](/docs/rigger/publishing) for how a stack is published.

## Tokens

The deployer reaches the cluster with `--server` or `NORCA_ADDR`, its token from `NORCA_TOKEN`
(`--norca-token-env` names another variable), its CA from `--norca-ca-cert` or `NORCA_CACERT`. A cluster that
verifies its clients (`security.verify_https_client`) takes the client certificate of `--norca-client-cert`
and `--norca-client-key`, or of `NORCA_CLIENT_CERT` and `NORCA_CLIENT_KEY`; for an operator, those are
`certs/cli.pem` and `certs/cli-key.pem` of the plan directory. The same flags serve `gitops daemon` and the
other `gitops` commands that reach the cluster.

| A binding that | needs in the namespace of the stack |
| --- | --- |
| applies | object `write` on `rigger.norca.io/Release`, object `read` on `rigger.norca.io/Operation`, and the rights of every resource of its releases |
| only plans | object `read` on `rigger.norca.io/Release`, and the right to read what the plan compares: `read-job` for jobs, `read` on the paths of Variables, `read-secret` for the stack's secrets and generated values |
| uses modules of a registry | object `read` on `rigger.norca.io/Registry` |
| syncs registries (`sync_registries`) | the right to sync them |
| runs in the daemon | `read` and `write` on the Variable `gitops/<binding>/status` (and `gitops/<binding>/image-updates`) |
| reports drift / heals it | `read` on the releases / `write` on them |

A plan-only token can't apply: it is the safe token for a first daemon, and for the plans of pull requests.
A binding without a `verify` block that applies, or that a webhook or the poll runs, also asks
[`GET /v1/rigger/info`](/docs/api/rigger-info), which needs object `read` on `rigger.norca.io/Release` in the
namespace.
See [Permissions of Rigger](/docs/rigger/permissions#what-each-operation-needs).

## gitops run

`gitops run` runs one binding once, in the foreground, and exits with the outcome.

```shell
norca-deployer gitops run \
  --provider forgejo --url https://forgejo.internal/acme/platform-env.git \
  --branch main --subpath stacks/platform --token-env GIT_TOKEN \
  --verify-key-file keys/ops.asc \
  --namespace platform --var replicas=5
```

Without `--url` it runs a binding of the plan (`--binding`, by default the first), and the flags override it;
a `--binding` the plan does not have is an error. With `--url` and without `--provider`, the provider comes from
the host of the URL: `github.com` is `github`, a host with `gitlab` or `gitea` in its name is that one, any other
`forgejo`.

| Flag | Description |
| --- | --- |
| `--binding NAME` | The binding of the plan to run (default: the first) |
| `--provider` | `forgejo`, `gitea`, `github`, `gitlab` (default with `--url`: from its host) |
| `--url` | The repository URL |
| `--branch`, `--tag`, `--ref`, `--commit` | What to fetch (default: the branch `main`) |
| `--subpath` | The directory of the stack within the repository |
| `--token-env NAME`, `--token`, `--username`, `--password` | The credentials of the Git host; prefer `--token-env` (arguments are visible to other processes); `--token` and `--password` take `!enc:` values |
| `--ssh-key-file`, `--known-hosts-file` | A deploy key and the host keys of an SSH URL |
| `--ca-cert`, `--insecure-skip-tls-verify` | The TLS of the Git host |
| `--api-url` | The API of a GitHub Enterprise Server or a GitLab instance |
| `--namespace`, `--region` | Where the stack is sent: those of its `rigger` block |
| `--mode apply\|plan-only` | The mode of this run (default: the binding's, else `apply`) |
| `--prune` | Uninstall the releases the stack owns and no longer has |
| `--full` | Send the stack without asking the servers whether it changed |
| `--var name=value` | A variable of the stack as text (repeatable); the servers convert it to the type of the variable |
| `--verify-key-file FILE` | An armored PGP public key the commit or tag must be signed with (repeatable) |
| `--no-verify` | Skip the signature check of the binding once: the run then applies only on servers that evaluate stacks in a process of their own ([unsigned stacks](#unsigned-stacks)); `--mode plan-only` plans on any |
| `--adopt` | Take over, for this run only, the objects that exist and no release owns and the releases another stack or package manager owns, of a stack binding and of a workbook binding alike |
| `--workbook-config FILE` | A startup configuration of the workbook commands: its placement and proxies are used, and a workbook binding reads its values and limits from it |
| `--server`, `--norca-token-env`, `--norca-ca-cert`, `--norca-insecure-skip-tls-verify` | The cluster |
| `--norca-client-cert`, `--norca-client-key` | The client certificate the cluster asks for (default `NORCA_CLIENT_CERT`, `NORCA_CLIENT_KEY`); both or neither |

- A run that applies needs `--verify-key-file`, or the `verify` block of its binding, unless the servers
  evaluate stacks in a process of their own ([unsigned stacks](#unsigned-stacks)).
- `--adopt` exists for the first takeover of releases and objects made by hand or by the node plan. A
  binding never adopts by itself: a push must not take over releases. A refusal of `gitops run` names the
  flag (`take it over with norca-deployer gitops run --adopt, for this run only`), and its plan marks each
  take-over (`(takes over: no release)`).
- `--mode`, `--prune` and `--full` are the [policy](#policy) of the run.
- **Region links.** A run of a binding of a plan with `security.region_links` first keeps the link CA
  of [region links](/docs/networking/region-links#the-link-ca) in the region, as `apply` does, but never
  creates the link root: with the root of `ca_dir` it installs the first intermediate of the region, or
  renews it ([Region links](/docs/deployer/multi-region#region-links)), and does the steps of a
  rotation of the link root that are due
  ([Rotating the link root](/docs/deployer/multi-region#rotating-the-link-root)). A plan-only run
  (`--mode plan-only`, or a binding whose policy is plan-only) only reports an intermediate and the
  steps of a rotation that are due, and writes, requests and installs nothing. An error of this step stops the run before the binding. The
  token then needs `operator:read`, and `operator:write` when an intermediate is installed; an
  encrypted root key needs the master key, only to sign. A root key in the clear is warned about. A run
  with `--url` reads no plan and does not do it.

## On apply

`norca-deployer apply` runs every binding of the plan after the stack of the plan (its post-cluster
stage): it fetches the stack, the servers plan it, and a stack that is not in sync is applied, or, with
`plan-only`, its plan is shown. It runs through the CLI of the first server, which must run Linux; on a
first server that runs Windows `apply` fails at this step, while `gitops run` works. See
[How apply works](/docs/deployer/how-apply-works).

A workbook is applied by `apply` too, as its last stage, with the `workbook` block of the plan
([Platform workbook next to a node plan](/docs/gitops/platform-workbook#next-to-a-node-plan)).

## Pull requests: checks in CI

A pull request is checked before it is merged, in the CI of the repository. The first checks need no
cluster, only the `rigger` program:

```shell
rigger fmt --check .                       # every .hcl file formatted
rigger stack validate stacks/platform      # the stack evaluates, its lock file fits
rigger module test modules/web             # the tests of the stack's own modules
```

A plan against the cluster needs a token that may read (the plan-only token of the binding is enough):

```shell
NORCA_ADDR=https://norca.example:4646 NORCA_TOKEN=$PLAN_TOKEN \
  norca rigger stack plan stacks/platform --values values/prod.vars.hcl
```

`norca rigger stack plan` exits with 0 when nothing would change, 2 when something would, and 1 on an error; a
CI step that should fail on an error only treats 2 as a success. For a workbook, `norca-deployer workbook plan
--detailed-exitcode --out plan.json` does the same for every stack and keeps the plan for the apply
([workbook commands](/docs/gitops/workbook-commands#saved-plans)).

## Without a network: a vendored stack

A deployer that reaches no module source packs only what the repository holds. **Vendor the stack** so that
its every module and part is local:

{{% steps %}}

### Vendor the stack

Where the sources are reachable, after `rigger stack sync` has written the lock file:

```shell
rigger stack vendor stacks/platform
```

The modules go into `vendor/modules/` of the stack, the published parts into `parts/`, and the lock file is
removed ([vendor](/docs/commands/rigger/stack#vendor)). A region stack with a fleet part outside it
(`../../fleet`) can't be vendored: keep the modules in `modules/` of the fleet and of the region stack.

### Push the stack

Push the vendored stack to the Git server the daemon watches. The run packs it from the repository alone;
`sync_registries` stays empty.

{{% /steps %}}

> [!NOTE]
> A vendored module is a `local` source: it is never signed for the servers, and an admission policy that
> asks for signed modules of a registry refuses it. A cluster that requires signed modules needs a
> registry it can sync, such as a mirror of the global registry on the internal Git server.

A [bundle](/docs/rigger/registries#bundles) imported into the cluster serves what the servers fetch by name:
a published stack bound with `source`, and installs from the catalog.
