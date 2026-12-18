---
title: "Native mTLS"
weight: 41
description: "Encrypted, mutually authenticated connections between services with short-lived SPIFFE certificates and service intentions, without Consul Connect."
---

## What and why

A service mesh does two things: it encrypts and mutually authenticates the connections between services,
and it decides who may connect to whom. In Nomad v1.6.5 this requires Consul Connect, and the native
service provider does not support Connect at all. The IP address of a connection does not identify the
sender either, because of address translation between nodes, so network rules alone cannot express
"only `web` may reach `api`".

Norca builds this into the scheduler. Every region runs its own certificate authority. Workloads of a
task group with an `mtls` service receive a short-lived X.509 certificate whose SPIFFE ID names their
namespace, job and group, and whose DNS names name their services. `ServiceIntention` objects allow or
deny connections between services. The certificate can be used by the application itself, or by an Envoy
sidecar that Norca injects and configures. **No Consul is involved.** Native mTLS is region-local: a
workload certificate is trusted only in the region that issued it.

## How it works

**Certificate authority.** The leader of each region creates an ECDSA P-256 CA whose certificate carries
the trust domain as URI SAN (`spiffe://<trust-domain>`). The CA certificate and key are stored in Raft,
the key encrypted with the active root key of the keyring, like Variables: it is replicated to every
server, included in every snapshot and [backup](/docs/features/backup-restore), and decryptable after a
full restore.

**The CA rotates in two steps.** At two thirds of the lifetime of the active CA (default 5 years) the
leader **prepares** the next CA: it enters the trust bundle at once and signs nothing. The leader
**activates** it [`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters) later (default 30
days): it signs from then on, the clients issue the certificates of their tasks again with it, and the
previous CA retires. In between, everyone outside the region who trusts its bundle takes the new CA
([region links](/docs/networking/region-links) don't need to: they trust the link CA): a peer that
takes it in time never refuses a certificate, though the early activation below can leave less time
than the delay. When less
than `leaf_cert_ttl` is left of the active CA, the leader activates the prepared one early (or, with
none prepared, creates and activates the next one in one step), and logs a warning, so the active CA
never expires. The same steps are commands:
[`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare) and
[`norca mtls ca activate`](/docs/commands/mtls/ca-activate);
[`norca mtls ca rotate`](/docs/commands/mtls/ca-rotate) does both at once, as a change of the trust
domain and `ca_activation_delay = "0"` do. A retired CA stays in the trust bundle until the
certificates it signed have expired.

**Trust bundle of the region.** The trust bundle holds the CAs of the region only: the active one, the
prepared one, and retired ones whose certificates are still valid. Every region is its own cluster, so **a certificate of
one region is not trusted in another.** The default trust domain is `<region>.norca`. A CA of another
region found in the state (for example from a restored backup of another region) is never served, and
the leader deletes it.

**Workload certificates.** For each task of a group with an `mtls` service, the client generates a key
pair and sends only a certificate signing request, with the task's workload identity, to the servers.
**The servers derive the identity from the allocation, never from the request:**

- URI SAN: `spiffe://<trust-domain>/ns/<namespace>/job/<job>/group/<group>`, where `<job>` is the parent job for a dispatched or periodic child (as in its workload identity), so intentions name the parent;
- DNS SANs, for every mtls service of the group: `<service>.service.<namespace>.norca`,
  `<service>.service.<namespace>.<region>.norca`, and `<service>.service.norca` in the `default`
  namespace.

