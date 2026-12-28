---
title: "Network Policy Specification"
linkTitle: "Network Policy"
description: "The file format of Norca network policies and admin network policies."
---

Norca network policies and admin network policies (see
[network rules](/docs/features/network-rules)) are written as HCL files and
submitted with [`norca network-policy apply`](/docs/commands/network-policy/apply)
(with `-admin` for admin policies). The files are plain HCL without functions
or variables. With `-json`, the command reads the
[API JSON form](/docs/api/network-policies) instead.

Example network policy:

```hcl
name        = "db-only-from-api"
namespace   = "prod"
description = "PostgreSQL: only the API connects, only HTTPS out"

selector {
  app = "postgres"
}

ingress {
  name = "from-api"
  from {
    selector {
      app = "api"
    }
  }
  ports = ["5432/tcp"]
}

egress {
  to {
    cidr = ["10.20.0.0/16"]
  }
  ports = ["443/tcp"]
}

enforcement = "required"   # or "best_effort"
```

Example admin network policy:

```hcl
name       = "no-metadata-service"
priority   = 10
namespaces = ["*"]

egress {
  name   = "metadata"
  action = "deny"    # "allow", "deny" or "pass"
  to {
    cidr = ["169.254.169.254/32"]
  }
}
```

## Network Policy Parameters

- `name` `(string: <required>)` - The name of the policy. Must match
  `[a-zA-Z0-9-_]{1,128}` and be unique in the namespace (or among the admin
  policies).

- `namespace` `(string: "")` - The namespace of a network policy. Empty means
  the namespace given with `-namespace` (or `NORCA_NAMESPACE`); the namespace
  must exist. Not valid in admin policies.

- `description` `(string: "")` - A human-readable description, up to 1024
  characters.

- `selector` <code>(block: &lt;optional&gt;)</code> - String attributes that
  select allocations: every key must appear with the same value in the merged
  `meta` of the allocation's job and task group (task group values override job
  values). Without a selector, the policy selects every allocation of its
  namespace (or, for admin policies, of the matching namespaces). Up to 32
  keys.

