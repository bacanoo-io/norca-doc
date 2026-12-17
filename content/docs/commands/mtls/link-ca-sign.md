---
title: "Command: mtls link-ca sign"
linkTitle: "link-ca sign"
description: "The mtls link-ca sign command signs the link intermediate of a region with the link root, offline, for the CSR of the region's servers."
weight: 7
---

The `mtls link-ca sign` command signs the link intermediate of a region with the link root, for the
CSR that [`norca mtls link-ca request`](/docs/commands/mtls/link-ca-request) printed in that region,
and prints the intermediate in PEM.

- **No cluster is needed**: run it where the link root key is
  ([`norca mtls link-ca create-root`](/docs/commands/mtls/link-ca-create-root)).
- **The region comes from `-region`, not from the CSR**: the intermediate carries a critical name
  constraint that permits only SPIFFE IDs under the link trust domain of that region,
  `spiffe://<lowered region>.link/...`. The names and the subject of the CSR are ignored. So a region
  can sign the link identities of its own region only, and never speak for another.
- The intermediate is valid for **2 years**, or until the root expires if that is sooner, and can sign
  no further CA (path length 0).
- The CSR's signature and key are checked (ECDSA P-256 or P-384, Ed25519, or RSA of at least 2048
  bits), and so are the root: it must be a CA that may sign a CA, not expired, and the key must match
  its certificate.

**The region name must be one DNS label** of ASCII letters, digits and `-` (not first or last, at most
63 characters). It is checked before any file is read.

## Usage

```plaintext
norca mtls link-ca sign -root-cert <file> -root-key <file> -region <region> <csr-file>
```

Only the PEM of the intermediate goes to the standard output, so it can be redirected to a file.

## Options

- `-root-cert=<file>` - The certificate of the link root, in PEM. Required.

- `-root-key=<file>` - The key of the link root, in PEM (PKCS #8, SEC 1 or PKCS #1). Required.

- `-region=<region>` - The region the intermediate is for. Required.

## Examples

```shell-session
$ norca mtls link-ca sign -root-cert ./link-ca/link-root.pem -root-key ./link-ca/link-root.key \
    -region us-east us-east.csr > us-east-intermediate.pem
```

Next: [`norca mtls link-ca install`](/docs/commands/mtls/link-ca-install) in the region, with the
intermediate and the root certificate.
