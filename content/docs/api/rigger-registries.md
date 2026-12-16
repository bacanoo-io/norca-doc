---
title: "Rigger Registries HTTP API"
linkTitle: "Rigger Registries"
description: "Registries of Rigger, the package manager: objects of the kind rigger.norca.io/Registry, synced when someone asks for it, and searched at the commit of their last sync."
---

A registry of **Rigger**, the package manager of Norca, lists modules and stacks: the **global
registry** (`github.com/bacanoo-io/norca-global-registry`, or a mirror of it) or a **registry
repository** of your own (a git repository with `modules/<name>` and `stacks/<name>`, versions tagged
`<name>/v<version>`). The Go client is `client.Rigger()` in `github.com/bacanoo-io/norca/norca/api`; the
command line is `rigger registry`, also as `norca rigger registry`.

**A registry is synced only when someone asks for it.** Nothing syncs on a schedule. A sync fetches
the **index** of the registry: the entries of the global registry, or the modules, stacks and tags of a
registry repository. The source of a module version is fetched only when it is installed. Searches and
installs read the registry **at the commit of its last good sync**, and a version that is newer than
that commit is not offered until the next sync. A registry that was never synced offers nothing.

## The object

Registries are cluster-scoped objects of the built-in kind `rigger.norca.io/Registry`. They are read and
written with the [Custom Objects HTTP API](/docs/api/objects) (`/v1/objects/rigger.norca.io/Registry`,
`/v1/object/rigger.norca.io/Registry/<name>`). Their **status is written by the servers** at a sync; a
write of the status through the object API is refused.

```hcl
kind  = "rigger.norca.io/Registry"
name  = "acme"
spec {
  type    = "git"
  source  = "https://git.example.com/acme/rigger-modules"
  display = "catalog"

  authSecret {
    namespace = "default"
    path      = "registries/acme"
  }
}
```

| Field | Meaning |
| --- | --- |
| `type` | `global` (only the registry named `global`) or `git` (a registry repository). |
| `source` | The git address of the registry. `ssh://` and `user@host:path` are read over ssh, as that user unless the credentials name one, only with the credentials of `authSecret` (the servers use no ssh agent and no `~/.ssh/config`); `host/path` over https. **An address carries no credentials**: a user or a password in an https address (`https://user:token@host/path`, `user@host/path`) and a password in an ssh address are refused, when the registry is written and when it is fetched. The address is stored in the object, in lock files and in release records, and is shown in errors; credentials go into the Variable of `authSecret`. |
| `trustedKeys` | Public keys that the signatures of its versions are checked with at an install. |
| `authSecret` | The Variable with the credentials of a private source: `username` and `password` (or `token`) for https; `ssh_private_key` and `known_hosts` (and optionally `ssh_user`, `ssh_key_passphrase`) for ssh. **Whoever writes the registry, or uses what it serves, must be able to read the Variable**: a change of a registry that has an `authSecret`, and every sync, search, read and install from it. So nobody can send the credentials of others to a source of their choosing, or read with them. |
| `display` | How the web UI shows the registry: `catalog` (default) shows every module and stack; `selected` shows only those in `selected`. |
| `selected` | The modules and stacks shown with `display = "selected"`: `{ kind = "module" \| "stack", namespace, name }`. A module of the global registry has a namespace; one of a registry repository has none. |

**The selection only changes what the UI shows.** A module or stack that is not selected is still found
by a search and still installs from the command line and from stacks.

**The UI reads the status, so it changes only with a sync.** A sync resolves the selection against the
index and writes what it found into the status (`shown`, with the versions) and what the index lacks
(`missing`). A changed selection is shown after the next sync.

The servers create the registry **`global`** (type `global`, `display = "selected"`) when it is missing;
it is not synced until someone asks for it. Point its `source` at a mirror for a closed network.

### Status

