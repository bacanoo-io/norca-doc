---
title: "Java Driver"
linkTitle: "Drivers: Java"
description: "The Java task driver is used to run Jars using the JVM."
upstream:
  path: "website/content/docs/drivers/java.mdx"
---

Name: `java`

The `java` driver is used to execute Java applications packaged into a Java Jar
file. **The driver requires the Jar file to be accessible from the Norca
client via the [`artifact` downloader](/docs/job-specification/artifact/).**

## Task Configuration

```hcl
task "webservice" {
  driver = "java"

  config {
    jar_path    = "local/example.jar"
    jvm_options = ["-Xmx2048m", "-Xms256m"]
  }
}
```

The `java` driver supports the following configuration in the job spec:

- `class` - (Optional) The name of the class to run. If `jar_path` is specified
  and the manifest specifies a main class, this is optional. If shipping classes
  rather than a Jar, please specify the class to run and the `class_path`.

- `class_path` - (Optional) The `class_path` specifies the class path used by
  Java to lookup classes and Jars.

- `jar_path` - (Optional) The path to the downloaded Jar. In most cases this will just be
  the name of the Jar. However, if the supplied artifact is an archive that
  contains the Jar in a subfolder, the path will need to be the relative path
  (`subdir/from_archive/my.jar`).

- `args` - (Optional) A list of arguments to the Jar's main method. References
  to environment variables or any [interpretable Norca
  variables](/docs/runtime/interpolation/) will be interpreted before
  launching the task.

- `jvm_options` - (Optional) A list of JVM options to be passed while invoking
  java. **These options are passed without being validated in any way by Norca.**

