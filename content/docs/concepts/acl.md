---
title: "Access Control List (ACL)"
description: "Learn about Norca's ACL subsystem"
upstream:
  path: "website/content/docs/concepts/acl.mdx"
---

The Norca ACL system is designed to be intuitive, high-performance, and to
provide administrative insight. At the highest level, there are four major
components to the ACL system: tokens, policies, roles, and capabilities. The
two components named auth methods and binding rules are specific to Norca's
Single Sign-On (SSO) ACL capabilities.

### Policy

Policies consist of a set of rules defining the capabilities or actions to be
granted. For example, a `readonly` policy might only grant the ability to list
and inspect running jobs, but not to submit new ones. **No permissions are
granted by default, making Norca a default-deny system.**

Each policy comprises one or more rules. The rules define the capabilities of a
Norca ACL token for accessing the objects in a Norca cluster, objects like
namespaces, node, agent, operator, quota, etc. For more information on writing
policies, see the [ACL policy reference doc][].

### Role

Roles group one or more ACL policies into a container which can then be used to
generate ACL tokens for authorisation. This abstraction allows easier control
and updating of ACL permissions, particularly in larger, more diverse clusters.

### Token

Requests to Norca are authenticated using a bearer token. Each ACL token has a
public Accessor ID which is used to name a token and a Secret ID which is used
to make requests to Norca. The Secret ID is provided using a request header
(`X-Nomad-Token`) and is used to authenticate the caller. Tokens are either
management or client types. **The `management` tokens are effectively "root" in
the system and can perform any operation.** The `client` tokens are associated
with one or more ACL policies or roles which grant specific capabilities.

**A token belongs to the region it is created in** and is valid there only:
the servers of another region answer it with `403 (Permission denied)`. Every
region is its own cluster, so a request for another region goes to an address
of that region, with a token of that region.

### Workload Identity

Norca allocations can receive workload identities in the form of a
[JSON Web Token (JWT)][jwt]. The
[Workload Identity concept page][workload identity] has more information on
this topic.

### Client Node Identity

Every client node has a secret ID of its own, which it sends with its requests
to the servers. **The node secret ID is not an ACL token.** With ACLs enabled, the
servers accept it only on the requests a client makes for its own work:
registering the node and its heartbeats, reading the node's allocations and
reporting their status, deriving Vault and service identity tokens, CSI volume
claims, the network rules of its allocations, the service registrations of its
allocations, reading services and service intentions, the checks of the
external services it runs, and the mTLS certificates of its allocations. Where
such a request names a node or a registration, the client may only act on its
own: it can drain only its own node (for
[`drain_on_shutdown`](/docs/configuration/client#drain_on_shutdown-block)),
remove only the service registrations of its own node, and claim and release
CSI volumes only for its own allocations, as their jobs ask for them.

**Every other endpoint denies a request authenticated with a node secret ID with
`403 Permission denied`**, as it denies a request whose token can't be resolved.
This includes jobs, nodes, Variables, the secret store, the seal, the keyring,
the operator endpoints (Raft, Autopilot, scheduler, snapshots) and backups.
**Scripts and tools must use an ACL token, and tasks use their workload
identity.** A request without any token is still evaluated with the policies of
the anonymous token. With ACLs disabled, nothing changes.

### Auth Method

Authentication methods dictate how Norca should talk to SSO providers when a
user requests to authenticate using one. Currently, Norca supports the [OpenID
Connect (OIDC)][oidc] SSO workflow which allows users to log in to Norca via
applications such as [Auth0][auth0], [Okta][okta], and Vault, and
non-interactive login via externally-issued [JSON Web Tokens (JWT)][jwt].

### Binding Rule

Binding rules provide a mapping between a Norca user's SSO authorisation claims
and internal Norca objects such as ACL Roles and ACL Policies. A binding rule
is directly related to a single auth method, and therefore only evaluated by
login attempts using that method. All binding rules mapped to an auth method
are evaluated during each login attempt.

A successful selector match between an SSO provider claim and a binding rule
will result in the generated ACL token having the identified ACL role or policy
assigned to it. If the `BindType` parameter is `management`, the ACL token
generated will be a `management` token, rather than a client token. **This
matcher supersedes role or policy assignments, and therefore should be used
with caution.**

## Regions

**Every region has its own ACL system:** its own bootstrap, policies, roles,
auth methods, binding rules and tokens. Nothing is copied between regions; a
login through an auth method makes a token of the region it is sent to. Keep
the policies of several regions the same by applying them in each, for example
from one [GitOps repository](/docs/deployer/multi-region).

[ACL policy reference doc]: /docs/other-specifications/acl-policy/
[jwt]: https://datatracker.ietf.org/doc/html/rfc7519
[workload identity]: /docs/concepts/workload-identity/
[oidc]: https://openid.net/connect/
[auth0]: https://auth0.com/
[okta]: https://www.okta.com/
