---
title: "Command: mtls"
linkTitle: "mtls"
description: "The mtls command groups the tools for the native mTLS certificate authority of a region."
---

The `mtls` command (Norca) groups the subcommands for the certificate authority of
[native mTLS](/docs/features/native-mtls): the CA of each region that signs the workload certificates
of the services with an `mtls` block. It is not the built-in certificate issuer
([`norca certificate`](/docs/commands/certificate)).

The CA rotates in two steps: the next CA is **prepared**, enters the trust bundle and signs nothing,
and is **activated** later, once everyone who trusts the bundle of the region (for example a
[linked region](/docs/networking/region-links)) has taken it. The leader does both by itself
([`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters)); these commands do them by hand.

## Usage

Usage: `norca mtls <subcommand> [options]`

| Subcommand | Description |
| --- | --- |
| [`roots`](/docs/commands/mtls/roots) | List the CAs of the trust bundle, or print them in PEM |
| [`ca prepare`](/docs/commands/mtls/ca-prepare) | Prepare the next CA: trusted, signs nothing yet |
| [`ca activate`](/docs/commands/mtls/ca-activate) | Activate the prepared CA |
| [`ca rotate`](/docs/commands/mtls/ca-rotate) | Replace the CA in one step |

The commands use the [mTLS HTTP API](/docs/api/mtls).
