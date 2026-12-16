---
title: "Command: rigger"
linkTitle: "rigger"
description: "norca rigger runs Rigger, the package manager of Norca: it installs modules and stacks as releases on the servers and manages registries and bundles. The rigger program writes, tests, signs and publishes them without a cluster."
---

The `rigger` command runs **Rigger**, the package manager of Norca. It installs modules (packages
written in typed HCL) and stacks (several modules with their values) as
[releases](/docs/rigger/releases). See [Rigger](/docs/rigger) for the concepts.

**Two programs, one purpose each:**

- **`norca rigger` operates.** It has every command, and only it runs the commands that read or change
  a cluster. They all go to the servers, which evaluate and apply; see [the cluster](#the-cluster).
- **The `rigger` program authors.** It writes, checks, tests, renders, signs and publishes modules and
  stacks, and changes no cluster. A command of a cluster given to it (`rigger stack apply`) asks the
  cluster nothing: it prints the `norca rigger` command to run instead and exits with 1:

```plaintext
rigger stack apply talks to a cluster; run: norca rigger stack apply ./shop --var replicas=3
```

## Usage

Usage: `norca rigger <command> [arguments] [flags]`

**A flag is written `--name`; the one-dash form `-name` is read the same**, and flags may come before or
after the arguments of a command. The short flags are `-f` (`--values`, a file of values) and `-o`
(`--output`). **An argument too many, or a flag the command does not use, is an error** (`--prune
does nothing for stack sync`), never ignored.

`norca rigger help` prints the commands, grouped by what they are for, under a header with the version.
The following commands are available; those marked **`norca rigger` only** talk to a cluster:

- [`rigger stack`](/docs/commands/rigger/stack) - Sync, vendor, validate, render and publish a stack;
  plan, apply, show and destroy it (`norca rigger` only)
- [`rigger install`](/docs/commands/rigger/install) - Install or upgrade one release of a module: of a directory, or by its name in a registry of the cluster (`norca rigger` only)
- [`rigger release`](/docs/commands/rigger/release) - List, show, roll back and uninstall releases, without a stack (`norca rigger` only)
- [`rigger operation`](/docs/commands/rigger/operation) - Follow, cancel and show an apply or a destroy the servers run (`norca rigger` only)
- [`rigger registry`](/docs/commands/rigger/registry) - List, sync and search the registries of the cluster (`norca rigger` only)
- [`rigger search`](/docs/commands/rigger/search) - List the modules and stacks of a registry, without a cluster
- [`rigger show`](/docs/commands/rigger/show) - Show one module or stack of a registry, without a cluster
- [`rigger module`](/docs/commands/rigger/module) - Validate, test, render and publish a module
- [`rigger fmt`](/docs/commands/rigger/fmt) - Format `.hcl` files
- [`rigger key`](/docs/commands/rigger/key) - Generate signing keys, sign and verify
- [`rigger bundle`](/docs/commands/rigger/bundle) - Carry the modules of a stack to a cluster without a network
  (`bundle import`: `norca rigger` only)
- [`rigger login`](/docs/commands/rigger/login) - Keep or forget the credentials of a host of git or OCI sources
- [`rigger index`](/docs/commands/rigger/registry-index) - Keep a registry of the shape of the global registry
- `rigger version` - Print the version and the build: commit, date, Go version and platform (`--json`;
  also `rigger --version`). Under norca the version is `(built into Norca <version>)`.
- `rigger help` - Print the commands; `rigger help <command>` prints the help of one command, with its
  flags and examples (also `rigger <command> --help` or `-h`, and the same under `norca rigger`).
- `rigger help environment` - Print the variables of the environment the commands read
- `rigger completion` - Write the shell completion script (the `rigger` program only; see below)
- `rigger cache clean` - Remove from the cache what is extracted again when it is needed; `--all`
  removes everything in it. See [the cache](/docs/rigger/registries#the-cache).
- `rigger cache import <file>` - Put the modules of a [bundle](/docs/commands/rigger/bundle) into the
  cache of the machine, all or none, each checked against the digest its manifest names. A stack that
  uses them then syncs, validates and renders from the cache, and `norca rigger` packs it from there.

The `rigger` program also has two generators, which `norca rigger` does not have:

- `rigger operator init` writes the project of an operator; see
  [scaffolding an operator](/docs/features/operator-framework/controllers#scaffolding-an-operator).
- `rigger generate examples [dir]` writes a local example project (default directory
  `rigger-examples`, `--owner` names the owner, `--force` overwrites): a registry repository of your
  own with two modules, a library module and a published stack; a stack of your own that installs
  from that registry by its path on disk, with values per environment, trust and a module of its
  own; an index of the shape of the global registry; and the Registry object that registers the
  registry in a cluster. Every file is commented, and the `README.md` of the project lists every
  command in its order, from `git init` and `rigger key generate` to `norca rigger stack apply`. The
  generator only writes files: it runs no git, signs nothing and needs no network or cluster.

## Flags

These flags may be given anywhere:

- `--log-format`: The format of the log on standard error: `text` (a tree of operations) or `json`.
  Defaults to `text`.

- `--log-level`: The lowest level logged: `debug`, `info`, `warn` or `error`. Defaults to `info`.

## Shell completion

The `rigger` program writes a completion script for bash, zsh, fish and PowerShell. It
completes the commands and the flags, and the values of `--kind` (`module`, `stack`), of `--registry`
of `search` (`global`), of `--category`, `--log-level` and `--log-format`, and the
`module|stack` word of `registry select` and `registry unselect`. `norca rigger` has no completion.

```shell
$ source <(rigger completion bash)                                # bash, this shell
$ rigger completion zsh > "${fpath[1]}/_rigger"                    # zsh
$ rigger completion fish > ~/.config/fish/completions/rigger.fish  # fish
PS> rigger completion powershell | Out-String | Invoke-Expression  # PowerShell
```

## The cluster

**The cluster is that of `NORCA_ADDR` and `NORCA_TOKEN`.** The commands that talk to a cluster take
`--region`, and those that work on releases take `--namespace`.

**Only the servers evaluate and apply.** Every command of a cluster sends its request to them:

- **A stack in a directory travels as a package.** `norca rigger` resolves the stack and every source it
  uses on the machine it runs on, with the credentials of that machine (git, OCI, registries, local
  files), packs the result and uploads it. The servers evaluate exactly that package, in their region.
  See [the package](/docs/api/rigger-stacks#the-package).
- **A published stack, or a module by name,** is fetched by the servers from the registries they have
  synced.
- **An apply or a destroy runs on the leader as an
  [operation](/docs/commands/rigger/operation)**, which the command follows. The CLI, the web UI and
  GitOps share one lock per stack and one log of operations.

There is no local apply, and no `--server` flag: the servers are the only place that changes the
cluster. A refusal of the servers is written as `file:line,col: summary`, with its detail, from the
[diagnostics](/docs/api/rigger-stacks#refusals-and-diagnostics) they answer.

## Sources

A stack names the source of each module:

- `<namespace>/<name>` that names no registry of the stack is a module of the global registry,
  `github.com/bacanoo-io/norca-global-registry`, or of `RIGGER_GLOBAL_REGISTRY` (a git address or a
  directory).
- Git repositories are read without the `git` program, so the credential helpers of git do not
  apply. An `ssh://` or `user@host:path` repository authenticates with the keys of the ssh agent and
  the known hosts of the user (`SSH_KNOWN_HOSTS`, else `~/.ssh/known_hosts`); `~/.ssh/config` gives
  only the host name and the port of a host alias. An https repository uses the credentials of its
  host, else it is read anonymously.
- Rigger has no built-in modules: `builtin/<name>` is refused.
- **A credential goes to its host only, over https**: **those of the environment below come first**,
  for the host they name, then those of [`rigger login`](/docs/commands/rigger/login).

## Environment

| Variable | Meaning |
| --- | --- |
| `NORCA_ADDR`, `NORCA_TOKEN` | The cluster and the ACL token. |
| `NORCA_NAMESPACE` | The default of `--namespace` of every command that has it. |
| `RIGGER_VAR_<name>` | The value of a variable, as `--var name=value` gives it; a `--var` wins over it. A name that is no variable is a warning. |
| `RIGGER_GIT_HOST`, `RIGGER_GIT_USERNAME`, `RIGGER_GIT_PASSWORD` | The credentials of the git sources of one host. |
| `RIGGER_OCI_HOST`, `RIGGER_OCI_USERNAME`, `RIGGER_OCI_PASSWORD` | The credentials of the OCI sources of one host. |
| `RIGGER_KEY_PASSWORD` | The password of a private signing key. |
| `RIGGER_GLOBAL_REGISTRY` | Another global registry: a git address or a directory. |
| `RIGGER_CREDENTIALS_FILE` | The file `rigger login` keeps credentials in, instead of `rigger/credentials.json` of the configuration directory of the user. |
| `RIGGER_CACHE_DIR` | The cache of fetched modules, instead of `rigger` in the cache directory of the user. |

A password in the environment without its `_HOST` is an error.

## Examples

```shell
$ norca rigger install ./my-module --name web
$ norca rigger install norca/redis --name cache
$ norca rigger release status web
$ norca rigger search redis
$ norca rigger show norca/redis
$ norca rigger registry sync global
$ norca rigger stack sync .
$ norca rigger stack plan . -f values/dev.vars.hcl
$ norca rigger stack apply . -f values/dev.vars.hcl
```
