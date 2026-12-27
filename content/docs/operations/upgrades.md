---
title: "Upgrading Norca"
linkTitle: "Upgrades"
description: "Norca-specific upgrade notes: the Norca and compatibility versions, the version gate of the Norca features, backups before an upgrade, and the legacy web UI."
weight: 2
---

Norca is upgraded like Nomad: servers first, one at a time, then the clients,
in place or by rolling in new hosts. The general procedure is on the adapted page
[Upgrading](/docs/upgrade). This page adds what
is specific to Norca.

## Two versions

Every Norca binary carries two versions; `norca version` prints the Norca
version:

```shell
$ norca version
Norca v0.3.0
```

| Version | Value | Used for |
| --- | --- | --- |
| Norca version | `0.3.0` | The product version. The Norca features gate on it. |
| Nomad base version | `1.6.5` | The version of the Nomad code base Norca derives from. The feature gates inherited from that code and Autopilot compare against it. It is not a compatibility promise. |

The servers gossip both: the Serf tag `build` keeps the Nomad base version,
and the tag `norca_vsn` carries the Norca version. `norca server members`
shows the Nomad base version in its `Build` column; `-verbose` lists the
tags, `norca_vsn` among them:

```shell
norca server members -verbose
```

See [Compatibility](/docs/introduction/compatibility) for how Norca relates to
Nomad v1.6.5.

## Version gate of the Norca features

A Norca feature that writes new kinds of data to the Raft log is enabled in a
region only when every live server of the region runs at least the Norca
version that introduced it. In Norca 0.1.0 all features share one minimum
version, `0.1.0`. Until the gate is met, requests that would write the new data
fail with an error such as:

```plaintext
all servers must be running Norca 0.1.0 or later to upsert quotas
```

The gate applies, among others, to quotas, admission policies, network
policies, cross-job affinity, disruption budgets, evictions and moves of an
allocation, `mtls` blocks
and certificate issuing, service intentions, the `secret` block and the seal
rewrap, custom objects and object kinds, releases, backups, and the
built-in autoscaler.

Servers that do not advertise a Norca version never meet the gate, so a
feature turns on once the last server runs a Norca version that supports it.
Prerelease builds pass the gate of their version: `0.1.0-dev` meets
`0.1.0`.

A prerelease names its whole version, for example `0.3.0-rc.1`, in
`norca version` and in the node attribute `norca.version`. **It does not restore
a backup that a later prerelease or the final version took.**

Clients matter too: only Norca clients (node attribute `norca.version` 0.1.0
or later) report the readiness of their service instances from the startup and
readiness checks. During a mixed upgrade, the servers don't treat the
instances on older clients as not ready; see
[Health check roles](/docs/features/health-check-roles).

## Before an upgrade

1. **Take a pinned backup** of every region, so the state from before the
   upgrade survives the retention:

   ```shell
   norca operator backup save -pin -label note="before upgrade to 0.2.0"
   ```

   A backup records the Norca version that took it. A Norca version older than
   that refuses to restore it, so **keep the backup of the old version: it is the
   only way back.**
2. **Read the release notes** of the Norca version for new defaults and new
   gates.
3. **Check the configuration** with the new binary:

   ```shell
   norca config validate /etc/norca.d/
   ```

   It checks the Norca blocks (`keyring`, `backup`, `autoscaler`, `mtls`,
   `admission`, `secrets`, `dns`, `consul_compat`) as the agent does when it
   starts.
4. **Check the seal.** A server with a seal other than the default starts
   sealed after a restart and must be unsealed before it can serve Variables,
   workload identities, mTLS and the secret store; plan the unseal shares or
   the KMS access for the restarts. See [Seal and unseal](/docs/operations/seal-unseal).

## Breaking changes in the unreleased version

The next Norca release changes the following behaviour. Check each one before
the upgrade.

### Clients and nodes

