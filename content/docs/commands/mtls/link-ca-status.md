---
title: "Command: mtls link-ca status"
linkTitle: "link-ca status"
description: "The mtls link-ca status command shows the link CA of a region: its link trust domain, the installed intermediate, its validity, the fingerprints of its link roots and a pending request."
weight: 9
---

The `mtls link-ca status` command shows the link CA of the region, the intermediate that signs the
link certificates of its [region links](/docs/networking/region-links#the-link-ca):

- its **link trust domain**, `<lowered region>.link`, or none when the region name can't use region
  links (it must be one DNS label of letters, digits and `-`);
- whether an intermediate is **installed**, and then the start and the end of its validity and the
  SHA-256 fingerprint of the **link root** it chains to: **the same fingerprint in every linked
  region**;
- during a [rotation of the link root](/docs/networking/region-links#rotating-the-link-root), the
  fingerprint of the **next root** the region trusts, or after the switch of the **previous root**;
- whether a **request** waits for its intermediate.

It never shows a key. **Renew the intermediate once less than a third of its validity is left**
([`norca mtls link-ca request`](/docs/commands/mtls/link-ca-request), then `sign` and `install`); the
leader logs a warning then, at most once an hour, and the gauge
[`norca.server.mtls.link_ca.expiry_seconds`](/docs/operations/metrics-reference#server-metrics) holds
the seconds left. An intermediate of another trust domain (from a snapshot of another region) is shown
as not installed.

If ACLs are enabled, this command requires a token with the `operator:read` capability.

## Usage

```plaintext
norca mtls link-ca status [options]
```

## General Options

The general options of the CLI (`-address`, `-region`, `-token`, the TLS and color options); see
[Commands](/docs/commands#environment-variables).

## Status Options

- `-json` - Output the status in JSON format, as
  [`GET /v1/mtls/link-ca/status`](/docs/api/mtls#read-link-ca-status) returns it.

## Examples

```shell-session
$ norca mtls link-ca status
Trust Domain     = us-east.link
Installed        = true
Not Before       = 2026-12-17T10:15:31Z
Not After        = 2028-12-17T10:20:31Z
Root Fingerprint = 3f9a0c1e7b2d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7
Pending Request  = false
```

During a rotation, after
[`norca mtls link-ca trust`](/docs/commands/mtls/link-ca-trust):

```shell-session
$ norca mtls link-ca status
Trust Domain          = us-east.link
Installed             = true
Not Before            = 2026-12-17T10:15:31Z
Not After             = 2028-12-17T10:20:31Z
Root Fingerprint      = 3f9a0c1e7b2d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7
Next Root Fingerprint = 8c2d71e0a9b4f3c6d5e8a7b0c1d2e3f405162738495a6b7c8d9e0f1a2b3c4d5e
Pending Request       = false
```

Before the first install:

```shell-session
$ norca mtls link-ca status
Trust Domain    = us-east.link
Installed       = false
Pending Request = true
```
