---
title: "server Block"
linkTitle: "server"
description: "The \"server\" block configures the Norca agent to operate in server mode to participate in scheduling decisions, register with service discovery, handle join failures, and more."
upstream:
  path: "website/content/docs/configuration/server.mdx"
---

**Placement:** `server`

The `server` block configures the Norca agent to operate in server mode to
participate in scheduling decisions, register with service discovery, handle
join failures, and more.

```hcl
server {
  enabled          = true
  bootstrap_expect = 3
  server_join {
    retry_join = [ "1.1.1.1", "2.2.2.2" ]
    retry_max = 3
    retry_interval = "15s"
  }
}
```

## `server` Parameters

- `auto_revert_bound_policies` `(string: "any_stable")` - (Norca) Specifies
  which version the automatic revert of a deployment
  ([`auto_revert`](/docs/job-specification/update#auto_revert)) registers for a
  job with ACL policies associated with it. `any_stable` reverts to the latest
  stable version, as in Nomad v1.6.5. `strict` reverts only to a stable version
  registered after the associated policies last changed (were applied, or their
  rules edited); with an older one the deployment fails without a revert. In
  both modes, only a token that holds the associated policies may mark versions
  of such a job stable, fail its deployment or set the health of its
  allocations. See [changing a job with associated
  policies](/docs/concepts/workload-identity#changing-a-job-with-associated-policies).
  Another value is refused at start.

- `admission` - (Norca) Configures the webhooks of dynamic admission control.
  See the [`admission` block](/docs/configuration/admission).

- `autoscaler` - (Norca) Enables and tunes the built-in autoscaler. See the
  [`autoscaler` block](/docs/configuration/autoscaler).

- `backup` - (Norca) Configures the scheduled, encrypted backups of the region
  into S3-compatible stores and directories. See the
  [`backup` block](/docs/configuration/backup).

- `bus` - (Norca) Configures the system bus, the NATS server with JetStream
  embedded in the servers. See the [`bus` block](/docs/configuration/bus).

- `metrics_store` - (Norca) Configures the history of the task group usage,
  the cluster, the control plane and the custom objects every server keeps.
  See the
  [`metrics_store` block](/docs/configuration/metrics_store).

- `rebalancer` - (Norca) Enables and tunes the rebalancer, which drains
  underused nodes of fragmented node pools. See the
  [`rebalancer` block](/docs/configuration/rebalancer).

- `rigger` - (Norca) Bounds what a server fetches for Rigger, the package
  manager, of one commit of a git repository. See the
  [`rigger` block](/docs/configuration/rigger).

- `bootstrap_expect` `(int: required)` - Specifies the number of server nodes to
  wait for before bootstrapping. It is most common to use the odd-numbered
  integers `3` or `5` for this value, depending on the cluster size. **A value of
  `1` does not provide any fault tolerance and is not recommended for production
  use cases.** Only servers with the `voter` [`role`](#role) count.

- `data_dir` `(string: "[data_dir]/server")` - Specifies the directory to use
  for server-specific data, including the replicated log. By default, this is
  the top-level [data_dir](/docs/configuration#data_dir) suffixed with "server",
  like `"/opt/norca/server"`. **The top-level option must be set, even when
  setting this value.** This must be an absolute path.

- `enabled` `(bool: false)` - Specifies if this agent should run in server mode.
  All other server options depend on this value being set.

- `enabled_schedulers` `(array<string>: [all])` - Specifies which sub-schedulers
  this server will handle. This can be used to restrict the evaluations that
  worker threads will dequeue for processing.

- `enable_event_broker` `(bool: true)` - Specifies if this server will generate
  events for its event stream.

- `encrypt` `(string: "")` - Specifies the secret key to use for encryption of
  Norca server's gossip network traffic. This key must be 32 bytes that are
  [RFC4648] "URL and filename safe" base64-encoded. You can generate an
  appropriately-formatted key with the [`norca operator gossip keyring
  generate`] command.
  - The provided key is automatically persisted to the data
    directory and loaded automatically whenever the agent is restarted. This means
    that to encrypt Norca server's gossip protocol, **this option only needs to be
    provided once on each agent's initial startup sequence.**
  - If it is provided
    after Norca has been initialized with an encryption key, then **the provided key
    is ignored** and a warning will be displayed.

  See the [encryption
  documentation](/docs/security/) for more details on this option and its impact on
  the cluster.

- `event_buffer_size` `(int: 1000)` - Specifies the number of events generated
  by the server to be held in memory. Increasing this value enables new
  subscribers to have a larger look back window when initially subscribing.
  Decreasing will lower the amount of memory used for the event buffer.
  (Norca) **The default is 1000 instead of 100**, so that
  [resumable subscriptions](/docs/features/event-stream#resumable-subscriptions)
  can resume from an older index.

- `node_gc_threshold` `(string: "24h")` - Specifies how long a node must be in a
  terminal state before it is garbage collected and purged from the system. This
  is specified using a label suffix like "30s" or "1h".

- `job_gc_interval` `(string: "5m")` - Specifies the interval between the job
  garbage collections. Only jobs who have been terminal for at least
  `job_gc_threshold` will be collected. Lowering the interval will perform more
  frequent but smaller collections. Raising the interval will perform collections
  less frequently but collect more jobs at a time. Reducing this interval is
  useful if there is a large throughput of tasks, leading to a large set of
  dead jobs. This is specified using a label suffix like "30s" or "3m".

- `job_gc_threshold` `(string: "4h")` - Specifies the minimum time a job must be
  in the terminal state before it is eligible for garbage collection. This is
  specified using a label suffix like "30s" or "1h". **With a batch job the servers forget
  which of its [work is done](/docs/concepts/schedulers#a-new-version-of-a-batch-job):** when it is
  registered again after that, all of it runs.

- `eval_gc_threshold` `(string: "1h")` - Specifies the minimum time an
  evaluation must be in the terminal state before it is eligible for garbage
  collection. This is specified using a label suffix like "30s" or "1h".

  > [!NOTE]
  > Note
  > that batch job evaluations are controlled via `batch_eval_gc_threshold`.
  > The allocations of a `sysbatch` job are kept until the job is
  > [finished](/docs/concepts/schedulers#system-batch).

- `batch_eval_gc_threshold` `(string: "24h")` - Specifies the minimum time an
  evaluation stemming from a batch job must be in the terminal state before it is
  eligible for garbage collection. This is specified using a label suffix like
  "30s" or "1h".

  > [!NOTE]
  > Note that the threshold is a necessary but insufficient condition
  > for collection, and **the most recent evaluation won't be garbage collected even if
  > it breaches the threshold.** The allocations whose work is done, or held, are kept
  > as long as the servers have the
  > [batch job](/docs/concepts/schedulers#a-new-version-of-a-batch-job), also when it is stopped.

- `deployment_gc_threshold` `(string: "1h")` - Specifies the minimum time a
  deployment must be in the terminal state before it is eligible for garbage
  collection. This is specified using a label suffix like "30s" or "1h". A failed
  deployment is kept while its version is the current one of the job, or an
  allocation of that version runs, also when the collection is forced.

- `csi_volume_claim_gc_interval` `(string: "5m")` - Specifies the interval
  between CSI volume claim garbage collections.

- `csi_volume_claim_gc_threshold` `(string: "5m")` - Specifies the minimum age of
  a CSI volume before it is eligible to have its claims garbage collected.
  This is specified using a label suffix like "30s" or "1h".

- `csi_plugin_gc_threshold` `(string: "1h")` - Specifies the minimum age of a
  CSI plugin before it is eligible for garbage collection if not in use.
  This is specified using a label suffix like "30s" or "1h".

- `acl_token_gc_threshold` `(string: "1h")` - Specifies the minimum age of an
  expired ACL token before it is eligible for garbage collection. This is
  specified using a label suffix like "30s" or "1h".

- `object_tombstone_gc_threshold` `(string: "5m")` - (Norca) Specifies how long
  the record of a deleted [custom object](/docs/features/operator-framework/lifecycle#owners-and-garbage-collection)
  (its tombstone) is kept, and with it **the event log of the object**, which
  stays listable until then. The tombstone is removed within about a minute
  after this time, once the dependents of the object are gone or marked for
  deletion (one that a finalizer holds does not keep the tombstone). `0s`
  removes it at the first pass that finds its dependents so; a negative value is
  refused at start. This is specified using a label suffix like "30s" or "1h".

- `default_scheduler_config` <code>([scheduler_configuration][update-scheduler-config]:
  nil)</code> - Specifies the initial default scheduler config when
  bootstrapping cluster. **The parameter is ignored once the cluster is bootstrapped** or
  value is updated through the [API endpoint][update-scheduler-config]. See [the
  example section](#configuring-scheduler-config) for more details.

- `heartbeat_grace` `(string: "10s")` - Specifies the additional time given
  beyond the heartbeat TTL of Clients to account for network and processing
  delays and clock skew. This is specified using a label suffix like "30s" or
  "1h". See [Client Heartbeats](#client-heartbeats) below for details.

- `min_heartbeat_ttl` `(string: "10s")` - Specifies the minimum time between
  Client heartbeats. This is used as a floor to prevent excessive updates. This
  is specified using a label suffix like "30s" or "1h". See [Client
  Heartbeats](#client-heartbeats) below for details.

- `failover_heartbeat_ttl` `(string: "5m")` - The shortest time that a new
  leader waits for the heartbeat of a Client after a Server leader election,
  before it marks the Client as `down`. In a large region the leader waits
  longer by itself, for as long as a Client can have been told to wait. This is
  specified using a label suffix like "30s" or "1h". See [Client
  Heartbeats](#client-heartbeats) below for details.

- `max_heartbeats_per_second` `(float: 50.0)` - Specifies the maximum target
  rate of heartbeats being processed per second. This allows the TTL to be
  increased to meet the target rate. See [Client Heartbeats](#client-heartbeats)
  below for details.

- `role` `(string: "voter")` - The role of this server in the Raft cluster of
  its region (Norca):

  - `voter` - Autopilot makes the server a voter once it is stable.
  - `observer` - The server replicates the Raft log and the state, serves
    [stale reads](/docs/api#consistency-modes) and runs scheduler workers, but
    **never votes and never becomes leader**. Observers add read and scheduling
    capacity without a larger quorum; the leader replicates to each of them.
  - `standby` - Like an observer until a voter fails: with autopilot
    [`target_voters`](/docs/configuration/autopilot#target_voters) set,
    autopilot promotes a standby when the healthy voters fall below the target
    and lets it step back when the voter returns. Without a target a standby
    never votes. See also
    [`operator raft promote-standby`](/docs/commands/operator/raft/promote-standby).

  Every server advertises its role to the others; `bootstrap_expect` counts
  only servers with the `voter` role. A server whose role changes takes the
  new role after a restart: a former voter is demoted by autopilot, after a
  leadership transfer if it was the leader, as long as a `voter`-role server
  keeps the vote **and the voters that are left have a healthy majority among
  themselves** (with another voter down the demotion waits). A server with another role than `voter` cannot set
  `bootstrap_expect = 1`.

- `num_schedulers` `(int: [num-cores])` - Specifies the number of parallel
  scheduler threads to run. This can be as many as one per core, or `0` to
  disallow this server from making any scheduling decisions. This defaults to
  the number of CPU cores. A negative value is refused when the agent starts; a
  value above the number of CPU cores is logged as a warning, as the extra
  workers only compete for the cores.

- `worker_shutdown_timeout` `(string: "30s")` - (Norca) Specifies how long a
  server that shuts down waits for its scheduling workers to stop. A worker that
  holds an evaluation hands it back to the broker before it stops, so the
  evaluation does not wait for the broker's nack timeout. When the time runs out,
  the server logs a warning and goes on with the shutdown; an evaluation a worker
  still holds is delivered again once its nack timeout passes. `0` disables the
  wait. A negative value is refused when the agent starts.

- `plan_rejection_tracker` <code>([PlanRejectionTracker](#plan_rejection_tracker-parameters))</code> -
  Configuration for the plan rejection tracker that the Norca leader uses to
  track the history of plan rejections.

- `raft_store` `(string: "badger")` - The store of the raft log: `badger`
  (in `<data_dir>/server/raft/badger`) or `boltdb` (the BoltDB file
  `<data_dir>/server/raft/raft.db`, tuned with `raft_boltdb`). Choose BoltDB on
  machines where memory matters more than write speed (see the comparison
  below), or as a fallback.

  > [!IMPORTANT]
  > **A server does not start when its raft directory
  > holds only the other store:** to switch a server, stop it, remove
  > `<data_dir>/server/raft/`, change the setting and start it; it rejoins the
  > cluster from the leader's snapshot. **Switch one server at a time;** servers of
  > one cluster may use different stores.

  <a id="raft-store-disk"></a>A server writes each change of the state into this store. When a write does not
  return for 30 seconds, the server logs the error `the disk of the Raft store does
  not answer`. **If this server is the leader of the region, its agent also ends its
  own process, with exit code 1.** Otherwise it would stay the leader, and the region
  would take no changes. The other servers then elect a new leader. The time is fixed.

  - Run the agent under a service manager that starts it again, such as systemd with
    `Restart=on-failure`. Tasks on the same machine go on.
  - Do not freeze the file system of `data_dir` for more than 30 seconds on the
    leader, as for a snapshot of its volume. Use a server that is not the leader.
  - In a region with one server the process ends too, although no other one can lead.
  - An agent with `-dev` has its state in memory and does not do this.

- `raft_boltdb` - A nested object for the BoltDB raft log
  (`raft_store = "boltdb"`):
    - `no_freelist_sync` `(bool: false)` - Do not write the free list of the
      BoltDB file with every commit: faster writes, a longer start.

- `badger` - A nested object that tunes the [Badger](https://github.com/dgraph-io/badger)
  database of the raft log (`<data_dir>/server/raft/badger`). **Writes are always
  durable, on Linux and on Windows;** the options trade memory against compaction work and disk space.
  `profile` sets all of them for the size of the machine, and every other key
  overrides the profile's value.
    - `profile` `(string: "default")` - `small` for servers with 2-4 GB of
      memory, `default`, or `large` for servers with plenty of memory and a busy
      raft log; see the [profiles](#badger-profiles) below.
    - `mem_table_size_mb` - Size of a memtable, the unit written to level 0 of
      the LSM tree.
    - `num_memtables` - Memtables kept in memory; with `mem_table_size_mb` the
      main memory use of the database.
    - `num_level_zero_tables` - Number of level 0 tables that starts a
      compaction of level 0.
    - `num_level_zero_tables_stall` - Number of level 0 tables at which writes
      stall until compaction catches up. Keep a gap to `num_level_zero_tables`,
      so that a burst of writes does not stall; the agent logs a warning when
      level 0 gets close to it.
    - `num_compactors` - Parallel compactions, at least 2.
    - `block_cache_size_mb` and `index_cache_size_mb` - Bounds of the block and
      index caches.
    - `value_threshold_kb` `(int: 4)` - Values larger than this go to the
      value log instead of the LSM tree. Large raft entries in large batches
      would otherwise fill the memtables and be rewritten by every compaction.
      At most an eighth of `mem_table_size_mb` is used. The client state keeps its values in the tree
      (1024 in the `client` block): it rewrites the same keys all the time.
    - `value_log_file_size_mb` - Size of a value log file, at least 64 for a
      server and 16 for a client. A file is created with twice this length. On
      Linux it takes the space on the disk in steps of 4 MB, ahead of the data;
      on Windows all of it at once.
    - `compression` `(string: "snappy")` - Compression of the LSM tables:
      `snappy`, `zstd` (smaller, more CPU) or `none`.
    - `value_log_gc_interval` `(string: "10m")` - How often the value log garbage
      collection runs, in the background. The raft log also collects after a
      snapshot deleted old entries, when its finished value log files take more
      than twice the space of the entries that are left.

  The metrics `norca.badger.raft.*` report the size of the LSM tree and the
  value log, the tables per level and the time of log writes, deletions and
  value log garbage collections.

  <a id="badger-profiles"></a>The profiles, for the raft log of a server and
  (in the `client` block) for the client state:

  | Key | `small` server | `small` client | `default` server | `default` client | `large` server | `large` client |
  | --- | --- | --- | --- | --- | --- | --- |
  | `mem_table_size_mb` | 16 | 8 | 64 | 16 | 128 | 32 |
  | `num_memtables` | 2 | 2 | 3 | 2 | 4 | 3 |
  | `num_level_zero_tables` | 5 | 5 | 8 | 5 | 10 | 8 |
  | `num_level_zero_tables_stall` | 15 | 15 | 24 | 15 | 30 | 24 |
  | `num_compactors` | 2 | 2 | 4 | 2 | 4 | 2 |
  | `block_cache_size_mb` | 32 | 8 | 128 | 16 | 512 | 64 |
  | `index_cache_size_mb` | 16 | 4 | 64 | 8 | 256 | 32 |
  | `value_log_file_size_mb` | 64 | 16 | 256 | 64 | 512 | 128 |
  | `value_threshold_kb` | 4 | 1024 | 4 | 1024 | 4 | 1024 |

  Which profile for which system (a rough guide; set the `server` and `client`
  blocks by the memory of the machine the agent runs on):

  | Profile | Machine memory | Cluster size (guide) | Badger memory, server / client |
  | --- | --- | --- | --- |
  | `small` | 2–4 GB | development, test and edge clusters; up to about 50 clients and a few hundred running allocations, a light raft write rate | about 80 MB / 30 MB |
  | `default` | 8–16 GB | the usual production cluster: up to a few hundred clients and some thousand allocations | about 400 MB / 60 MB |
  | `large` | 32 GB or more | large or busy clusters: 1000 or more clients, tens of thousands of allocations, frequent bursts of job registrations | about 1.3 GB / 200 MB |

  The Badger memory is the memtables (`mem_table_size_mb` × `num_memtables`)
  plus the block and index caches; the agent itself and its other state come on
  top, and a burst of large raft entries needs room beyond it. **A server whose
  agent is also a client needs both blocks.** On the 2 GB lab machines **the
  `default` server profile ran out of memory under large raft batches, while
  `small` did not;** the cluster sizes of `default` and `large` are estimates
  from the memory they need, not measurements.

  Why Badger needs a profile and BoltDB (`raft_store = "boltdb"`) does not: BoltDB
  has nothing to size. It maps one file into memory and leaves caching to the
  operating system, so its memory grows with the data and the kernel can take
  it back under pressure; its only option is `raft_boltdb { no_freelist_sync }`.
  The price is speed and disk writes: BoltDB rewrites whole pages and its free
  list with every commit. Badger keeps fixed budgets in the agent's own memory
  (the memtables and caches above), which the kernel cannot reclaim, and in
  return writes faster and far less. On the 2 GB lab machines:

  | | BoltDB | Badger `default` | Badger `small` |
  | --- | --- | --- | --- |
  | Agent memory, maximum | 426–518 MB | 481–792 MB | 433–521 MB |
  | Agent disk writes per minute | 200–220 MB | 11–19 MB | 12–24 MB |
  | Raft write latency, p50 under a steady load | 9.4–18.5 ms (growing over time) | about 4.1 ms | about 4.6 ms |
  | Data directory | about 150 MB | about 820 MB (length of the files) | about 250 MB |

  The [storage update](/docs/technology-updates/storage-update/#results)
  has the full measurements.

  ```hcl
  server {
    badger {
      profile             = "small"
      block_cache_size_mb = 64
    }
  }
  ```

- `raft_multiplier` `(int: 1)` - An integer multiplier used by Norca servers to
  scale key Raft timing parameters. Omitting this value or setting it to 0 uses
  default timing described below. Lower values are used to tighten timing and
  increase sensitivity while higher values relax timings and reduce sensitivity.
  Tuning this affects the time it takes Norca to detect leader failures and to
  perform leader elections, at the expense of requiring more network and CPU
  resources for better performance. **The maximum allowed value is 10.**

  By default, Norca will use the highest-performance timing, currently equivalent
  to setting this to a value of 1. Increasing the timings makes leader election
  less likely during periods of networking issues or resource starvation. Since
  leader elections pause Norca's normal work, it may be beneficial for slow or
  unreliable networks to wait longer before electing a new leader. The trade-off
  when raising this value is that during network partitions or other events
  (server crash) where a leader is lost, Norca will not elect a new leader for
  a longer period of time than the default. The [`norca.server.leader.barrier` and
  `norca.raft.leader.lastContact` metrics](/docs/operations/metrics-reference/) are a good
  indicator of how often leader elections occur and Raft latency.

- `raft_snapshot_threshold` `(int: "8192")` - Specifies the minimum number of
  Raft logs to be written to disk before the node is allowed to take a snapshot.
  This reduces the frequency and impact of creating snapshots. During node
  startup, Raft restores the latest snapshot and then applies the individual
  logs to catch the node up to the last known state. This can be tuned during
  operation by a hot configuration reload.

- `raft_snapshot_interval` `(string: "120s")` - Specifies the minimum time between
  checks if Raft should perform a snapshot. The Raft library randomly staggers
  between this value and twice this value to avoid the entire cluster performing
  a snapshot at once. Nodes are eligible to snapshot once they have exceeded the
  `raft_snapshot_threshold`. This value can be tuned during operation by a hot
  configuration reload.

- `raft_trailing_logs` `(int: "10240")` - Specifies how many logs are retained
  after a snapshot. These logs are used so that Raft can quickly replay logs on
  a follower instead of being forced to send an entire snapshot. This value can
  be tuned during operation by a hot configuration reload.

- `redundancy_zone` `(string: "")` - **Not supported in Norca:** redundancy zones
  are not available, and **the agent refuses to start when this is set.**

- `rejoin_after_leave` `(bool: false)` - Specifies if Norca will ignore a
  previous leave and attempt to rejoin the cluster when starting. By default,
  Norca treats leave as a permanent intent and does not attempt to join the
  cluster again when starting. This flag allows the previous state to be used to
  rejoin the cluster.

- `root_key_gc_interval` `(string: "10m")` - Specifies the interval between
  [encryption key][] metadata garbage collections.

- `root_key_gc_threshold` `(string: "1h")` - Specifies the minimum time that an
  [encryption key][] must exist before it can be eligible for garbage
  collection.

- `root_key_rotation_threshold` `(string: "720h")` - Specifies the minimum time
  that an [encryption key][] must exist before it is automatically rotated on
  the next garbage collection interval.

- `server_join` <code>([server_join][server-join]: nil)</code> - Specifies
  how the Norca server will connect to other Norca servers. The `retry_join`
  fields may directly specify the server address or use go-discover syntax for
  auto-discovery. See the [server_join documentation][server-join] for more detail.

- `upgrade_version` `(string: "")` - **Not supported in Norca:** custom upgrade
  versions are not available, and **the agent refuses to start when this is set.**

- `search` <code>([search][search]: nil)</code> - Specifies configuration parameters
  for the Norca search API.

- `job_max_priority` `(int: 100)` - Specifies the maximum priority that can be assigned to a job.
   A valid value must be between `100` and `32766`.

- `job_default_priority` `(int: 50)` - Specifies the default priority assigned to a job.
   A valid value must be between `50` and `job_max_priority`.

- `job_max_source_size` `(string: "1M")` - Specifies the size limit of the associated
  job source content when registering a job.

  > [!NOTE]
  > Note this is not a limit on the actual
  > size of a job. **If the limit is exceeded, the original source is simply discarded
  > and no error is returned from the job API.**

- `job_tracked_versions` `(int: 6)` - Specifies the number of historic job versions that
  are kept.

- `mtls` <code>([mtls](/docs/configuration/mtls): nil)</code> - (Norca) Configures the native
  mTLS certificate authority of the region: trust domain and certificate lifetimes. The trust
  bundle holds the CAs of the region only. **On by default.**

- `native_service_discovery` <code>([native_service_discovery](/docs/configuration/native_service_discovery#server-block): nil)</code> -
  (Norca) Sets the overflow fraction the servers fill in for service `discovery` blocks that
  leave it unset.

- `keyring` <code>([keyring](/docs/configuration/keyring): nil)</code> - (Norca) Configures
  the seal that wraps the root keys of the keyring and the key of the built-in secret store.
  Without it the server uses the `aead` seal.

- `secrets` <code>([secrets](/docs/configuration/secrets#server-secrets-block): nil)</code> -
  (Norca) Configures the audit file of the built-in secret store and the acceptance of jobs
  with `vault` blocks without a Vault integration.

### Deprecated Parameters

- `retry_join` `(array<string>: [])` - Specifies a list of server addresses to
  retry joining if the first attempt fails. This is similar to
  [`start_join`](#start_join), but only invokes if the initial join attempt
  fails. The list of addresses will be tried in the order specified, until one
  succeeds. After one succeeds, no further addresses will be contacted. This is
  useful for cases where we know the address will become available eventually.
  Use `retry_join` with an array as a replacement for `start_join`, **do not use
  both options**. See the [server_join][server-join]
  section for more information on the format of the string. This field is
  deprecated in favor of the [server_join block][server-join].

- `retry_interval` `(string: "30s")` - Specifies the time to wait between retry
  join attempts. This field is deprecated in favor of the [server_join
  block][server-join].

- `retry_max` `(int: 0)` - Specifies the maximum number of join attempts to be
  made before exiting with a return code of 1. By default, this is set to 0
  which is interpreted as infinite retries. This field is deprecated in favor of
  the [server_join block][server-join].

- `start_join` `(array<string>: [])` - Specifies a list of server addresses to
  join on startup. If Norca is unable to join with any of the specified
  addresses, agent startup will fail. See the [server address
  format](/docs/configuration/server_join#server-address-format)
  section for more information on the format of the string. This field is
  deprecated in favor of the [server_join block][server-join].

### `plan_rejection_tracker` Parameters

The leader plan rejection tracker can be adjusted to prevent evaluations from
getting stuck due to always being scheduled to a client that may have an
unexpected issue. Refer to [Monitoring Norca][monitoring_nomad_progress] for
more details.

- `enabled` `(bool: false)` - Specifies if plan rejections should be tracked.

- `node_threshold` `(int: 100)` - The number of plan rejections for a node
  within the `node_window` to trigger a client to be set as ineligible.

- `node_window` `(string: "5m")` - The time window for when plan rejections for
  a node should be considered.

- If you observe too many false positives (clients being marked as ineligible
  even if they don't present any problem) you may want to **increase
  `node_threshold`.**

- Or if you are noticing jobs not being scheduled due to plan rejections for the
  same `node_id` and the client is not being set as ineligible you can try
  **increasing the `node_window`** so more historical rejections are taken into
  account.

## `server` Examples

### Common Setup

This example shows a common Norca agent `server` configuration block. The two
IP addresses could also be DNS, and should point to the other Norca servers in
the cluster

```hcl
server {
  enabled          = true
  bootstrap_expect = 3

  server_join {
    retry_join     = [ "1.1.1.1", "2.2.2.2" ]
    retry_max      = 3
    retry_interval = "15s"
  }
}
```

### Configuring Data Directory

This example shows configuring a custom data directory for the server data.

```hcl
server {
  data_dir = "/opt/norca/server"
}
```

### Automatic Bootstrapping

The Norca servers can automatically bootstrap if Consul is configured. For a
more detailed explanation, please see the
[automatic Norca bootstrapping documentation](/docs/configuration/consul/).

### Restricting Schedulers

This example shows restricting the schedulers that are enabled as well as the
maximum number of cores to utilize when participating in scheduling decisions:

```hcl
server {
  enabled            = true
  enabled_schedulers = ["batch", "service"]
  num_schedulers     = 7
}
```

### Bootstrapping with a Custom Scheduler Config {#configuring-scheduler-config}

While bootstrapping a cluster, you can use the `default_scheduler_config` block
to prime the cluster with a [`SchedulerConfig`][update-scheduler-config]. The
scheduler configuration determines which scheduling algorithm is configured—
spread scheduling or binpacking—and which job types are eligible for preemption.

> [!WARNING]
> Once the cluster is bootstrapped, you must configure this using
> the [update scheduler configuration][update-scheduler-config] API. This
> option is only consulted during bootstrap.

The structure matches the [Update Scheduler Config][update-scheduler-config] API
endpoint, which you should consult for canonical documentation. However, the
attributes names must be adapted to HCL syntax by using snake case
representations rather than camel case.

This example shows configuring spread scheduling and enabling preemption for all
job-type schedulers.

```hcl
server {
  default_scheduler_config {
    scheduler_algorithm             = "spread"
    memory_oversubscription_enabled = true
    reject_job_registration         = false
    pause_eval_broker               = false

    preemption_config {
      batch_scheduler_enabled    = true
      system_scheduler_enabled   = true
      service_scheduler_enabled  = true
      sysbatch_scheduler_enabled = true
    }
  }
}
```

## Client Heartbeats {#client-heartbeats}

> [!WARNING]
> This is an advanced topic. It is most beneficial to clusters over 1,000
>    nodes or with unreliable networks or nodes (eg some edge deployments).

Norca Clients periodically heartbeat to Norca Servers to confirm they are
operating as expected. Norca Clients which do not heartbeat in the specified
amount of time are considered `down` and their allocations are marked as `lost`
or `disconnected` (if [`max_client_disconnect`][max_client_disconnect] is set)
and rescheduled.

The various heartbeat related parameters allow you to tune the following
tradeoffs:

- The longer the heartbeat period, the longer a `down` Client's workload will
  take to be rescheduled.
- The shorter the heartbeat period, the more likely transient network issues,
  leader elections, and other temporary issues could cause a perfectly
  functional Client and its workloads to be marked as `down` and the work
  rescheduled.

While Norca Clients can connect to any Server, **all heartbeats are forwarded to
the leader for processing.** Since this heartbeat processing consumes resources,
Norca adjusts the rate at which Clients heartbeat based on cluster size. The
goal is to try to keep the resource cost of processing heartbeats constant
regardless of cluster size.

The base formula for determining how often a Client must heartbeat is:

```
<number of Clients> / <max_heartbeats_per_second>
```

Other factors modify this base TTL:

- A random factor up to `2x` is added to the base TTL to prevent the
  [thundering herd][herd] problem where a large number of clients attempt to
  heartbeat at exactly the same time.
- [`min_heartbeat_ttl`](#min_heartbeat_ttl) is used as the lower bound to
  prevent small clusters from sending excessive heartbeats.
- [`heartbeat_grace`](#heartbeat_grace) is the amount of _extra_ time the
  leader will wait for a heartbeat beyond the base heartbeat.
- After a leader election the new leader does not know when each Client was told
  to send its next heartbeat. It gives all Clients the longest time that this
  can have been, plus `heartbeat_grace`, and never less than
  `failover_heartbeat_ttl`. This gives Clients time to discover a functioning
  Server in case they were directly connected to a leader that crashed.

For example, given the default values for heartbeat parameters, different sized
clusters will use the following TTLs for the heartbeats.

> [!NOTE]
> Note that the `Server TTL`
> simply adds the `heartbeat_grace` parameter to the TTL Clients are given.

| Clients | Client TTL  | Server TTL  | Server TTL after an election |
| ------- | ----------- | ----------- | ---------------------------- |
| 10      | 10s - 20s   | 20s - 30s   | 5m                           |
| 100     | 10s - 20s   | 20s - 30s   | 5m                           |
| 1000    | 20s - 40s   | 30s - 50s   | 5m                           |
| 5000    | 100s - 200s | 110s - 210s | 5m                           |
| 10000   | 200s - 400s | 210s - 410s | 6m50s                        |

The Server TTL after an election is the larger of `failover_heartbeat_ttl` and:

```
(2 * max(<number of Clients> / <max_heartbeats_per_second>, <min_heartbeat_ttl>)) + <heartbeat_grace>

# For example with 10000 Clients:
(2 * (10000 / 50)) + 10 = 410s (6m50s)
```

You do not have to increase `failover_heartbeat_ttl` for a large region. Clients
that went down shortly before the election still count, because the others were
told to wait as for all of them. A `failover_heartbeat_ttl` below the result of
the formula has no effect.

A new leader calculates with the Clients that it knows and with its own
parameters, not with those of the leader before:

- All Servers should have the same values for the heartbeat parameters. Before
  you change `max_heartbeats_per_second`, `min_heartbeat_ttl` or
  `heartbeat_grace`, set `failover_heartbeat_ttl` on all Servers to the result
  of the formula with the old values, if that is more than it is now. Then
  change the other parameters, and set `failover_heartbeat_ttl` back at the end.
- Clients that are not in the state any more do not count: those that were
  purged or removed by a garbage collection, and those that are missing from a
  smaller backup that was restored. When many Clients were removed and an
  election follows within minutes, some of the others can be marked as `down`
  until their next heartbeat. Raise `failover_heartbeat_ttl` first in the same
  way before you remove a large part of the Clients of a large region.

Increase `failover_heartbeat_ttl` when Clients need more time to find a Server
after an election. Take into account how much delay your system tolerates in
noticing crashed Clients: with a `failover_heartbeat_ttl` of 30 minutes, and an
election due to a datacenter-wide failure that affects Clients too, it takes 30
minutes before Norca recognizes that they are `down` and reschedules their work.

[server-join]: /docs/configuration/server_join/ 'Server Join'
[update-scheduler-config]: /docs/api/operator/scheduler#update-scheduler-configuration 'Scheduler Config'
[rfc4648]: https://tools.ietf.org/html/rfc4648#section-5
[monitoring_nomad_progress]: /docs/operations/monitoring-nomad#progress
[`norca operator gossip keyring generate`]: /docs/commands/operator/gossip/keyring-generate/
[search]: /docs/configuration/search/
[encryption key]: /docs/operations/key-management/
[max_client_disconnect]: /docs/job-specification/group#max-client-disconnect
[herd]: https://en.wikipedia.org/wiki/Thundering_herd_problem
