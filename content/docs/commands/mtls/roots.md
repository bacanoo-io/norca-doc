---
title: "Command: mtls roots"
linkTitle: "roots"
description: "The mtls roots command lists the CAs of the native mTLS trust bundle of a region, or prints them in PEM."
weight: 1
---

The `mtls roots` command lists the certificate authorities of the
[native mTLS](/docs/features/native-mtls) trust bundle of the region:

- the **active** CA, which signs the workload certificates;
- the **prepared** CA, which is trusted and signs nothing until it is activated;
- the **retired** CAs, trusted until the certificates they signed have expired.

## Usage

```plaintext
norca mtls roots [options]
```

The CAs are public: no capability is needed beyond a request the servers accept.

## Options

- `-pem` - Print the certificate of every CA of the trust bundle (active, prepared and retired) in
  PEM, one after another, sorted by their start of validity: **the bundle a peer has to trust**, such
  as a tool or a browser that connects to services with workload certificates. Region links don't use
  it: they trust the [link CA](/docs/networking/region-links#the-link-ca).

- `-json` - Output the trust bundle in JSON format, as
  [`GET /v1/mtls/roots`](/docs/api/mtls#read-trust-bundle) returns it. Keys are never part of it.

`-pem` and `-json` can't be given together.

## Examples

```shell-session
$ norca mtls roots
Trust Domain = us.norca
Active CA    = 1f3c9a52-7a0e-5d1c-b7a2-2f6d0c1e9b44

ID                                    State     Trust Domain  Not After             Prepared At           Rotated Out At
1f3c9a52-7a0e-5d1c-b7a2-2f6d0c1e9b44  active    us.norca      2031-10-19T08:12:40Z
8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b  prepared  us.norca      2035-02-28T09:00:00Z  2030-03-01T09:00:00Z
```

```shell-session
$ norca mtls roots -pem > norca-mtls-ca.pem
```

The command fails while the region has no CA yet: the leader creates it once the keyring is ready.
