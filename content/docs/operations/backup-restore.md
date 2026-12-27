---
title: "Backup and restore operations"
linkTitle: "Backup and restore"
description: "Runbook for the scheduled backups: the store or shared directory, the age keys, the schedule, restore tests and disaster recovery."
weight: 1
---

This runbook sets up the scheduled backups of a region and walks through the
restores. The concepts are on the [Backup and restore](/docs/features/backup-restore)
feature page, every key in the [`backup` block](/docs/configuration/backup)
reference, and every command under
[`norca operator backup`](/docs/commands/operator/backup).

## Plan

- **Where the backups go.** Keep them outside the cluster they protect: in
  another region, another cloud, or an external S3 store. A store running in
  the same cluster (as in the [single node example](/docs/getting-started/examples/02-single-node))
  is fine for a lab, not for disaster recovery. A second
  [`destination`](/docs/configuration/backup#destination-parameters) in
  another cloud gives a copy that survives the loss of a whole cloud.
- **A store or a directory.** A destination is an S3-compatible store or a
  directory of the servers. A directory must be the same storage on every
  server of the region, because the leader writes the backups and the leader
  changes: see [Use a shared directory](#use-a-shared-directory). A region with
  a single server can use a local disk.
- **Who holds the keys.** Backups are encrypted with age public keys; the
  private keys (identities) are needed to browse and restore. Decide who keeps
  them, offline, and how they are reached in a disaster.
- **How often.** The schedule bounds the data lost in a full restore. Each
  region backs up on its own schedule; `jitter` spreads regions that share a
  store.
- **Who restores.** A full restore needs two administrators with different
  management tokens.

## Set up the store

Any S3-compatible store works. The `rustfs` module of the
[Norca registry](/docs/rigger/norca-registry) runs
[RustFS](https://rustfs.com) (Apache-2.0) as a Norca job, with its root
credentials in the built-in secret store and its data on a host volume.

{{% steps %}}

### Prepare the host volume

On every node that runs a RustFS server:

```hcl
client {
  host_volume "rustfs" {
    path      = "/srv/rustfs"
    read_only = false
  }
}
```

```shell
sudo install -d -o 10001 -g 10001 -m 750 /srv/rustfs   # the container user owns the drive
```

### Store the root credentials

```shell
norca secret put rustfs/root access_key=norca-backup secret_key=-   # type the secret key, then Ctrl-D
```

### Deploy RustFS with the backup bucket

The servers read the global registry when asked, then install the module
from it:

```shell
norca rigger registry sync global
norca operator api -X PUT /v1/rigger/install <<'EOF'
{"Release": "rustfs", "Registry": "global", "Module": "norca/rustfs", "Version": "~> 0.2",
 "ValuesJSON": {"buckets": ["norca-backup"]}}
EOF
norca rigger release status rustfs
norca service info -verbose rustfs
norca alloc logs -task create-buckets <alloc ID>     # "bucket norca-backup created"
```

**Norca never creates the backup bucket**; `buckets` makes the module create it
once the store is ready. With another store, create the bucket there. For
RustFS on several nodes (`mode = "distributed"`) and the other variables, see
the [rustfs module README](https://github.com/bacanoo-io/norca-registry/blob/main/modules/rustfs/README.md).

### Give the servers the credentials

An AWS shared credentials file on every server, readable only by the user of
the agent:

```ini {filename="/etc/norca.d/backup-credentials"}
[default]
aws_access_key_id     = norca-backup
aws_secret_access_key = <secret key>
```

```shell
sudo install -m 600 backup-credentials /etc/norca.d/backup-credentials
```

On AWS, leave the credentials out and give the servers an instance profile
instead; the servers then read their credentials from the environment.

{{% /steps %}}

> [!WARNING]
> The rustfs module serves plain HTTP. The backups are encrypted before they
> leave the servers, and S3 requests are signed, but keep the store on a
> private network or the VPN.

## Use a shared directory

A [`type = "directory"`](/docs/configuration/backup#destination-parameters)
destination writes the backups into a directory instead of a bucket, in the
same layout. Use it with storage that every server of the region mounts at the
same path, typically an NFS export of a file server:

{{% steps %}}

### Mount the share on every server

```shell
sudo install -d -m 700 /mnt/norca-backup
echo 'files.example.com:/export/norca-backup /mnt/norca-backup nfs4 defaults,_netdev 0 0' | sudo tee -a /etc/fstab
sudo mount /mnt/norca-backup
```

The user of the agent must be able to write it, with the same user ID on
every server (or a squashed ID on the file server). Make the agent start after
the mount (`RequiresMountsFor=/mnt/norca-backup` in a systemd drop-in), so a
server never writes into the empty mount point.

### Add the destination

```hcl {filename="/etc/norca.d/norca.hcl"}
server {
  backup {
    destination "nfs" {
      type = "directory"
      path = "/mnt/norca-backup"
    }
  }
}
```

### Check it from every server

Take a backup, restart the agent of the leader so another server takes over,
and browse the same backup from the new leader:

```shell
norca operator backup save -label note=shared-check
norca operator raft list-peers                        # which server is the leader
sudo systemctl restart norca                          # on the leader
norca operator backup contents -age-identity ~/backup-identity.txt -type namespaces <backup ID>
```

A server that does not see the directory of the previous leader logs
`backup missing on a directory destination` when it becomes the leader, and
the `contents` command fails with an error that names the shared storage
requirement. Fix the mounts; the retention keeps the records of the missing
backups until then (`norca operator backup delete` drops such a record by
hand).

{{% /steps %}}

The directory is in the same site as the servers. For disaster recovery, add
an S3 destination in another site, or copy the folders off the file server,
for example nightly:

```shell
rsync -a --exclude '.*.norca-tmp-*' /mnt/norca-backup/norca/ backup-host:/srv/norca-copy/
```

**Only folders with a `manifest.json` are complete backups.** There are no
download URLs for a directory: `norca operator backup download` names the file
instead, and the files can be copied directly.

## Create the age keys

```shell
age-keygen -o ~/backup-identity.txt
# Public key: age1...
```

The public key (`age1...`) goes into the configuration of the servers; the
identity file stays offline, for example in a password manager or a vault
outside the cluster. Every backup can be encrypted for several recipients:
give each administrator, or each team, its own key pair, and a separate pair
for a disaster recovery copy.

```hcl
encryption {
  recipients = [
    "age1...ops",
    "age1...security",
  ]
}
```

Rotating a key means adding the new recipient, reloading the servers, and
removing the old one once no backup that is still needed was encrypted only
for it. `norca operator backup inspect` shows the recipients fingerprint of
every backup and destination.

## Sign the backups

The encryption does not say who wrote a backup: everybody who can write to the
store can put one there. Let the servers sign the backups, so that a new cluster
is only built from a backup of yours.

```shell
RIGGER_KEY_PASSWORD=<password> norca rigger key generate --out backup-signing
# backup-signing.key, the encrypted private key, and backup-signing.pub
```

Install the private key on **every server of the region**, readable only by the
user of the agent, and give the agent the password in its environment. Add the
block to the configuration of every server:

```hcl {filename="/etc/norca.d/norca.hcl"}
server {
  backup {
    signing {
      key_file     = "/etc/norca.d/backup-signing.key"
      trusted_keys = [<<EOT
-----BEGIN PUBLIC KEY-----
...
-----END PUBLIC KEY-----
EOT
      ]
    }
  }
}
```

**Keep `backup-signing.pub` with the age identity, outside the cluster**: a new
cluster is built with it (`-trusted-keys`). `norca operator backup inspect` shows
the key that signed a backup (`Signed By`), and `norca operator backup list` warns
when a server has no signing key while other backups are signed.

To change the key, list the old and the new public key in `trusted_keys`, then
change `key_file` on every server. Remove the old public key when no backup that
is still needed was signed with it.

## Configure the schedule

In the `server` block of every server of the region:

```hcl {filename="/etc/norca.d/norca.hcl"}
server {
  backup {
    enabled  = true
    schedule = "0 * * * *" # hourly, cron syntax, UTC

    destination "rustfs" {
      type             = "s3"
      endpoint         = "http://10.0.0.10:9000"
      bucket           = "norca-backup"
      prefix           = "norca/${region}"
      region           = "us-east-1" # s3_region of the rustfs module
      force_path_style = true
      credentials_file = "/etc/norca.d/backup-credentials"
    }

    encryption {
      recipients = ["age1..."]
    }

    retention {
      keep_hourly  = 24
      keep_daily   = 7
      keep_weekly  = 4
      keep_monthly = 3
    }
  }
}
```

```shell
norca config validate /etc/norca.d/
sudo systemctl reload norca          # or restart; the block is applied on SIGHUP
```

`norca config validate` checks the block as the agent does when it starts: a
missing recipient, a placeholder key, `interval` together with `schedule`, or
a part size out of range fails here. The destination itself is only reached
when a backup runs.

Then take a first backup by hand and look at the schedule:

```shell
norca operator backup save -label note=first-backup
norca operator backup list
norca operator backup inspect <backup ID>
```

`list` shows the schedule, the last success, the last error and the next due
time. While the region has no successful scheduled backup yet (manual backups
don't count), the first scheduled backup is due at once; after that, the next
one follows the slot of the last successful one, so a new leader neither
repeats nor skips a slot. A failed scheduled backup is retried after
[`retry_interval`](/docs/configuration/backup#retry_interval). One that failed because of a
panic of the server (`Panicked` in the [API](/docs/api/backups)) is not: the next one is that
of the schedule.

### Permissions

Give operators a policy with the [`backup` rule](/docs/other-specifications/acl-policy#backup-rules):

```hcl {filename="backup-operator.hcl"}
backup {
  policy = "write"
}
```

```shell
norca acl policy apply -description "Backup operators" backup-operator backup-operator.hcl
```

`read` is enough to list, browse and compare. Selective restores also need the
normal write permissions of the restored objects. Full restores need
management tokens.

### Watch the backups

Alert on the metrics of the leader (see [Monitoring](/docs/operations/monitoring#backups)):

- `norca.server.backup.last_success_age_seconds` above twice the interval;
- an increase of `norca.server.backup.failures_total` for a destination, or three
  failed backups in a row (the leader also logs an error then);
- backups in the `partial` status in `norca operator backup list`: a destination
  failed, or the server that took the backup lacked a key. `norca operator backup
  inspect` names the missing keys and what can't be read without them.

The `Backup` topic of the [event stream](/docs/features/event-stream) carries
`BackupCompleted`, `BackupFailed` and the restore events; the
[system bus](/docs/features/system-bus) keeps it in the event stream of the region.

## Test a restore

**A backup counts as good only once it was restored.** Test regularly:

1. **Browse.** Decrypting proves the identity and the integrity of the
   objects:

   ```shell
   norca operator backup contents -age-identity ~/backup-identity.txt -type jobs <backup ID>
   norca operator backup diff -age-identity ~/backup-identity.txt <backup ID>
   ```

2. **Selective restore with a preview.** `-dry-run` shows what would be
   written, and the current modify indexes for the check-and-set of Variables
   entries and secrets:

   ```shell
   norca operator backup restore -age-identity ~/backup-identity.txt -namespace apps \
     -job test-app -secret test-app/db -dry-run <backup ID>
   ```

3. **Full restore preview.** Shows what a full restore would remove, restore
   or revert, and how many allocations would stop, without requesting it:

   ```shell
   norca operator backup restore -full -dry-run -age-identity ~/backup-identity.txt <backup ID>
   ```

4. **A new cluster from the backup.** Restore the latest backup into a
   temporary single-server cluster with `restore-bootstrap` (see below), then
   check the job count against the manifest (`norca operator backup inspect`
   shows the summary) and read a Variables entry and a secret.

## Restore objects

The everyday restore brings back a deleted or broken object as a new version:

```shell
# An older version of a job; the backups keep versions the cluster no longer has.
norca operator backup contents -age-identity ~/backup-identity.txt \
  -type job-versions -job example <backup ID>
norca operator backup restore -age-identity ~/backup-identity.txt -job example@3 <backup ID>

# A Variables entry that still exists: give its current modify index.
norca operator backup restore -age-identity ~/backup-identity.txt \
  -variable nomad/jobs/example -dry-run <backup ID>
norca operator backup restore -age-identity ~/backup-identity.txt \
  -variable nomad/jobs/example@1234 <backup ID>

# Namespaces and ACL objects (management token).
norca operator backup restore -age-identity ~/backup-identity.txt \
  -restore-namespace apps -acl-policy app-developer <backup ID>
```

The **Backups** page of the web UI offers the same in the restore wizard, and
the job history across the backups.

## Restore a whole region

**A full restore returns the region to the time of a backup and loses every
change since.** Use it when the state is broken beyond selective repair, for
example after a mass deletion.

{{% steps %}}

### Request the restore

The first administrator previews and requests it, typing the region name:

```shell
norca operator backup restore -full -dry-run -age-identity ~/backup-identity.txt <backup ID>
norca operator backup restore -full -age-identity ~/backup-identity.txt -confirm eu-1 <backup ID>
```

The request waits for [`approval_ttl`](/docs/configuration/backup#approval_ttl)
(one hour by default). Only one request can wait at a time.

### Review and approve

A second administrator, with another management token, reviews the preview
and the warnings, then approves:

```shell
norca operator backup restores
norca operator backup restores <restore ID>
norca operator backup approve -age-identity ~/backup-identity.txt <restore ID>
```

The approval is refused, and nothing is changed, when the backup in the store is
not the one that was requested any more. Find out who changed it, reject the
request and make a new one. If only the manifest was damaged, a change of the pin
or of a label writes it again (`norca operator backup pin`).

A second administrator can also reject the request, and so can the requester:

```shell
norca operator backup reject -reason "wrong backup" <restore ID>
```

### Check the result

The approval takes a pinned pre-restore backup, adds the keys of the backup on
every server and restores the Raft state; the command waits until it is done.
The leader then reconciles the clients with the restored state: they stop the
allocations that are not in the backup, the restored allocations their clients
ended since the backup are replaced by the scheduler, and the running ones keep
the status their client reports. The record's status description names the
outcome. If the leader changes during the restore, the new leader finishes the
reconcile.

```shell
norca operator backup restores <restore ID>   # complete, with the pre-restore backup ID
norca job status
```

### Undo, if needed

The pre-restore backup holds the state from just before the restore. Restore
it the same way to undo the full restore.

{{% /steps %}}

## Disaster recovery: build a new cluster

When a region is lost, build it again from a backup in its store, or from a
copy of the folder of a directory destination. This works in another cloud
too, as long as the store or the copy is reachable.

{{% steps %}}

### Start one new server

Use the configuration of the lost region: the same `region`,
`bootstrap_expect = 1`, ACLs as before, and the `backup` block so the new
cluster backs up again. **Do not start the other servers yet.**

If the region used a seal other than the default (for example `shares`),
initialize and unseal the new server first, so it can store the restored keys;
see [Seal and unseal](/docs/operations/seal-unseal).

### Bootstrap the ACLs

```shell
norca acl bootstrap
export NORCA_TOKEN=<Secret ID of the new bootstrap token>
```

### Restore the backup

On an administrator's machine with the age identity and S3 credentials of the
store (they are never sent to the cluster):

```shell
export AWS_ACCESS_KEY_ID=norca-backup AWS_SECRET_ACCESS_KEY=<secret key>
norca operator backup restore-bootstrap -age-identity ~/backup-identity.txt \
  -trusted-keys ~/backup-signing.pub \
  -endpoint http://10.0.0.10:9000 -s3-region us-east-1 -force-path-style \
  -from s3://norca-backup/norca/eu-1/
```

`-trusted-keys` is the file with the public keys that the old servers
[signed their backups](#sign-the-backups) with; a backup that none of them signed
is refused. Leave it out when the backups are not signed: the command then warns
that the origin of the backup was not checked.

From a copy of a directory destination on the administrator's machine, give
its folder as a `file://` URL; the S3 options and credentials are not needed:

```shell
norca operator backup restore-bootstrap -age-identity ~/backup-identity.txt \
  -from file:///srv/norca-copy/eu-1/
```

`-from` with the prefix of a destination (the folder with `latest.json`)
restores the latest backup; give the folder of a backup
(`.../2026/10/24/<backup ID>/`) for an older one. **Compare the ID and the time
that the command prints with what you expect**: `latest.json` is not signed. The
command checks that the cluster is new (one server, no jobs), that the region
matches and that the backup was not taken by a newer Norca version, downloads
and verifies everything before it touches the cluster, then restores the
keys, the Raft state and the key of the secret store.

### Switch to the tokens of the backup

The ACL tokens of the backup are in effect now; the bootstrap token of the
new cluster no longer exists. Continue with a management token of the backup.
If the command warns that the secret store is wrapped by a seal this region
does not use, enter the old unseal shares with
`norca operator unseal -recover`.

### Join the other servers and the clients

Start the other servers and join them to the first one (`server_join`, or
`norca server join`); they replicate the state and the keys from the first
server. Then start or reconnect the clients; the scheduler places the
allocations of the restored jobs.

**The nodes of the backup go down** after `failover_heartbeat_ttl` (default 5
minutes), or later in a region with more than about 7,250 Clients (see [Client
Heartbeats](/docs/configuration/server#client-heartbeats)),
unless their clients join, and the allocations on them are replaced
then. A check that a node is down must wait longer than that.

**A client that survived the loss of the old servers resyncs itself.** It
saw the indexes of the old cluster, above the new cluster's, so it could not
follow the new cluster by itself. (Norca) It does not have to: nothing is done
on the client hosts except to make the new servers reachable (their addresses
in `servers`, or the discovery the clients use) and their CA trusted by the
clients. Then:

1. At its next heartbeat the client reports the cluster history of its state.
   The leader sees another history than its own. It marks the node
   `initializing`, so nothing is placed on it, marks the node's allocations
   that are not terminal lost, and creates the evaluations. The scheduler
   replaces the lost allocations on other nodes at once, whatever their
   reschedule policy, as for a node that went down. A lost `sysbatch`
   allocation is not run again while the job is unchanged, also as for a node
   that went down.
2. The client stops its allocations in order (tasks with their
   `kill_timeout`, mounts, networks, CSI volumes, and the allocations that
   provide a CSI plugin last), removes their state and their alloc
   directories, and registers again. It keeps its node ID, its secret, its
   dynamic node metadata and its driver and device plugin state.
3. The registration with the new cluster history completes the resync. The
   node becomes `ready` at the next heartbeat and receives work again, as a
   new node would. If that registration reached a leader that could not
   decide yet (just elected, or with a restore running), the next heartbeat
   completes the resync instead: once its resync is done, and never before,
   the client reports in its heartbeats the cluster history it resynced into.

[`norca node status`](/docs/commands/node/status) shows a `Resync` line with
the reason, the time of the mark and the cluster history while the mark is
open. The [event stream](/docs/api/events) carries the events
`NodeResyncRequired` and `NodeResyncCompleted` of the `Node` topic, and the
node's own events (the last ones are in `norca node status`) name the reason
and the number of allocations. The lost allocations have client status `lost`
and desired status `stop`, as those of a node that went down, with the
description "the client resynced with this cluster (state of another
history)". The servers always drop later updates a client sends for them.

What it costs: every task on a surviving client is restarted as a replacement
elsewhere, data in `ephemeral_disk` is lost, and the node takes no work while
it resyncs. A node that registers again under a new ID instead is marked down
after `failover_heartbeat_ttl`, and its allocations are replaced.

The [client setting `auto_resync`](/docs/configuration/client)
turns this on or off per client. It is `true` by default when the client's RPC
uses TLS and `false` without TLS, where an answer of a server is not
authenticated. Without ACLs, anyone who can reach the RPC port of the servers
can report a foreign cluster history for a node and so force a resync mark,
as they can mark a node down. Both get the node's allocations replaced
elsewhere, but a forged mark lasts longer: a forged `down` status ends at the
client's next heartbeat, while a node with a forged mark stays `initializing`
until its client registers again, for example when its agent restarts (a
client that resynced into this cluster history before ends it at its next
heartbeat). Keep that port on a trusted network.

| Situation | How it shows | What happens, and what to do |
| :--- | :--- | :--- |
| The client cannot reach or does not trust the new servers | The node stays `down` in the new cluster; the client log shows RPC or TLS errors | Outside the resync: fix the server addresses or the CA the client trusts. The resync starts at the first heartbeat that gets through |
| `auto_resync` is `false` (also the default without TLS) | The node has an open `Resync` mark with `manual` and keeps its status; a node event says it must be resynced by hand; the client logs an Error with the procedure | Run the [manual procedure](#with-auto_resync--false), or set `auto_resync = true` and restart the agent. Nothing is marked lost until the client resyncs |
| A task does not stop | The node stays `initializing`; the node event "resync blocked: allocation `<id>`, task `<name>` does not stop" (once per stuck runner); the client logs an Error every 30 seconds | Kill the process or restart the host; the resync goes on by itself, also after a host restart. The replacement already runs elsewhere. A restart does not help an allocation with a CSI volume whose claim the replacement now holds (a single-writer volume): restored after the restart, it retries the claim for up to 24 hours, and the resync waits with the same node event although no task runs. Run the [manual procedure](#with-auto_resync--false) for that client instead; if the node stays `initializing` after it, restart the agent once |
| The client crashes or the host reboots during the resync | The node is `initializing` with an open mark | Nothing: at start the client finds the interrupted resync and finishes it (except for the CSI case of the row above) |
| The leader changes during the resync | Nothing beyond a delay | The new leader answers from the open mark; the client finishes. If the registration that ends the resync reaches the new leader before it can decide, the client's next heartbeat completes the resync |
| The restore of the new cluster did not finish its reconcile (the restore mark is pending) | No resync starts; the gauge `norca.server.restore.mark_pending` is 1; the leader logs it | The leader retries at each leadership; until then clients stay as they are. Check the leader log of the restore |
| A client was moved here from an unrelated cluster | A resync with reason `lineage`; the servers had no allocations of it to lose | Intended: its old work is stopped and it joins clean |
| A restore of the same cluster whose restore mark was lost (rare) | A resync with reason `index` on every client that saw newer indexes | Intended: those clients converge instead of staying blind; their work is replaced |
| A second resync into the same cluster history within 10 minutes | The client logs an Error "refusing a repeated resync" | This points at a fault on the servers, for example a cluster history that keeps changing; check the leader log and the node events before you restart the client |
| A normal full or snapshot restore of the same cluster | No resync | Intended: the [restore reconcile](#restore-a-whole-region) already brings those clients up to date |

The resync does not keep tasks running across it, does not move data, does
not make the client trust the new servers, and cannot be started on a healthy
node on request.

The metrics are `norca.server.node_resync.marks`,
`norca.server.node_resync.open` and `norca.server.restore.mark_pending` on the
servers and `norca.client.resync.total` and `norca.client.resync.duration` on
the clients; see the [metrics reference](/docs/operations/metrics-reference).

{{% /steps %}}

A backup of another region can be restored with `-allow-region-change`, for
example to clone a region; the region references inside the jobs are not
rewritten.

### With `auto_resync = false`

A client with `auto_resync = false` is not changed by the servers. They mark
the node (it keeps its status, and `norca node status` shows the `Resync` line
with `manual`), record the node event that it must be resynced by hand, and
mark no allocation lost. Left running, such a client gets nothing, not even
new work, while its heartbeats keep its node ready; restarted with its state
it misses the changes to the allocations it already runs, so **a plain restart
of the agent is not enough**. For each such client, in this order:

1. Save the dynamic node metadata: `norca node meta read -json`.
2. Stop the agent and keep it from starting when the host restarts, as it
   would start with the old state: `sudo systemctl disable --now norca`.
3. Restart the host. Or stop the tasks the agent left running and unmount
   their alloc directory mounts; external driver plugins lose their reattach
   state. Without a restart the client can't always be sure that nothing is left,
   see below.
4. Remove the client state: `client.state_dir`, by default
   `<data_dir>/client`, which holds `state` or `state.db`. Keep `client-id`
   and `secret-id` in it: they are the identity of the node in the restored
   state.
5. Remove the alloc directory: `client.alloc_dir`, by default
   `<data_dir>/alloc`.
6. Point the agent at the new servers, then enable and start it:
   `sudo systemctl enable --now norca`.
7. Apply the saved metadata again: `norca node meta apply`.

A client with `auto_resync = false` then runs the restored allocations of its
node and follows the new cluster from then on. **After a restart of the host they start
again with any driver that runs its tasks on the host**, as the client sees that the
machine was started after them. As the reset removes the directories of the allocations,
[prestart tasks run again](/docs/job-specification/lifecycle#prestart-tasks-that-run-again)
before the main tasks. Keep to the order of the steps: tasks that ran on the host
after its last restart may not be in the backup, and an external driver plugin can't find
them.

If the host was not restarted, an allocation is started again
only when the driver can tell that nothing is left of its old tasks. Tasks of
`raw_exec`, `exec`, `java` and `qemu` on hosts with cgroups v1, and of external
driver plugins, are not: their allocations fail and the servers place new ones
(see [lost client state](/docs/configuration/client#lost-client-state)).

A client with
`auto_resync = true` sent through this procedure (the CSI case in the table
above) joins without allocations: the servers already marked them lost and
replaced them elsewhere.

The registration of the started agent ends the open `Resync` mark. If that
registration reached a leader that could not decide yet (just elected, or
with a restore running), the `Resync` line stays in `norca node status`, and a
node of an `auto_resync = true` client stays `initializing`: the client lost
the record of a resync with its state, so its heartbeats cannot end the mark.
Restart the agent once.

## Inspect a backup offline

The objects of a backup can be downloaded and decrypted outside the cluster,
for example to check a snapshot with the Raft tools:

```shell
curl -o state.snap.age "$(norca operator backup download <backup ID>)"
age --decrypt -i ~/backup-identity.txt -o state.snap state.snap.age
norca operator snapshot inspect state.snap
```

On a directory destination, copy `state.snap.age` from the folder that
`norca operator backup inspect` shows instead.

[`norca operator snapshot restore`](/docs/commands/operator/snapshot/restore)
restores such a snapshot without its keys; Variables, workload identities and
secrets of the backup are then unreadable. **Prefer `restore-bootstrap`, which
restores the keys with the state.**