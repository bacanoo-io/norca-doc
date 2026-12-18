---
title: "Command: mtls"
linkTitle: "mtls"
description: "The mtls command groups the tools for the native mTLS certificate authority of a region and for the link CA of region links."
---

The `mtls` command (Norca) groups the subcommands for two certificate authorities:

- the CA of [native mTLS](/docs/features/native-mtls): the CA of each region that signs the workload
  certificates of the services with an `mtls` block. It is not the built-in certificate issuer
  ([`norca certificate`](/docs/commands/certificate)).
- the **link CA** of [region links](/docs/networking/region-links#the-link-ca): one link root, kept
  outside the clusters, and in each region a link intermediate that signs the link certificates of
  that region only.

The workload CA rotates in two steps: the next CA is **prepared**, enters the trust bundle and signs
nothing, and is **activated** later, once everyone who trusts the bundle of the region has taken it.
The leader does both by itself ([`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters));
the `ca` commands do them by hand. Region links don't trust the workload CA, so its rotation does not
touch them.

The deployer sets up and renews the link CA
([`security.region_links`](/docs/deployer/multi-region#region-links)); the `link-ca` commands do the
same by hand, for clusters without the deployer.

## Usage

Usage: `norca mtls <subcommand> [options]`

| Subcommand | Description |
| --- | --- |
| [`roots`](/docs/commands/mtls/roots) | List the CAs of the trust bundle, or print them in PEM |
| [`ca prepare`](/docs/commands/mtls/ca-prepare) | Prepare the next CA: trusted, signs nothing yet |
| [`ca activate`](/docs/commands/mtls/ca-activate) | Activate the prepared CA |
| [`ca rotate`](/docs/commands/mtls/ca-rotate) | Replace the CA in one step |
| [`link-ca create-root`](/docs/commands/mtls/link-ca-create-root) | Create the link root (no cluster needed) |
| [`link-ca request`](/docs/commands/mtls/link-ca-request) | Have the servers generate the key of the region's link intermediate and print its CSR |
| [`link-ca sign`](/docs/commands/mtls/link-ca-sign) | Sign the link intermediate of a region with the link root (no cluster needed) |
| [`link-ca install`](/docs/commands/mtls/link-ca-install) | Install the signed link intermediate in the region |
| [`link-ca status`](/docs/commands/mtls/link-ca-status) | Show the link CA of the region |
| [`link-ca trust`](/docs/commands/mtls/link-ca-trust) | Trust the next link root, or remove the next or the previous one: the steps of a rotation of the link root |

The commands that reach a cluster use the [mTLS HTTP API](/docs/api/mtls).

## The link CA by hand

```shell
norca mtls link-ca create-root -out ./link-ca        # once, on a machine outside the clusters
norca mtls link-ca request > us-east.csr             # in region us-east
norca mtls link-ca sign -root-cert ./link-ca/link-root.pem -root-key ./link-ca/link-root.key \
  -region us-east us-east.csr > us-east-intermediate.pem
norca mtls link-ca install us-east-intermediate.pem ./link-ca/link-root.pem   # in region us-east
norca mtls link-ca status                            # in region us-east
```

Repeat `request`, `sign` and `install` in every linked region, and again in each region before its
intermediate ends (2 years).

A rotation of the link root, in every linked region:

```shell
norca mtls link-ca create-root -out ./link-ca-next   # the next root, outside the clusters
norca mtls link-ca trust ./link-ca-next/link-root.pem                  # in every region first
norca mtls link-ca request > us-east.csr             # then in each region: switch it
norca mtls link-ca sign -root-cert ./link-ca-next/link-root.pem -root-key ./link-ca-next/link-root.key \
  -region us-east us-east.csr > us-east-intermediate.pem
norca mtls link-ca install us-east-intermediate.pem ./link-ca-next/link-root.pem
norca mtls link-ca trust -remove-previous            # a day after the last switch, in every region
```

See [Rotating the link root](/docs/networking/region-links#rotating-the-link-root).
