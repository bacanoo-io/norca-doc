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
- **An installed intermediate that can never sign again is dropped**: one of another region (from a
  snapshot of another region), or one whose key can't be decrypted because its root key is gone from
  the keyring. The region then issues no link certificate until the intermediate of the new request is
  installed; the link certificates already issued stay valid until they expire, and the tasks get new
  ones from the new intermediate when they renew them. The command says so on stderr. **The link root
  stays the same**: sign the new request with the link root of the region, whose fingerprint
  [`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) still shows.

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

## Request Options

- `-force`: Also drop an installed intermediate whose key the leader can't decrypt while the keyring
  still lists the root key that encrypted it. This is the recovery after a restore that kept the root
  key in the keyring list but lost the key on every server (see
  [After a restore that lost a root key](/docs/features/native-mtls#after-a-restore-that-lost-a-root-key)).
  Without `-force` such a request fails with `503` (`the root key <key ID> of the link CA is not loaded
  on this server yet`), because the key may only not have reached the leader yet. **Use it only when the
  root key is lost on every server.** An intermediate whose key decrypts is kept either way.

## Examples

```shell-session
$ norca mtls link-ca request > us-east.csr
$ cat us-east.csr
-----BEGIN CERTIFICATE REQUEST-----
...
-----END CERTIFICATE REQUEST-----
```

After a restore that lost the root key of the installed intermediate:

```shell-session
$ norca mtls link-ca request -force > us-east.csr
The installed link CA intermediate could never sign again and was dropped: the region issues no link certificate until the intermediate of this request is installed. Sign it with the link root of the region and install it (norca mtls link-ca install).
```

The command fails when native mTLS is disabled on the servers (`native mTLS is disabled in the server
configuration`), and with `503` (`native mTLS is not ready: ...`) while not every server of the region
runs a Norca version that supports it or the keyring is not initialized yet; try again later.