| Field | Meaning |
| --- | --- |
| `phase` | `Ready` after a good sync, `Error` after a failed one; empty for a registry never synced. |
| `message` | The error of a failed sync. |
| `lastSyncedAt`, `lastGoodSyncAt` | The last sync and the last good one. |
| `source`, `commit` | The source and commit of the last good sync: what searches and installs read. **A failed sync keeps them.** |
| `modules`, `stacks` | How many the last good sync found. |
| `shown`, `missing` | With `display = "selected"`: the selected modules and stacks the sync found, with their versions, and those it did not. |

## Sync a registry

| Method | Path | Produces |
| --- | --- | --- |
| `PUT` or `POST` | `/v1/rigger/registry/:name/sync` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `write` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

The sync runs on the leader: it fetches the source now, checks the index, resolves the selection and
writes the status. An entry of the global registry the server can't read (a newer format of the index,
a file in the wrong place) is left out of the catalog and logged with its file; the other entries are
offered. Advisories that can't be read fail the sync, so that no blocked version is offered. A failed sync
is an error of the call and is recorded in the status and in the event log of the object
(`SyncFailed`); a good one is recorded as `Synced`.

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" https://localhost:4646/v1/rigger/registry/acme/sync
```

```json
{
  "name": "acme",
  "spec": {"type": "git", "source": "https://git.example.com/acme/rigger-modules", "display": "catalog"},
  "status": {
    "phase": "Ready",
    "lastSyncedAt": "2026-11-22T10:00:00Z",
    "lastGoodSyncAt": "2026-11-22T10:00:00Z",
    "source": "https://git.example.com/acme/rigger-modules",
    "commit": "fedcba9876543210fedcba9876543210fedcba98",
    "modules": 3,
    "stacks": 1
  }
}
```

## Search a registry

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/registry/:name/search` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

Returns a page of the modules and stacks of the registry at the commit of its last good sync, modules
first, by namespace and name, the versions the newest first. The display of the registry does not
matter: a search finds everything. A registry never synced is an error (409) that names the sync
command.

| Parameter | Meaning |
| --- | --- |
| `kind` | `module` or `stack`; both when empty. |
| `text` | Found in `<namespace>/<name>` or in the description, case-insensitively. |
| `category` | One category: `application`, `database`, `messaging`, `observability`, `platform`, `networking`, `security`, `storage`, `developer-tools`, `ai` or `other`. Another is an error (400). |
| `keyword` | The modules and stacks with the keyword. |
| `offset`, `limit` | The page: `limit` 50 by default, at most 500. |

```shell-session
$ curl -H "X-Nomad-Token: $TOKEN" "https://localhost:4646/v1/rigger/registry/global/search?kind=module&text=nats"
```

```json
{
  "Items": [{
    "kind": "module", "namespace": "norca", "name": "nats", "versions": ["1.1.0", "1.0.0"],
    "description": "A NATS cluster per region", "category": "messaging", "keywords": ["nats", "jetstream"], "license": "Apache-2.0"
  }],
  "Total": 1,
  "Commit": "0123456789abcdef0123456789abcdef01234567"
}
```

**An item says what its newest version says of itself**: the description, category, keywords and
license of its `metadata.hcl`. The global registry lists them in each version of its index; a registry
repository has them from `metadata.hcl` at the commit of its last good sync.

## ACL

The capabilities are object capabilities of the kind, in the namespace `*` (the kind is cluster-scoped):

```hcl
namespace "*" {
  object "rigger.norca.io/Registry" {
    capabilities = ["read", "write"]
  }
}
```

`read` lists, reads and searches registries; `write` writes them, syncs them and changes their
selection. **A registry with an `authSecret` also needs read on that Variable** for everything but
listing and reading the object.

## Command line

```shell-session
$ norca rigger registry list
$ norca rigger registry status global
$ norca rigger registry sync global
$ norca rigger registry search global nats -kind module
$ norca rigger registry select global module norca/nats
$ norca rigger registry unselect global module norca/nats
```

`select` and `unselect` write the selection with a check-and-set on the registry as they read it; the
UI shows the change after the next `norca rigger registry sync`. The cluster is that of `NORCA_ADDR` and
`NORCA_TOKEN`.
