---
title: "mtls Block"
linkTitle: "mtls"
description: "The mtls block of the server configuration configures the native mTLS certificate authority of the region."
---

**Placement:** `server -> mtls`

In a plan of the deployer, the block is the [`mtls` section](/docs/deployer/configuration#mtls), written to every server.

The `mtls` block (Norca) configures the certificate authority of
[native mTLS](/docs/features/native-mtls). The leader of each region runs the CA; it signs the workload
certificates of task groups with an [`mtls`](/docs/job-specification/mtls) service. **The CA is on by
default and only used by jobs with an `mtls` block.** Native mTLS is region-local: the trust bundle of
a region holds its own CAs only, and a workload certificate is trusted only in the region that issued
it.

```hcl
server {
  mtls {
    enabled       = true
    trust_domain  = "global.norca"
    leaf_cert_ttl       = "24h"
    ca_cert_ttl         = "43800h"
    ca_activation_delay = "720h"
  }
}
```

## `mtls` Parameters

- `enabled` `(bool: true)` - Runs the certificate authority of the region. With `false`, **jobs with
  `mtls` blocks are rejected.**

- `trust_domain` `(string: "<region>.norca")` - The SPIFFE trust domain of the region:
  lowercase letters, digits, `.`, `-` and `_`. The default uses the name of the region. The regions do
  not share a trust domain: each trusts only its own CA. **Changing it rotates the CA in one step**, without
  `ca_activation_delay`: the new CA signs at once.

- `leaf_cert_ttl` `(string: "24h")` - Lifetime of workload certificates. At least 10 minutes. Clients
  renew a certificate after two thirds of its lifetime. The link certificates of
  [region links](/docs/networking/region-links#the-link-ca) take it too, but never last longer than 24
  hours.

- `ca_cert_ttl` `(string: "43800h")` - Lifetime of the CA certificate (5 years). At least ten times
  `leaf_cert_ttl`. After two thirds of its lifetime the leader prepares the next CA.

- `ca_activation_delay` `(string: "720h")` - Time between the preparation of the next CA by the
  leader's automatic rotation and its activation (30 days). A prepared CA is in the trust bundle and
  signs nothing, so that everyone outside the region who trusts its bundle can take it before it
  signs ([region links](/docs/networking/region-links) don't: they trust the link CA). `"0"` turns
  the two steps off: the automatic rotation then creates and activates the next CA at once. A
  negative value is refused. **When less than `leaf_cert_ttl` is left of the active CA, the leader
  activates the prepared CA without waiting for the delay** and logs a warning, so the active CA
  never expires (with no CA prepared by then, it creates and activates the next one in one step, also
  with a warning); the leader also warns once when it starts if the delay is longer than a third of
  `ca_cert_ttl` minus `leaf_cert_ttl`, the longest it can wait. A CA prepared by hand
  ([`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare)) waits for
  [`norca mtls ca activate`](/docs/commands/mtls/ca-activate) until the active CA reaches two thirds of
  its lifetime; then the leader activates it `ca_activation_delay` after its preparation. Its lifetime
  started at the preparation, so an old prepared CA brings the next rotation early: activate a CA
  prepared by hand soon.

The block has no other key: an unknown key is refused when the agent starts
(`mtls.server unexpected keys <key>`).

## Key material

**The CA key is stored in the Raft state, encrypted with the active root key of the keyring**, like
Variables.

- It is replicated to every server and included in snapshots and backups; a full restore
  restores the keyring first, so the key can be decrypted.
- After a root key rotation the leader re-encrypts the CA key with the new root key, and the key of a
  prepared CA too.
- A retired CA loses its key and stays in the trust bundle until `leaf_cert_ttl` plus one hour after
  the rotation.

## `mtls` Examples

{{< tabs >}}
{{< tab name="Shorter certificates" >}}

```hcl
server {
  mtls {
    leaf_cert_ttl = "1h"
  }
}
```

{{< /tab >}}
{{< tab name="Another trust domain" >}}

```hcl
server {
  mtls {
    trust_domain = "eu-1.example.norca"
  }
}
```

{{< /tab >}}
{{< tab name="A week to update the peers" >}}

```hcl
server {
  mtls {
    ca_activation_delay = "168h"
  }
}
```

{{< /tab >}}
{{< /tabs >}}
