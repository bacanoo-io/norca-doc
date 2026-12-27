---
title: "Security Model"
description: "Norca relies on both a lightweight gossip mechanism and an RPC system to provide various features. Both of the systems have different security mechanisms that stem from their designs. However, the security mechanisms of Norca have a common goal: to provide confidentiality, integrity, and authentication."
upstream:
  path: "website/content/docs/concepts/security.mdx"
---

## Overview

Norca is a flexible workload orchestrator to deploy and manage any containerized
or legacy application using a single, unified workflow. It can run diverse
workloads including Docker, non-containerized, microservice, and batch
applications.

Norca utilizes a lightweight gossip and RPC system, similar to
Consul, which provides
various essential features. Both of these systems provide security mechanisms
which should be utilized to help provide [confidentiality, integrity and
authentication](https://en.wikipedia.org/wiki/Information_security).

Using defense in depth is crucial for cluster security, and deployment
requirements may differ drastically depending on your use case. This
documentation may need to be adapted to your deployment situation, but the
general mechanisms for a secure Norca deployment revolve around:

- **[mTLS](/docs/configuration/tls)** -
  Mutual authentication of both the TLS server and client x509 certificates
  prevents internal abuse by preventing unauthenticated access to network
  components within the cluster.

- **[ACLs](/docs/concepts/acl)** - Enables
  authorization for authenticated connections by granting capabilities to ACL
  tokens.

- **Namespaces** -
  Access to read and write to a namespace can be
  controlled to allow for granular access to job information managed within a
  multi-tenant cluster.

- **[Admission control](/docs/features/admission-control)** - Admission
  policies check or change jobs when they are submitted, for example to
  restrict task drivers or images within a cluster.

### Personas

When thinking about Norca, it helps to consider the following types of base
personas when managing the security requirements for the cluster deployment. The
granularity may change depending on your team's use case where rigorous roles
can be accurately defined and managed with [ACL](/docs/concepts/acl) policies
and roles.

> [!IMPORTANT]
> It's important to note that **there's no traditional concept of a user
> within Norca itself.**

- **System Administrator** - This is someone who has access to the underlying
  infrastructure to a Norca cluster. Often she has access to SSH or RDP
  directly into a server within a cluster through a bastion host. Ultimately
  they have read, write and execute permissions for the actual Norca binary.
  This binary is the same for server and client nodes using different
  configuration files. These users potentially have something like sudo,
  administrative, or some other super-user access to the underlying compute
  resource. Users like these are essentially totally trusted by Norca as they
  have administrative rights to the system and can start or stop the agent.

- **Norca Administrator** - This is someone (probably the same **System
  Administrator**) who has access to define the Norca agent configurations
  for servers and clients, and/or have a Norca management ACL token. They also
  have total rights to all of the parts in the Norca system including the
  ability to start and stop all jobs within a cluster.

- **Norca Operator** - This is someone who likely has selective access with
  restricted capabilities to manage jobs applicable to their namespace within
  a cluster.

- **User** - This is someone who is a user of an application being run on the
  system. In some cases applications may be public facing and exposed to the
  internet such as a web server. This is someone who shouldn't have any
  network access to the Norca server API.

### Secure Configuration

Norca's security model is applicable only if all parts of the system are running
with a secure configuration; **Norca is not secure-by-default.** Without the following
mechanisms enabled in Norca's configuration, it may be possible to abuse access
to a cluster. Like all security considerations, one must appropriately determine
what concerns they have for their environment and adapt to these security
recommendations accordingly.

#### Requirements

- **mTLS enabled**

  - Mutual TLS (mTLS) enables [mutual
    authentication](https://en.wikipedia.org/wiki/Mutual_authentication) with
    security properties to prevent the following problems:

    - Unauthorized access because both server and clients must provide valid TLS
      [X.509](https://en.wikipedia.org/wiki/X.509) certificates signed by the same
      valid [CA](https://en.wikipedia.org/wiki/Certificate_authority) in order to
      communicate within the cluster.

    - Observing or tampering communication between nodes is thwarted due to the
      traffic being encrypted using the well known network security protocol
      [TLS](https://en.wikipedia.org/wiki/Transport_Layer_Security) version 1.2,
      with a [configurable minimal
      version](/docs/configuration/tls#tls_min_version).
      Both server and client agents must be configured to validate each other's
      certificates to ensure mTLS is actually enabled. This requires appropriate
      certificates to be distributed to servers, clients, machines, or operators
      for things like CLI usage. It is recommended to use
      Vault
      to securely manage the certificate creation and rotation for nodes.

    - Agent role misconfiguration is prevented using the X.509
      [SAN](https://en.wikipedia.org/wiki/Subject_Alternative_Name) extension.
      This is essentially a domain name that is used to identify and verify a
      node's region and role name are configured as expected (e.g.
      `client.us-east.norca`).

    - Using the previously mentioned role name prevents maliciously masquerading
      as a server or client node, and allows other services to be signed easily by
      the same CA. This also avoids any potential pitfalls with certificates using
      the IP or Hostname of nodes within a cluster.

    - Using [`tls.verify_https_client=false`][verify_https_client] downgrades the
      Norca agent HTTP server to use TLS instead of mTLS. **This is safe if ACLs are
      enabled** and is recommended if you are using the Norca web UI to avoid the
      difficulty of distributing client certificates to browsers.

- **[ACLs enabled](/docs/concepts/acl)** - The
  access control list (ACL) system provides a capability-based control
  mechanism for Norca administrators allowing for custom roles (typically
  within Vault) to be tied to an individual human or machine operator
  identity. This allows for access to capabilities within the cluster to be
  restricted to specific users.

- **Namespaces**

  - This feature allows for a cluster to be shared by
    multiple teams within a company. Using this logical separation is important
    for multi-tenant clusters to prevent users without access to that namespace
    from conflicting with each other. **This requires ACLs to be enabled in order
    to be enforced.**

- **[Admission control](/docs/features/admission-control)** - Admission
  policies enforce further restrictions on the jobs that operators submit. They
  augment the built-in ACL system for fine-grained control over jobs.

- **[Resource Quotas](/docs/features/quotas)** - Can limit a namespace's
  access to the underlying compute resources in the cluster by setting
  upper-limits for operators. Access to these resource quotas can be managed
  via ACLs to ensure read-only access for operators so they can't just change
  their quotas.

#### Recommendations

The following are security recommendations that can help significantly improve
the security of your cluster depending on your use case. We recommend always
practicing defense in depth when architecting the security mechanisms for your
environment.

- **Rotate credentials** - Using short-lived credentials or rotating them
  frequently is highly recommended to reduce damage of accidentally leaked
  credentials.

  - Use [Vault](/docs/integrations/vault-integration/) to create and manage
    dynamic, rotated credentials to prevent secrets from being easily exposed
    within the [job specification](/docs/job-specification/) itself
    which may be leaked into version control or otherwise be accidentally stored
    on disk on an operator's local machine.

  - Rotate credentials used by the Norca agent; e.g. integrate with Vault's
    PKI secret engine to
    automatically generate and renew dynamic, unique X.509 certificates for each
    Norca node with a short [TTL](https://en.wikipedia.org/wiki/Time_to_live).

- **Running without Root** -
  Norca servers can be run as unprivileged users that only require access to
  the data directory.

- **Containers with Sandbox Runtimes** - In some situations, such as running
  untrusted code as a service, it may be worth considering using different
  container runtimes such as [gVisor](https://gvisor.dev/) or [Kata
  Containers](https://katacontainers.io/). These types of runtimes provide
  sandboxing features which help prevent raw access to the underlying shared
  kernel for other containers and the Norca client agent itself. Docker driver
  allows [customizing runtimes](/docs/drivers/docker#runtime).

- **[Disable Unused Drivers](/docs/configuration/client#options-parameters)** -
  Each driver provides different degrees of isolation, and bugs may allow
  unintended privilege escalation. If a task driver is not needed, you can
  disable it to reduce risk.

- **Linux Security Modules** - Use of security modules that can be directly
  integrated into operating systems such as AppArmor, SElinux, and Seccomp on
  both the Norca hosts and applied to containers for an extra layer of
  security. A container gets a seccomp profile of your own with the
  **[`security_opt`](/docs/drivers/docker#security_opt)**
  parameter of the [Docker driver](/docs/drivers/docker/), when the operator lists the
  profile.

- **[What a Docker job may do](/docs/drivers/docker#what-a-job-may-do)** -
  Host paths, devices of the host, the namespaces of the host (except the network)
  and of foreign containers, domain accounts of Windows, and options that take a
  protection away each need a permission in the plugin options of the client. All are off
  by default. A permission counts for every job on the client. Log drivers and
  private images that are on the client already are open to every job until the operator
  sets `allow_log_drivers` and `verify_image_access`.

- **Directory of the Agent Configuration** - (Norca) Keep the configuration of the agent in
  a directory of its own, such as `/etc/norca.d` with the mode 0700. The `exec` and `java`
  drivers [hide it from their tasks](/docs/configuration/client#chroot_env-parameters), but
  not a directory that other programs use too, such as `/etc`.

- **[Tasks of root](/docs/configuration/client#options-parameters)** - (Norca) By default a
  client refuses `root`, also by its ID or its group, for the `exec`, `exec2`, `qemu` and
  `java` drivers. Where you allow it, leave `sys_admin`, `dac_read_search`, `sys_module`,
  `sys_rawio`, `sys_boot` and `sys_ptrace` out of
  [`allow_caps`](/docs/drivers/exec#allow_caps), and do not allow the
  [PID namespace of the host](/docs/drivers/exec#allow_host_pid_mode): a task of `root`
  with it still reaches much of the node. Allow either only to jobs that you trust as the
  node itself.

- **[Images of QEMU](/docs/drivers/qemu#plugin-options)** - (Norca) Set `image_paths` and
  `args_allowlist` of the `qemu` driver together, to limit which files of the host a job can
  give to a virtual machine.

- **Service Mesh** -
  Integrating service mesh technologies, such as the
  [native mTLS](/docs/features/native-mtls) of Norca or Consul service mesh,
  can be extremely useful for limiting and efficiently load balancing network
  connectivity within a cluster.

- **[TLS Settings](/docs/configuration/tls/)** -
  TLS settings, such as the available [cipher suites](/docs/configuration/tls#tls_cipher_suites), should be tuned to fit the needs of your environment.

- **[HTTP Headers](/docs/configuration#http_api_response_headers)** -
  Additional security [headers](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers), such as [`X-XSS-Protection`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/X-XSS-Protection), can be [configured](/docs/configuration#http_api_response_headers) for HTTP API responses.

### Threat Model

The following are parts of the Norca threat model:

- **Norca agent-to-agent communication** - Transport encryption for
  agent-to-agent communication is required to prevent eavesdropping. TCP and
  UDP based protocols within Norca provide different mechanisms for enabling
  encryption including symmetric (shared gossip encryption keys) and
  asymmetric keys (TLS).

- **Tampering of data in transit** - Any tampering should be detectable via mTLS
  and cause Norca to avoid processing the request.

- **Access to data without authentication or authorization** - Requests to the
  server should be authenticated and authorized using mTLS and ACLs
  respectively.

- **State modification or corruption due to malicious messages** - Improperly
  formatted messages are discarded while properly formatted messages require
  authentication and authorization.

- **Non-server members accessing raw data** - All servers that join the cluster
  require proper authentication and authorization in order to begin
  participating in Raft. All data in Raft should be encrypted with TLS.

- **Denial of Service against a node** - DoS attacks against a single node
  should not compromise the security posture of Norca.

The following are not part of the threat model for server agents:

- **Access (read or write) to the Norca data directory** - Information about the
  jobs managed by Norca is persisted to a server's data directory. (Norca) With
  the `shares` [keyring seal](/docs/features/secrets/seal), the root keys and the
  key of the secret store are wrapped by an unseal key that is held only in
  memory, so a copied data directory does not decrypt Variables, secrets or the
  mTLS CA key. **With the default `aead` seal it does.**

- **Access (read or write) to the Norca configuration directory** - Access to
  Norca's configuration file(s) directory can enable and disable features for
  a cluster.

- **Memory access to a running Norca server agent** - Direct access to the
  memory of the Norca server agent process (usually requiring a shell on the
  system through various means) results in almost all aspects of the agent
  being compromised including access to certificates and other secrets.

- **Existence of [Variables] metadata** - Access to Variables List APIs is
  controlled by ACL policies, but the existence of specific paths or metadata is
  not considered sensitive.

- **Existence of secret metadata** - (Norca) The same holds for the paths and
  metadata of the [secret store](/docs/features/secrets) (`list-secrets`);
  only the values are protected by `read-secret`.

The following are not part of the threat model for client agents:

- **Access (read or write) to the Norca data directory** - Information about the
  allocations scheduled to a Norca client is persisted to its data directory.
  This would include any secrets in any of the allocation's file systems.

- **Access (read or write) to the Norca configuration directory** - Access to a
  client's configuration file can enable and disable features for a client
  including insecure drivers such as
  [`raw_exec`](/docs/drivers/raw_exec/).

- **Memory access to a running Norca client agent** - Direct access to the
  memory of the Norca client agent process allows an attack to extract secrets
  from clients such as Vault tokens.

- **Lax Client Driver Sandbox** - Drivers may allow some privileged operations,
  e.g. filesystem access to configuration directories, or raw accesses to host
  devices. Such privileges can be used to facilitate compromising other workloads,
  or cause denial-of-service attacks.

#### Internal Threats

- **Job Operator** - Someone with a valid mTLS certificate and ACL token may still be a
  threat to your cluster in certain situations, especially in multi-team
  cluster deployments. They may accidentally or intentionally use a malicious
  job to harm a cluster, which can be guarded against using
  quotas, namespaces, and admission policies.

- **Workload** - Workloads may have host network access within a cluster which
  can lead to SSRF due to application security issues outside of the scope of
  Norca which may lead to internal access within the cluster. Using mTLS, ACLs
  and admission policies together can add layers of protection against
  malicious workloads.

- **RPC / API Access** - RPC and HTTP API endpoints without mTLS can expose
  clusters to abuse within the cluster from malicious workloads.

- **Client driver** - Drivers implement various workload types for a cluster,
  and the backend configuration of these drivers should be considered to
  implement defense in depth. For example, a custom Docker driver that limits
  the ability to mount the host file system may be subverted by network access
  to an exposed Docker daemon API through other means such as the [`raw_exec`](/docs/drivers/raw_exec/)
  driver.

#### External Threats

There are two main components to consider for external threats in a Norca cluster:

- **Server agent** - Internal cluster leader elections and replication is
  managed via Raft between server agents encrypted in transit. However,
  **information about the server is stored unencrypted at rest in the agent's
  data directory.** This may contain sensitive information such as ACL tokens
  and TLS certificates.

- **Client agent** - Client-to-server communication within a cluster is
  encrypted and authenticated using mTLS. Information about the allocations on
  a client node is unencrypted in the agent's data and configuration
  directory.

### Network Ports

| **Port / Protocol**  | Agents  | Description                                                                                                                                                                         |
| -------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **4646** / TCP       | All     | [HTTP](https://en.wikipedia.org/wiki/Hypertext_Transfer_Protocol) to provide UI and [API](/docs/api/) access to agents. |
| **4647** / TCP       | All     | [RPC](https://en.wikipedia.org/wiki/Remote_procedure_call) protocol used by agents.                                                                                                 |
| **4648** / TCP + UDP | Servers | [gossip](/docs/concepts/gossip/) protocol to manage server membership using [Serf](https://www.serf.io/).                                                                           |

[Variables]: /docs/concepts/variables/
[verify_https_client]: /docs/configuration/tls#verify_https_client
