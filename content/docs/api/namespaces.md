---
title: "Namespace HTTP API"
linkTitle: "Namespace"
description: "The /namespace endpoints are used to query for and interact with namespaces."
upstream:
  path: "website/content/api-docs/namespaces.mdx"
---

The `/namespace` endpoints are used to query for and interact with namespaces.

## List Namespaces

This endpoint lists all namespaces.

| Method | Path             | Produces           |
| ------ | ---------------- | ------------------ |
| `GET`  | `/v1/namespaces` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required                                                               |
| ---------------- | -------------------------------------------------------------------------- |
| `YES`            | `namespace:*`<br />Any capability on the namespace authorizes the endpoint |

### Parameters

- `prefix` `(string: "")` - Specifies a string to filter namespaces on based on
  an index prefix. This is specified as a query string parameter.

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/namespaces
```

```shell
$ curl \
    https://localhost:4646/v1/namespaces?prefix=prod
```

### Sample Response

```json
[
  {
    "Capabilities": null,
    "CreateIndex": 1,
    "Description": "Default shared namespace",
    "Meta": null,
    "ModifyIndex": 1,
    "Name": "default",
    "Quota": ""
  },
  {
    "Capabilities": null,
    "CreateIndex": 17,
    "Description": "Development Staging Namespace",
    "Meta": {
        "type": "dev",
        "contact": "helpdesk@example.com"
    },
    "ModifyIndex": 17,
    "Name": "staging",
    "Quota": ""
  }
]
```

## Read Namespace

This endpoint reads information about a specific namespace.

| Method | Path                       | Produces           |
| ------ | -------------------------- | ------------------ |
| `GET`  | `/v1/namespace/:namespace` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required                                                               |
| ---------------- | -------------------------------------------------------------------------- |
| `YES`            | `namespace:*`<br />Any capability on the namespace authorizes the endpoint |

### Parameters

- `:namespace` `(string: <required>)` - Specifies the namespace to query.

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/namespace/staging
```

### Sample Response

```json
{
  "Capabilities": null,
  "CreateIndex": 17,
  "Description": "Development Staging Namespace",
  "Meta": {
    "type": "dev",
    "contact": "helpdesk@example.com"
  },
  "ModifyIndex": 17,
  "Name": "staging",
  "Quota": ""
}
```

## Create or Update Namespace

This endpoint is used to create or update a namespace.

| Method | Path                                              | Produces           |
| ------ | ------------------------------------------------- | ------------------ |
| `POST` | `/v1/namespace/:namespace` <br /> `/v1/namespace` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `management` |

### Parameters

- `cas` `(int: <unset>)` - (Norca) Check-and-set: write only if the
  namespace's modify index is this value; `0` writes only if the namespace
  does not exist. A mismatch writes nothing and fails with status 409 and a
  message naming the namespace, for example `check-and-set conflict: namespace
  "api-prod" has modify index 12, expected 10`; a value that is not a number
  fails with status 400. Query parameter. In the Go API
  client: `Namespaces().CheckedRegister`, whose conflict error wraps
  `api.ErrIndexConflict`.

- `Name` `(string: <required>)` - Specifies the namespace to create or
  update.

- `Description` `(string: "")` - Specifies an optional human-readable
  description of the namespace.

- `Meta` `(object: null)` - Optional object with string keys and values of
  metadata to attach to the namespace. **Namespace metadata is not used by Norca**
  and is intended for use by operators and third party tools.

- `Quota` `(string: "")` - Specifies the name of a quota specification to
  attach to the namespace. See [resource quotas](/docs/features/quotas).

- `Capabilities` `(Capabilities: <optional>)` - Specifies capabilities allowed
  in the namespace. These values are checked at job submission.

  - `EnabledTaskDrivers` `(array<string>: [])` - List of task drivers allowed
    in the namespace. **If empty all task drivers are allowed.**

  - `DisabledTaskDrivers` `(array<string>: [])` - List of task drivers disabled
    in the namespace.

### Sample Payload

```json
{
  "Name": "api-prod",
  "Description": "Production API Servers",
  "Meta": {
    "contact": "platform-eng@example.com"
  },
  "Quota": "prod-quota",
  "Capabilities": {
    "DisabledTaskDrivers": ["raw_exec"]
  }
}
```

### Sample Request

```shell
$ curl \
    --request POST \
    --data @namespace.json \
    https://localhost:4646/v1/namespace/api-prod
```

```shell
$ curl \
    --request POST \
    --data @namespace.json \
    https://localhost:4646/v1/namespace
```

Create the namespace only if it does not exist yet:

```shell
$ curl \
    --request POST \
    --data @namespace.json \
    "https://localhost:4646/v1/namespace/api-prod?cas=0"
```

## Delete Namespace

This endpoint is used to delete a namespace.

(Norca) A write into a namespace that is deleted at the same moment is refused.

(Norca) A namespace that still has something in it is not deleted: the answer is `409` and names all
that is left with its counts (jobs that are not dead, CSI volumes, variables, custom objects, running
operations of Rigger, external services, secrets and secret engines). See
[what holds a namespace](/docs/commands/namespace/delete). The service intentions and the network
policies of the namespace are deleted with it, and so are the operations of Rigger stacks that have
ended (`rigger.norca.io/Operation`), each published as a `CustomObjectDeleted` event. The deletion
itself is the event `NamespaceDeleted` of the topic `Namespace`.

| Method   | Path                       | Produces           |
| -------- | -------------------------- | ------------------ |
| `DELETE` | `/v1/namespace/:namespace` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `management` |

### Parameters

- `:namespace` `(string: <required>)` - Specifies the namespace to delete.

- `purge_secrets` `(bool: false)` - (Norca) Deletes the secrets of the namespace, with all of their
  versions, and its secret engines, with their roles and configuration, in one step with the namespace.
  They can't be restored. Each has the event and the audit record of its single deletion. A lease that
  is not revoked keeps the namespace also then. Query parameter.

### Sample Request

```shell
$ curl \
    --request DELETE \
    https://localhost:4646/v1/namespace/api-prod
```

```shell
$ curl \
    --request DELETE \
    "https://localhost:4646/v1/namespace/api-prod?purge_secrets=true"
```
