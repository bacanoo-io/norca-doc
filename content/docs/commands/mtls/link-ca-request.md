---
title: "Command: mtls link-ca request"
linkTitle: "link-ca request"
description: "The mtls link-ca request command has the servers of a region generate the key of its link intermediate and prints the certificate signing request for the link root."
weight: 6
---

The `mtls link-ca request` command starts the link intermediate of the region, the CA that signs the
link certificates of its [region links](/docs/networking/region-links#the-link-ca). The leader
generates an ECDSA P-256 key pair and prints its certificate signing request (CSR) in PEM, for the
link root to sign with [`norca mtls link-ca sign`](/docs/commands/mtls/link-ca-sign).

- **The key never leaves the region**: it is stored in the state of the servers, encrypted with the
  active root key of the keyring like the key of the workload CA.
- **A new request replaces a pending one.**
- **An installed intermediate keeps signing** until the intermediate of the new request is installed,
  so a renewal never leaves the region without a link CA.
- The CSR is for the link trust domain of the region, `<lowered region>.link` (for example
  `us-east.link`). The signer takes the region from its own flag, not from the CSR.

**The region name must be one DNS label** of ASCII letters, digits and `-` (not first or last, at most
63 characters) to use region links; otherwise the command fails with `the region name must be one DNS
label of letters, digits and "-" to use region links`. Two linked regions must differ after lowering:
`US-East` and `us-east` have the same link trust domain.

Request a new intermediate to renew the link CA, when less than a third of the lifetime of the
installed one is left ([`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) shows it).
With the deployer's [`security.region_links`](/docs/deployer/multi-region#region-links) a pending
request is completed by the next `apply`, `gitops run` or pass of `gitops daemon`, so this command
alone renews a region early.

If ACLs are enabled, this command requires a token with the `operator:write` capability.

## Usage

```plaintext
norca mtls link-ca request [options]
```

## General Options

The general options of the CLI (`-address`, `-region`, `-token`, the TLS and color options); see
[Commands](/docs/commands#environment-variables).

## Examples

```shell-session
$ norca mtls link-ca request > us-east.csr
$ cat us-east.csr
-----BEGIN CERTIFICATE REQUEST-----
...
-----END CERTIFICATE REQUEST-----
```

The command fails when native mTLS is disabled on the servers (`native mTLS is disabled in the server
configuration`), and with `503` (`native mTLS is not ready: ...`) while not every server of the region
runs a Norca version that supports it or the keyring is not initialized yet; try again later.
