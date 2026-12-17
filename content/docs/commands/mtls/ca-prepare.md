---
title: "Command: mtls ca prepare"
linkTitle: "ca prepare"
description: "The mtls ca prepare command prepares the next native mTLS CA of a region: trusted at once, signing nothing until it is activated."
weight: 2
---

The `mtls ca prepare` command prepares the next certificate authority of
[native mTLS](/docs/features/native-mtls) in the region:

- the new CA **enters the trust bundle at once**, so the clients add it to the bundle of every task;
- it **signs nothing** until it is activated with
  [`norca mtls ca activate`](/docs/commands/mtls/ca-activate).

In between, everyone who trusts the bundle of the region takes the new CA, for example the peers of a
[region link](/docs/networking/region-links#rotating-a-ca-without-interruption), with
[`norca mtls roots -pem`](/docs/commands/mtls/roots). **If a CA of the configured trust domain is prepared
already, the command prints it and changes nothing**; a prepared CA of another trust domain is replaced
by a new one. The leader prepares the next CA by itself at two thirds of the lifetime of the
active one.

**Activate a CA prepared by hand soon**, once the peers hold it. Its lifetime starts at the
preparation: left prepared, it is activated by the leader only when the active CA reaches two thirds
of its lifetime, and by then a good part of its own lifetime is gone, so the next rotation comes
early.

## Usage

```plaintext
norca mtls ca prepare [options]
```

If ACLs are enabled, this command requires a management token.

## Examples

```shell-session
$ norca mtls ca prepare
Prepared certificate authority 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b: it is in the trust bundle and signs nothing until it is activated
```

The command fails while the region has no CA yet (`the certificate authority of the region is not
initialized yet`).
