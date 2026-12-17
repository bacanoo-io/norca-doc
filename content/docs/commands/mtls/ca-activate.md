---
title: "Command: mtls ca activate"
linkTitle: "ca activate"
description: "The mtls ca activate command activates the prepared native mTLS CA of a region."
weight: 3
---

The `mtls ca activate` command activates the prepared certificate authority of
[native mTLS](/docs/features/native-mtls) in the region
([`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare)):

- the prepared CA **signs the workload certificates from now on**, and the clients issue the
  certificates of their tasks again with it;
- the previous CA **retires**: it stays in the trust bundle until the certificates it signed have
  expired (`leaf_cert_ttl` plus one hour).

Activate once everyone who trusts the bundle of the region holds the new CA, for example the peers of
a [region link](/docs/networking/region-links#rotating-a-ca-without-interruption), and do not wait
much longer: the lifetime of the prepared CA started at its preparation. The leader activates a CA it
prepared by itself [`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters) after the
preparation.

## Usage

```plaintext
norca mtls ca activate [options]
```

If ACLs are enabled, this command requires a management token.

## Options

- `-root-id=<ID>` - The ID of the prepared CA, as `norca mtls ca prepare` or
  [`norca mtls roots`](/docs/commands/mtls/roots) shows it. If another CA is prepared, nothing changes
  and the command fails. Without it the prepared CA is activated, whichever it is.

## Examples

```shell-session
$ norca mtls ca activate -root-id 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b
Activated certificate authority 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b
```

The command fails without a prepared CA (`no prepared certificate authority`), with the ID of another
one (`the prepared certificate authority is <ID>, not <root-id>`), and when the trust domain changed
since the preparation (`the prepared certificate authority belongs to trust domain <old>, not
<configured>; it was dropped, prepare again`): the prepared CA is then deleted, and a change of the
trust domain rotates the CA in one step by itself.
