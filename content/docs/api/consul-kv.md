---
title: "Consul KV HTTP API"
linkTitle: "Consul KV"
description: "The /v1/consul-kv endpoint reads the keys of the built-in Consul KV of Norca from the servers, from either backend."
---

The `/v1/consul-kv` endpoint (Norca) reads the keys of the **built-in** Consul KV of Norca: the KV
that the [Consul-compatible API](/docs/api/consul-compatible#kv-endpoints) of the clients keeps on
the servers, in the bucket of the [system bus](/docs/features/system-bus) (backend `bus`) or in
Variables (backend `variables`). It is served by the Norca HTTP API of the agents, not by the
Consul-compatible listener of a client, so a tool reads the keys of a namespace without a client.
The endpoint is **read-only**: the keys are written through the Consul-compatible API, or by a
[release](/docs/rigger/releases) that owns them (kind `kv-entry`). An external NATS (backend `nats`
of the clients) and a real Consul are not read.

## List keys

This endpoint lists the keys with a prefix of one key space, with their values.

| Method | Path            | Produces           |
| ------ | --------------- | ------------------ |
| `GET`  | `/v1/consul-kv` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | Variables `list` on the prefix (`<path>/<prefix>`); the keys without Variables `read` are left out |

### Parameters

- `namespace` `(string: "default")` - The namespace of the keys. `*` is a `400`: the keys are read
  in one namespace. Specified as a query string parameter.

- `path` `(string: "consul/kv")` - The Variables path of the key space, the `path` of the `kv` block
  of [`consul_compat`](/docs/configuration/consul_compat#kv-parameters) of the clients that read the
  keys. Specified as a query string parameter.

- `prefix` `(string: "")` - The prefix of the keys (a string prefix, not a path). Empty lists every
  key of the key space. Specified as a query string parameter.

- `backend` `(string: "auto")` - `auto` (the bucket of the system bus when the servers run one,
  Variables otherwise, as the `auto` backend of the clients resolves it), `bus` or `variables`.
  `nats` and any other name are a `400`. `bus` on servers that run no system bus is a `503`.
  Specified as a query string parameter.

The keys are read through the leader, unless the request allows a stale answer (`stale`).

### Sample Request

```shell-session
$ curl -H "X-Nomad-Token: $NORCA_TOKEN" \
    "https://localhost:4646/v1/consul-kv?namespace=shop&prefix=app/"
```

### Sample Response

```json
{
  "Namespace": "shop",
  "Path": "consul/kv",
  "Prefix": "app/",
  "Backend": "bus",
  "Entries": [
    { "Key": "app/config/level", "Value": "aW5mbw==", "Flags": 0, "ModifyIndex": 42 },
    { "Key": "app/db.url", "Value": "cG9zdGdyZXM6Ly9kYjo1NDMyL2FwcA==", "Flags": 0, "ModifyIndex": 17 }
  ]
}
```

- `Namespace`, `Path`, `Prefix` - The key space and the prefix read.
- `Backend` - The backend the keys were read from: `bus` or `variables`, `auto` resolved.
- `Entries` - The keys, sorted by key; an empty list when none matches.
  - `Key` - The key.
  - `Value` - The value, any bytes, base64 in JSON.
  - `Flags` - The flags; always `0` on the `bus` backend, which keeps none.
  - `ModifyIndex` - An opaque token per key: the revision of the key on `bus`, the modify index of its
    Variable on `variables`.

`X-Nomad-Index` is the index of the result: on `bus` one above the highest revision of the matched
keys (above the last sequence of the bucket when none matches), on `variables` the index of the
Variables table.

The Go API client reads the keys with `client.ConsulKV().List(&api.ConsulKVListOptions{Path, Prefix,
Backend}, q)`; the namespace is the one of the query options.

## Changes of the keys

The writes and deletions of the keys on the `bus` backend are events of the
[`ConsulKV` topic](/docs/api/events#additional-event-types) of the event stream (`KeySet`,
`KeyDeleted`, never the value), and the keys on the `variables` backend events of the `Variables`
topic. A watcher lists the keys here and follows the topic.
