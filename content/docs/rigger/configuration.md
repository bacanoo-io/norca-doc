---
title: "Configuration and limits"
linkTitle: "Configuration and limits"
weight: 13
description: "How to configure Rigger: the rigger program and norca rigger (the cluster, flags, environment variables, credentials, key files, cache), the servers (the rigger block of the agent, the bus settings of operation logs and bundles), the /v1/rigger HTTP API, and the limits of modules, stacks, fetches, bundles and releases."
---

## The rigger program and norca rigger

**The `rigger` program has no configuration file.** It is set by flags and by the environment; the only
files it keeps are the credentials of `rigger login` and its cache.

### The cluster

The commands that talk to a cluster are `norca rigger` only, and use the settings of the `norca`
command: `NORCA_ADDR`, `NORCA_TOKEN`, `NORCA_REGION`, `NORCA_NAMESPACE` and the TLS settings
(`NORCA_CACERT`, ...). `search`, `show`, `module`, `fmt`, `key`, `index`, `login`, `cache`,
`stack sync`, `stack vendor`, `stack validate`, `stack render` and `stack publish` need no cluster, and
the `rigger` program has only these.

| Flag | Meaning |
| --- | --- |
| `--namespace` | The namespace of a release (default `NORCA_NAMESPACE`, else `default`, for every command that has the flag). A stack in a directory names its own. |
| `--region` | The region to talk to: the region of the cluster at the address, since every region is its own cluster and another region is refused. A stack is applied in the region of its `rigger` block. `install` without `--region` takes the region of the cluster, and fails when the cluster can't tell it. |
| `--log-level` | `debug`, `info`, `warn`, `error` (default `info`). |
| `--log-format` | `text` (a tree of operations) or `json`. The log goes to standard error. |

A flag is written `--name`; the one-dash form `-name` is read the same, and flags may come before or
after the arguments. An argument too many, or a flag the command does not use, is an error.
`rigger help <command>` (or `--help`) shows the flags and examples of a command, `rigger help
environment` the environment below.

### Environment

