---
title: "Command: rigger stack"
linkTitle: "rigger stack"
description: "The rigger stack command syncs, validates, plans, applies, shows, destroys and publishes a stack: the modules of a region with their values."
---

The `rigger stack` command works on a **stack**: a directory with a `stack.hcl` that names modules
with their values. Rigger installs each module as a release, in the region of the stack, and keeps
their versions in the lock file `rigger.lock.hcl`. See [the stack language](/docs/rigger/stack-language).

## Usage

```plaintext
norca rigger stack sync [dir] [--upgrade]
norca rigger stack validate [dir] [-f values] [--var name=value]
norca rigger stack plan [dir] [-f values] [--var name=value] [--prune] [--adopt] [--json]
norca rigger stack apply [dir] [-f values] [--var name=value] [--prune] [--adopt] [--json]
norca rigger stack status [dir] [--json]
norca rigger stack destroy [dir]
norca rigger stack publish [dir] [-f values] [--var name=value] [--key name.key]
```

| Command | What it does |
| --- | --- |
| `stack sync` | Resolves the versions of the modules of the stack, fetches and verifies them, and writes `rigger.lock.hcl`. |
| `stack validate` | Evaluates the stack without a cluster, with each file of `values/` when none is given. |
| `stack plan` | Shows what an apply would change. **The exit code is 2 when there are changes, 1 when the servers would refuse a change**, 0 when there are none. |
| `stack apply` | Plans and applies, release after release. |
| `stack status` | Shows the releases of the stack, their revision and their drift. |
| `stack destroy` | Uninstalls the releases of the stack. |
| `stack publish` | Validates a stack with `metadata.hcl` and its lock file (with the values of `-f` and `--var`, or each of its value files), then the commit of HEAD as a registry validates it: with the committed value files only, `examples/*.vars.hcl` of a published stack. Signs it, commits the signature and tags the version in its git repository with the `git` program. The tag is not pushed. A stack with a variable without a default needs a value file under `examples/` that gives it: `-f` and `--var` are not published. |

**What a plan shows.** For each release its action (`install`, `upgrade`, `unchanged`, `remove`), and for
an install or an upgrade the servers' dry run of it: each resource that would be created, updated or
deleted, with `in <namespace>` when it is not in the namespace of the release. A change the servers
would refuse carries a `refused:` line with their reason (a job with policies the token does not hold,
a resource they reject), so a bad resource is found before any release of the stack is applied. A job
that changes shows the fields that change (`group web: Count: "1" -> "3"`); the values of its `Env` and
`Template` are not shown. What the servers say of a release comes as `warning:` lines: a new release
whose namespace does not exist yet (the stack creates it, or a stack applied before it does) is shown as
created, without checks, with such a warning.

```plaintext
stack platform, region eu
  ~ db     data  upgrade (drifted)  postgres 1.4.0
      drifted job db: modified
  ~ web    shop  upgrade            web 2.1.0
      job web: update (taken over from release shop/old-web, with --adopt)
        group web: Count: "1" -> "3"
  secret admin  data  create
```

- **A drifted release is an upgrade**: a release whose digest did not change but whose resources
  drifted is shown as `upgrade (drifted)` with what drifted, and the apply writes it again.
- **A resource another release owns** (a release renamed in the stack keeps the ID of its job) is
  shown as `taken over from release <namespace>/<name>, with --adopt`.