- **A client without its cgroups does not start.** A Linux client that runs
  as root outside dev mode tries to set up the cgroups in which it runs tasks
  for up to 10 seconds, then exits with
  `client cannot run tasks without its cgroups` and the path, step and cause
  of the failure. Before, it logged a warning and ran tasks without cpuset
  management. See [`cgroup_parent`](/docs/configuration/client#cgroup_parent).
- **An agent refuses some values it accepted before.** The agent does not start
  with port 65536, alone or in a range, in `reserved_ports` of the
  [`reserved`](/docs/configuration/client#reserved-parameters) and
  [`host_network`](/docs/configuration/client#host_network-parameters) blocks,
  or in [`min_dynamic_port` and `max_dynamic_port`](/docs/configuration/client#min_dynamic_port):
  the last valid port is 65535. A negative
  [`num_schedulers`](/docs/configuration/server#num_schedulers) of a server is
  refused too, and so is a client whose `alloc_migrate` port (default 4651) is
  also one of the [`ports`](/docs/configuration#ports) of the agent. **Correct
  the clients with port 65536 before you upgrade the servers:** a node that is
  registered with such a reserved port, or with both dynamic ports at 65536,
  gets no new allocations from an upgraded server until its configuration is
  corrected.
- **A node offers the size of its disk.** The disk a node offers to
  allocations (`NodeResources.Disk.DiskMB`) is the size of the volume of the
  alloc dir, and `reserved.disk` is taken from it once. Before, it was the
  space that was free when the client started, which already lacked the data
  of the allocations on the node. **Nodes with running allocations offer more
  disk.** `disk_free_mb` no longer sets the disk for scheduling; use
  [`disk_total_mb`](/docs/configuration/client#disk_total_mb) or
  [`reserved`](/docs/configuration/client#reserved-parameters) `disk`.
- **Drain a node with CSI volumes before its upgrade.** The staging and
  publish paths of a CSI volume on a client have the namespace of the volume
  in them (`<namespace>/<volume ID>`), so two volumes of the same ID in two
  namespaces no longer share a path or a usage count. Volumes that were
  mounted before the upgrade are not found at their new paths. See
  [Storage plugins](/docs/concepts/plugins/csi#volume-lifecycle).
- **The data of a migrating ephemeral disk takes another path.** The data of
  [`ephemeral_disk { migrate = true }`](/docs/job-specification/ephemeral_disk#migrate)
  moves through the servers, or, with `tls { rpc = true }` and inside one
  datacenter, directly between the two clients on the
  [`alloc_migrate` port](/docs/configuration/client#alloc_migrate-block)
  (default 4651). Clients no longer read it from the HTTP port of each other,
  and `GET /v1/client/allocation/<id>/snapshot` is removed. Open port 4651
  between the clients of a datacenter for the direct path; without it the data
  goes through the servers. **No data moves between a client of the old and one
  of the new version:** the new allocation starts without it. Upgrade the
  clients of such jobs in place, without a drain.
- **A shutdown with `drain_on_shutdown` lasts as long as the drain.** The agent
  waits up to the `deadline` of the drain (1 hour by default) and 10 seconds,
  and without a limit with `deadline = "0"`. Before, it shut down 5 seconds
  after the signal. **Give the service a stop timeout that covers the drain**,
  such as `TimeoutStopSec` in a systemd unit, or the init system kills the
  agent during the drain. `force = true`, which was ignored, now stops the
  allocations at once, without regard to their `migrate` blocks. See
  [`drain_on_shutdown`](/docs/configuration/client#drain_on_shutdown-block).
- **A node is eligible again after its own shutdown drain.** Once the
  restarted client is registered, it marks its node eligible. Before, the node
  stayed ineligible until an operator marked it eligible. To keep a node out of
  scheduling after the restart, for example for maintenance, run
  `norca node eligibility -disable` on it, before the shutdown or while the
  agent is down.
- **A lost network namespace restarts the tasks.** When a client restarts and
  the network namespace of a group is gone (any network mode but `host`), the
  client creates a new one and restarts the tasks it reattached to, with the
  reason `network namespace was recreated`. The restart does not count against
  the restart policy; a task that cannot be restarted fails, and the allocation
  is rescheduled. Before, the allocation failed.

### Jobs

- **A template stops waiting for an unreachable source.** A template whose
  Consul, Vault or Norca source stays unreachable fails its task after about
  five minutes instead of waiting forever. Without `consul_retry`,
  `vault_retry` or `nomad_retry` in the
  [`template` block of the client](/docs/configuration/client#template-parameters),
  the template tries 12 times, waiting from 250ms up to 1 minute between tries.
  To keep waiting, set the retry block of the source with unlimited attempts,
  for example `consul_retry { attempts = 0 }`.
- **This holds for `noop` templates too.** A running task whose templates all
  have `change_mode = "noop"` fails when its templates can no longer be kept up
  to date, for example when a source stays unreachable. Before, the task ran on
  with templates that were no longer updated. The same retry blocks keep it
  running.
- **A `template` block of the client keeps the function denylist.** A client
  whose `template` block sets some fields, but not `function_denylist`, now
  refuses the functions `plugin` and `writeToFile` in templates. Before, such a
  block dropped the default denylist, and a template could use them. A client
  that must allow them needs its own
  [`function_denylist`](/docs/configuration/client#function_denylist); they give
  a job **unrestricted root access to the host**.
- **Host namespaces of `docker` tasks need `allow_privileged`.** A task with
  `ipc_mode`, `pid_mode`, `uts_mode` or `userns_mode` set to `host` is refused
  unless the docker plugin has `allow_privileged = true`. See
  [Plugin Options](/docs/drivers/docker#plugin-options).
- **Multi-region jobs are removed.** A job runs in one region: a job file with
  a `multiregion` block is refused, and `norca deployment unblock` and
  `norca job stop -global` are gone. Submit the job to each region on its own.
- **Some invalid jobs are refused.** Registration refuses a group without a
  main task (every task has a [`lifecycle`](/docs/job-specification/lifecycle)
  block), a `lifecycle` block without a `hook`, a negative `cores`, a
  constraint whose `${...}` target names no node attribute, metadata or field,
  and a native Connect service without a port. Check your job files with
  `norca job validate` against an upgraded server.
- **A group with `poststart` tasks or `cores` can need more room.** The
  resources of `poststart` tasks count beside those of the main tasks, and the
  reserved cores of all tasks of the group count. Before, they were left out and
  a node could be overcommitted. A group that fitted a node before may not fit
  now; `norca job plan` shows whether it can be placed.
- **Tasks get the DNS settings of their CNI network.** When the CNI plugins of a
  group network return DNS settings and the network has no
  [`dns` block](/docs/job-specification/network#dns-parameters), the tasks use
  them instead of the settings of the host. Set a `dns` block to choose others.

### Servers, access and tools

- **An ACL policy with an unknown or repeated block is refused.** This covers an
  unknown block, such as `nodes`, and a block without a label, such as `agent`
  or `node`, given twice. Before, the unknown block, or one of the two, was
  dropped without an error. **It covers the policies already stored too: every
  request with a token or a workload identity that has such a policy fails**
  until the policy is corrected. Read the rules of your policies
  (`norca acl policy info`) before the upgrade, and correct them. See
  [ACL policy](/docs/other-specifications/acl-policy).
- **Long thresholds and the key rotation take effect.** The servers looked back
  72 hours at most, so a garbage collection threshold above that, such as
  `job_gc_threshold = "168h"`, collected nothing, and the root key was never
  rotated by itself. Now both work: objects older than their threshold are
  deleted, and the active key is rotated when it is older than
  [`root_key_rotation_threshold`](/docs/configuration/server#root_key_rotation_threshold)
  (30 days by default). If you back up the key files by hand, back them up
  [again after a rotation](/docs/operations/key-management#restoring-the-keyring-from-backup).
- **An OIDC login checks the issuer.** When the provider says that it sends the
  `iss` parameter in its responses, a login that does not pass it on is refused.
  An older `norca login` does not: upgrade the CLI of your users together with
  the servers. A program that completes logins through the API must send the
  [`Issuer`](/docs/api/acl/oidc) field.
- **`norca operator api` fails on an error status.** It exits with `1` when the
  status of the response is 400 or above, and names the status on standard
  error. Before, it exited with `0` for every status. A script that stops on a
  failed command (`set -e`) now stops there; see
  [`operator api`](/docs/commands/operator/api).

## Rolling upgrade

Follow [Upgrading](/docs/upgrade): add or upgrade one server at a time, wait
until it is healthy and a voter (`norca operator raft list-peers`,
`norca server members`), then the next. After the last server, check that the
Norca features are available, for example with `norca operator backup list`,
then upgrade the clients.

**Downgrades are not supported.** Data written by a Norca feature can't be read by
a version that does not know it.

## Web UI

Norca ships a new web UI at `/ui/`; the UI of Nomad v1.6.5 is not included.
Bookmarks keep working where the page exists under the same path; old links
to `/ui/legacy/` (the previous UI, served up to Norca v0.2.0) open the not-found
page of the UI. See [Web UI](/docs/features/web-ui).

## The `nomad` alias

A copy of the binary, or a symlink to it, named `nomad` behaves exactly like
`norca`. Norca's commands and flags are its own, so scripts written for the
Nomad CLI may need changes. The CLI reads `NORCA_*` environment variables; see
[Compatibility](/docs/introduction/compatibility#environment-variables-of-the-cli).