| Variable | Meaning |
| --- | --- |
| `RIGGER_VAR_<name>` | The value of the variable `<name>` of a module or stack: over the files of `-f`, under `--var`. A name that is no variable is a warning. Not read for a module the servers fetch. |
| `RIGGER_GLOBAL_REGISTRY` | The global registry: a git address or a directory (default `github.com/bacanoo-io/norca-global-registry`). |
| `RIGGER_CACHE_DIR` | The cache of fetched repositories, modules and registries (default `rigger` in the user's cache directory). |
| `RIGGER_CREDENTIALS_FILE` | The file of `rigger login` (default `rigger/credentials.json` in the user's configuration directory). |
| `RIGGER_GIT_HOST`, `RIGGER_GIT_USERNAME`, `RIGGER_GIT_PASSWORD` | Credentials of the git sources of one host, before those `rigger login` keeps for it. |
| `RIGGER_OCI_HOST`, `RIGGER_OCI_USERNAME`, `RIGGER_OCI_PASSWORD` | Credentials of the OCI sources of one host, likewise. |
| `RIGGER_KEY_PASSWORD` | The password of a private key, for `key generate`, `key sign`, `module publish` and `stack publish`; empty for a key without a password. |
| `SSH_AUTH_SOCK`, `SSH_KNOWN_HOSTS` | The ssh agent and known hosts for `ssh://` and `user@host:path` repositories (default `~/.ssh/known_hosts`). `~/.ssh/config` gives the host name and the port of a host alias (`Hostname`, `Port`), nothing else. |

**The environment comes first, then `rigger login`.** For the host that `RIGGER_GIT_HOST` or
`RIGGER_OCI_HOST` names, the credentials of the environment are taken; every other host takes those of
`rigger login`, else it is read anonymously. The deployer reads them in the same order.

### Files

| File | Written by | Holds |
| --- | --- | --- |
| `~/.config/rigger/credentials.json` (the user's configuration directory) | `rigger login`, `rigger logout` | Credentials per host, readable by the user only. A login or logout holds the lock file `credentials.json.lock` beside it, so two at once keep both changes. |
| `~/.cache/rigger/` (the user's cache directory) | every fetch, `rigger cache import` | Mirrors of repositories, trees of commits and OCI layers, the index of the global registry, imported bundles. Cleaned with [`rigger cache clean`](/docs/rigger/registries#the-cache). |
| `<name>.key`, `<name>.pub` | `rigger key generate` | A key pair; the private key encrypted with `RIGGER_KEY_PASSWORD`. |
| `.rigger-signatures/<key ID>.json` | `rigger key sign`, `module publish` | A signature of a module or stack. |
| `rigger.lock.hcl` | `rigger stack sync` | The lock file of a stack. |

### Shell completion

```shell
source <(rigger completion bash)                                # also zsh, fish, powershell
```

`norca rigger` has no completion.

## The servers

Rigger on the servers needs no setting to work; the leader of each region runs it. Two blocks bound
what it fetches, evaluates and keeps:

```hcl
server {
  enabled = true

  # What a server writes into its cache for one fetched commit of a git repository,
  # and the process it evaluates the modules and stacks of an operation in.
  rigger {
    fetch_tree_max_bytes  = "1GiB"
    fetch_file_max_bytes  = "128MiB"
    fetch_tree_max_files  = 100000
    evaluation_max_memory = "1GiB"
    evaluation_max_time   = "60s"
  }

  # The logs of stack operations and the bundles, on the system bus.
  bus {
    rigger_logs_max_bytes    = "256MiB"
    rigger_logs_max_age      = "720h"
    rigger_bundles_max_bytes = "1GiB"
  }
}
```

- The [`rigger` block](/docs/configuration/rigger) bounds one fetched commit of a registry, module or
  stack. A commit past a limit is not written; the sync or install fails with "the tree of the commit is
  past a limit of the fetcher". Each server has its own cache (`<data_dir>/server/rigger/cache`), so set
  it on every server; a change needs a restart.
- The same block bounds **the process of the evaluations**: a server evaluates the modules and stacks of an
  operation in a process of its own, with `evaluation_max_memory` of memory (on Linux) and
  `evaluation_max_time` per evaluation. An evaluation past either fails its operation, not the server. See
  [the process of the evaluations](/docs/rigger/architecture#the-process-of-the-evaluations).
- The [`bus` block](/docs/configuration/bus) keeps the full log of every stack operation
  (`rigger_logs_*`) and the imported bundles (`rigger_bundles_max_bytes`). A server without the bus
  keeps operation logs only in its own log.
- **The registries of the cluster** are objects (`rigger.norca.io/Registry`), not settings: see
  [registries of the cluster](/docs/rigger/registries#registries-of-the-cluster).

## The HTTP API

| Endpoint | Does | Reference |
| --- | --- | --- |
| `GET /v1/releases`, `GET /v1/release/:name` | List and read releases | [Releases](/docs/api/releases) |
| `PUT /v1/release/:name`, `POST /v1/release/:name/plan` | Apply or plan a release (the servers send the resources of each release here) | [Releases](/docs/api/releases) |
| `GET /v1/release/:name/history`, `/revision/:n`, `/drift` | Revisions, drift | [Releases](/docs/api/releases) |
| `POST /v1/release/:name/rollback`, `/test`; `DELETE /v1/release/:name` | Roll back, test, uninstall | [Releases](/docs/api/releases) |
| `PUT /v1/rigger/install` | The servers install one module | [Rigger Installs](/docs/api/rigger-install) |
| `GET /v1/rigger/registry/:name/module`, `/icon`, `/stack` | A version of a module or stack for a form | [Rigger Installs](/docs/api/rigger-install), [Rigger Stacks](/docs/api/rigger-stacks) |
| `PUT /v1/rigger/registry/:name/sync`, `GET .../search` | Sync and search a registry | [Rigger Registries](/docs/api/rigger-registries) |
| `PUT /v1/rigger/stack/plan`, `/status`, `/apply`, `/destroy` | The servers run a stack | [Rigger Stacks](/docs/api/rigger-stacks) |
| `POST /v1/rigger/stack/check` | Which of many stacks changed since their last apply | [Rigger Stacks](/docs/api/rigger-stacks#check-which-stacks-changed) |
| `PUT /v1/rigger/operation/:name/cancel`, `GET .../log` | An operation of a stack | [Rigger Stacks](/docs/api/rigger-stacks#operations) |
| `PUT /v1/rigger/bundle`, `GET /v1/rigger/bundles`, `DELETE /v1/rigger/bundle/:name` | Bundles of the cluster | [Rigger Stacks](/docs/api/rigger-stacks#bundles-for-a-cluster-without-a-network) |
| `GET /v1/rigger/info` | How the servers evaluate, and their limits | [Rigger Info](/docs/api/rigger-info) |
| `/v1/objects/rigger.norca.io/<Kind>` | Read releases, revisions, registries and operations as objects | [Custom Objects](/docs/api/objects) |

The Go client is `client.Releases()` and `client.Rigger()` of `github.com/bacanoo-io/norca/norca/api`.

## Limits

| What | Limit | Set by |
| --- | --- | --- |
| All files of a module | 16 MiB | the engine |
| A package of a stack | 16 MiB compressed, 64 MiB of files, 4096 files | the engine |
| Stacks in one check | 1000 | the servers |
| One file of a module or stack | 1 MiB | the engine |
| Resources of an evaluated module | 1000 | the engine |
| Resources of one release | 256 | the servers |
| Nesting of child modules | 8 | the engine |
| Modules of a module or stack (children counted each call) | 1000 | the engine |
| One evaluation | 30 seconds, looked at with each step | the engine |
| Steps of one evaluation | 1,000,000 | the engine; on the servers `rigger.evaluation_max_steps` |
| Memory of the process of the evaluations of an operation, a server | 1 GiB, on Linux | `rigger.evaluation_max_memory` |
| One evaluation in that process | 60 seconds, then the process is killed | `rigger.evaluation_max_time` |
| Stack of that process | an eighth of its memory, at least 8 MiB, at most 256 MiB | follows `rigger.evaluation_max_memory` |
| Tokens parsed in one load | one per 16 bytes of the module bound (1,048,576) | the engine |
| A number computed or written | at most 1000 digits | the engine |
| Signature files of a module | 64, each at most 64 KiB | the engine |
| The icon of a module | PNG, 64 by 64 pixels, 32 KiB | the engine |
| One fetched commit or OCI layer, the program | 4 GiB, 1 GiB a file, 1,000,000 files | the program |
| One fetched commit, a server | 1 GiB, 128 MiB a file, 100,000 files | [`rigger` block](/docs/configuration/rigger) |
| What one clone or fetch writes into a mirror | 4 GiB in the program, 1 GiB on a server | the program; `rigger.fetch_mirror_max_bytes` |
| A bundle unpacked by the program | 4 GiB | fixed |
| A bundle imported into the cluster | 64 MiB, 1000 modules, 512 MiB unpacked | the servers |
| The bundles of a cluster | `bus.rigger_bundles_max_bytes` (1 GiB) | the servers |
| The rendered content of a revision | about 224 KiB compressed | the servers |
| Revisions kept of a release | 10 by default, at most 100 (`max_history`) | the stack |
| Waiting for a release to be ready | 5 minutes by default, at most 2 hours | `timeout`, `--timeout` |
| One install by the servers | 10 minutes | the servers |
| Operations kept per stack | the last 10 | the servers |
| A search page | 50 by default, at most 500 | `--limit` |

**What the limits of an evaluation count:**

- **A step** is a call of a function, an item that a function returns or that a `for` expression or a
  splat iterates over; `setproduct`, `format`, `formatlist` and `indent` are counted for what they would
  make, before they make it. The time of the evaluation is looked at with each step, inside one
  expression too. An evaluation past its steps fails with "it took more than 1000000 steps, the limit of
  the engine".
- **A `for` expression is refused where a constant is read** ("Not a constant"): in the default of a
  variable, a file of values, `metadata.hcl` and a `show_if`. No limit of an evaluation would bound it
  there.
- **A number of more than 1000 digits** is an error where it is computed or given ("the number has more
  than 1000 digits").
- **A load parses at most one token per 16 bytes of the module bound**, so a small file can't hold a
  very long parse ("more than N tokens to parse").
- The steps do not bound the work inside one step over a large value, the length of strings, or the
  memory and the stack of the process. **On the servers the process of the evaluations bounds them**: an
  evaluation past its memory, its stack or `rigger.evaluation_max_time` ends that process and fails its
  operation; the server goes on. `rigger stack render` and `rigger module render` run on the machine of
  their user and have no such bound.
