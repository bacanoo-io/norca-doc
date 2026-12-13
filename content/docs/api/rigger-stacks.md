---
title: "Rigger Stacks HTTP API"
linkTitle: "Rigger Stacks"
description: "The servers plan, apply and destroy stacks of Rigger: an apply or a destroy runs on the leader as an operation, with its full log on the system bus."
---

The servers can run a **stack** of Rigger, the package manager, themselves: a published stack (of the
global registry or a git repository) or a local stack sent as files. A plan and the status of a stack
answer at once; **an apply and a destroy run on the leader as an operation**, an object of the kind
`rigger.norca.io/Operation` in the namespace of the stack, and answer with it at once. The Go client is
`client.Rigger()` in `github.com/bacanoo-io/norca/norca/api`.

Every request is in the namespace of the stack (the `namespace` query parameter or
`X-Nomad-Namespace`); a stack of another namespace is refused. **A stack runs on the servers of its
region**: a stack of another region is refused (400), and a stack without a region is of `global`
(except in a [federation run](#a-federation-run), whose stack is of the servers' region). The
releases are applied through the [release API](/docs/api/releases) with the caller's token.

**The servers evaluate the stack in a process of their own**, one per plan, status, apply or destroy,
bounded by the [`rigger` block](/docs/configuration/rigger#the-process-of-the-evaluations). An evaluation
past its memory or its time fails that call or operation with `the evaluation process ended: ...`, not the
server; [`GET /v1/rigger/info`](/docs/api/rigger-info) reports the limits.

## The request

| Field | Meaning |
| --- | --- |
| `Source`, `Version` | A published stack: `<namespace>/<name>` of the global registry, or a git address; `Version` is a version constraint. A stack of the global registry needs a [sync](/docs/api/rigger-registries#sync-a-registry) of the registry `global`. |
| `Files` | A local stack sent as files instead (base64 in JSON): the archive the `rigger` program makes of a stack directory (`Stack.Archive` of the Go library). |
| `Values`, `ValuesJSON` | The values of the variables: a values file (HCL), or the same as one JSON object, a member per variable, as a form sends them (`"ValuesJSON": {"count": 2}`). Both give the same values, so the same release. One of them at most. |
| `Prune` | An apply uninstalls the releases the stack no longer has: those it owns whose block is gone. A release that is written with `enabled = false` is still of the stack: if it was installed before, it **stays installed** and is not pruned. The plan shows it once, as `disabled` with the revision that stays, and warns when the stack has another version of its module than the one installed. |
| `Adopt` | An apply takes over the releases that its plan shows as taken over: those another manager applied or another stack owns, and the resources another release owns (the `owner` of a change). A release that became another's after the plan is refused (409), not taken over. |
| `Origin` | Where a stack sent as files came from; only with `Files`. See [the origin](#the-origin-of-a-stack-sent-as-files). |
| `Federation` | A [federation run](#a-federation-run): the configuration package of the federation, applied in the region of the servers. |
| `PruneGuarded` | A federation run makes the deletions and changes that stop work, which it holds otherwise. Only with `Federation` (else `400`: `PruneGuarded is only for a federation run`). |
| `FederationObject` | The package object the federation run applies, `<epoch>.<version>-<digest>`; the operation records it. Only with `Federation`, and only a valid object name (else `400`). |

The token needs object `read` on `rigger.norca.io/Release` in the namespace for `plan` and `status`, and
object `write` for `apply` and `destroy`. A plan writes nothing and reads with the caller's token what it
compares (`read-job` for jobs, `read` on the paths of Variables, `read-secret` for the stack's secrets and
its generated values at `rigger/stacks/<stack>/generated`, and in the namespace of a part that names its
own); see the
[plan of a release](/docs/api/releases#plan-release). For a published stack, and
for a stack sent as files that takes anything from a registry or a bundle, it also needs:

- object `read` on `rigger.norca.io/Registry`;
- **read on the Variable of `authSecret`** of each private registry the stack uses, also when the
  content comes from the cache of the servers or from a bundle.

| Method | Path | Answers |
| --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/stack/plan` | the plan: the action of each release (`install`, `upgrade`, `unchanged`, `remove`) with its `drift`, `warnings`, `takes_over`, `held`, `holding` and `changes` (each with its `namespace`, its `owner` when another release owns it, the `error` of a change the servers would refuse, `not_checked` of one not checked for a right of the token, and of a federation run `unowned`, `held` and `held_reason`), the values an apply generates, the secrets with their `namespace` |
| `PUT`, `POST` | `/v1/rigger/stack/status` | the releases the stack owns, their current revision and their drift |
| `PUT`, `POST` | `/v1/rigger/stack/apply` | the operation of the apply, started |
| `PUT`, `POST` | `/v1/rigger/stack/destroy` | the operation of the uninstall of the releases of the stack, started |

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" "https://localhost:4646/v1/rigger/stack/apply?namespace=shop" \
    -d '{"Source": "acme/shop", "Version": "~> 1.2", "Values": "replicas = 3\n"}'
```

## The origin of a stack sent as files

Whoever sends a stack as files may say where the files came from. A GitOps controller, such as the
one of the [deployer](/docs/gitops/stack-bindings), fetches a stack directory from a repository and knows
the commit it applies; the servers can't know it.

```json
{
  "Files": "...",
  "Origin": {
    "repository": "https://git.example.com/acme/platform-env.git",
    "ref": "main",
    "commit": "fedcba9876543210fedcba9876543210fedcba98",
    "signer": "ops@example.com"
  }
}
```

| Field | Meaning |
| --- | --- |
| `repository` | The address of the repository, **without credentials**. At most 2048 bytes. |
| `ref` | The branch or the tag. At most 255 bytes. |
| `commit` | The commit: 7 to 64 hexadecimal digits. |
| `signer` | Who signed the commit or the tag, when the sender verified a signature. At most 255 bytes. |

- **The operation records the origin** (`spec.origin` of the `rigger.norca.io/Operation` object of an
  apply or a destroy).
- **The releases of the stack's own modules record the commit** (`spec.pack.commit`): the modules
  of `./modules/...` came with the files of the stack. A module of a git source or of the global
  registry records the commit it was fetched at.
- **The commit is no part of the digest of a release.** The same stack at a later commit changes
  nothing: the plan shows its releases as unchanged, and a release keeps the commit that last
  changed it.
- **The servers verify nothing of it.** It is what the sender says, like the files themselves.

An origin is taken with a plan, a status, an apply and a destroy. These are refused (400):

- an origin with a published stack (`Source`), which has its own source;
- a commit that is not 7 to 64 hexadecimal digits;
- a field that is too long or has a control character, and a space in the repository or the ref;
- a repository with credentials in its address (a password, or any user part of an http or https
  address): the operation is read by everyone who may read operations.

## Where the servers fetch from

**The servers fetch only from registered sources.** This holds for each module and part of a stack, also
for a status and a destroy, which load the stack:

| Source | What the servers read |
| --- | --- |
| `<namespace>/<name>` | The global registry at its last good sync. |
| A git repository, also `<registry>/<name>` | A registry of the type `git` with that source, at the commit of its last good sync. Its `trustedKeys` hold beside the `trust` of the stack; a repository registered twice is under the keys of both. |
| `./modules/...` of a stack sent as files | The files sent. |
| A [bundle](#bundles-for-a-cluster-without-a-network) | Only the repository, commit and digest the lock file of the stack records. |

Anything else is refused (400), and the error says how to register it. The servers read no `oci://` and
no `dir://` source: the `rigger` program does, on the machine it runs on.

**Hidden paths are no content.** A file or a directory whose name starts with a dot is outside the digest
of a module, so a module can't read it and it can't be the source of a module.

## What is checked before a plan

- **`required_version`** of the stack and of its parts, against the Norca version of the cluster.
- **`requires { module }`** of the modules of the stack: met by a release of the stack at a fitting
  version, or by one installed in the namespace. A requirement with `when` counts only when that
  variable turns it on.
- **The owner of each release.** A stack is the owner by its namespace and name. A plan shows a release
  it would take over (`takes_over`), and a resource another release owns (the `owner` of the change);
  an apply without `Adopt` is then refused (409) before it starts. With `Adopt` the apply takes over
  each only where the plan showed it.
- **A plan the servers would refuse is not applied.** An apply whose plan has a change the servers would
  refuse (the `error` of a change) is answered with 409 and starts no operation. A change not checked
  for a right of the token (`not_checked`) is no refusal.
- **The drift of each unchanged release.** A release that drifted is planned as an `upgrade`, with its
  `drift`, and the apply writes it again.

## A federation run

A request with `Federation` applies the configuration package of a
[federation](/docs/federation/applying): each region's configuration binding sends it to its own
servers. **A federation run is refused (400)**:

- on servers without the [`federation` block](/docs/federation/configuration):
  `this region is in no federation: a federation run needs the federation block in the configuration of the servers`;
- in another namespace than `norca-system`, and for another stack than `federation`;
- without `Files`: `a federation run is of a stack sent as files, not of the published stack "..."`. A
  region fetches nothing when it applies a package;
- for a stack that is not at the root of its files, and with a `FederationObject` whose digest is not the
  digest of the stack sent (`the stack sent, of the digest ..., is not the stack of the federation object
  "..."`);
- for a stack that names a region (`rigger.region`). **The stack is evaluated in the region of the
  servers**, which takes the place of the region check of a stack;
- when its plan, or the plan made again at the start of the apply, renders anything a
  [configuration package](/docs/federation/packages#what-a-package-may-hold) may not hold, with the
  `allowed_kinds` of the servers' block.

**Every release request of the run carries `Federation`**, the dry runs of its plan included
([the release API](/docs/api/releases#install-or-upgrade-release)), and the plan says what it means:

| Field of the plan | Meaning |
| --- | --- |
| `changes[].unowned` | The resource exists and no release and no tenant owns it: the apply takes it over only with `Adopt`. |
| `takes_over` | What an apply takes over, which needs `Adopt`: whose the release is, when it is another's, and `resources no release owns: <kind>/<namespace>/<name>, ...`. |
| `changes[].held`, `changes[].held_reason` | A deletion or change the run holds because it stops work: the reason is `node pool`, `namespace`, `deleting it stops work`, `lowers the bounds of the NodeGroup below its size`, `lowers the replicas of the NodeGroup below its size` or `switches the NodeGroup off`. A deletion not held yet is shown as held only to a token that may read the resource; one the release holds already is shown to every caller of the plan. |
| `held` | The resources the current revision of the release keeps held, `<kind>/<namespace>/<name>: <reason>` (`<kind>/<name>: <reason>` for a kind of the whole cluster). |
| `holding` | An upgrade planned only because the current revision holds resources: an apply without `PruneGuarded` skips it when it would change nothing but them, so it makes no new revision. |

- **Without `PruneGuarded` the run holds** the deletion of a node pool, of a namespace (with the quota it
  names) and of an object whose deletion stops work, and every change of a `NodeGroup` that shrinks it or
  switches it off: a `max` below its size or a `min` above it (in the spec or in a window of its
  `schedule`), `replicas` below its size, and `enabled = false`. The resource stays as it is, and the
  release keeps it in its status marked `held` ([release resources](/docs/api/releases#response-fields)).
- **The servers decide each deletion when they make it**, so the holds of an apply can differ from what
  the plan showed. A resource that was written while the run deleted it stays the release's, held with
  the reason `changed while the run deleted it`; no plan shows that hold, and the next run deletes the
  resource as it is then.
- With `Prune`, a release the stack no longer has is not uninstalled while it holds resources: it keeps
  only them. **A destroy with `Federation` holds in the same way**: the releases that hold something stay.
- **With `PruneGuarded`** the run makes these deletions and changes, and uninstalls such releases.
- The operation records `federation`, `pruneGuarded` and `federationObject` in its `spec`; the step of a
  release the run holds is marked `held` in its `plan`, and its outcome in `outcomes`, for an apply and
  for a destroy. **An outcome also has `holds`**, the resources the release holds after the operation,
  `<kind>/<namespace>/<name>: <reason>` as its current revision records them.
- **The pruning of the packages keeps the object** of the newest successful federation apply that names
  one, and the retention of operations keeps that apply at any age ([operations](#operations)).

## Read a version of a published stack

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/registry/:name/stack?name=<stack>&version=<constraint>` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

What a form needs of the newest version of a stack of a synced
[registry](/docs/api/rigger-registries) that meets the constraint. `name` is `<namespace>/<name>` in
the global registry and `<name>` in a registry repository. The version is fetched and verified as an
apply verifies it, its modules included, so the rules of the sources of the request hold also for
modules of other registries.

| Field | Meaning |
| --- | --- |
| `Source` | The address to apply it by: the `Source` of a [request](#the-request), with `Version`. `<namespace>/<name>` of the global registry, `<repository>//stacks/<name>` of a registry repository. |
| `Metadata` | The `stack` block of its `metadata.hcl`: name, version, description, license, category, keywords, requirements. |
| `Readme` | Its `README.md`. |
| `FormSchema` | The JSON Schema of the form of its `variables.hcl`, with the `x-ui-*` hints the web UI reads; the tabs come from the `ui` block of its `metadata.hcl`, as for a module. |
| `Versions` | The versions of the stack at the last sync, the newest first. |
| `Meets`, `Unmet` | Whether the cluster meets the requirements of the version, and what it lacks. |
| `Warnings` | The advisories of the version. |

## Operations

An operation is planned before it starts, so an invalid stack is an error of the call. Then the leader
runs it and records it:

| Status field | Meaning |
| --- | --- |
| `phase` | `Running`, then `Succeeded`, `Failed`, `Cancelled` or `Interrupted`. |
| `plan`, `outcomes` | The action of each release, and what was done to it (the revision, or skipped), each with the `warnings` of the servers on its plan and its apply. |
| `error` | The error of a failed operation. |
| `startedAt`, `finishedAt` | The times. |
| `logSubject`, `logStored`, `logDropped` | Where its log is on the bus, whether it was stored there, and how many records were not. |
| `cancelRequested` | A cancel was asked for. |

- **One operation of a stack at a time.** Another apply or destroy of the same stack is refused
  (409) and names the running one.
- **A cancel stops between two releases**: the release being applied finishes, the rest are skipped,
  the phase is `Cancelled`.
- **The token of the caller lives only in the memory of the leader**, never in the state of the
  cluster. When the leader changes, a running operation can't go on: the new leader marks it
  `Interrupted`. Apply the stack again; the releases already done come back unchanged.
- **The end is written until it is stored.** When that write fails, the leader tries again for up to a
  minute and the stack stays busy meanwhile; after that the operation is marked `Interrupted`.
- **The last 10 operations of a stack are kept**; the leader deletes older finished ones. It keeps the
  newest successful apply of the stack `federation` in `norca-system` that names a package object at any
  age: it [pins](#a-federation-run) the package the region last applied. **The log of
  an operation goes with it**, also of one deleted through the object API: the leader purges it within
  a minute, as it does the log of a start that failed at its plan.
- **The operations that have ended go with their namespace.** When the namespace of a stack is deleted
  (after its releases were uninstalled, for example by a destroy), its ended operations are deleted
  with it and their logs purged, each published as a `CustomObjectDeleted` event; a running operation
  keeps the namespace until it has ended.

Operations are written by the servers only; they are read (and deleted) with the
[Custom Objects HTTP API](/docs/api/objects): `/v1/objects/rigger.norca.io/Operation?namespace=shop`,
`/v1/object/rigger.norca.io/Operation/<name>?namespace=shop`.

### Cancel an operation

| Method | Path | ACL Required |
| --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/operation/:name/cancel` | object `write` on `rigger.norca.io/Release` in the namespace |

An operation that has ended can't be cancelled (409).

### Read the log of an operation

| Method | Path | ACL Required |
| --- | --- | --- |
| `GET` | `/v1/rigger/operation/:name/log` | object `read` on `rigger.norca.io/Operation` in the namespace |

**The full log of an operation is in a stream of the [system bus](/docs/configuration/bus)**, a
subject per operation, every record of Rigger at every level: what it fetched, verified, evaluated
and applied, as a tree of operations. It is followed while the operation runs and read in full
afterwards; it is kept within `bus.rigger_logs_max_bytes` and `bus.rigger_logs_max_age`. A server
without the bus keeps the log only in its own log. **Only the servers write these subjects, and they
are read through this endpoint only**: a [bus rule](/docs/other-specifications/acl-policy#bus-rules)
reaches neither side of `norca.rigger.oplog.>`, so no token writes into the log of an operation or
reads it past the right to read operations.

| Parameter | Meaning |
| --- | --- |
| `after` | The sequence of the last record read; the records after it. |
| `limit` | At most this many records (default 500, at most 1000). |
| `wait` | How long to wait for the first record (`10s`, at most `30s`). |

```json
{
  "Lines": [
    {"Seq": 41, "Line": {"time": "2026-11-22T12:00:01Z", "level": "INFO", "msg": "started", "op": "release.apply", "release": "db"}}
  ],
  "Phase": "Running",
  "Finished": false
}
```

To follow a running operation, read again with `after` set to the last `Seq` and a `wait`, until
`Finished` is true: the operation has ended and the page holds the rest of its log. **A full page
(`limit` records) is never `Finished`**, and neither is the page during which the operation ended when
it has records; read on. A wait ends with the first records, or within a second of the end of the
operation. Durations and times in the records are text (`"1.8ms"`).

**When the log can't be read** (a server without the bus), the answer is still 200: it has no lines,
the reason in `LogUnavailable`, and the phase, which a wait follows. `Finished` is then true once the
operation has ended.

## Bundles for a cluster without a network

A cluster that can't reach the git repositories of its modules installs them from a **bundle**: the
archive `rigger bundle create` makes of the modules of a stack, as its lock file pins them. **A bundle
imported into the cluster is kept in an object store of the [system bus](/docs/configuration/bus)**,
replicated between the servers, within `bus.rigger_bundles_max_bytes`:

- **The server checks a bundle when it is imported**: each module and each stack of a part must have
  the digest its manifest names. A bundle is at most 64 MiB, has at most 1000 modules, and unpacks to
  at most 512 MiB, counted with a tree for each module.
- **The leader unpacks the bundles its cache lacks before it plans or applies anything**, so a bundle
  outlives a change of leader.
- **A bundle serves only what the lock file of the stack pins**: the repository, commit and digest. A
  synced registry that offers the version comes first. The stack must be synced (`rigger stack sync`)
  before its bundle is made.
- **A bundle needs no registered source**, but its use needs object `read` on
  `rigger.norca.io/Registry`, and read on the Variable when its repository is that of a private
  registry.
- **A module of the global registry installs from a bundle without the index.** The keys of its
  namespace come with the index, so then the digest of the lock file and the `trust` of the stack are
  what is checked.
- **A release with content that only a bundle vouches for is admitted as a client's**
  (`serverRendered` is false).

| Method | Path | Answers | ACL Required |
| --- | --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/bundle` | the bundle, kept (the body is the archive) | object `write` on `rigger.norca.io/Registry` |
| `GET` | `/v1/rigger/bundles` | the bundles: name, stack, modules, size, time of the import | object `read` on `rigger.norca.io/Registry` |
| `DELETE` | `/v1/rigger/bundle/:name` | | object `write` on `rigger.norca.io/Registry` |

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" --data-binary @shop.riggerbundle https://localhost:4646/v1/rigger/bundle
{"Name": "bundle-87267ca88bfae93bc3fc1a665c12e614", "Stack": "shop", "Modules": ["git.example.com/acme/modules//modules/web 1.0.0"], "Size": 544, "Imported": "2026-11-22T14:04:19Z"}
```

The same bundle imported again keeps its name. A deleted bundle stays in the caches of the servers it
was unpacked into until they are cleared.

## From the command line

The `rigger` program and `norca rigger` evaluate a stack on the machine they run on, unless they are
given **`-server`** (or `RIGGER_SERVER=1`): then `stack plan`, `apply`, `status` and `destroy`,
`install` and `bundle import` go to the servers of `NORCA_ADDR`, which fetch and evaluate. The other
commands work locally: `RIGGER_SERVER` doesn't apply to them, and a `-server` given to them is an
error.

- A stack in a directory is sent as files, in its own namespace and region; a published stack names
  its namespace with `-namespace`. The values of `-f` and `-var` are sent as a values file.
- **An apply or a destroy follows the log of its operation** as it comes, then writes what it did.
  Where the log can't be read it says so and follows the phase. A read that fails (an election of the
  leader, a 5xx of a proxy) is tried again for up to 2 minutes; then the command ends with
  `lost the operation <name>` and the command that follows it again.
- **`stack apply --json`** writes one document after the operation: `{"operation", "plan",
  "outcomes"}`, with the warnings of each release; without `--json` the warnings go to standard error. A destroy writes `remove <namespace>/<name>: done` for each release.
- **A plan the servers would refuse exits with 1**, as a plan of the program does.
- **Ctrl-C cancels the operation** before its next release and waits for its end; **a second Ctrl-C
  leaves it running**. `rigger operation follow <name>`, `cancel` and `status` reach it again.

```shell-session
$ rigger bundle import shop.riggerbundle -server
$ rigger stack apply ./shop -server -var replicas=3
operation shop-20261122-140938-a847 of the stack shop in default
  install default/db
  install default/web
...
install default/db: done (revision 1)
install default/web: done (revision 1)
```
