---
title: "client Block"
linkTitle: "client"
description: "The \"client\" block configures the Norca agent to accept jobs as assigned by the Norca server, join the cluster, and specify driver-specific configuration."
upstream:
  path: "website/content/docs/configuration/client.mdx"
---

**Placement:** `client`

The `client` block configures the Norca agent to accept jobs as assigned by
the Norca server, join the cluster, and specify driver-specific configuration.

```hcl
client {
  enabled = true
  servers = ["1.2.3.4:4647", "5.6.7.8:4647"]
}
```

## `client` Parameters

- `alloc_dir` `(string: "[data_dir]/alloc")` - Specifies the directory to use
  for allocation data. By default, this is the top-level
  [data_dir](/docs/configuration#data_dir) suffixed with
  "alloc", like `"/opt/norca/alloc"`. This must be an absolute path.

- `chroot_env` <code>([ChrootEnv](#chroot_env-parameters): nil)</code> -
  Specifies a key-value mapping that defines the chroot environment for jobs
  using the Exec and Java drivers.

- `enabled` `(bool: false)` - Specifies if client mode is enabled. All other
  client configuration options depend on this value.

- `max_kill_timeout` `(string: "30s")` - Specifies the maximum amount of time a
  job is allowed to wait to exit. Individual jobs may customize their own kill
  timeout, but **it may not exceed this value.**

- `disable_remote_exec` `(bool: false)` - Specifies if the client should disable
  remote task execution to tasks running on this client.

- `auto_resync` `(bool: true with TLS, false without)` - (Norca) Specifies if the
  client resyncs itself when the servers tell it that its state is of another
  cluster history, as after a
  [`restore-bootstrap`](/docs/operations/backup-restore#join-the-other-servers-and-the-clients)
  of a new cluster that the client survived. The servers then mark the node
  `initializing` and its allocations lost (the scheduler replaces them whatever
  their reschedule policy), and the client stops its allocations, removes their
  state and registers again with the same node ID. **Every task on the client is
  restarted as a replacement, and data in `ephemeral_disk` is lost.** The default
  is `true` when the client's RPC uses TLS (`tls { rpc = true }`) and `false`
  without TLS. With `false` the servers only mark the node and record a node
  event that it must be resynced by hand; the client logs the procedure. A client
  refuses a repeated resync into the same cluster history within 10 minutes.
  **Without TLS an answer of a server is not authenticated**, and a forged
  "resync required" could stop the client's work, so `true` without TLS logs the
  warning "auto_resync is on without TLS: server answers are not authenticated".
  Without ACLs, anyone who can reach the RPC port of the servers can report a
  foreign cluster history for a node and force a resync mark, as they can mark a
  node down. Both get the node's allocations replaced elsewhere, but a forged
  mark lasts longer: a forged `down` status ends at the client's next
  heartbeat, while a node with a forged mark stays `initializing` until its
  client registers again, for example when its agent restarts (a client that
  resynced into this cluster history before ends it at its next heartbeat).
  Keep the port on a trusted network.

- `dynamic_user_min` `(int: 80000)` and `dynamic_user_max` `(int: 89999)` -
  The range of user IDs (inclusive) that the client gives to tasks without a
  `user` on drivers that run such tasks as anonymous users, such as
  [`exec2`](/docs/drivers/exec2/#dynamic-users). Each task gets its own ID as
  UID and GID. **Choose a range that no user or group of the node uses;** the
  client does not start if the range is empty or not positive. See [the range of
  dynamic users](#the-range-of-dynamic-users) for its size and for how to change
  it.

- `state_store` `(string: "badger")` - The store of the client state:
  `badger` (in `<data_dir>/client/state`) or `boltdb` (the BoltDB file
  `<data_dir>/client/state.db`).

  > [!IMPORTANT]
  > **A client does not start when its state
  > directory holds only the other store:** to switch a client, drain it, stop it,
  > remove the state, change the setting and start it; it gets its allocations
  > from the servers again.

- `badger` - A nested object that tunes the [Badger](https://github.com/dgraph-io/badger)
  database of the client state (`<data_dir>/client/state`), where the client
  keeps its allocations and task states for restarts. Writes are always
  durable, and a write of an unchanged value is skipped. It takes the same keys
  as the [`badger` block of a server](/docs/configuration/server/), `profile`
  included, with the client values of the
  [profiles](/docs/configuration/server/#badger-profiles); the `default` profile
  of a client is 16 MB × 2 memtables, 16 MB block and 8 MB index cache and
  64 MB value log files. **Choose the profile by the memory of the node:** `small`
  for 2–4 GB, `default` for 8–16 GB, `large` for 32 GB or more; see
  [which profile for which system](/docs/configuration/server/#badger-profiles).

  The metrics `norca.badger.client.*` report the size of the LSM tree and the
  value log and the tables per level.

- `meta` `(map[string]string: nil)` - Specifies a key-value map that annotates
  with user-defined metadata.

  The key `norca.scale_standby` has a meaning of its own: it names the
  [node groups](/docs/features/node-scaling) for which this node stands by,
  separated by commas (`"workers-dc-a, batch-dc-a"`). While the node is ready it
  counts for the minimum and the headroom of each of these groups, so they buy
  no node for them. It is for nodes that you install yourself, in the node pool
  and datacenter of the group. See
  [your own machines](/docs/features/node-scaling#your-own-machines).

- `network_interface` `(string: varied)` - Specifies the name of the interface
  to force network fingerprinting on. When run in dev mode, this defaults to the
  loopback interface. When not in dev mode, the interface attached to the
  default route is used. The scheduler chooses from these fingerprinted IP
  addresses when allocating ports for tasks. This value supports [go-sockaddr/template
  format][go-sockaddr/template].

  On Linux the interface of the default route is read from the routing table
  of the kernel (`/proc/net/route`, and `/proc/net/ipv6_route` on a host
  without an IPv4 default route): the route with the lowest metric. **The
  `ip` program is not needed for it**, so a client starts in a minimal image
  without iproute2. A host without a default route needs
  `network_interface`. A go-sockaddr template that asks for the default
  interface itself (`GetDefaultInterfaces`) still runs `ip route`.

  If no non-local IP addresses are found, Norca could fingerprint link-local IPv6
  addresses depending on the client's
  [`"fingerprint.network.disallow_link_local"`](#options-parameters)
  configuration value.

- `network_speed` `(int: 0)` - Specifies an override for the link speed of the
  fingerprinted interface, in MBits. If set, **this value overrides the detected
  speed.** With `0` the client uses the speed it detects, or 1000 MBits when it
  detects none.

- `cpu_total_compute` `(int: 0)` - Specifies an override for the total CPU
  compute. This value should be set to `# Cores * Core MHz`. For example, a
  quad-core running at 2 GHz would have a total compute of 8000 (4 \* 2000). Most
  clients can determine their total CPU compute automatically, and thus **in most
  cases this should be left unset.**

- `memory_total_mb` `(int:0)` - Specifies an override for the total memory. If set,
  this value overrides any detected memory.

- `disk_total_mb` `(int:0)` - Specifies an override for the size of the volume
  of the allocation directory (the attribute `unique.storage.bytestotal`).
  **The node offers this size to allocations,** less the disk of
  [`reserved`](#reserved-parameters); the disk of its allocations counts against it.
  This value can be seen in `norca node status` under Allocated Resources. The
  actual total disk space can be determined via the [Read Stats API](/docs/api/client#read-stats)

- `disk_free_mb` `(int:0)` - Specifies an override for the free disk space
  fingerprint attribute `unique.storage.bytesfree`. **This value is not used by
  the scheduler** unless you have constraints set on that attribute: the node
  offers the size of the volume (`disk_total_mb`), not the space free when the
  client starts, which already lacks the data of the allocations on the node.

- `min_dynamic_port` `(int:20000)` - Specifies the minimum dynamic port to be
  assigned. Individual ports and ranges of ports may be excluded from dynamic
  port assignment via [`reserved`](#reserved-parameters) parameters.

- `max_dynamic_port` `(int:32000)` - Specifies the maximum dynamic port to be
  assigned. Individual ports and ranges of ports may be excluded from dynamic
  port assignment via [`reserved`](#reserved-parameters) parameters.

- `node_class` `(string: "")` - Specifies an arbitrary string used to logically
  group client nodes by user-defined class. This value can be used during job
  placement as an [`affinity`][] or [`constraint`][] attribute and other places
  where [variable interpolation][runtime_var_interpolation] is supported.

- `node_pool` `(string: "default")` - Specifies the node pool in which the
  client is registered. If the node pool does not exist yet in the region, it
  is created automatically when the node registers.

- `options` <code>([Options](#options-parameters): nil)</code> - Specifies a
  key-value mapping of internal configuration for clients, such as for driver
  configuration.

- `reserved` <code>([Reserved](#reserved-parameters): nil)</code> - Specifies
  that Norca should reserve a portion of the node's resources from receiving
  tasks. This can be used to target a certain capacity usage for the node. For
  example, a value equal to 20% of the node's CPU could be reserved to target
  a CPU utilization of 80%.

- `servers` `(array<string>: [])` - Specifies an array of addresses to the Norca
  servers this client should join. This list is used to register the client with
  the server nodes and advertise the available resources so that the agent can
  receive work. This may be specified as an IP address or DNS, with or without
  the port. If the port is omitted, the default port of `4647` is used, also for an
  IPv6 address given bare or in brackets (`fd00::1`, `[fd00::1]`). (Norca) **The
  servers must be in the client's own region**: they refuse the RPCs of a node
  that name another region (see
  [clients](/docs/concepts/architecture#clients)).

- `server_join` <code>([server_join][server-join]: nil)</code> - Specifies
  how the Norca client will connect to Norca servers. The `start_join` field
  is not supported on the client. The retry_join fields may directly specify
  the server address or use go-discover syntax for auto-discovery. See the
  [server_join documentation][server-join] for more detail.

- `state_dir` `(string: "[data_dir]/client")` - Specifies the directory to use
  to store client state. By default, this is the top-level
  [data_dir](/docs/configuration#data_dir) suffixed with
  "client", like `"/opt/norca/client"`. This must be an absolute path. See
  [lost client state](#lost-client-state) for a state that is damaged or gone.

- `gc_interval` `(string: "1m")` - Specifies the interval at which Norca
  attempts to garbage collect terminal allocation directories.

- `gc_disk_usage_threshold` `(float: 80)` - Specifies the disk usage percent which
  Norca tries to maintain by garbage collecting terminal allocations.

- `gc_inode_usage_threshold` `(float: 70)` - Specifies the inode usage percent
  which Norca tries to maintain by garbage collecting terminal allocations.

- `gc_max_allocs` `(int: 50)` - Specifies the maximum number of allocations
  which a client will track before triggering a garbage collection of terminal
  allocations. This will _not_ limit the number of allocations a node can run at
  a time, however **after `gc_max_allocs` every new allocation will cause terminal
  allocations to be GC'd.**

- `gc_parallel_destroys` `(int: 2)` - Specifies the maximum number of
  parallel destroys allowed by the garbage collector. This value should be
  relatively low to avoid high resource usage during garbage collections.

- `no_host_uuid` `(bool: true)` - By default a random node UUID will be
  generated, but setting this to `false` will use the system's UUID.

- `cni_path` `(string: "/opt/cni/bin")` - Sets the search path that is used for
  CNI plugin discovery. Multiple paths can be searched using colon delimited
  paths

- `cni_config_dir` `(string: "/opt/cni/config")` - Sets the directory where CNI
  network configuration is located. The client will use this path when fingerprinting
  CNI networks. Filenames should use the `.conflist` extension. Filenames with
  the `.conf` or `.json` extensions are loaded as individual plugin
  configuration.

- `bridge_network_name` `(string: "nomad")` - Sets the name of the bridge to be
  created by Norca for allocations running with bridge networking mode on the
  client.

- `bridge_network_subnet` `(string: "172.26.64.0/20")` - Specifies the subnet
  which the client will use to allocate IP addresses from.

- `bridge_network_hairpin_mode` `(bool: false)` - Specifies if hairpin mode
  is enabled on the network bridge created by Norca for allocations running
  with bridge networking mode on this client. You may use the corresponding
  node attribute `nomad.bridge.hairpin_mode` in constraints.

- `artifact` <code>([Artifact](#artifact-parameters): varied)</code> -
  Specifies controls on the behavior of task
  [`artifact`](/docs/job-specification/artifact/) blocks.

- `template` <code>([Template](#template-parameters): nil)</code> - Specifies
  controls on the behavior of task
  [`template`](/docs/job-specification/template/) blocks.

- `host_volume` <code>([host_volume](#host_volume-block): nil)</code> - Exposes
  paths from the host as volumes that can be mounted into jobs.

- `host_network` <code>([host_network](#host_network-block): nil)</code> - Registers
  additional host networks with the node that can be selected when port mapping.

- `drain_on_shutdown` <code>([drain_on_shutdown](#drain_on_shutdown-block):
  nil)</code> - Controls the behavior of the client when
  [`leave_on_interrupt`][] or [`leave_on_terminate`][] are set and the client
  receives the appropriate signal.

- `alloc_migrate` <code>([alloc_migrate](#alloc_migrate-block): nil)</code> -
  Controls how the client receives the data of a previous allocation on another
  node ([`ephemeral_disk { migrate = true }`][ephemeral_disk_migrate]).

- `cgroup_parent` `(string: "/nomad")` - Specifies the cgroup parent for which cgroup
  subsystems managed by Norca will be mounted under. Currently this only applies to the
  `cpuset` subsystems. **This field is ignored on non Linux platforms.**

  **A client that runs as root outside dev mode does not start without its
  cgroups.** It tries to set up the cgroup parent for up to 10 seconds, since
  at boot the cgroup hierarchy or the systemd slice can appear late, and then
  exits with `client cannot run tasks without its cgroups`, followed by the
  path, the step and the cause of the failure. A dev agent, and a client that
  runs as a normal user, log the failure and run their tasks without cpuset
  management.

  (Norca) On cgroups v2 the client also makes the cgroup `executors` in it, for the helper
  processes of stopped tasks.

- `native_service_discovery` <code>([native_service_discovery](/docs/configuration/native_service_discovery): nil)</code> -
  (Norca) Makes the service lookups of the client's workloads (templates, Task API) return only
  healthy instances by default.

- `dns` <code>([dns](/docs/configuration/dns): nil)</code> - (Norca) Runs the built-in DNS server
  that answers from the native service catalog, and sets the token the client reads the catalog
  with.

- `consul_compat` <code>([consul_compat](/docs/configuration/consul_compat): nil)</code> - (Norca)
  Runs the Consul-compatible HTTP API on top of the native service catalog.

- `bus` - (Norca) Whether the client uses the [system bus](/docs/features/system-bus) of the
  servers.
  - With `enabled = true` (default), the client connects to the bus when a feature needs
    it. It logs in with its node secret, and uses TLS when the agent uses TLS for RPC. The servers
    send their bus addresses with the heartbeat.
  - `enabled = false` keeps the client off the bus.

  The Consul KV of `consul_compat` does not use this connection: the client reaches the bucket of
  the bus through the RPC of the servers, whatever this setting.

  ```hcl
  client {
    bus {
      enabled = true
    }
  }
  ```

- `usage` - (Norca) Whether the client reports the CPU and memory usage of its task groups,
  and the statistics of its host (CPU, memory, the disk of the allocation directory), on the
  [system bus](/docs/features/system-bus#task-group-usage). The servers ask for it while
  the [built-in autoscaler](/docs/configuration/autoscaler) or the
  [metrics store](/docs/configuration/metrics_store) is enabled; with `enabled = true` (default)
  the client then reports every
  [`client_metrics_interval`](/docs/configuration/autoscaler#client_metrics_interval) of the
  servers' `autoscaler` block.
  - `enabled = false` turns the reports
    off on this node, for example when an external monitoring system collects the usage: **its task
    groups then get no built-in autoscaler metrics and no history**, and the node no
    [node metrics](/docs/configuration/metrics_store#node-metrics).
  - A client off the bus
    (`bus { enabled = false }`) reports nothing either.
  - `app_metrics` `(bool: true)` - Whether the client reads the metrics endpoints of the
    allocations of its task groups that have a
    [`metrics`](/docs/job-specification/metrics) block, and sends the values with its usage
    report. **With `false` the groups on this node give no application values**, so a check on
    `app.<name>` sees only the allocations of the other nodes. `enabled = false` stops the
    reads too. A client runs at most 8 reads at once, shared between its jobs; a read that
    gets no slot within its interval is skipped (see
    [the limits of a read](/docs/job-specification/metrics#what-the-client-reads)).
  - `app_scrape_timeout` `(string: "2s")` - How long one read of a metrics endpoint may take,
    the connection and the response together; it must be positive. A read that takes longer
    gives no value for that allocation.

  ```hcl
  client {
    usage {
      enabled            = true
      app_metrics        = true
      app_scrape_timeout = "2s"
    }
  }
  ```

- `secrets` <code>([secrets](/docs/configuration/secrets#client-secrets-block): nil)</code> -
  (Norca) Configures the secret delivery of the client: provider routes, the mapping of Vault
  KV paths to the built-in secret store and the Vault-compatible endpoint for tasks.

### The Range of Dynamic Users

(Norca) The IDs from `dynamic_user_min` to `dynamic_user_max` are for tasks that run as
[dynamic users](/docs/drivers/exec2#dynamic-users).

**How long an ID is in use.** From before the start of the first task of an
allocation until the directory of the allocation is removed from the node. An
ended allocation keeps its IDs until it is [garbage collected](#gc_max_allocs).
An allocation that [takes over the data](/docs/job-specification/ephemeral_disk#the-owner-of-kept-files)
of another one on the node has the same IDs, which are in use until both directories
are gone. An ID is never given to another task before that. The client hands the IDs
out in turn, so one that has become free is not used again right away.

**How large the range has to be.** Count the tasks without a `user` of all
allocations that the node can have at the same time, the running ones and those
that have ended and are not collected yet. With the defaults the client starts to
collect at 50 allocations, so 10000 IDs are far more than a node needs. For a
small range, take at least

```text
(gc_max_allocs + most running allocations) x tasks of an allocation
```

**If no ID is free, a new allocation fails**, and the event of its tasks names the
range. The client does not remove other allocations for it.
[`norca system gc`](/docs/commands/system/gc) frees the IDs of ended allocations.

**How to change the range.** Drain the node first:

1. `norca node drain -enable -self`, and wait until it is complete.
2. `norca system gc`, so that the ended allocations are removed.
3. Change `dynamic_user_min` and `dynamic_user_max`, and restart the client.
4. `norca node eligibility -enable -self`

Without a drain nothing breaks: allocations that are there keep their IDs, also
those outside of the new range, and the log of the client has a warning for each.
But their files keep these IDs, so do not give the old range to other users of
the node before the allocations are gone.

The ranges of two nodes don't have to be the same. When data moves to another
node, the files of a task get the ID that the task has there.

### `chroot_env` Parameters

Drivers based on [isolated fork/exec](/docs/drivers/exec/) implement file
system isolation using chroot on Linux. The `chroot_env` map allows the chroot
environment to be configured using source paths on the host operating system.
The mapping format is:

```text
source_path -> dest_path
```

The following example specifies a chroot which contains just enough to run the
`ls` utility:

```hcl
client {
  chroot_env {
    "/bin/ls"           = "/bin/ls"
    "/etc/ld.so.cache"  = "/etc/ld.so.cache"
    "/etc/ld.so.conf"   = "/etc/ld.so.conf"
    "/etc/ld.so.conf.d" = "/etc/ld.so.conf.d"
    "/etc/passwd"       = "/etc/passwd"
    "/lib"              = "/lib"
    "/lib64"            = "/lib64"
  }
}
```

When `chroot_env` is unspecified, the `exec` driver will use a default chroot
environment with the most commonly used parts of the operating system. Please
see the [Norca `exec` driver documentation](/docs/drivers/exec#chroot) for
the full list.

**The entries are mounted read-only into the chroot of each task**; nothing is copied.
The files of a task, such as its templates, can't be placed below them (see
[Chroot](/docs/drivers/exec#chroot)). A source that does not exist on the node is left
out. Two sources for one destination are an error. When a source contains the
`alloc_dir`, that directory is hidden in the chroot.

**The directories with the configuration of the agent
([`-config`](/docs/commands/agent#command-line-options)) are always empty in a task.** A
directory that other programs use too, such as `/etc` or `/etc/default`, is not hidden. Keep
the configuration in a directory of its own, such as `/etc/norca.d`, with the mode 0700.

### `options` Parameters

> [!WARNING]
> The client configuration options for drivers are deprecated.
> See the [plugin block][plugin-block] documentation for more information.

The following is not an exhaustive list of options for only the Norca
client. To find the options supported by each individual Norca driver, please
see the [drivers documentation](/docs/drivers/).

- `"driver.allowlist"` `(string: "")` - Specifies a comma-separated list of
  allowlisted drivers . If specified, drivers not in the allowlist will be
  disabled. If the allowlist is empty, all drivers are fingerprinted and enabled
  where applicable.

  ```hcl
  client {
    options = {
      "driver.allowlist" = "docker,qemu"
    }
  }
  ```

- `"driver.denylist"` `(string: "")` - Specifies a comma-separated list of
  denylisted drivers . If specified, drivers in the denylist will be
  disabled.

  ```hcl
  client {
    options = {
      "driver.denylist" = "docker,qemu"
    }
  }
  ```

- `"env.denylist"` `(string: see below)` - Specifies a comma-separated list of
  environment variable keys not to pass to these tasks. **Norca passes the host
  environment variables to `exec`, `raw_exec` and `java` tasks.** If specified,
  the defaults are overridden. If a value is provided, **all** defaults are
  overridden (they are not merged).

  ```hcl
  client {
    options = {
      "env.denylist" = "MY_CUSTOM_ENVVAR"
    }
  }
  ```

  The default list is:

  ```text
  CONSUL_TOKEN
  CONSUL_HTTP_TOKEN
  VAULT_TOKEN
  NORCA_LICENSE
  AWS_ACCESS_KEY_ID
  AWS_SECRET_ACCESS_KEY
  AWS_SESSION_TOKEN
  GOOGLE_APPLICATION_CREDENTIALS
  ```

- `"user.denylist"` `(string: see below)` - Specifies a comma-separated
  denylist of usernames for which a task is not allowed to run. This only
  applies if the driver is included in `"user.checked_drivers"`. If a value is
  provided, **all** defaults are overridden (they are not merged).

  ```hcl
  client {
    options = {
      "user.denylist" = "root,ubuntu"
    }
  }
  ```

  The default list is:

  ```text
  root
  Administrator
  ```

  **A user is refused however the job names it**: by its name, by its ID, or with a
  group. Each user with the ID 0 is `root`.

  Where `root` is refused:
  - **A job cannot name its group either**: `nobody:root`, `nobody:0`, or another group with
    the ID 0 on the node. A user without a name, as `:www`, counts as `root`. Groups that a
    user is in on the node are not affected.
  - **A `user` that is only a number, as `1234`, needs a group too**, as `1234:1234`, unless
    the node has a user with that ID. Without a group and an entry in the passwd file, such
    a task would have the group of `root`.

- `"user.checked_drivers"` `(string: see below)` - Specifies a comma-separated
  list of drivers for which to enforce the `"user.denylist"`. For drivers using
  containers, this enforcement is usually unnecessary. If a value is provided,
  **all** defaults are overridden (they are not merged).

  ```hcl
  client {
    options = {
      "user.checked_drivers" = "exec,raw_exec"
    }
  }
  ```

  The default list is:

  ```text
  exec
  exec2
  qemu
  java
  ```

  The [Norca deployer](/docs/deployer/configuration#driver-options) sets this option with
  `driver_options.exec2.allow_root`.

- `"fingerprint.allowlist"` `(string: "")` - Specifies a comma-separated list of
  allowlisted fingerprinters. If specified, any fingerprinters not in the
  allowlist will be disabled. If the allowlist is empty, all fingerprinters are
  used.

  ```hcl
  client {
    options = {
      "fingerprint.allowlist" = "network"
    }
  }
  ```

- `"fingerprint.denylist"` `(string: "")` - Specifies a comma-separated list of
  denylisted fingerprinters. If specified, any fingerprinters in the denylist
  will be disabled.

  ```hcl
  client {
    options = {
      "fingerprint.denylist" = "network"
    }
  }
  ```

- `"fingerprint.network.disallow_link_local"` `(string: "false")` - Specifies
  whether the network fingerprinter should ignore link-local addresses in the
  case that no globally routable address is found. The fingerprinter will always
  prefer globally routable addresses.

  ```hcl
  client {
    options = {
      "fingerprint.network.disallow_link_local" = "true"
    }
  }
  ```

### `reserved` Parameters

`cpu`, `memory` and `disk` must not be negative; the agent does not start otherwise.

- `cpu` `(int: 0)` - Specifies the amount of CPU to reserve, in MHz.

- `cores` `(string: "")` - Specifies the cpuset of CPU cores to reserve. No task gets one
  of them for its [`cores`](/docs/job-specification/resources#cores).
  - **The MHz of these cores are not offered to tasks, on every system.** When `cpu` is
    set too, the larger of the two counts, not the sum. The node reports that value as its
    reserved CPU.
  - **Tasks without `cores` are kept off these cores on Linux only.** When no other core is
    left, they run on them.
  - A task that already has a core that is reserved later keeps it until it is replaced.
    Until then the core counts twice on the node: for the task and as reserved.
  - The agent does not start with a range that ends before it starts, such as `4-0`.

  ```hcl
    client {
      reserved {
        cores = "0-4"
      }
    }
  ```

- `memory` `(int: 0)` - Specifies the amount of memory to reserve, in MB.

- `disk` `(int: 0)` - Specifies the amount of disk to reserve, in MB. It is
  taken once from the size of the volume of the allocation directory, which
  the node offers to allocations. A value that is not less than that size
  leaves no disk for allocations, and the client logs a warning.

- `reserved_ports` `(string: "")` - Specifies a comma-separated list of ports
  to reserve on all fingerprinted network devices. Ranges can be specified by
  using a hyphen separating the two inclusive ends. See also
  [`host_network`](#host_network-block) for reserving ports on specific host
  networks. An allocation that already uses a port that is added later, here or in a
  `host_network`, keeps it until it is replaced. New allocations do not get the port.

### `artifact` Parameters

- `http_read_timeout` `(string: "30m")` - Specifies the maximum duration in
  which an HTTP download request must complete before it is canceled. Set to
  `0` to not enforce a limit.

- `http_max_size` `(string: "100GB")` - Specifies the maximum size allowed for
  artifacts downloaded via HTTP. Set to `0` to not enforce a limit.

- `gcs_timeout` `(string: "30m")` - Specifies the maximum duration in which a
  Google Cloud Storage operation must complete before it is canceled. Set to
  `0` to not enforce a limit.

- `git_timeout` `(string: "30m")` - Specifies the maximum duration in which a
  Git operation must complete before it is canceled. Set to `0` to not enforce
  a limit.

- `hg_timeout` `(string: "30m")` - Specifies the maximum duration in which a
  Mercurial operation must complete before it is canceled. Set to `0` to not
  enforce a limit.

- `s3_timeout` `(string: "30m")` - Specifies the maximum duration in which an
  S3 operation must complete before it is canceled. Set to `0` to not enforce a
  limit.

- `decompression_size_limit` `(string: "100GB")` - Specifies the maximum amount
  of data that will be decompressed before triggering an error and cancelling the
  operation. Set to `"0"` to not enforce a limit.

- `decompression_file_count_limit` `(int: 4096)` - Specifies the maximum number
  of files that will be decompressed before triggering an error and cancelling the
  operation. Set to `0` to not enforce a limit.

- `disable_filesystem_isolation` `(bool: false)` - Specifies whether filesystem
  isolation should be disabled for artifact downloads. Applies only to systems
  where filesystem isolation via [landlock] is possible (Linux kernel 5.13+).

- `set_environment_variables` `(string:"")` - Specifies a comma separated list
  of environment variables that should be inherited by the artifact sandbox from
  the Norca client's environment. By default a minimal environment is set including
  a `PATH` appropriate for the operating system.

### `template` Parameters

A `template` block that sets some of these fields keeps the defaults of the
others, the default `function_denylist` among them. To allow every function,
set `function_denylist = []`.

- `function_denylist` `([]string: ["plugin", "writeToFile"])` - Specifies a
  list of template rendering functions that should be disallowed in job specs.
  By default the `plugin` and `writeToFile` functions are disallowed as **they
  allow unrestricted root access to the host.**

- `disable_file_sandbox` `(bool: false)` - Allows templates access to arbitrary
  files on the client host via the `file` function. By default, templates can
  access files only within the [task working directory], also through a link.

- `max_stale` `(string: "87600h")` - This is the maximum interval to allow "stale"
  data. If `max_stale` is set to `0`, only the Consul leader will respond to queries, and
  requests that reach a follower will forward to the leader. In large clusters with
  many requests, this is not as scalable. This option allows any follower to respond
  to a query, so long as the last-replicated data is within this bound. Higher values
  result in less cluster load, but are more likely to have outdated data. This default
  of 10 years (`87600h`) matches the default Consul configuration.

- `wait` `(map: { min = "5s" max = "4m" })` - Defines the minimum and maximum amount
  of time to wait before attempting to re-render a template. Consul Template re-renders
  templates whenever rendered variables from Consul, Norca, or Vault change. However in
  order to minimize how often tasks are restarted or reloaded, Norca will configure Consul
  Template with a backoff timer that will tick on an interval equal to the specified `min`
  value. Consul Template will always wait at least as long as the `min` value specified.
  - If the underlying data has not changed between two tick intervals, Consul Template will
    re-render.
  - If the underlying data has changed, Consul Template will delay re-rendering
    until the underlying data stabilizes for at least one tick interval, or the configured
    `max` duration has elapsed.
  - Once the `max` duration has elapsed, Consul Template will
    re-render the template with the data available at the time.

  This is useful to enable in
  systems where Consul is in a degraded state, or the referenced data values are changing
  rapidly, because it will reduce the number of times a template is rendered. This
  configuration is also exposed in the _task template block_ to allow overrides per task.

  ```hcl
  wait {
    min     = "5s"
    max     = "4m"
  }
  ```

- `wait_bounds` `(map: nil)` - Defines client level lower and upper bounds for
  per-template `wait` configuration. If the individual template configuration has
  a `min` lower than `wait_bounds.min` or a `max` greater than the `wait_bounds.max`,
  the bounds will be enforced, and the template `wait` will be adjusted before being
  sent to `consul-template`.

  ```hcl
  wait_bounds {
    min     = "5s"
    max     = "10s"
  }
    ```

- `block_query_wait` `(string: "5m")` - This is the amount of time to wait
  for the results of a blocking query. Many endpoints in Consul support a feature known as
  "blocking queries". A blocking query is used to wait for a potential change
  using long polling.

- `consul_retry` `(map: { attempts = 12 backoff = "250ms" max_backoff = "1m" })`-
  This controls the retry behavior when an error is returned from Consul. The template
  runner uses exponential back-off and retry functions to wait for the Consul cluster
  to become available, as is customary in distributed systems. **When the attempts
  are used up, the template fails its task** (`Template failed: ...`), with the
  defaults after about five minutes, and the allocation follows the
  [`reschedule`][reschedule] policy of its group. To keep waiting for good, set
  `attempts = 0`.

  ```hcl
  consul_retry {
    # This specifies the number of attempts to make before giving up. Each
    # attempt adds the exponential backoff sleep time. Setting this to
    # zero will implement an unlimited number of retries.
    attempts = 12
    # This is the base amount of time to sleep between retry attempts. Each
    # retry sleeps for an exponent of 2 longer than this base. For 5 retries,
    # the sleep times would be: 250ms, 500ms, 1s, 2s, then 4s.
    backoff = "250ms"
    # This is the maximum amount of time to sleep between retry attempts.
    # When max_backoff is set to zero, there is no upper limit to the
    # exponential sleep between retry attempts.
    # If max_backoff is set to 10s and backoff is set to 1s, sleep times
    # would be: 1s, 2s, 4s, 8s, 10s, 10s, ...
    max_backoff = "1m"
  }
  ```

- `vault_retry` `(map: { attempts = 12 backoff = "250ms" max_backoff = "1m" })` -
  This controls the retry behavior when an error is returned from Vault. The
  template runner uses exponential back-off and retry functions to wait for the
  cluster to become available, as is customary in distributed systems. **When the
  attempts are used up, the template fails its task** (`Template failed: ...`),
  with the defaults after about five minutes, and the allocation follows the
  [`reschedule`][reschedule] policy of its group. To keep waiting for good, set
  `attempts = 0`.

  ```hcl
  vault_retry {
    # This specifies the number of attempts to make before giving up. Each
    # attempt adds the exponential backoff sleep time. Setting this to
    # zero will implement an unlimited number of retries.
    attempts = 12
    # This is the base amount of time to sleep between retry attempts. Each
    # retry sleeps for an exponent of 2 longer than this base. For 5 retries,
    # the sleep times would be: 250ms, 500ms, 1s, 2s, then 4s.
    backoff = "250ms"
    # This is the maximum amount of time to sleep between retry attempts.
    # When max_backoff is set to zero, there is no upper limit to the
    # exponential sleep between retry attempts.
    # If max_backoff is set to 10s and backoff is set to 1s, sleep times
    # would be: 1s, 2s, 4s, 8s, 10s, 10s, ...
    max_backoff = "1m"
  }
  ```

- `nomad_retry` `(map: { attempts = 12 backoff = "250ms" max_backoff = "1m" })` -
  This controls the retry behavior when an error is returned from Norca. The
  template runner uses exponential back-off and retry functions to wait for the
  cluster to become available, as is customary in distributed systems. **When the
  attempts are used up, the template fails its task** (`Template failed: ...`),
  with the defaults after about five minutes, and the allocation follows the
  [`reschedule`][reschedule] policy of its group. To keep waiting for good, set
  `attempts = 0`.

  ```hcl
  nomad_retry {
    # This specifies the number of attempts to make before giving up. Each
    # attempt adds the exponential backoff sleep time. Setting this to
    # zero will implement an unlimited number of retries.
    attempts = 12
    # This is the base amount of time to sleep between retry attempts. Each
    # retry sleeps for an exponent of 2 longer than this base. For 5 retries,
    # the sleep times would be: 250ms, 500ms, 1s, 2s, then 4s.
    backoff = "250ms"
    # This is the maximum amount of time to sleep between retry attempts.
    # When max_backoff is set to zero, there is no upper limit to the
    # exponential sleep between retry attempts.
    # If max_backoff is set to 10s and backoff is set to 1s, sleep times
    # would be: 1s, 2s, 4s, 8s, 10s, 10s, ...
    max_backoff = "1m"
  }
  ```

### `host_volume` Block

The `host_volume` block is used to make volumes available to jobs.

The key of the block corresponds to the name of the volume for use in the
`source` parameter of a `"host"` type [`volume`](/docs/job-specification/volume/)
and ACLs.

```hcl
client {
  host_volume "ca-certificates" {
    path = "/etc/ssl/certs"
    read_only = true
  }
}
```

#### `host_volume` Parameters

- `path` `(string: "", required)` - Specifies the path on the host that should
  be used as the source when this volume is mounted into a task. **The path must
  exist on client startup.**

- `read_only` `(bool: false)` - Specifies whether the volume should only ever be
  allowed to be mounted `read_only`, or if it should be writeable.

### `host_network` Block

The `host_network` block is used to register additional host networks with
the node that can be used when port mapping.

The key of the block corresponds to the name of the network used in the
[`host_network`](/docs/job-specification/network#host-networks).

```hcl
client {
  host_network "public" {
    cidr = "203.0.113.0/24"
    reserved_ports = "22,80"
  }
}
```

#### `host_network` Parameters

- `cidr` `(string: "")` - Specifies a cidr block of addresses to match against.
  If an address is found on the node that is contained by this cidr block, the
  host network will be registered with it.

- `interface` `(string: "")` - Filters searching of addresses to a specific interface.

- `reserved_ports` `(string: "")` - Specifies a comma-separated list of ports to
  reserve on all addresses associated with this network. Ranges can be specified by using
  a hyphen separating the two inclusive ends.
  [`reserved.reserved_ports`](#reserved_ports) are also reserved on each host
  network.

### `drain_on_shutdown` Block

The `drain_on_shutdown` block controls the behavior of the client when
[`leave_on_interrupt`][] or [`leave_on_terminate`][] are set. **By default
`drain_on_shutdown` is not configured and clients will not drain on any
signal.** With several configuration files, `force = false` and `ignore_system_jobs = false`
in a later one replace `true` of an earlier one.

If `drain_on_shutdown` is configured, the node will drain itself when receiving
the appropriate signal (`SIGINT` for `leave_on_interrupt` or `SIGTERM` on
`leave_on_terminate`). By default this acts similarly to running [`norca node
drain -self -no-deadline`][]. The client drains itself with its node secret ID
and needs no ACL token for it; with ACLs enabled, the servers let a node secret
ID drain only its own node.

The agent waits for the drain before it shuts down: up to the `deadline` and a
margin of 5 seconds, plus the 5 seconds it gives every graceful leave. A forced
drain is waited for up to the client's [`max_kill_timeout`](#max_kill_timeout)
and the margin. With `deadline = "0"` the agent waits until the drain is done.
The drain includes the unmount of the CSI volumes, also with
`ignore_system_jobs` when their plugins run as system jobs, because the plugins
end with the client: give it a deadline that covers it.
**A second interrupt or terminate signal ends the wait at once**, and the
agent shuts down without waiting for the rest of the drain.

After the restart, the node becomes eligible for scheduling again when the
drain was its own shutdown drain. The client keeps a record of the drain in
its state, and once it is registered again it marks the node eligible, if the
node is still ineligible and its last drain is that drain. The node stays
ineligible when:

- the node was ineligible or an operator drain was running when the agent
  stopped: the client keeps a record only of a drain that starts on an
  eligible node, and only when it can read the node from the servers;
- an operator drained the node after the shutdown drain, since that drain
  replaces the last drain of the node;
- an operator updated the shutdown drain while it ran, or canceled it with
  `norca node drain -disable -keep-ineligible`: the drain is the operator's from
  then on, and the client neither ends it nor makes the node eligible;
- an operator ran [`norca node eligibility -disable`][] on the node after the
  shutdown drain started, also while the agent was down. The client finds it
  among the node events, of which the servers keep the last ten: when more
  than ten node events follow it, the node is made eligible again;
- the client lost its state dir.

**A restore that the [rebalancer](/docs/features/rebalancer#restoring-eligibility) still
has to make is not lost.** When the agent stops while a drain of the rebalancer runs, or
before the node is eligible again after it, the servers make the node eligible after the
restart, not the client.

A drain that was still running when the agent was stopped, for example by
`SIGKILL`, ends when the node is marked eligible again.

> [!WARNING]
> Note that even if no deadline is set, **your init system may send `SIGKILL` to
> Norca if the drain takes longer than allowed by the service shutdown.** For
> example, when running under Linux with `systemd`, you should adjust the
> [`TimeoutStopSec`][] value in the `norca.service` unit file to account for
> enough time for the client to drain.

```hcl
client {
  # Either leave_on_interrupt or leave_on_terminate must be set
  # for this to take effect.
  drain_on_shutdown {
    deadline           = "1h"
    force              = false
    ignore_system_jobs = false
  }
}
```

- `deadline` `(string: "1h")` - Set the deadline by which all allocations must
  be moved off the client. Remaining allocations after the deadline are removed
  from the client, regardless of their [`migrate`][] block. Defaults to 1 hour.

- `force` `(bool: false)` - Setting to `true` drains all the allocations on the
  client immediately, ignoring the [`migrate`][] block and the `deadline`.

  > [!WARNING]
  > Note if you have
  > multiple allocations for the same job on the draining client without
  > additional allocations on other clients, **this will result in an outage for
  > that job until the drain is complete.**

- `ignore_system_jobs` `(bool: false)` - Setting to `true` allows the drain to
  complete without stopping system job allocations. By default system jobs (and
  CSI plugins) are stopped last.

### `alloc_migrate` Block

The `alloc_migrate` block controls the path by which this client receives the
data of a previous allocation that ran on another node
([`ephemeral_disk { migrate = true }`][ephemeral_disk_migrate]). The setting
belongs to the client of the new allocation, the one that receives the data.

```hcl
client {
  alloc_migrate {
    mode = "auto"
    port = 4651
  }
}
```

- `mode` `(string: "auto")` - Sets the path of the data. One of:
  - `auto` - When the previous node is in the same datacenter, the client
    copies the data directly from it. When the connection cannot be made (it is
    refused, it is not up within 5 seconds including the TLS handshake, the TLS
    handshake or a certificate is refused, or the previous node publishes no
    direct address), or when the previous node answers that it is busy (503,
    after the request waited up to one minute for a free transfer), that the
    request is forbidden (403) or that it has no such allocation (404),
    the client uses the server relay for the rest of the migration. The servers
    check the request again on the relay, which has no limit of transfers. When
    the previous node is in another datacenter, the client uses the relay at
    once. When the previous node is busy, the fallback to the relay can come up
    to one minute later.
  - `direct` - Direct only. A failed attempt is retried like a failure of the
    relay, and a forbidden or not-found answer is final. A busy previous node
    is asked again for about 15 minutes from the first attempt (an attempt
    that is still waiting for a free transfer can end up to a minute later),
    while the new allocation waits to start; these retries do not count
    against the 5 attempts. Busy is the busy answer, which the previous node
    gives after the wait for a free transfer, or at once after the TLS
    handshake when it already holds 64 connections in all; or a connection
    the previous node closes in the TLS handshake because the new client
    already holds 16 connections to it (4 transfers and 12 waiting requests).
    When the previous node stays busy for about 15 minutes, the data is not
    migrated. Stopping the new
    allocation, or shutting down its client, ends the wait. When the previous
    node is in another datacenter, the data is not migrated, and the task event
    `Previous Data Not Migrated` gives the reason `direct mode, the previous
    allocation is in datacenter <dc>`. When the previous node has no direct
    listener, the reason is `direct mode, the previous node has no direct
    listener`.
  - `relay` - Always through the servers.

- `port` `(int: 4651)` - The TCP port of the direct listener that every client
  opens. It must be between 1 and 65535 and must not be one of the other ports of
  the agent (`ports.http`, `rpc`, `serf`, `bus`, `bus_cluster`,
  `bus_leafnode`). Each client publishes its own address and port, and the
  new client dials the address the previous node published, so the ports may
  differ between clients. Equal ports only make the firewall rule simpler.

There is never a direct path between datacenters: the servers give the direct
token only to a replacement in the datacenter of the previous node, and the
previous client checks the token against its own datacenter.

The client logs every migration that brought the data at the `INFO` level, as
`migrated the data of the previous allocation` with the fields `path`
(`direct` or `relay`) and `bytes`. When the data is not migrated, the message
of the `Previous Data Not Migrated` task event ends with the path of the last
attempt, `(path: direct)` or `(path: relay)`.

Every client with [`tls { rpc = true }`][tls] opens the listener. Without TLS
for RPC there is no listener, and `auto` uses the relay. The listener serves
only the snapshot of an allocation, with no exec, no file system and no API. It
requires mutual TLS: the connecting client must present a client certificate of
the region (`client.<region>.norca`) that the agent CA signed. It binds to the
host of the advertised HTTP address of the client and publishes its address in
the node attribute `norca.alloc_migrate.address`. It serves 4 transfers at a
time. A further request waits up to one minute for a free transfer, in the
order the requests came; only a request with a client certificate of the region
and valid tokens waits. When the minute ends without a free transfer, the
request is told that the client is busy: in `auto` mode the new client then
uses the relay, in `direct` mode it tries again. The listener accepts 16
connections per source IP and 64 connections after the TLS handshake, waiting
requests included, and gives a connection 10 seconds for the TLS handshake.

The listener presents the agent certificate of the client, and the connecting
client checks it for the name `client.<region>.norca`. An agent that runs both
a server and a client has one certificate for both: a certificate you make
yourself needs `client.<region>.norca` as a subject alternative name beside the
server name, or the migrations from and to that node go through the relay
(`auto`) or fail (`direct`). The [Norca deployer][deployer_security] adds the
name on its own.

The listener also stays closed when the advertised HTTP address names no host
or when the bind fails; the client then logs a warning, removes the node
attribute, and `auto` uses the relay.

The TCP port of every client must be open to the other clients of its
datacenter and nowhere else. The previous node must still be up and connected
to the servers on both paths.

## Lost Client State

(Norca) The state in [`state_dir`](#state_dir) tells the client which processes belong
to its allocations. When that state is lost or can't be read, the client doesn't know
them any more. **For each allocation that the servers have as running, it first stops
what is left of the old processes, and then starts the allocation again on the same
node with its data**, as after a restart of the machine.

When the driver can't be sure that nothing is left, nothing is started beside the old
task: the allocation is reported as failed, an event of the task names the directory
to look for, and the servers place a replacement. **Look then on the node for processes
that use this directory, and stop them.** What a driver can tell:

| Driver | Can tell whether something is left |
| --- | --- |
| `docker`, `exec2` | Always |
| `raw_exec`, `qemu` | On Linux with cgroups v2, and on Windows. With cgroups v1 only while the process that runs the task is there |
| `exec`, `java` | With cgroups v2. With cgroups v1 only while the process that runs the task, or its saved container, is there |
| Drivers in a plugin of their own | Never |

`raw_exec` without cgroups, with `no_cgroups = true` or an agent that isn't root, tells as
much as with cgroups v1.

**After a restart of the machine the driver doesn't have to tell.** The allocation starts
again on the node with any driver when

- the directory of the allocation is gone too,
- the machine was started more than a minute after the last start or event of the tasks of
  the allocation that the servers know, and
- the servers know the start of the tasks that ran.

An event of the task then names both times. The clock of the machine is compared with the
times that the client reported before, so keep the clocks of the nodes synchronized. A
process that a driver finds counts more than the times, and drivers that run their tasks on
other machines are left out.

**When the directory of the allocation is gone, its prestart tasks run again.** The main
tasks would otherwise start without the files that the prestart tasks made for them. This
holds for prestart tasks that had ended and aren't sidecars, and only when a main task is to
start again. An event of the task says so. What a prestart task did outside of the
allocation, for example a migration of a database, is then done a second time: write such
tasks so that they can run more than once. While the directory is there, a prestart task
that had ended doesn't run again. Other data that the tasks had in the directory is gone.

For a driver or a host that the table does not name, count on a replacement, unless the
machine was restarted as described above.

**If the agent does not start because a file of the state is damaged**, the error names
the path: move it to another place and start the agent again. Keep `client-id` and
`secret-id`, which are the identity of the node: without them the client registers as a
new node, and doesn't look for what is left of the allocations of the old one.

## `client` Examples

### Common Setup

This example shows the most basic configuration for a Norca client joined to a
cluster.

```hcl
client {
  enabled = true
  server_join {
    retry_join = [ "1.1.1.1", "2.2.2.2" ]
    retry_max = 3
    retry_interval = "15s"
  }
}
```

### Reserved Resources

This example shows a sample configuration for reserving resources to the client.
This is useful if you want to allocate only a portion of the client's resources
to jobs.

```hcl
client {
  enabled = true

  reserved {
    cpu            = 500
    memory         = 512
    disk           = 1024
    reserved_ports = "22,80,8500-8600"
  }
}
```

### Custom Metadata, Network Speed, and Node Class

This example shows a client configuration which customizes the metadata, network
speed, and node class. The scheduler can use this information while processing
[constraints][metadata_constraint]. The metadata is completely user configurable;
the values below are for illustrative purposes only.

```hcl
client {
  enabled       = true
  network_speed = 500
  node_class    = "prod"

  meta {
    owner           = "ops"
    cached_binaries = "redis,apache,nginx,jq,cypress,nodejs"
    rack            = "rack-12-1"
  }
}
```

[`affinity`]: /docs/job-specification/affinity/
[ephemeral_disk_migrate]: /docs/job-specification/ephemeral_disk#migrate
[tls]: /docs/configuration/tls/
[deployer_security]: /docs/deployer/security#tls-and-the-internal-ca
[reschedule]: /docs/job-specification/reschedule/
[`constraint`]: /docs/job-specification/constraint/
[plugin-options]: #plugin-options
[plugin-block]: /docs/configuration/plugin/
[server-join]: /docs/configuration/server_join/ 'Server Join'
[metadata_constraint]: /docs/job-specification/constraint#user-specified-metadata 'Norca User-Specified Metadata Constraint Example'
[runtime_var_interpolation]: /docs/runtime/interpolation/
[task working directory]: /docs/runtime/environment#task-directories 'Task directories'
[go-sockaddr/template]: https://godoc.org/github.com/hashicorp/go-sockaddr/template
[landlock]: https://docs.kernel.org/userspace-api/landlock.html
[`leave_on_interrupt`]: /docs/configuration#leave_on_interrupt
[`leave_on_terminate`]: /docs/configuration#leave_on_terminate
[`migrate`]: /docs/job-specification/migrate/
[`norca node drain -self -no-deadline`]: /docs/commands/node/drain/
[`norca node eligibility -disable`]: /docs/commands/node/eligibility/
[`TimeoutStopSec`]: https://www.freedesktop.org/software/systemd/man/systemd.service.html#TimeoutStopSec=