- **A release taken over** shows `(takes over: <what>; with --adopt)` after its action: `the stack
  <namespace>/<name>` or `the package manager pack` for a release that is another's, and, in a
  [federation run](/docs/api/rigger-stacks#a-federation-run), `resources no release owns: <kind>/<namespace>/<name>, ...`
  for resources of the region that no release owns.
- **What a federation run holds** shows as `holds <kind>/<namespace>/<name>: <reason>` under the release
  (the resources its current revision keeps held), and on a change as `(held: <reason>)`, for example
  `namespace team: delete (held: namespace)`. An apply prints `(held: keeps resources whose removal or
  change stops work)` after the outcome of such a release.
- **A release to remove** is a change only with `--prune`; without it the line says `(with --prune)`.
- **Secrets** are shown with their namespace and what the apply does with them (`create`, `keep`,
  `overwrite`); a secret with `overwrite` whose items are those of the store is kept, not written again.

**Exit codes of a plan:** 0 when nothing would change, 2 when something would, and 1 when the servers
would refuse a change (a `refused:` line) or on an error. **A plan the servers would refuse is applied
by no one**: `stack apply` applies nothing of it, and with `--server` the servers answer the apply with
409 and start no operation. A change the token may not read or write is no refusal: it shows
`not checked: the token may not write <type>` (or `read`), and the plan exits with 2 (see
[permissions](/docs/rigger/permissions)).

With `--server`, the warnings of the servers on each release (of its plan and of its apply) are kept in
the operation: `stack apply --server` writes them as a local apply does, and its `--json` document
carries them.

Every command but `sync` and `publish` takes, instead of a directory, a **published stack**:
`<namespace>/<name>` of the global registry or a git address, with `--version`. Nothing records the
version a run took: **`--version` is the pin**, and an exact version (`"1.2.3"`) runs that version each
time. A version of the global registry is taken only listed and signed by a key of its namespace; a
version of a git repository that no key signed is taken with a warning.

An argument is a directory when it is there or starts with `./`, `../` or `/`; else one that reads as a
source is a published stack (`./acme/data-platform` is the directory, `acme/data-platform` the stack).

**Ctrl-C** stops an apply or a destroy of the program before its next release: the release being written
finishes (up to its timeout and one more minute). A second Ctrl-C ends the program.

With `--server` (or `RIGGER_SERVER=1`), `plan`, `apply`, `status` and `destroy` go to the servers of the
cluster, which fetch and evaluate. An apply or a destroy runs there as an operation whose log the
command follows. **Ctrl-C cancels the operation before its next release; a second Ctrl-C leaves it
running.** See [`rigger operation`](/docs/commands/rigger/operation) and
[the stacks API](/docs/api/rigger-stacks#from-the-command-line).

## Stack Options

- `-f`, `--values`: A file of values of the stack (`values/dev.vars.hcl`). May be given more than once.

- `--var`: A value of the stack, `name=value`. May be given more than once. The value of a string,
  number or bool variable is the text as it is; the value of a list or an object is HCL:
  `'tags=["a", "b"]'`. An environment variable `RIGGER_VAR_<name>` gives a value the same way; a
  `--var` wins over it.

- `--json`: `plan` and `status`: write the plan or the status as JSON. Each release of a plan has its
  `warnings`, `drift`, `takes_over`, `held`, `holding` and `changes` (with the `namespace` and the `owner`
  of a resource, the `error` of a refusal, the `not_checked` of a change not checked, and `unowned`,
  `held` and `held_reason` of a federation run), and each
  secret its `namespace`. `apply`: write one document after the apply, `{"plan", "outcomes"}`, with
  `--server` `{"operation", "plan", "outcomes"}`; a plan the servers would refuse is written with no
  outcomes.

- `--prune`: `apply`: uninstall the releases the stack owns and no longer has. `plan`: count such a
  release as a change.

- `--adopt`: `apply`: take over releases that another manager applied or another stack owns, and the
  resources of a release that another release owns (in a federation run also the resources no release
  owns), each only where the plan showed it: a release marked `takes over: ...`, a resource marked
  `taken over from release ...`. Without it such an apply is
  refused and nothing is applied.

- `--upgrade`: `sync`: take the newest version that meets each constraint, not the locked one.

- `--version`: A published stack: the version constraint (`"~> 1.2"`). Without it the newest version
  is taken. It is the pin of the run: an exact version runs that version each time.

- `--key`: `publish`: the private key the version is signed with. Its password is read from
  `RIGGER_KEY_PASSWORD`.

- `--server`: Send the command to the servers of the cluster, which evaluate it. Defaults to
  `RIGGER_SERVER`.

- `--namespace`: With `--server`, or for a published stack: the namespace of the stack. Defaults to
  `NORCA_NAMESPACE`.

- `--region`: The region to talk to. Defaults to the region of the stack.

## Examples

```shell
$ norca rigger stack sync my-stack
$ norca rigger stack plan my-stack -f values/dev.vars.hcl
$ norca rigger stack apply my-stack -f values/dev.vars.hcl
$ norca rigger stack status my-stack
```

A published stack of the global registry:

```shell
$ norca rigger stack plan acme/data-platform --version "~> 1.2" -f my.vars.hcl
```

An apply that the servers run:

```shell
$ norca rigger stack apply ./shop --server --var replicas=3
```
