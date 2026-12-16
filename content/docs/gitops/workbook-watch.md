---
aliases:
  - /docs/gitops/tree-watch
title: "Workbook watch and workbook bindings"
linkTitle: "Workbook watch"
weight: 9
description: "A platform workbook applied continuously from Git: workbook bindings of the GitOps daemon, and workbook watch, the watcher of one workbook with its own API, held stacks, the guard of its own job, SIGHUP reload, healthz, and running it under a supervisor or as a Norca job."
---

A [platform workbook](/docs/gitops/platform-workbook) in Git is applied continuously by a **workbook binding**: a
binding whose `subpath` is the root of a workbook. A push or a poll fetches the workbook into memory, verifies the
commit, builds the stacks, checks the whole workbook, plans every stack and applies them in order, as
`workbook apply` does; the commit goes into each operation and release. The drift of the workbook's releases is
checked and healed for the kinds the policy names.

Two programs run workbook bindings outside the cluster, and [the GitOps operator](/docs/gitops/operator) runs them
from inside it, as a `Binding` with `workbook {}` in the workbook namespace:

| | `gitops daemon --workbook-config FILE` | `workbook watch` |
| --- | --- | --- |
| Bindings | Workbook bindings next to stack bindings, from the deployment plan | **One** workbook binding, from the `watch` block of the startup configuration |
| API | `/v1/gitops/*` | `/v1/workbook/*`, with drift and graph |
| Its own job | Not protected | **Never applied, healed or pruned** |
| `SIGHUP` reload | No | Yes (Linux, macOS) |
| Default listen address | `:9095` | `:9096` |

## Workbook bindings of the GitOps daemon

```hcl
rigger {
  gitops {
    enabled = true

    binding "cluster" {
      region = "eu-1"
      values = { replicas = 3 } # the values of the written stacks

      forgejo {
        url     = "https://git.example.com/acme/platform.git"
        branch  = "main"
        subpath = "cluster-config"
      }

      workbook {}

      verify {
        public_keys = ["!file:keys/ops.asc"]
      }

      policy {
        mode          = "apply"
        poll_interval = "60s"
        prune         = false
        auto_apply    = ["job", "data", "custom-object"] # the kinds a run applies by itself
        heal          = ["admission-policy", "acl"]      # the kinds whose drift is healed
      }
    }
  }
}
```

```shell
norca-deployer -c cluster-deploy.hcl gitops daemon --workbook-config norca-workbook.hcl
```

- **A workbook binding has no `namespace`**: each stack has its own. Its status is the Variable
  `gitops/<binding>/status` of the namespace `default`.
- It has a repository, never a `source`, and no `values_files`: the written stacks have their `values/`.
  `values` of the binding are the values of the written stacks.
- **`--workbook-config FILE`** (also on `gitops run`) reads a startup configuration of the workbook commands: its
  `values` block is what the value forms of the workbook may read, its `limits` what a run may do (`kinds`,
  `prune`, `max_changes`, `on_failure`, `rollback_scope`, `test`). Without it a workbook may hold plain and
  generated values only. A policy that prunes while `limits.prune = false` is refused.
- **Tokens per stack.** With a `region` block of the binding's region in the workbook configuration, each stack is
  planned and applied with its `scoped_token` (the plans with a `for = ["plan"]` one), else with the token of
  the region block, else with the daemon's. A token that is named and gives nothing blocks the run: a stack is
  never applied with another token. **An encrypted token is not read by a workbook binding**: use `token_env` or
  `token_file`.
- **The whole workbook, or nothing.** An invalid file, a version outside `requires`, or a stack a guard blocks
  applies nothing, and the commit is not retried until a new one. Servers on mixed versions are retried later.
- The binding status keeps the outcome and the operation of each stack (`Stack:` lines in `gitops status`).
- Release tests and their rollback are `limits.test` and `limits.on_failure` of the workbook configuration, not
  `policy.test`.