- `pid_mode` - (Optional) Set to `"private"` to enable PID namespace isolation for
  this task, or `"host"` to disable isolation. If left unset, the behavior is
  determined from the [`default_pid_mode`][default_pid_mode] in plugin configuration.
  `"host"` needs [`allow_host_pid_mode = true`][allow_host_pid_mode] there, or
  `"host"` as the default mode. A job that sets `"host"` is placed only on nodes that
  allow it (see [Client Attributes](#client-attributes)). With a variable of the node in
  the value, the job is placed on any node, and where it is not allowed the task is
  refused, and not tried again.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will
> be able to access sensitive process information like environment variables.
>
> (Norca) **A task of `root` with the PID namespace of the host still reaches much of the
> node**, whatever its capabilities are.

- `ipc_mode` - (Optional) Set to `"private"` to enable IPC namespace isolation for
  this task, or `"host"` to disable isolation. If left unset, the behavior is
  determined from the [`default_ipc_mode`][default_ipc_mode] in plugin configuration.
  `"host"` needs [`allow_host_ipc_mode = true`][allow_host_ipc_mode] there, or
  `"host"` as the default mode. A job that sets `"host"` is placed only on nodes that
  allow it (see [Client Attributes](#client-attributes)). With a variable of the node in
  the value, the job is placed on any node, and where it is not allowed the task is
  refused, and not tried again.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will be
> able to make use of IPC features, like sending unexpected POSIX signals.

- `cap_add` - (Optional) A list of Linux capabilities to enable for the task.
  **A task with a user other than root, such as the default `nobody`, has only the
  capabilities listed here**, and none without this option. They must be among the
  allowed capabilities configured with [`allow_caps`][allow_caps]. A task that opens
  a port below 1024 needs `cap_add = ["net_bind_service"]`. `ping` may need
  `net_raw`, which `allow_caps` does not have by default.
  The rights to files are the ones of the user too: the task writes into a volume or a
  directory of the node only where their owner and mode let it. For a CSI volume, see
  [`mount_group`](/docs/job-specification/volume).

```hcl
config {
  cap_add = ["net_raw", "sys_time"]
}
```

- `cap_drop` - (Optional) A list of Linux capabilities to disable for the task. A
  task with a user other than root does not need it, as it has no capabilities but
  those of `cap_add`. `cap_add` wins over `cap_drop`.

(Norca) **A task of `root` has the capabilities `sys_admin`, `dac_read_search`,
`sys_module`, `sys_rawio` and `sys_boot` only when `cap_add` names them, or `"all"`**, and
`allow_caps` has them. The same holds for `sys_ptrace` where the task has the PID namespace
of the host, by its `pid_mode` or the `default_pid_mode` of the plugin. Without `sys_admin`
no mount works in the task. The log of the client names those that a task of `root` does
not have.

### User of the Task

On Linux the [`user`](/docs/job-specification/task#user) of a task can have a group,
such as `www:www` or `1234:1234`. Both are looked up in `/etc/passwd` and `/etc/group` of
the [chroot](#chroot), which are those of the node by default.

- **A number needs a group**, as `1234:1234`, unless the node has a user with that ID.
  `norca job validate` warns about a number without a group, and a client that
  [refuses `root`](/docs/configuration/client#options-parameters), as it does by default,
  refuses the task.
- The driver refuses a user that would have the group of `root` only because of a passwd
  or group file that the task brings, or because it is missing there.

## Examples

A simple config block to run a Java Jar:

```hcl
task "web" {
  driver = "java"

  config {
    jar_path    = "local/hello.jar"
    jvm_options = ["-Xmx2048m", "-Xms256m"]
  }

  # Specifying an artifact is required with the "java" driver. This is the
  # mechanism to ship the Jar to be run.
  artifact {
    source = "https://internal.file.server/hello.jar"

    options {
      checksum = "md5:123445555555555"
    }
  }
}
```

A simple config block to run a Java class:

```hcl
task "web" {
  driver = "java"

  config {
    class       = "Hello"
    class_path  = "${NORCA_TASK_DIR}"
    jvm_options = ["-Xmx2048m", "-Xms256m"]
  }

  # Specifying an artifact is required with the "java" driver. This is the
  # mechanism to ship the Jar to be run.
  artifact {
    source = "https://internal.file.server/Hello.class"

    options {
      checksum = "md5:123445555555555"
    }
  }
}
```

## Capabilities

The `java` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation                |
| -------------------- | ----------------------------- |
| `norca alloc signal` | false                         |
| `norca alloc exec`   | false                         |
| filesystem isolation | none, chroot (only for linux) |
| network isolation    | host, group                   |
| volume mounting      | none, all (only for linux)    |

## Plugin Options

(Norca) The [Norca deployer](/docs/deployer/configuration#driver-options) writes the options
that give a job more rights from `driver_options` of its plan.

- `default_pid_mode` `(string: optional)` - Defaults to `"private"`. Set to
  `"private"` to enable PID namespace isolation for tasks by default, or `"host"` to
  disable isolation.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will
> be able to access sensitive process information like environment variables.

- `default_ipc_mode` `(string: optional)` - Defaults to `"private"`. Set to
  `"private"` to enable IPC namespace isolation for tasks by default,
  or `"host"` to disable isolation.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will be
> able to make use of IPC features, like sending unexpected POSIX signals.

- `allow_host_pid_mode` `(bool: false)` - Lets a task set `pid_mode = "host"`. Not
  needed when `default_pid_mode` is `"host"`. **A task of `root` with the PID namespace of
  the host still reaches much of the node**, such as its files, also without the capability
  `sys_ptrace`. Allow both only to jobs that you trust as the node itself.

- `allow_host_ipc_mode` `(bool: false)` - Lets a task set `ipc_mode = "host"`. Not
  needed when `default_ipc_mode` is `"host"`.

- `allow_caps` - A list of allowed Linux capabilities. Defaults to

```hcl
["audit_write", "chown", "dac_override", "fowner", "fsetid", "kill", "mknod",
 "net_bind_service", "setfcap", "setgid", "setpcap", "setuid", "sys_chroot"]
```

  which is modeled after the capabilities allowed by [docker by default][docker_caps]
  (without `NET_RAW`). It limits which capabilities a task can ask for with
  [`cap_add`][cap_add]; a task with a user other than root gets none of them by itself.
  Supports the value `"all"` as a shortcut for allow-listing all capabilities supported
  by the operating system.

> [!CAUTION]
> Allowing more capabilities beyond the default may lead to
> undesirable consequences, including untrusted tasks being able to compromise the
> host system. With `sys_admin`, `dac_read_search`, `sys_module`, `sys_rawio` or
> `sys_boot`, and with `sys_ptrace` in the PID namespace of the host, a task can
> read or change more of the node than it sees: allow these only to jobs that you trust as
> the node itself.

## Client Requirements

- The `java` driver requires Java to be installed and in your system's `$PATH`.
- On
  Linux, **Norca must run as root** since it will use `chroot` and `cgroups` which
  require root privileges.
- **The task must also specify at least one artifact to
  download**, as this is the only way to retrieve the Jar being run.

## Client Attributes

The `java` driver will set the following client attributes:

- `driver.java` - Set to `1` if Java is found on the host node. Norca determines
  this by executing `java -version` on the host and parsing the output
- `driver.java.version` - Version of Java, ex: `1.6.0_65`
- `driver.java.runtime` - Runtime version, ex: `Java(TM) SE Runtime Environment (build 1.6.0_65-b14-466.1-11M4716)`
- `driver.java.vm` - Virtual Machine information, ex: `Java HotSpot(TM) 64-Bit Server VM (build 20.65-b04-466.1, mixed mode)`
- `driver.java.host_pid_mode.enabled`, `driver.java.host_ipc_mode.enabled` - (Norca) `true`
  when jobs may use the PID or the IPC namespace of the host. A node that does not allow it
  does not have the attribute. A job that asks for one is placed only on nodes with it.

Here is an example of using these properties in a job file:

```hcl
job "docs" {
  # Only run this job where the JVM is higher than version 1.6.0.
  constraint {
    attribute = "${attr.driver.java.version}"
    operator  = ">"
    value     = "1.6.0"
  }
}
```

## Resource Isolation

The resource isolation provided varies by the operating system of
the client and the configuration.

On Linux, Norca will attempt to use cgroups, namespaces, and chroot
to isolate the resources of a process. **If the Norca agent is not
running as root, many of these mechanisms cannot be used.**

As a baseline, the Java jars will be run inside a Java Virtual Machine,
providing a minimum amount of isolation.

A task uses no swap above its memory limit, on cgroups v1 and v2. A kernel without
swap accounting cannot limit it.

### Chroot

The chroot created on Linux has the following directories of the host machine:

```
[
  "/bin",
  "/etc",
  "/lib",
  "/lib32",
  "/lib64",
  "/run/resolvconf",
  "/sbin",
  "/usr",
]
```

**They are read-only mounts that only the task sees**; nothing is linked or copied.
What the host has mounted below such a directory is there too. The allocation
directory of the client is hidden, and so are
[the directories with the configuration of the agent](/docs/configuration/client#chroot_env-parameters).
Programs in these directories with the setuid or
setgid bit give no other rights, so `sudo` or `su` do nothing useful in a task.

**The files of a task can't be placed below these directories.** A template or an
artifact with a destination such as `etc/app.conf` fails the task before its start, and
so does a volume at a path there that the host does not have. Use a path in the task
directory, such as `local/app.conf`, or ask the operator for another list: it is set
with [`chroot_env`](/docs/configuration/client#chroot_env-parameters) in the agent client
configuration.

[default_pid_mode]: /docs/drivers/java#default_pid_mode
[default_ipc_mode]: /docs/drivers/java#default_ipc_mode
[allow_host_pid_mode]: /docs/drivers/java#allow_host_pid_mode
[allow_host_ipc_mode]: /docs/drivers/java#allow_host_ipc_mode
[cap_add]: /docs/drivers/java#cap_add
[allow_caps]: /docs/drivers/java#allow_caps
[docker_caps]: https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities
