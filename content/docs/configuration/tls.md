---
title: "tls Block"
linkTitle: "tls"
description: "The \"tls\" block configures Norca's TLS communication via HTTP and RPC to enforce secure cluster communication between servers and clients."
upstream:
  path: "website/content/docs/configuration/tls.mdx"
---

**Placement:** `tls`

The `tls` block configures Norca's TLS communication via HTTP and RPC to enforce
secure cluster communication between servers, clients, and between.

> [!NOTE]
> Note that in
> most cases, this is mutual TLS (mTLS) where both ends of the connection
> authenticate each other. The Norca documentation will typically use "TLS" to
> refer to this communication except when it is potentially ambiguous between TLS
> and mTLS.

```hcl
tls {
  http = true
  rpc  = true
}
```

> [!WARNING]
> Incorrect configuration of the TLS configuration can result in failure to
> start the Norca agent.

This section of the documentation only covers the configuration options for
`tls` block. The [`norca tls`](/docs/commands/tls) commands create a CA and the
agent certificates.

## `tls` Parameters

- `ca_file` `(string: "")` - Specifies the path to the CA certificate to use for
  Norca's TLS communication.

- `cert_file` `(string: "")` - Specifies the path to the certificate file used
  for Norca's TLS communication.

- `key_file` `(string: "")` - Specifies the path to the key file to use for
  Norca's TLS communication.

