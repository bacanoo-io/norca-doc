---
title: "mTLS HTTP API"
linkTitle: "mTLS"
description: "The /v1/mtls endpoints read the native mTLS trust bundle of a region, prepare, activate and rotate its certificate authority, and set up the link CA of region links."
---

The `/v1/mtls` endpoints (Norca) read the trust bundle of [native mTLS](/docs/features/native-mtls),
prepare, activate and rotate the certificate authority of a region, and request, install and read the
[link CA](#link-ca-of-region-links) of [region links](/docs/networking/region-links). The CLI is
[`norca mtls`](/docs/commands/mtls). **Workload and link certificates are not issued through the HTTP
API**: clients request them over RPC for the tasks they run.

## Read Trust Bundle

This endpoint returns the trust bundle of the region: the CA certificates of the region (the active one,
the prepared one, which signs nothing until it is activated, and retired ones that still have valid
certificates), sorted by `NotBefore`. It holds no CA of another region: native mTLS is
region-local. The certificates are public, so **the endpoint requires no ACL capability**. The index
of a blocking query also moves when the [link CA](#link-ca-of-region-links) of the region changes,
since the clients follow the link root with the same query.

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

Write the CA certificates to a file, for example to let a browser or a tool trust workload
certificates (region links don't: they trust the [link CA](#link-ca-of-region-links)):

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
| `409` | `the prepared certificate authority <ID> can't be activated: ...`: the leader can't decrypt its key, for example after a restore that lost the root key of the keyring that encrypted it; [rotate](#rotate-ca) replaces it |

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

**Rotate is also the recovery of a CA whose key is lost**, for example after a restore that kept a root
key in the keyring list but lost the key on every server: it never needs the key of the active CA, and
a prepared CA whose key the leader can't decrypt is deleted instead of activated, and a new CA is
created and activated in its place. See
[After a restore that lost a root key](/docs/features/native-mtls#after-a-restore-that-lost-a-root-key).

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

## Link CA of region links

The link CA signs the **link certificates** of [region links](/docs/networking/region-links#the-link-ca):
one link root, kept outside the clusters, and in each region a link intermediate that the root signed
for that region only. The endpoints below request the intermediate's key pair, install the signed
intermediate, change the link roots the region trusts during a
[rotation of the link root](/docs/networking/region-links#rotating-the-link-root) and read its status.
The key of the link root never reaches a cluster: it is created and
used offline ([`norca mtls link-ca create-root`](/docs/commands/mtls/link-ca-create-root) and
[`sign`](/docs/commands/mtls/link-ca-sign)), or by the deployer
([`security.region_links`](/docs/deployer/multi-region#region-links)).

**The region name must be one DNS label** of ASCII letters, digits and `-` (not first or last, at most
63 characters) to use region links: its **link trust domain** is `<lowered region>.link`, for example
`us-east.link`. Two linked regions must differ after lowering. Request and install answer `400` for
another name (`the region name must be one DNS label of letters, digits and "-" to use region
links: ...`), and the status has an empty `TrustDomain`.

Changes of the link CA are events of the topic `MTLSLinkCA` of the
[event stream](/docs/api/events#norca-extensions). The leader sets the gauge
[`norca.server.mtls.link_ca.expiry_seconds`](/docs/operations/metrics-reference#server-metrics) to the
seconds left of the installed intermediate, and logs a warning, at most once an hour, while less than a
third of its lifetime is left.

**Link certificates.** A client asks for one, over RPC, for every task of a group with an `app` mode
service with [`link = true`](/docs/job-specification/mtls#mtls-parameters). The servers refuse it with:

| Status | Answer | What the client does |
| --- | --- | --- |
| `409` | `task group "<group>" has no app mode mtls service with link = true` | Retries: the servers have an update that removed the link service and the client has not received it yet |
| `400` | `the region name must be one DNS label of letters, digits and "-" to use region links: ...` | A task that starts fails: the region has no link trust domain |
| `503` | `the link CA of the region is not installed` | Retries: a task that starts waits in its prestart, with the task event `Waiting for an mTLS link certificate: ...`; a running task keeps its link certificate and retries the renewal (task event `Failed to get the mTLS link certificate: ...`) |
| `503` | `the link CA intermediate of the region expired at <time>: request and install a new one` | Retries |
| `503` | `the link CA intermediate of the region is not valid before <time>: check the clocks or install another one` | Retries |
| `503` | `the link CA of the region is not available: ...`: the servers can't read the installed intermediate or its key | Retries |

## Request Link CA

This endpoint has the leader generate a new ECDSA P-256 key pair for the link intermediate of the
region and returns its certificate signing request (CSR) in PEM, for the link root to sign. **The key
never leaves the region**: it is stored in the state, encrypted with the active root key of the
keyring. A new request replaces a pending one; **an installed intermediate keeps signing** until the
intermediate of the new request is installed.

**An installed intermediate that can never sign again is dropped**: one of another region (from a
snapshot of another region), one whose root key of the keyring is gone, and, with `force`, one whose key
the leader can't decrypt while the keyring still lists its root key. The region then issues no link
certificate until the intermediate of the new request is installed; the link certificates already
issued stay valid until they expire. The root of a dropped intermediate of the region stays named in
the [status](#read-link-ca-status), so the new request is signed with the same link root.

| Method | Path                       | Produces           |
| ------ | -------------------------- | ------------------ |
| `PUT`  | `/v1/mtls/link-ca/request` | `application/json` |

`POST` is accepted as well.

| Blocking Queries | ACL Required     |
| ---------------- | ---------------- |
| `NO`             | `operator:write` |

### Parameters

- `force` `(bool: false)` - Also drop an installed intermediate whose key the leader can't decrypt while
  the keyring still lists the root key that encrypted it: the recovery after a restore that kept the
  root key in the keyring list but lost the key on every server. Without it such a request answers
  `503`, because the key may only not have reached the leader yet. **Use it only when the root key is
  lost on every server.** An intermediate whose key decrypts is kept either way. Specify this as a query
  parameter.

### Errors

| Status | Answer |
| --- | --- |
| `400` | The region name can't use region links, or `native mTLS is disabled in the server configuration` |
| `409` | Starts with `the link CA of the region changed while the request ran: try again` (another change of the link CA came first) |
| `503` | Starts with `native mTLS is not ready`: not every server of the region runs a Norca version that supports native mTLS yet (`all servers must be running Norca <version> or later`), or the keyring is not initialized yet |
| `503` | Starts with `native mTLS is not ready: the root key <key ID> of the link CA is not loaded on this server yet`: the keyring of the leader does not hold the root key that encrypts the installed intermediate. Try again; if the root key is lost on every server, request with `force` |

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <token with operator:write>" \
    https://localhost:4646/v1/mtls/link-ca/request
```

### Sample Response

```json
{
  "CSR": "-----BEGIN CERTIFICATE REQUEST-----\n...\n-----END CERTIFICATE REQUEST-----\n",
  "DroppedIntermediate": false
}
```

`DroppedIntermediate` is `true` when the request dropped the installed intermediate.

## Install Link CA

This endpoint installs the link intermediate of the pending request, with the link root that signed
it. The servers check that the intermediate carries the key of the pending request, chains to the
root, is valid now, carries exactly the name constraint of the region (the one permitted URI domain
`<lowered region>.link`, critical), is a CA with path length 0 and may sign certificates. The installed
intermediate replaces the previous one. **Installing the installed intermediate and root again changes
nothing**, also without a pending request, so a tool can install on every pass.

**The root must be the root of the region, or its next root** ([trust](#change-link-ca-trust)); the
first install of a region takes any root. An intermediate of the next root **switches the region**: the
next root becomes its root, and the old root its previous root, which stays in the link bundle. With
`ReplaceRoot` any root is taken and becomes the only one the region trusts: the one-step rotation of a
compromised root, which cuts the links with the regions that still use the old root.

| Method | Path               | Produces |
| ------ | ------------------ | -------- |
| `PUT`  | `/v1/mtls/link-ca` | –        |

`POST` is accepted as well. A successful install answers `200` with an empty body.

| Blocking Queries | ACL Required     |
| ---------------- | ---------------- |
| `NO`             | `operator:write` |

### Parameters

- `CertPEM` `(string: <required>)` - The intermediate, one certificate in PEM, at most 64 KiB.

- `RootPEM` `(string: <required>)` - The link root that signed it, one certificate in PEM, at most
  64 KiB.

- `ReplaceRoot` `(bool: false)` - Take an intermediate of any link root, and drop the old root, the
  next root and the previous root from the link bundle of the region at once.

Specify these in the JSON body.

### Errors

| Status | Answer |
| --- | --- |
| `400` | `the link CA intermediate was refused: <check>`: the check that failed |
| `400` | `no link CA request is pending: request one (norca mtls link-ca request) and install the intermediate the link root signed for its CSR` |
| `400` | The region name can't use region links, a certificate is larger than 64 KiB, or `native mTLS is disabled in the server configuration` |
| `409` | Starts with `the link CA intermediate was refused: it chains to the link root with SHA-256 fingerprint <new>, but the region uses the root <root>`: the root is neither the root nor the next root of the region |
| `409` | Starts with `the link CA of the region changed while the request ran: try again` (another change of the link CA came first) |
| `503` | Starts with `native mTLS is not ready`: not every server of the region runs a Norca version that supports native mTLS yet (`all servers must be running Norca <version> or later`), or the keyring is not initialized yet |

### Sample Payload

```json
{
  "CertPEM": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
  "RootPEM": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n"
}
```

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <token with operator:write>" \
    --data @payload.json \
    https://localhost:4646/v1/mtls/link-ca
```

## Change Link CA Trust

This endpoint changes the link roots the region trusts besides its root, the steps of a
[rotation of the link root](/docs/networking/region-links#rotating-the-link-root): it sets the **next
root**, which enters the link bundle of the region at once and signs nothing, or removes the next or
the **previous root** (the root before the last switch). A next root replaces an earlier one; setting
the same next root again changes nothing. The region must have a link root already.

| Method | Path                     | Produces |
| ------ | ------------------------ | -------- |
| `PUT`  | `/v1/mtls/link-ca/trust` | –        |

`POST` is accepted as well. A successful change answers `200` with an empty body.

| Blocking Queries | ACL Required     |
| ---------------- | ---------------- |
| `NO`             | `operator:write` |

### Parameters

Exactly one of:

- `NextRootPEM` `(string: "")` - The next link root: one self-signed CA certificate in PEM, valid now,
  at most 64 KiB, neither the root nor the previous root of the region.

- `RemoveNext` `(bool: false)` - Remove the next root.

- `RemovePrevious` `(bool: false)` - Remove the previous root.

Specify these in the JSON body.

### Errors

| Status | Answer |
| --- | --- |
| `400` | `a link CA trust change sets the next root, or removes the next or the previous root: exactly one of them` |
| `400` | Starts with `the next link root was refused`: not one self-signed CA certificate valid now, or it is the root or the previous root of the region |
| `409` | Starts with `the region has no link root yet` |
| `409` | Starts with `the link CA of the region changed while the request ran: try again` |

### Sample Payload

```json
{
  "NextRootPEM": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n"
}
```

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <token with operator:write>" \
    --data @payload.json \
    https://localhost:4646/v1/mtls/link-ca/trust
```

## Read Link CA Status

This endpoint returns the link CA of the region: its link trust domain, whether an intermediate is
installed, the start and the end of its validity, the SHA-256 fingerprint of the link root it chains
to (lower-case hex of the DER, **the same in every linked region**), the fingerprints of its next and
its previous root during a [rotation](/docs/networking/region-links#rotating-the-link-root), and
whether a request waits for its intermediate. It never returns a key. An installed intermediate of another trust domain (from a
snapshot of another region) is reported as not installed. Renew the intermediate once less than a
third of its validity is left.

| Method | Path                      | Produces           |
| ------ | ------------------------- | ------------------ |
| `GET`  | `/v1/mtls/link-ca/status` | `application/json` |

| Blocking Queries | ACL Required    |
| ---------------- | --------------- |
| `YES`            | `operator:read` |

### Parameters

- `region` `(string: "")` - The region of the agent, which is the default. Another region is refused
  with `400` ([every region is its own cluster](/docs/api#regions)).

### Sample Request

```shell
$ curl \
    --header "X-Nomad-Token: <token with operator:read>" \
    https://localhost:4646/v1/mtls/link-ca/status
```

### Sample Response

```json
{
  "TrustDomain": "us-east.link",
  "Installed": true,
  "NotAfter": "2028-12-17T10:20:31Z",
  "NotBefore": "2026-12-17T10:15:31Z",
  "RootFingerprint": "3f9a0c1e7b2d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7",
  "NextRootFingerprint": "",
  "PreviousRootFingerprint": "",
  "Pending": false
}
```

`NotAfter` and `NotBefore` are zero (`0001-01-01T00:00:00Z`) while no intermediate is installed.
`RootFingerprint` is empty then too, except after a request dropped an intermediate of the region
whose key was lost: it still names the link root of the region, which signs the new intermediate.
