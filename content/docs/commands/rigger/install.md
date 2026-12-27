---
title: "Command: rigger install"
linkTitle: "rigger install"
description: "The rigger install command installs or upgrades one release of a module: of a directory, or by its name in a registry of the cluster."
---

The `rigger install` command installs one [release](/docs/rigger/releases) of a module, or
upgrades it when it exists, and waits until the release is ready. **`norca rigger` only:** the servers
of the cluster evaluate the module and apply the release; the `rigger` program prints the
`norca rigger install` command to run instead.

(Norca) **A job with an [approval gate](/docs/job-specification/gate) ends the wait:** when the
deployment of a job of the release waits for approval, the install is done, the release is
`deployed` with the `Ready` condition `Unknown` / `AwaitingApproval`, and the command prints
`approval gate: waits for approval: deployment <id> of job <namespace>/<job> waits for approval
(norca deployment run <id>)`. An operator approves it with `norca deployment run` or rejects it with
`norca deployment fail`; see [jobs with an approval gate](/docs/rigger/releases#jobs-with-an-approval-gate).

## Usage

```plaintext
norca rigger install <dir> --name <release> [--namespace ns] [-f values] [--var name=value]
norca rigger install <namespace>/<name> --name <release> [--version constraint] [--namespace ns] [-f values] [--var name=value]
norca rigger install <module> --registry <registry> --name <release> [--version constraint] ...
```

**The first argument is a directory or a module of a registry.** A path that exists, or one that starts
with `./`, `../` or `/`, or is absolute, is a directory; without an argument it is the current directory.
Anything else that reads as a source is a module, even when a directory of its first part is here:
`./norca/redis` is the directory, `norca/redis` the module.

- **A directory** is sent to the servers as the archive of the module, which holds only its local
  files. Its release records the source `local`.
- **`<namespace>/<name>`** is a module of the global registry, such as `norca/redis`, and
  **`<name> --registry <registry>`** one of another [registry of the cluster](/docs/commands/rigger/registry).
  The servers fetch it themselves, from the registry as they last synced it, at the newest version that
  meets `--version`. A registry must have been synced first (`norca rigger registry sync <name>`; the
  global registry is `global`), otherwise the servers refuse the install and say so.
- **A git or `oci://` address is refused**: the servers fetch no such address for an install. Use the
  module in a [stack](/docs/commands/rigger/stack), which goes to the servers with every source it uses,
  or register its repository as a registry.

Rigger has no built-in modules: `builtin/<name>` is refused (`redis` is `norca/redis` of the global
registry). A version of the global registry is taken only with the tree digest its index lists and
signed by a key of its namespace; its advisories are shown as warnings.

> [!IMPORTANT]
> **A module in a directory is never signed for the servers.** Local files cannot be signed: a module
> signed with `rigger key sign` and installed from its directory is refused in a namespace whose
> admission policy requires a signature (`the module <digest> is not signed`). A signed install comes
> from a registry the servers have synced.

## Install Options

- `--name`: The name of the release.

- `--namespace`: The namespace of the release. Defaults to `NORCA_NAMESPACE`, else `default`.

- `--region`: The region of the release. Defaults to the region of the cluster; when the cluster
  can't tell its region, the install fails and asks for `--region` (the region is part of the release,
  so it is never guessed).

- `--version`: A version constraint (`"~> 1.2"`) for a module of a registry. Defaults to the newest
  version. Not allowed with a directory.

- `--registry`: The registry of the cluster to install from; the argument is then the module as that
  registry lists it (`<name>`).

- `-f`, `--values`: A file of values (`*.vars.hcl`). May be given more than once.

- `--var`: A value, `name=value`. May be given more than once. The value of a string, number or bool
  variable is the text as it is; the value of a list or an object is HCL: `'tags=["a", "b"]'`. An
  environment variable `RIGGER_VAR_<name>` gives a value the same way; a `--var` wins over it. **A
  module the servers fetch** (of a registry) is not loaded by the program, so there a `--var` is typed
  as it is written and `RIGGER_VAR_<name>` gives no value.

- `--timeout`: How long to wait until the release is ready. Defaults to the timeout of the servers.

- `--adopt`: Take over a release that another manager applied or a stack owns, and the objects that
  exist and no release owns. Without it such an install is refused. See
  [taking over](/docs/rigger/lifecycle#taking-over-adopt).

- `--purge-secrets`: Delete the secrets and the secret engines of a namespace that is deleted with it,
  because the release no longer has it. Without it nothing is changed when there are any. They can't be
  restored.

## Examples

```shell
$ norca rigger install ./example/modules/test-app --name test-app --namespace apps -f test-app.hcl
$ norca rigger release status test-app --namespace apps
```

```shell
$ norca rigger install norca/nats --version "~> 2.0" --name nats --namespace apps
$ norca rigger install norca/redis --name cache --var memory=512
$ norca rigger install web --registry acme --name shop
```
