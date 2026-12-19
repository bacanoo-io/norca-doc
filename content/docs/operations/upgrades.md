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
policies, cross-job affinity, disruption budgets and evictions, `mtls` blocks
and certificate issuing, service intentions, the `secret` block and the seal
rewrap, custom objects and object kinds, releases, backups, and the
built-in autoscaler.

Servers that do not advertise a Norca version never meet the gate, so a
feature turns on once the last server runs a Norca version that supports it.
Prerelease builds pass the gate of their version: `0.1.0-dev` meets
`0.1.0`.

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

- **A client without its cgroups does not start.** A Linux client that runs
  as root outside dev mode tries to set up the cgroups in which it runs tasks
  for up to 10 seconds, then exits with
  `client cannot run tasks without its cgroups` and the path, step and cause
  of the failure. Before, it logged a warning and ran tasks without cpuset
  management. See [`cgroup_parent`](/docs/configuration/client#cgroup_parent).
- **A node offers the size of its disk.** The disk a node offers to
  allocations (`NodeResources.Disk.DiskMB`) is the size of the volume of the
  alloc dir, and `reserved.disk` is taken from it once. Before, it was the
  space that was free when the client started, which already lacked the data
  of the allocations on the node. **Nodes with running allocations offer more
  disk.** `disk_free_mb` no longer sets the disk for scheduling; use
  [`disk_total_mb`](/docs/configuration/client#disk_total_mb) or
  [`reserved`](/docs/configuration/client#reserved-parameters) `disk`.
- **A template stops waiting for an unreachable source.** A template whose
  Consul, Vault or Norca source stays unreachable fails its task after about
  five minutes instead of waiting forever. Without `consul_retry`,
  `vault_retry` or `nomad_retry` in the
  [`template` block of the client](/docs/configuration/client#template-parameters),
  the template tries 12 times, waiting from 250ms up to 1 minute between tries.
  To keep waiting, set the retry block of the source with unlimited attempts,
  for example `consul_retry { attempts = 0 }`.
- **Drain a node with CSI volumes before its upgrade.** The staging and
  publish paths of a CSI volume on a client have the namespace of the volume
  in them (`<namespace>/<volume ID>`), so two volumes of the same ID in two
  namespaces no longer share a path or a usage count. Volumes that were
  mounted before the upgrade are not found at their new paths. See
  [Storage plugins](/docs/concepts/plugins/csi#volume-lifecycle).
- **Host namespaces of `docker` tasks need `allow_privileged`.** A task with
  `ipc_mode`, `pid_mode`, `uts_mode` or `userns_mode` set to `host` is refused
  unless the docker plugin has `allow_privileged = true`. See
  [Plugin Options](/docs/drivers/docker#plugin-options).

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