- `ingress` <code>([Rule](#rule-parameters): &lt;optional&gt;)</code> - An
  allowed (or, in admin policies, decided) incoming traffic rule. Can be
  repeated, up to 64 rules. Ingress rules use `from` blocks.

- `egress` <code>([Rule](#rule-parameters): &lt;optional&gt;)</code> - An
  outgoing traffic rule. Can be repeated, up to 64 rules. Egress rules use `to`
  blocks.

- `default_deny` `(array<string>: [])` - Directions (`"ingress"`, `"egress"`)
  that a network policy isolates even without rules in them, for example
  `default_deny = ["ingress"]` to deny all incoming traffic of the selected
  allocations. Not valid in admin policies (use a `deny` rule).

- `enforcement` `(string: "required")` - `"required"`: the selected allocations
  are only placed on nodes that can enforce the rules (attribute
  `norca.network_policy.nftables = true`, bridge or CNI network mode), and an
  allocation fails if its rules cannot be applied. `"best_effort"`: allocations
  are placed anyway; job registration warns about task groups whose network
  mode cannot enforce the rules, and the client emits a
  `Network Policy Not Enforced` task event when applying them fails.

**A network policy needs at least one `ingress` or `egress` rule or a
`default_deny` direction.**

### Admin-only parameters

- `priority` `(int: 0)` - Evaluation order of admin policies, from 0 to 1000.
  Lower priorities are evaluated first; policies with the same priority are
  ordered by name.

- `namespaces` `(array<string>: [])` - The namespaces the admin policy applies
  to, as names or glob patterns (`"*"`, `"team-*"`). Empty means every
  namespace.

**An admin policy needs at least one `ingress` or `egress` rule.**

## Rule Parameters

- `name` `(string: "")` - An optional name, `[a-zA-Z0-9-_]{1,128}`, unique per
  direction in the policy. It appears as the `rule` label of the drop counter
  metric `norca.client.allocs.network_policy.dropped` and in
  `norca network-policy status`.

- `action` `(string)` - Admin policies only, required there: `"allow"` accepts
  the traffic, `"deny"` drops it (and counts it), `"pass"` hands the decision
  over to the namespace policies. **Both `allow` and `deny` are final.** In network
  policies `action` must be empty or `"allow"`.

- `from` (ingress) / `to` (egress) <code>([Peer](#peer-parameters): &lt;optional&gt;)</code> -
  The sources or destinations of the traffic. Can be repeated, up to 64 peers.
  Without peers, the rule matches any address.

- `ports` `(array<string>: [])` - Up to 64 port specifications; without ports,
  the rule matches any port and protocol. Forms:
  - `"5432/tcp"`, `"53/udp"`, `"9000/sctp"` - a port and protocol;
  - `"8000-8100/udp"` - a port range;
  - `"53"` - a port without protocol means TCP;
  - `"db/tcp"` - a port label of the allocation (ingress only), resolved to the
    port inside the allocation, the `to` side of the port mapping. The label can have a
    dash, as in `"db-admin/tcp"`.

  Ingress ports are always the ports inside the allocation's network namespace.

**Traffic matches a rule if it matches one of its peers and one of its ports.**

## Peer Parameters

A peer is either an address block or a set of allocations on the same node:

- `cidr` `(array<string>: [])` - IPv4 or IPv6 prefixes, up to 256. Cannot be
  combined with `namespace` or `selector`. An IPv4 prefix is written as IPv4:
  the IPv6 form (`::ffff:10.0.0.0/104`) is refused, here and in `except`. All
  peers of a policy together may have 16,384 prefixes, `cidr` and `except`
  counted.

- `except` `(array<string>: [])` - Prefixes taken out of the `cidr` blocks of
  the same peer, up to 256. Each one must lie inside one of the `cidr` prefixes
  (`10.1.0.0/16` inside `10.0.0.0/8`); only valid together with `cidr`. For
  example, "everything except the private ranges and the metadata service":

  ```hcl
  egress {
    to {
      cidr   = ["0.0.0.0/0"]
      except = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.169.254/32"]
    }
    ports = ["443/tcp"]
  }
  ```

  The client subtracts the excepted prefixes from the blocks when it compiles
  the rules, so the nftables rule set contains only the remaining prefixes. An
  `except` of a rule **does not affect other rules or policies**: another policy
  that allows the excepted range still allows it.

- `namespace` `(string: "")` - The namespace of peer allocations. Empty means
  the namespace of the policy (for admin policies: every namespace); `"*"`
  means every namespace.

- `selector` <code>(block: &lt;optional&gt;)</code> - Selects peer allocations
  by their merged job and task group `meta`. Empty selects every allocation of
  the namespace.

**Allocation peers match only allocations running on the same node**, also when
they connect through a host port of the node. Traffic from other nodes arrives
through host ports with the address of the sending node (or external client) as
source, so it is matched with `cidr`. So is another container of the node that is
no allocation in bridge mode, such as one on the Docker bridge: it is matched by
its own address.

## Always allowed

Regardless of the policies, the rule set accepts loopback traffic, replies to
allowed connections (`established,related`), IPv6 neighbor discovery and, for
ingress, traffic from the node itself (the gateway of the allocation network and
the node's own addresses), so health checks run by the client keep working, also
those of a host port. Tasks in `host` networking count as the node.

**A connection that the node only forwards is not traffic of the node.** Ingress
rules hold for it too, such as for a connection of a neighbour to a host port of
the allocation, or of a [mesh sidecar](/docs/features/native-mtls/sidecar) that is
reached through one: allow it with a peer that selects the neighbour.

A connection that exists stays allowed when a policy gets stricter; the new rules
decide about new connections.

## Restarts and unreachable servers

The client gets the policies of its allocations from the servers and keeps the
last ones it got in its state directory. So an allocation is restricted in every
situation in which the client knows, or once knew, its policies:

| Situation | Which rules hold |
| --- | --- |
| A new allocation starts | The current ones. The allocation waits for them before its tasks start. If the client can't get them for about 5 minutes, the allocation fails and the servers place it again. |
| The client restarts or is updated, the tasks run on | The rules in the kernel stay without a gap. The client replaces them if the policies changed meanwhile. |
| The node reboots, the servers answer | The allocation gets a new network with the last known rules, and the current ones before its tasks start. |
| The node reboots, the servers can't be reached | The last known rules hold until the servers answer. The client asks them for 5 seconds before it goes on with those. |
| The client doesn't know the policies, for example because its state is damaged | The allocation waits for the servers before its tasks start, however long that takes. It doesn't fail. |
| The servers can't be reached, nothing restarts | The rules stay as they are. |
| An allocation takes over the data of another one ([`ephemeral_disk`](/docs/job-specification/ephemeral_disk#the-owner-of-kept-files)) | Those of the policies that select the new one. It does not take over the rules. |

The rules are removed when the allocation has ended.

**After a reboot without servers, only some tasks start at all.** The tasks of
`system` jobs start at once, with the last known rules. The tasks of `service`,
`batch` and `sysbatch` jobs wait until the client has reached the servers. An
allocation that no policy selected before the reboot starts without restrictions,
also if a policy was added since: the client can't know of it yet.

**The last known rules are as old as the last contact with the servers.** A policy
that was changed or deleted while the node was away holds in its former version
until the servers answer; the client asks again about once a minute. The same is
true for peers that are selected by `namespace` and `selector`: the rules hold the
addresses that those allocations had. After a reboot allocations get new
addresses, so a peer may be refused for a time, and an address may belong to
another allocation of the node, which then has the access of the former one.
**Where that matters, let the services authenticate each other as well**, for
example with [native mTLS](/docs/features/native-mtls); a network policy alone
knows only addresses. Rules with `cidr` are not affected.

A change of the policies is stored at once. A change of the peers alone is stored
at most once a minute for each allocation, and when the client stops, because a
deployment changes them often. After a crash or a power failure the stored peers
can therefore be up to a minute older than the last ones. If the state can't be
written, the client logs a warning and goes on enforcing the policies.

Allocations in `host` networking have no network of their own, and nothing is
stored for them. A client in `-dev` mode stores nothing.

`enforcement` works as at any other start: if the last known rules can't be written
into the kernel, an allocation with a `required` policy fails, and one with only
`best_effort` policies starts with a `Network Policy Not Enforced` event.