- `distrusted_ca_file` `(string: "")` - Specifies the path to a PEM file of CA
  certificates that are no longer trusted, such as a node CA whose key was
  stolen. An incoming connection whose client certificate chains through a
  certificate with the public key of one of them is refused, on RPC, on the
  event bus (its clients and the routes between the servers) and on the HTTPS
  API with `verify_https_client`.
  - The match is on the
    public key, so a CA issued again with the same key is refused too.
  - **Set it on
    the servers.**
  - The list is checked when a connection is made, and the file is
    read again when it changes (another file renamed over it, its modification
    or change time, its size) and at least every 30 seconds; when it can't be
    read any more, the last list that could be read stays in force.
  - **A missing or empty file at start is an
    error.**
  - **Connections that are open already stay open until a `SIGHUP`:** the file
    is part of the TLS configuration, so the reload closes the connections
    between the agents. Of the HTTP API and of the routes of the system bus it
    closes those whose certificate the list now refuses (see
    [reloads](#tls-configuration-reloads)).

- `http` `(bool: false)` - Specifies if TLS should be enabled on the HTTP
  endpoints on the Norca agent, including the API. By default this is non-mutual
  TLS. You can upgrade this to mTLS by setting
  [`verify_https_client=true`](#verify_https_client), but this can complicate
  using the Norca UI by requiring mTLS in your browser or running a proxy in
  front of the Norca UI.

- `rpc` `(bool: false)` - Toggle the option to enable mTLS on the RPC endpoints
  and [Raft][raft] traffic. When this setting is activated, it establishes
  protection both between Norca servers and from the clients back to the
  servers, ensuring mutual authentication. **Setting `rpc=true` is required for
  secure operation of Norca.**

- `rpc_upgrade_mode` `(bool: false)` - **This option should be used only when the
  cluster is being upgraded to TLS, and removed after the migration is
  complete.** This allows the agent to accept both TLS and plaintext traffic.

- `tls_cipher_suites` `(string: "")` - Specifies the TLS cipher suites that will
  be used by the agent as a comma-separated string. Known insecure ciphers are
  disabled (3DES and RC4). By default, an agent is configured to use
  `TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384`,
  `TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384`,
  `TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305`,
  `TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305`,
  `TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256` and
  `TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256`.

- `tls_min_version` `(string: "tls12")`- Specifies the minimum supported version
  of TLS. Accepted values are `"tls10"`, `"tls11"`, `"tls12"`.

- `verify_https_client` `(bool: false)` - Specifies agents should require client
  certificates for all incoming HTTPS requests, effectively upgrading
  [`tls.http=true`](#http) to mTLS. The client certificates must be signed by
  the same CA as Norca. By default, `verify_https_client` is set to `false`,
  which is safe so long as ACLs are enabled. This is recommended if you are
  using the Norca web UI to avoid the difficulty of distributing client certs to
  browsers.

- `verify_server_hostname` `(bool: false)` - Specifies if outgoing TLS
  connections should verify the server's hostname. On a server with
  `rpc = true` it also decides **who may connect to the RPC port**: every
  incoming connection must present a certificate of the CA whose common name
  or a DNS name is `client.<region of the server>.norca` or
  `server.<region of the server>.norca`. Any other certificate, such as one
  made with `norca tls cert create -cli` or a server certificate of another
  region, is refused in the TLS handshake.

  **A node registers the first time without a credential of its own, so this
  setting is what limits node registration to node and server certificates.**
  Without it, any certificate signed by the CA may register a node; without
  RPC TLS, or with [`rpc_upgrade_mode`](#rpc_upgrade_mode), anyone who reaches
  the RPC port may. The node certificates that Norca issues (`norca-join`, the
  node scaling operator, the deployer) carry `client.<region>.norca`.

  `norca alloc fs`, `alloc logs` and `alloc exec` connect to the client node
  directly when they can, and expect that name in its certificate. Without it
  they go through the servers.

## `tls` Examples

The following examples only show the `tls` blocks. Remember that the
`tls` block is only valid in the placements listed above.

### Enabling TLS

This example shows enabling TLS configuration. This enables mTLS communication
between all servers and clients using the CA and certificate files that it
names.

```hcl
tls {
  http = true
  rpc  = true

  ca_file   = "/etc/certs/ca.crt"
  cert_file = "/etc/certs/norca.crt"
  key_file  = "/etc/certs/norca.key"
}
```

### Shutting out a node CA

Norca's TLS has no revocation list, and a CA that chains up to the cluster CA
stays valid until it expires. When the key of an intermediate CA that signs the
certificates of nodes is lost, list it on the servers:

```hcl
tls {
  rpc     = true
  ca_file = "/etc/norca/tls/ca.pem"
  # ...
  distrusted_ca_file = "/etc/norca/tls/distrusted.pem"
}
```

`distrusted.pem` holds the certificate of the lost CA (more can follow, one PEM
block each), then send the servers a `SIGHUP` to close the connections that are
open. **The nodes it signed can no longer connect;** issue a new node CA for the
nodes that stay and replace their certificates.

To see that it works, **watch the nodes, not the logs:** the nodes of the CA go
down once their heartbeats run out. A refused connection is not always in the log of a
server; whether it is depends on where the connection fails.

### `tls` Configuration Reloads

Norca supports dynamically reloading both client and server TLS
configuration. To reload an agent's TLS configuration, first update the TLS
block in the agent's configuration file and then send the Norca agent a `SIGHUP`
signal.

> [!NOTE]
> Note that this will only reload a subset of the configuration file,
> including the TLS configuration.

The agent reloads its network connections when there are changes to its
TLS configuration during a config reload via `SIGHUP`. All settings of the block
are applied. Any new connections established will use the updated configuration,
and **the old connections between the agents are closed.** The open connections
of the HTTP API are closed when a setting of the HTTP API has changed, and stay
open when only the certificates are new. This process works when upgrading to
TLS, downgrading from it, as well as rolling certificates.

With [`verify_https_client`](#verify_https_client), **each reload checks the client
certificate of every open connection of the HTTP API again**, with the new `ca_file` and
`distrusted_ca_file`. One that would be refused now is closed, also when it carries a session of
[`norca alloc exec`](/docs/commands/alloc/exec), and the agent logs its address and the reason.
The others go on without a break.

**A configuration that cannot be used changes nothing**, for example one with a
certificate that does not match its key. The agent logs the reason and goes on
with the old one.

The [system bus](/docs/configuration/bus) of a server takes the new CA,
certificate and TLS settings as well:

- **Its client and leaf node connections are closed**, all of them (nodes,
  tokens, workload identities, CDC readers, leaf nodes), and connect again
  under the new configuration, as at a
  [change of the servers](/docs/configuration/bus#clustering) or when the
  server drops its retired reader accounts. NATS clients and leaf nodes
  reconnect on their own; a CDC reader continues from its durable consumer.
- **Its routes to the other servers are checked against the new CA and
  distrusted CA list;** a route the new configuration refuses is closed. A
  route that passes stays open, so a renewed certificate of the same CA does
  not drop the routes.
- **Turning the TLS of the bus on or off takes a restart** of the server:
  the reload leaves the bus as it is and logs a warning.
- A client closes its bus connection at the reload and connects with the new
  configuration the next time it uses the bus.

[raft]: /docs/concepts/consensus