### auto_apply: what a run applies by itself

`policy.auto_apply` (kind identifiers and groups, see [kinds](/docs/gitops/platform-workbook#kinds-and-groups))
decides **per stack**, as a release is applied whole:

- a stack whose plan changes only those kinds is applied;
- a stack whose plan changes another kind is planned and **held** for a `workbook apply` by a person, and
  **every stack after it is held too**, as it may rely on it;
- unset applies every stack; `[]` holds them all.

The binding status names the held stacks and why; the binding is `OutOfSync` then.

```mermaid
flowchart TD
    Start["Plans of every stack, in order"] --> Next{"Next stack<br/>with changes"}
    Next -- "none left" --> Done["Apply the stacks that are not held"]
    Next --> Before{"Was a stack<br/>before it held?"}
    Before -- "yes" --> Held["Held: the stack before it is held"]
    Before -- "no" --> Self{"Does its plan change<br/>the watcher's own job?"}
    Self -- "yes" --> HeldSelf["Held: only a workbook apply changes it"]
    Self -- "no" --> Auto{"Only kinds of auto_apply?"}
    Auto -- "no" --> HeldKind["Held: auto_apply does not name the kind"]
    Auto -- "yes" --> Apply["To apply"]
    Held --> Next
    HeldSelf --> Next
    HeldKind --> Next
    Apply --> Next
```

```text
  Status:  OutOfSync
    Stack:    workbook-cluster held: its plan changes the kind acl-policy, which policy.auto_apply does not name
    Stack:    workbook-ns-apps held: the stack workbook-cluster before it is held
```

A safe start is `auto_apply` with the kinds a team changes daily (`job`, `data`, `external-service`,
`custom-object`), leaving `workbook-cluster` (namespaces, quotas, ACL policies) to a person's `workbook apply`.

## workbook watch

`norca-deployer workbook watch` keeps a platform on a workbook in Git. It is the GitOps daemon with **one workbook
binding**, configured in the `watch` block of the [startup configuration](/docs/gitops/platform-workbook#the-startup-configuration),
with its own API and its own protection against changing itself. It runs in the foreground.

```hcl
region "global" {
  address   = "https://10.0.0.11:4646"
  token_env = "NORCA_TOKEN"
}

watch {
  listen        = ":9096"                # the API (also --listen)
  api_token_env = "NORCA_WORKBOOK_API_TOKEN" # the token of the API; without one it answers on loopback only
  debounce      = "10s"                  # pushes within this window make one run (default 5s)

  self {                                 # the watcher's own job (below)
    namespace = "platform"
    job       = "norca-platform"
  }

  binding "platform" {
    forgejo {
      url     = "https://git.example.com/acme/platform.git"
      branch  = "main"
      subpath = "cluster-config"         # the root of the workbook
    }

    verify {
      public_keys = ["!file:keys/ops.asc"]
    }

    webhook {
      secret_key      = "!file:webhook-secret"
      filter_branches = ["main"]
    }

    policy {
      mode          = "plan-only"
      poll_interval = "60s"
      auto_apply    = ["job", "data", "external-service", "custom-object"]
      heal          = ["admission-policy"]
      window        = "Mon-Fri 07:00-19:00 Europe/Budapest"
    }
  }

  notification "ops" {
    url    = "!file:chat-webhook"
    format = "slack"
    events = ["failed", "degraded", "drifted"]
  }
}
```

| Key of `watch` | Default | Description |
| --- | --- | --- |
| `listen` | `:9096` | The address of the API; `--listen` wins |
| `api_token_env` | `NORCA_WORKBOOK_API_TOKEN` | The variable with the token of the API; without a token the API answers on loopback only |
| `tls_cert`, `tls_key` | | The TLS of the API, relative to the startup configuration |
| `debounce` | `5s` | Pushes within this window make one run |
| `log_buffer_size` | `500` | The entries of the log the API keeps |
| `self` | the job of the task environment | `namespace` and `job` of the watcher's own job |
| `binding "<name>"` | | **One** binding, with the keys of a [stack binding](/docs/gitops/stack-bindings#the-keys-of-a-binding); its `workbook {}` block may be left out |
| `notification "<name>"` | | The [notifications](/docs/gitops/daemon#notifications) of the GitOps daemon |

- The binding has no `namespace` and no `source`: a workbook is watched in a repository. Its region is the
  binding's `region`, else `--region`, else the only `region` block; the endpoint and the tokens are those of
  the region block, with its `scoped_token` blocks per stack. A `--region` other than the binding's `region` is
  refused: every region is its own cluster.
- `!file:` paths and `tls_cert`/`tls_key` are relative to the startup configuration; `!enc:` values are
  decrypted with the master key (`--secret-key-file`). The generated forms (`!generate:`, `!nkey-seed:`,
  `!nkey-public:`) are refused in the binding's `values` and its secrets: they are kept in the state directory of
  a plan, and the `watch` block has none. Give such a value with `!enc:` or `!file:`.
- The binding follows the rule of a [stack binding](/docs/gitops/stack-bindings#unsigned-stacks): without a
  `verify` block the watcher sends the stacks of a commit, to apply them or to plan what a push or the poll
  brought, only to servers that evaluate stacks in a process of their own. It asks them
  ([`GET /v1/rigger/info`](/docs/api/rigger-info)) before the first stack of a run, and the startup
  configuration warns of the rule (`[WARN] watch: gitops binding ...`). A `workbook sync` of a `plan-only`
  binding is a run by hand and asks nothing.
- `values` and `limits` of the same file hold for the runs, as for `workbook apply`.

### Running it

```shell
norca-deployer workbook watch --config norca-workbook.hcl --mode plan-only
```

| Flag | Description |
| --- | --- |
| `--config` | The startup configuration with the `watch` block (default `NORCA_DEPLOYER_WORKBOOK_CONFIG`, then `./norca-workbook.hcl`) |
| `--mode apply\|plan-only` | Wins over the policy's mode: the first run of a new watcher should only plan |
| `--listen` | The address of the API (default `watch.listen`, then `:9096`) |
| `--no-poll` | Run on webhooks only |
| `--use-login-credentials` | Also fetch the sources of the stacks with the credentials of `rigger login` and the ssh agent ([credentials of the sources](/docs/gitops/security#credentials-of-the-sources)) |
| `--allow-local-sources` | Take sources of the stacks that are a `file://` URL, a local path or `dir://` |
| `--region`, `--server`, `--norca-token-env`, `--norca-ca-cert`, `--norca-insecure-skip-tls-verify` | The endpoint, over the region block |
| `--placement`, `--proxy` | How the region is reached ([placement](/docs/gitops/placement-and-proxies)) |
| `--secret-key`, `--secret-key-file` | The master key, for `!enc:` values of the startup configuration |

The first run of a new watcher should only plan, with a token that can only read (release `read` and read
on what the plans compare).

**What it does**, all from the GitOps daemon: polls the head of the branch and takes pushes; runs one run at a
time and merges the pushes of a run into the next; retries transient failures from 1 to 30 minutes and does not
retry a rejected or invalid commit; after `max_failures` failed runs is `Degraded` until a new commit,
`workbook resume` or `workbook sync`; checks drift every `drift_interval`; keeps its status in the cluster (the
Variable `gitops/<binding>/status` of the namespace `default`), so a restarted watcher does not apply an
unchanged commit again.

**Stopping the applies.** Three ways, all keep the watcher watching and reporting: `workbook pause` (through the API,
or the status in the cluster); a [change window](/docs/gitops/change-windows-and-freeze) (`policy.window`):
outside it a run only plans, and a run when it opens applies, also after a restart; and a **`freeze` file** at
the root of the workbook, committed during an incident: while the head has it, every run only plans, `workbook sync`
included, and no drift is healed. A person's `workbook apply` stops for none of them; it warns about a `freeze`
file.

The watcher stops on `SIGINT`/`SIGTERM` (Ctrl+C), letting a running operation of the servers go on unless the
policy says `cancel_on_shutdown`.

### Reloading the configuration

`SIGHUP` (Linux, macOS; not on Windows) reads the startup configuration again without a restart:

- **applied at once:** the binding and its policy (mode, window, `auto_apply`, `heal`, prune, `max_failures`,
  verify keys, webhook secret), the notifications, the tokens of the region (a rotated token file), the `values`
  and `limits` blocks, and `self`. A run under way ends with what it started with;
- **only a restart applies:** `listen`, `api_token_env`, `tls_cert`, `tls_key`, `debounce`,
  `log_buffer_size`, `poll_interval`, `drift_interval`, and the `git` and `proxy` blocks. A reload that changed
  one of them is logged as `RELOAD`, naming them;
- a configuration that can't be read, or whose binding has another name, changes nothing and is logged
  (`FAILED`, trigger `reload`).

```shell
systemctl reload norca-workbook-watch      # with ExecReload=/bin/kill -HUP $MAINPID
kill -HUP "$(pidof norca-deployer)"
```

## The watcher's own job

A watcher that runs as a Norca job may find its own job in the workbook. It **never applies, heals or prunes its
own job**: a stack whose plan changes it (an update, a delete, an install of a release that holds it, or a
release of its namespace that is removed) is **held** for a `workbook apply` by a person, and the stacks after it
are held too. A drift of the job is reported, never healed. Otherwise a bad commit could stop the only thing
able to repair it.

The job is the `self` block, else the job of the task environment (`NORCA_JOB_ID`, `NORCA_NAMESPACE`) when
the watcher runs as a Norca job.

## The API

| Endpoint | What it does |
| --- | --- |
| `POST /v1/workbook/webhook` | A push (the HMAC providers of the GitOps daemon); `/v1/gitops/webhook` works too |
| `GET /healthz` | Liveness, for a service check or a systemd watchdog; no token |
| `GET /v1/workbook/status` | The state and the binding status: commits, the outcome of each stack, held stacks and why, drift |
| `GET /v1/workbook/runs?tail=N` | The outcomes of the last runs |
| `GET /v1/workbook/logs?tail=N` | The log of the last runs |
| `GET /v1/workbook/drift` | The drifted releases of the last drift check |
| `GET /v1/workbook/graph?format=text\|dot\|mermaid\|json` | The order of the stacks and the dependencies of their releases in the workbook of the last run (its commit in the header `X-Norca-Workbook-Commit`), as `workbook graph` shows them |
| `POST /v1/workbook/sync` | A run now, as a push would (also of a `Degraded` watcher, not of a paused one) |
| `POST /v1/workbook/pause?reason=...`, `POST /v1/workbook/resume` | Stop and start the applies; the watcher keeps watching and reporting |
| `GET /metrics` | The Prometheus [metrics](/docs/gitops/daemon#metrics) of the GitOps daemon |

All but the webhook and `/healthz` need the token of `api_token_env` (`Authorization: Bearer ...`); without a
token they answer on the loopback interface only, to programs on the same machine (not to web pages).

The state in `GET /v1/workbook/status`:

| State | Meaning |
| --- | --- |
| `idle` | Watching; no run under way |
| `running` | A run is under way |
| `paused` | `workbook pause`: no applies |
| `degraded` | `max_failures` runs of the head failed |
| `frozen` | The commit has a `freeze` file |
| `waiting` | Waiting for the change window |
| `awaiting-approval` | The deployments of the last apply wait for an operator's [approval](/docs/gitops/status-and-lifecycle#awaiting-approval); the status names the releases that wait |

```shell
curl -s -H "Authorization: Bearer $NORCA_WORKBOOK_API_TOKEN" http://127.0.0.1:9096/v1/workbook/status
curl -s -H "Authorization: Bearer $NORCA_WORKBOOK_API_TOKEN" "http://127.0.0.1:9096/v1/workbook/graph?format=mermaid"
```

The commands that talk to it:

| Command | What it does |
| --- | --- |
| `workbook status --addr :9096` | The state of the running watcher (`--format json`: the answer of `/v1/workbook/status`) |
| `workbook sync [--addr :9096]` | A run now |
| `workbook pause [--addr A] [--reason R]`, `workbook resume [--addr A]` | Through the running watcher; without `--addr`, in the binding status in the cluster (`--config` names the startup configuration), for a watcher that is down |

## Keeping it running

`workbook watch` is a foreground process; keeping it running is the operator's part, with the tool of the place it
runs in: a systemd unit, a Windows service wrapper, a container, or a Norca job. **The deployer installs no
services.** What the watcher gives a supervisor:

- it stops gracefully on `SIGINT` and `SIGTERM` and exits non-zero when it fails to start;
- `GET /healthz` answers without a token, for a health check or a watchdog;
- it keeps **no state on disk**: the binding status is in the cluster, so a restarted or moved watcher goes on
  from it without applying an unchanged commit again; `placement.json` (the remembered probes) is a cache in
  the user's cache directory;
- it needs the master key (`--secret-key-file`) only when the startup configuration holds `!enc:` values.

```ini
# /etc/systemd/system/norca-workbook-watch.service, an example
[Unit]
Description=Norca platform workbook watcher
After=network-online.target
Wants=network-online.target

[Service]
User=norca-workbook
WorkingDirectory=/etc/norca-workbook
EnvironmentFile=/etc/norca-workbook/env              # NORCA_TOKEN, NORCA_WORKBOOK_API_TOKEN
ExecStart=/usr/local/bin/norca-deployer workbook watch --config /etc/norca-workbook/norca-workbook.hcl
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

A watcher **outside** the cluster it manages is the **break-glass path**: it still runs when Norca is down.

## As a Norca job

The watcher can run as a service job of the cluster it manages: scheduled, restarted and updated by Norca, and
visible in its service catalog with the health check. The [example](/docs/gitops/examples#the-watcher-as-a-norca-job)
has the job, its startup configuration and its ACL policy.

```mermaid
flowchart LR
    subgraph Cluster["Norca cluster"]
        Job["Job norca-platform<br/>namespace platform"]
        Var["Variable nomad/jobs/norca-platform<br/>config, git_token, webhook_secret, api_token"]
        Pol["ACL policy workbook-watch<br/>bound with job_acl"]
        Srv["Servers: releases of the workbook"]
    end
    Git["Git host"]
    Var -- "templates" --> Job
    Pol -- "workload identity: NORCA_TOKEN" --> Job
    Job -- "poll, webhook" --> Git
    Job -- "plan, apply" --> Srv
```

- **Workload identity**: `identity { env = true }` gives the task its token (`NORCA_TOKEN`); the ACL policy is
  bound to the job with `job_acl`, so no long-lived management token exists. Give it what the kinds of
  `auto_apply` need in the namespaces it writes: object `write` on `rigger.norca.io/*` and the rights of the
  resources; a `plan-only` watcher needs only read. See [workload identity](/docs/concepts/workload-identity).
- **Secrets** (the startup configuration, the Git token, the webhook secret, the token of the API) come from a
  Variable of the job through templates, never from the job file.
- **One instance.** Two would both apply; high availability with a leader is the operator form, which is not
  available yet.
- **Failure domain.** A watcher in Norca cannot repair Norca. Keep a watcher outside the cluster as the
  break-glass path. Both may run at once only if one of them is `plan-only`.

## Not yet

High availability (the operator form).