The certificate (default lifetime 24 hours), its key and the trust bundle are written to
`secrets/mtls/cert.pem`, `key.pem` and `bundle.pem`, named by the environment variables
`NORCA_MTLS_CERT_FILE`, `NORCA_MTLS_KEY_FILE`, `NORCA_MTLS_CA_FILE` (and `NORCA_MTLS_SPIFFE_ID`); the
certificate and its key [change together](/docs/features/native-mtls/app-mode#reacting-to-renewals). The
client renews the certificate at two thirds of its lifetime, rewrites the bundle whenever it changes and
re-issues the certificate after a CA rotation.

```mermaid
sequenceDiagram
  participant T as Task (client)
  participant L as Leader of the region
  L->>L: create the CA, key encrypted with the keyring
  T->>T: generate a key pair
  T->>L: CSR + workload identity token
  L->>L: SPIFFE ID and DNS names from the allocation
  L-->>T: certificate (24 h) + trust bundle
  T->>T: write secrets/mtls/, renew at 2/3 of the lifetime
```

**Modes.** The `mtls` block of a service selects how the certificate is used:

| Mode | Who terminates TLS | Page |
| --- | --- | --- |
| `app` (default) | The application, with the files of `secrets/mtls`, for example with the Go library `api/mtls` | [App mode](/docs/features/native-mtls/app-mode) |
| `sidecar` | An injected Envoy task: it terminates mTLS in front of the application, enforces the intentions and exposes upstreams on local ports | [Sidecar and upstreams](/docs/features/native-mtls/sidecar) |

The mode `gateway` is refused: `mtls mode "gateway" is not supported: workload mTLS is region-local`.

**Authorization.** [Service intentions](/docs/features/native-mtls/intentions) allow or deny connections
from a source service to a destination service. They are evaluated when a connection is set up, from the
SPIFFE ID and DNS names of the peer certificate; **without a matching intention a connection is denied.**

**Connection path.** The sidecar of the client connects to the sidecar of the server directly, inside
the region; **mTLS is end to end** and the intentions of the region decide. An upstream names a service
of the job's region: an upstream with a `region` or a `gateway` is refused.

```mermaid
flowchart LR
  subgraph eu1["Region eu-1"]
    app1["probe (app)"] -->|"127.0.0.1:9001"| sc1["Envoy sidecar of probe"]
    sc2["Envoy sidecar of test-api"] -->|"plain TCP, 127.0.0.1"| app2["test-api (app)"]
    sc3["Envoy sidecar of web"] -->|"mTLS"| sc2
  end
  sc1 -->|"mTLS, SNI test-api.service.apps.eu-1.norca"| sc2
```

### After a restore that lost a root key

The key of the CA is encrypted with a root key of the keyring, and the keyring lives on the disks of the
servers, not in a snapshot. A restore that brings back the state but not the keyring of the servers
(an [operator snapshot restore](/docs/commands/operator/snapshot/restore) onto new servers, for
example) keeps the root key in the keyring list and loses the key. **The CA can then never sign
again**, and Norca never replaces it by itself: the key may only not have reached the leader yet, and a
new CA is a change the operator decides.

- The leader logs `certificate authority maintenance failed` with `no such key`, and names the
  recovery; [`norca operator root keyring remove`](/docs/commands/operator/root/keyring-remove) refuses
  to remove the lost key and names it too.
- If the active root key itself is lost, first make a new one:
  [`norca operator root keyring rotate`](/docs/commands/operator/root/keyring-rotate).
- **Workload CA:** [`norca mtls ca rotate`](/docs/commands/mtls/ca-rotate) creates and activates a new
  CA without the lost key (a prepared CA with the lost key is deleted, not activated). The clients
  re-issue the certificates of their tasks with the new CA; peers in the region take the new trust
  bundle as usual.
- **Link CA of [region links](/docs/networking/region-links):**
  [`norca mtls link-ca request -force`](/docs/commands/mtls/link-ca-request) drops the intermediate
  whose key is lost and requests a new one; sign it with the same link root and install it (with the
  deployer, the next `apply`, `gitops run` or pass of `gitops daemon` does it).
- Then remove the lost root key with `norca operator root keyring remove`.

## Example

A service whose application listens on port 8080 behind a sidecar, and an intention that lets `web`
connect to it:

```hcl
job "api" {
  group "api" {
    network {
      mode = "bridge"
    }

    service {
      name     = "api"
      port     = "8080"
      provider = "nomad"

      mtls {
        mode = "sidecar"
      }
    }

    task "api" {
      driver = "docker"
      config {
        image = "example/api:1"
      }
    }
  }
}
```

```shell
norca job run api.norca.hcl
norca service intention create web api
norca service intention check web api    # exit code 0: allowed
norca mtls roots                         # the trust bundle of the region
```

## Configuration reference

The certificate authority is configured in the `server { mtls { ... } }` block. Full reference:
[mtls](/docs/configuration/mtls).

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `enabled` | bool | `true` | Run the CA of the region. It is only used by jobs with an `mtls` block. |
| `trust_domain` | string | `"<region>.norca"` | SPIFFE trust domain of the region. |
| `leaf_cert_ttl` | duration | `"24h"` | Lifetime of workload certificates (at least 10 minutes). |
| `ca_cert_ttl` | duration | `"43800h"` (5 years) | Lifetime of the CA certificate (at least ten times `leaf_cert_ttl`). |
| `ca_activation_delay` | duration | `"720h"` (30 days) | Time between the preparation of the next CA and its activation; `"0"` rotates in one step. |

Job specification: the [`mtls` block](/docs/job-specification/mtls) of a service. Sidecar tasks also read
client node meta (the Envoy image, see [Envoy image](/docs/features/native-mtls/sidecar#envoy-image)) and
the [`dns { token }`](/docs/configuration/dns) of the client, with which they read the catalog.

## CLI and API

| Task | CLI | HTTP API |
| --- | --- | --- |
| Manage intentions | [`norca service intention`](/docs/commands/service/intention) | [Service intentions API](/docs/api/service-intentions) |
| Read the trust bundle | [`norca mtls roots`](/docs/commands/mtls/roots) (`-pem` for the certificates) | [`GET /v1/mtls/roots`](/docs/api/mtls#read-trust-bundle) |
| Prepare the next CA | [`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare) | [`PUT /v1/mtls/ca/prepare`](/docs/api/mtls#prepare-ca) |
| Activate the prepared CA | [`norca mtls ca activate`](/docs/commands/mtls/ca-activate) | [`PUT /v1/mtls/ca/activate`](/docs/api/mtls#activate-ca) |
| Rotate the CA in one step | [`norca mtls ca rotate`](/docs/commands/mtls/ca-rotate) | [`PUT /v1/mtls/ca/rotate`](/docs/api/mtls#rotate-ca) |

## Limits and status

- All three steps of the design are implemented: the CA and app mode, intentions with the Go library,
  and the Envoy sidecar with upstreams. The sidecar is tested with Envoy 1.39 and 1.40.
- **Region-local**: no trust, upstream or gateway across regions. To reach a service of another region,
  link the regions with the region-link module: [region links](/docs/networking/region-links).
- **TCP only**: there is no HTTP routing, no retries and no L7 intentions.
- `mtls` blocks require `provider = "nomad"`. The namespace, the job ID and the names of groups with
  mtls services must be valid SPIFFE path segments (letters, digits, `.`, `-`, `_`). A service name that
  is interpolated at runtime is left out of the certificate, so intentions can't refer to it.
- **Enabling or disabling `mtls` on a group is a destructive update.**
- Every server of the region must run Norca to use `mtls` blocks.

## Design

[Consul independence – plan, item 5](/docs/design/consul-independence-plan#5-native-mtls-and-service-authorization).
