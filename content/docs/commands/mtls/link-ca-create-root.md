---
title: "Command: mtls link-ca create-root"
linkTitle: "link-ca create-root"
description: "The mtls link-ca create-root command creates the link root of region links, offline: the CA that signs the link intermediate of every linked region."
weight: 5
---

The `mtls link-ca create-root` command creates a new **link root**, the CA that every
[linked region](/docs/networking/region-links#the-link-ca) trusts on its links and that signs the link
intermediate of each region. It writes an ECDSA P-256 key and a self-signed CA certificate valid for
10 years, and prints the SHA-256 fingerprint of the certificate.

- **No cluster is needed**: run it on a machine outside the clusters, once for all linked regions.
- **The key is the one secret of region links**: whoever holds it can sign the link intermediate of any
  region. Keep it outside the clusters; no region ever needs it.
- **It never replaces a file**: when `link-root.pem` or `link-root.key` exists in the directory, the
  command refuses and writes nothing.

Clusters set up by the deployer don't need this command: with
[`security.region_links`](/docs/deployer/multi-region#region-links) the deployer creates the root
itself, and its `ca_dir` may also hold a root made by this command.

## Usage

```plaintext
norca mtls link-ca create-root -out <dir>
```

## Options

- `-out=<dir>` - The directory to write the root to: the certificate `<dir>/link-root.pem` (mode
  0644) and the key `<dir>/link-root.key` (mode 0600, readable by the owner only). The directory is
  created with mode 0700 if it does not exist. Required.

## Examples

```shell-session
$ norca mtls link-ca create-root -out ./link-ca
==> Link root certificate saved to: link-ca/link-root.pem
==> Link root key saved to: link-ca/link-root.key
==> Link root fingerprint (SHA-256): 3f9a0c1e7b2d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7
```

The fingerprint is the one [`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) shows in
every region whose intermediate this root signed. Next:
[`norca mtls link-ca request`](/docs/commands/mtls/link-ca-request) in each region.
