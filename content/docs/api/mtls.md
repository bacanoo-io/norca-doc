---
title: "mTLS HTTP API"
linkTitle: "mTLS"
description: "The /v1/mtls endpoints read the native mTLS trust bundle of a region, and prepare, activate and rotate its certificate authority."
---

The `/v1/mtls` endpoints (Norca) read the trust bundle of [native mTLS](/docs/features/native-mtls) and
prepare, activate and rotate the certificate authority of a region. The CLI is
[`norca mtls`](/docs/commands/mtls). **Workload certificates are not issued through the HTTP API**:
clients request them over RPC for the tasks they run.

## Read Trust Bundle

This endpoint returns the trust bundle of the region: the CA certificates of the region (the active one,
the prepared one, which signs nothing until it is activated, and retired ones that still have valid
certificates), sorted by `NotBefore`. It holds no CA of another region: native mTLS is
region-local. The certificates are public, so **the endpoint requires no ACL capability**.

| Method | Path             | Produces           |
| ------ | ---------------- | ------------------ |
| `GET`  | `/v1/mtls/roots` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `YES`            | `none`       |

### Parameters

- `region` `(string: "")` - The region of the agent, which is the default. Another region is refused
  with `400` ([every region is its own cluster](/docs/api#regions)).

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/mtls/roots
```

### Sample Response

```json
{
  "TrustDomain": "global.norca",
  "ActiveRootID": "1f3c9a52-7a0e-5d1c-b7a2-2f6d0c1e9b44",
  "Roots": [
    {
      "ID": "1f3c9a52-7a0e-5d1c-b7a2-2f6d0c1e9b44",
      "Region": "global",
      "TrustDomain": "global.norca",
      "RootCert": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
      "Active": true,
      "NotBefore": "2026-10-20T08:12:40Z",
      "NotAfter": "2031-10-19T08:12:40Z",
      "RotatedOutAt": "0001-01-01T00:00:00Z",
      "PreparedAt": "0001-01-01T00:00:00Z",
      "CreateIndex": 18,
      "ModifyIndex": 18
    },
    {
      "ID": "8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b",
      "Region": "global",
      "TrustDomain": "global.norca",
      "RootCert": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
      "Active": false,
      "NotBefore": "2030-03-01T09:00:00Z",
      "NotAfter": "2035-02-28T09:00:00Z",
      "RotatedOutAt": "0001-01-01T00:00:00Z",
      "PreparedAt": "2030-03-01T09:00:00Z",
      "CreateIndex": 4120,
      "ModifyIndex": 4120
    }
  ]
}
```

The state of a CA:

| State | `Active` | `PreparedAt` | `RotatedOutAt` |
| --- | --- | --- | --- |
| active: signs the workload certificates | `true` | set if it was prepared first | zero |
| prepared: trusted, signs nothing until it is activated | `false` | set | zero |
| retired: trusted until the certificates it signed have expired | `false` | kept | set |

Changes of the trust bundle are also events of the topic `MTLSRoot` of the
[event stream](/docs/api/events#norca-extensions).

Write the CA certificates to a file, for example to let a browser, a tool or a
[linked region](/docs/networking/region-links) trust workload certificates:

```shell
$ norca mtls roots -pem > norca-mtls-ca.pem
```

## Prepare CA

This endpoint prepares the next CA of the region: it enters the trust bundle at once and signs nothing
until it is activated, so everyone who trusts the bundle of the region can take it first. **If a CA of
the configured trust domain is prepared already, the endpoint returns it and changes nothing**; a
prepared CA of another trust domain is replaced by a new one. The leader prepares the next CA by
itself at two thirds of the lifetime of the active one.

| Method | Path                  | Produces           |
| ------ | --------------------- | ------------------ |
| `PUT`  | `/v1/mtls/ca/prepare` | `application/json` |

`POST` is accepted as well.

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `management` |

The region answers `503` while it has no CA yet: `the certificate authority of the region is not
initialized yet`.

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <management token>" \
    https://localhost:4646/v1/mtls/ca/prepare
```

### Sample Response

```json
{
  "RootID": "8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b"
}
```

## Activate CA

This endpoint activates the prepared CA of the region: it signs the workload certificates from now on,
the clients issue the certificates of their tasks again with it, and the previous CA retires. The
leader activates a CA it prepared by itself
[`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters) after the preparation.

| Method | Path                   | Produces           |
| ------ | ---------------------- | ------------------ |
| `PUT`  | `/v1/mtls/ca/activate` | `application/json` |

`POST` is accepted as well.

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `management` |

### Parameters

- `root_id` `(string: "")` - The ID of the prepared CA, as the prepare endpoint returned it. When it is
  given and another CA is prepared, nothing changes. Specify this as a query parameter.

### Errors

| Status | Answer |
| --- | --- |
| `400` | `no prepared certificate authority` |
| `409` | `the prepared certificate authority is <ID>, not <root_id>` |
| `409` | `the prepared certificate authority belongs to trust domain <old>, not <configured>; it was dropped, prepare again`: the trust domain changed since the preparation; the prepared CA is deleted |

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <management token>" \
    "https://localhost:4646/v1/mtls/ca/activate?root_id=8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b"
```

### Sample Response

```json
{
  "RootID": "8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b"
}
```

## Rotate CA

This endpoint replaces the active CA of the region in one step: it activates the prepared CA, or a new
one when none is prepared. The previous CA loses its key and stays in the trust bundle until
`leaf_cert_ttl` plus one hour after the rotation; clients re-issue the certificates it signed. **Peers
that trust the bundle of the region and have not taken the new CA yet refuse the certificates it
signs**: use [prepare](#prepare-ca) and [activate](#activate-ca) to give them the time. The leader
rotates in one step by itself when the trust domain changes, and with `ca_activation_delay = "0"`.

| Method | Path                 | Produces           |
| ------ | -------------------- | ------------------ |
| `PUT`  | `/v1/mtls/ca/rotate` | `application/json` |

`POST` is accepted as well.

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `management` |

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <management token>" \
    https://localhost:4646/v1/mtls/ca/rotate
```

### Sample Response

```json
{
  "RootID": "8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b"
}
```
