---
title: "Exec2 Driver"
linkTitle: "Drivers: Exec2"
description: "The exec2 task driver runs processes without an image, isolated with Landlock, cgroups v2 and anonymous users."
adapted:
  name: "HashiCorp nomad-driver-exec2 v0.1.1"
  path: "README.md"
  copyright: "Copyright (c) HashiCorp, Inc."
---

Name: `exec2`

The `exec2` driver runs a command on the host without a container image, like
[`exec`](/docs/drivers/exec/) and [`raw_exec`](/docs/drivers/raw_exec/), with a
different isolation model: instead of a chroot it limits what the task may
reach on the host filesystem with the [Landlock LSM][landlock], runs the task
as an [anonymous user](#dynamic-users) that no other task has, and limits CPU,
memory and processes with cgroups v2. Tasks start fast and need no copy of the
host filesystem.

The driver comes from the HashiCorp `nomad-driver-exec2` plugin v0.1.1 (MPL
2.0), built into the Norca agent on Linux; **it needs no plugin installation.**

## Task Configuration

```hcl
task "webservice" {
  driver = "exec2"

  config {
    command = "python3"
    args    = ["-m", "http.server", "${NORCA_PORT_http}", "--directory", "${NORCA_TASK_DIR}"]
    unveil  = ["r:/etc/mime.types"]
  }
}
```

The `exec2` driver supports the following configuration in the job spec:

- `command` `(string: <required>)` - The command to run. The path of the
  command is not made reachable automatically: a binary outside the default
  paths (see [unveil](#filesystem-isolation-unveil)) must be unveiled with
  `unveil` or the plugin option `unveil_paths`. A command that cannot be found
  or run ends the task with exit code 127. For a command that a signal ended, the
  exit code is 128 plus the number of the signal.

- `args` `(array<string>: [])` - Arguments of the command. References to
  environment variables and [interpolated Norca
  variables](/docs/runtime/interpolation/) are resolved before the task starts.

- `unveil` `(array<string>: [])` - More host paths the task may reach, as
  `<mode>:<path>` (see [unveil](#filesystem-isolation-unveil)). Allowed only if
  the plugin option `unveil_by_task` is `true`; otherwise the task does not
  start.

- `oom_score_adj` `(int: 0)` - The `oom_score_adj` of the task process: how
  likely the kernel picks it when the node runs out of memory (a higher value
  makes it more likely, see `proc(5)`). The value of the agent is not passed on.

- `pids_limit` `(int: 0)` - The most processes and threads the task may run
  (`pids.max`). It may only lower the plugin option `pids_limit`; a higher value
  fails the start. `0` uses the plugin option.

The task [`user`](/docs/job-specification/task#user) is optional: without it
the task runs as a [dynamic user](#dynamic-users).

Environment variables whose name begins with `LD_` are not passed on to the command.

## Examples

A batch job that prints its environment, as a dynamic user and with the
default paths only:

```hcl
job "env" {
  type = "batch"

  group "group" {
    task "task" {
      driver = "exec2"

      config {
        command = "env"
      }
    }
  }
}
```

A web server that serves a rendered page from its task directory. The task
needs read access to `/etc/mime.types`, which the plugin must allow with
`unveil_by_task = true`:

```hcl
job "http" {
  group "web" {
    network {
      port "http" {
        static = 8181
      }
    }

    task "python" {
      driver = "exec2"

      config {
        command = "python3"
        args    = ["-m", "http.server", "${NORCA_PORT_http}", "--directory", "${NORCA_TASK_DIR}"]
        unveil  = ["r:/etc/mime.types"]
      }

      template {
        destination = "local/index.html"
        data        = "<html><body><p>Hello</p></body></html>"
      }

      resources {
        cpu    = 200
        memory = 128
      }
    }
  }
}
```

A Java program from the allocation directory. The JVM reads its configuration
from `/etc/java-17-openjdk` on this host (the path differs between
distributions):

```hcl
job "java" {
  type = "batch"

  group "group" {
    task "main" {
      driver = "exec2"

      config {
        command = "/usr/bin/java"
        args    = ["-cp", "${NORCA_ALLOC_DIR}", "Test"]
        unveil  = ["r:/etc/java-17-openjdk"]
      }
    }
  }
}
```

## Capabilities

The `exec2` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation    |
| -------------------- | ----------------- |
| `norca alloc signal` | true              |
| `norca alloc exec`   | false             |
| filesystem isolation | unveil            |
| network isolation    | none, host, group |
| volume mounting      | none              |
| dynamic users        | true              |

Because `norca alloc exec` is not supported, `script` checks cannot run in an
`exec2` task. Host volumes and CSI volumes cannot be mounted into the task; the
task can reach a host path that is unveiled for it. In `bridge` network mode the
task joins the network namespace of the allocation, so the
[network rules](/docs/features/network-rules) apply to it as to other tasks.

## Client Requirements

- Linux with cgroups v2 (the node attribute `unique.cgroup.version` is `v2`).
- The Landlock LSM enabled in the kernel (the node attribute
  `kernel.landlock` is set). **The driver requires Landlock: if the kernel does
  not support it, the task fails at start.**
- The `unshare` and `nsenter` commands (util-linux).
- The Norca client running as root.

Recent distributions, for example Ubuntu 22.04 and later or Fedora 36 and
later, meet these requirements. The driver checks the root user and the two
commands when it fingerprints the node; to place tasks only on nodes with
Landlock, use a constraint:

```hcl
constraint {
  attribute = "${attr.kernel.landlock}"
  operator  = "is_set"
}
```

## Plugin Options

```hcl
plugin "exec2" {
  config {
    unveil_defaults = true
    unveil_paths    = ["rx:/opt/bin", "r:/srv/certs"]
    unveil_by_task  = false
    pids_limit      = 4096
    allow_swap      = false
  }
}
```

- `unveil_defaults` `(bool: true)` - Unveil the default system paths and the
  task's own directories (see below). With `false`, a task reaches only the
  paths in `unveil_paths` and its `unveil` list.

- `unveil_paths` `(array<string>: [])` - Host paths every `exec2` task may
  reach, as `<mode>:<path>`.

- `unveil_by_task` `(bool: false)` - Whether jobs may unveil more paths with the
  task option `unveil`.

- `pids_limit` `(int: 0)` - The most processes and threads a task may run on
  this node (`pids.max`). A task may set a lower limit with its own
  `pids_limit`, not a higher one. `0` means no limit.

- `allow_swap` `(bool: false)` - Let tasks use swap. By default the driver sets
  `memory.swap.max` to `0`, as the Docker driver disables swap for its
  containers.

## Client Attributes

The `exec2` driver sets the following client attributes:

- `driver.exec2` - Set to `1` when the driver is available.
- `driver.exec2.unveil.defaults` - The value of the plugin option
  `unveil_defaults`.
- `driver.exec2.unveil.tasks` - The value of the plugin option
  `unveil_by_task`.

## Filesystem Isolation (unveil)

The task runs on the host filesystem, but Landlock limits which paths it may
reach. A path is given with the access it grants, modeled after the OpenBSD
`unveil` system call: a prefix of `r` (read), `w` (write), `x` (execute) and
`c` (create), then a colon and the path.

| Path                  | Access                                   |
| --------------------- | ---------------------------------------- |
| `r:/srv/www`          | read files under `/srv/www`              |
| `rwc:/var/cache/app`  | read, write and create under the path    |
| `rx:/opt/bin/app`     | read and execute one program             |
| `wc:/var/log/app`     | write and create files under the path    |

With `unveil_defaults = true` the task may reach:

- its task directory, the shared allocation directory, its secrets directory
  and the task's `tmp` directory (`NORCA_TASK_DIR`, `NORCA_ALLOC_DIR`,
  `NORCA_SECRETS_DIR`), with read, write, execute and create access;
- `/bin`, `/usr/bin` and `/usr/local/bin` for reading and executing;
- the groups of system paths that the [go-landlock] library defines: shared
  libraries and the dynamic linker configuration, standard I/O devices and
  `/tmp`, the DNS files (`/etc/hosts`, `/etc/resolv.conf` and others) and the
  system CA certificates. Paths that do not exist on the node are skipped.

**Everything else on the host is out of reach, also for a task that runs as
root.**

## Dynamic Users

A task without a `user` runs as a dynamic user: the client gives it a user ID
from a range reserved for this purpose, and uses it as both UID and GID. The
user is not in `/etc/passwd`; the task sees it as `USER=norca:<id>` and has no
home directory (`HOME=/nonexistent`). **A job can't ask for such a user by
name**: `user = "norca:<id>"` is refused when the job is submitted, and by the
client.

**No other task has the same ID while files of the task can be on the node**, so
no other task can read them, and neither can a user of the host. The files the
client writes for the task (secrets, the workload identity token, the mTLS
certificates and the task API socket) belong to the dynamic user too.

The range is set in the client configuration with
[`dynamic_user_min` and `dynamic_user_max`][range] (default 80000 to 89999).
Choose a range that no user or group of the node uses.

### How long a task has its ID

An allocation has the IDs of all its tasks before the first one starts. It keeps
them after the tasks have ended, until the client removes the directory of the
allocation (see [garbage collection][gc]), because the files in it belong to
them.

**When another allocation takes over the data**, with `sticky` or `migrate` in
the [`ephemeral_disk`][ephemeral_disk] block, each task gets **the ID of the task
with the same name** in the allocation it replaces. It can go on with its files,
also with those that only their owner may read.

| Case | ID of the task | Files of the task |
| --- | --- | --- |
| The task is restarted | the same | stay |
| The client is restarted | the same | stay |
| The machine is restarted | the same | stay; the secrets are written again |
| New version of the job, same node, with `sticky` or `migrate` | the same | move to the new allocation |
| Reschedule after a failure, same node, with `sticky` or `migrate` | the same | move to the new allocation |
| Rollback, same node, with `sticky` or `migrate` | the same, also for a task that the version between did not have | move back; of a task that the version between did not have, those in `alloc/data` only |
| New version, reschedule, drain or rollback to another node, with `migrate` | another one | are copied, and belong to the new ID |
| The same, with `sticky` alone | another one | do not go along |
| Any new allocation without `sticky` and `migrate` | another one | do not go along |
| Canary | another one | none, as a canary replaces no allocation |

Which files move is described with the [`ephemeral_disk`][ephemeral_disk] block:
those in `alloc/data` and in the `local` directory of the task.

Some details:

- On the same node the data and the IDs go to one allocation only. If a second one
  replaces the same allocation there, its tasks start without the data, and with the
  event `Previous Data Not Migrated`.
- On the same node the new allocation waits until all tasks of the old one have
  ended. If a process of the old one cannot be stopped, the new allocation starts
  without the data, with the same event. The IDs of the old one then stay in use
  until the machine is restarted.
- On another node, a file of a task that neither the old nor the new version of
  the group has belongs to `nobody`.
- If no ID of the range is free, the allocation fails, and the event of its
  tasks says so. See [how large the range has to be][range].
- If the state of the client is lost, the client finds the IDs in use from the
  owners of the files that are there.

[`norca operator client-state`](/docs/commands/operator/client-state) shows the IDs of
each allocation under `DynamicUsers`, while the client is stopped.

### When to name a user

Name a [`user`](/docs/job-specification/task#user) that exists on every node
where the task can run, instead of a dynamic one, if

- **the task keeps data outside of its allocation**, in a path of the host that is
  unveiled for it. A dynamic user is another one on each node, and after the
  allocation is removed another task can get its ID;
- **tasks of the group share files** that are not open to all users. Each task has
  a dynamic user of its own;
- **the driver may change.** A task of another driver runs as another user and
  cannot go on with the files;
- a program needs a user with a name or a home directory.

**Decide it before there is data**: when a `user` is added to a task or taken away,
the files that are there keep their owner. If the task returns to a dynamic user
in a later version, it gets the ID of these files again.

### Example: a database that keeps its data

A database whose data stays with the job can run as a dynamic user. It makes a
directory of its own below `alloc/data`, which belongs to it:

```hcl
job "cache" {
  group "redis" {
    ephemeral_disk {
      sticky = true
      size   = 1000
    }

    task "redis" {
      driver = "exec2"

      config {
        command = "/bin/sh"
        args    = ["-c", "mkdir -p -m 0700 $NORCA_ALLOC_DIR/data/redis && exec redis-server --dir $NORCA_ALLOC_DIR/data/redis --appendonly yes"]
      }
    }
  }
}
```

A new version of the job on the same node finds the data, with the same ID. With
`sticky` alone the data does not go to another node; `migrate = true` copies it there
while the old client can still be reached. **It is no backup**: when the node is lost,
the data is lost.

The same database with its data in a directory of the host needs a `user`, and
the directory must belong to that user on each node. The plugin has to allow the
path, here with `unveil_by_task = true`:

```hcl
task "redis" {
  driver = "exec2"
  user   = "redis"

  config {
    command = "redis-server"
    args    = ["--dir", "/srv/redis", "--appendonly", "yes"]
    unveil  = ["rwc:/srv/redis"]
  }
}
```

### Tasks with a user

A task with a `user` runs as that user, which must exist on the node, as with
the `exec` driver. The client does not change the owner of files that are kept.

**`user = "root"` is refused by default**, by the client options
[`user.denylist` and `user.checked_drivers`](/docs/configuration/client#options-parameters).
Where the operator allows it, the task has no Linux capabilities and can open only the
devices that every container has.

## Resource Isolation

The client creates a cgroup for every task; the driver starts the task process
directly in it and sets these limits:

| Resource      | cgroup file        | Value |
| ------------- | ------------------ | ----- |
| `cpu`         | `cpu.max`          | a hard limit: the task's MHz as a share of one core's speed, with a 100 ms period |
| `cores`       | `cpuset.cpus`      | the reserved cores (set by the client) |
| `memory`      | `memory.max`       | the memory of the task; with `memory_max`, `memory.low` (protected) |
| `memory_max`  | `memory.max`       | the upper limit, if [memory oversubscription](/docs/job-specification/resources#memory-oversubscription) is enabled |
| swap          | `memory.swap.max`  | `0` unless the plugin option `allow_swap` is `true` |
| processes     | `pids.max`         | `pids_limit` of the task or the plugin |
| out of memory | `memory.oom.group` | `1`: an out of memory kill stops the whole task |

Unlike the default of the Docker driver, **the CPU limit is always hard: a task
cannot use more CPU than its `cpu` value even when the node is idle.**

When the task stops, the driver sends the stop signal and, after the kill
timeout, kills every process of the task's cgroup.

[landlock]: https://docs.kernel.org/security/landlock.html
[go-landlock]: https://github.com/shoenig/go-landlock
[gc]: /docs/configuration/client#gc_max_allocs
[ephemeral_disk]: /docs/job-specification/ephemeral_disk#the-owner-of-kept-files
[range]: /docs/configuration/client#the-range-of-dynamic-users
