---
title: "Docker Driver"
linkTitle: "Drivers: Docker"
description: "The Docker task driver is used to run Docker based tasks."
upstream:
  path: "website/content/docs/drivers/docker.mdx"
---

Name: `docker`

The `docker` driver provides a first-class Docker workflow on Norca. The Docker
driver handles downloading containers, mapping ports, and starting, watching,
and cleaning up after containers.

> [!NOTE]
> Docker Desktop for Windows or macOS runs Docker in a virtual machine, so the
> containers do not share the network of the host that runs the Norca client.
> By default the tasks cannot reach endpoints of the host network, such as a
> service listening on the loopback address. To connect them, bind the Norca
> client to a network interface that is not the loopback, and make everything
> else the tasks must reach listen on that interface too. For example, with the
> interface `en0`:
>
> ```shell-session
> $ sudo norca agent -dev -bind=0.0.0.0 -network-interface=en0
> ```
>
> On Windows, the WSL 2 backend of Docker Desktop is the easiest place to start.

## Task Configuration

```hcl
task "webservice" {
  driver = "docker"

  config {
    image = "redis:7"
    labels {
      group = "webservice-cache"
    }
  }
}
```

The `docker` driver supports the following configuration in the job spec. **Only
`image` is required.** Some options need a permission of the operator: see
[what a job may do](#what-a-job-may-do).

- `image` - The Docker image to run. The image may include a tag or custom URL
  and should include `https://` if required. By default it will be fetched from
  Docker Hub. **If the tag is omitted or equal to `latest` the driver will always
  try to pull the image.** If the image to be pulled exists in a registry that
  requires authentication credentials must be provided to Norca. Please see the
  [Authentication section](#authentication). An image with a tag and a digest, such
  as `app:1.2@sha256:...`, is pulled by its digest.

  ```hcl
  config {
    image = "https://hub.docker.internal/redis:7"
  }
  ```

- `image_pull_timeout` - (Optional) A time duration that controls how long Norca
  will wait before cancelling an in-progress pull of the Docker image as specified
  in `image`. Defaults to `"5m"`. Tasks that wait for the same image share one pull, and
  each has its own limit.

- `args` - (Optional) A list of arguments to the optional `command`. If no
  `command` is specified, the arguments are passed directly to the container.
  References to environment variables or any [interpretable Norca
  variables](/docs/runtime/interpolation/) will be interpreted before
  launching the task. For example:

  ```hcl
  config {
    args = [
      "-bind", "${NORCA_PORT_http}",
      "${node.datacenter}",
      "${MY_ENV}",
      "${meta.foo}",
    ]
  }
  ```

- `auth` - (Optional) Provide authentication for a private registry (see below).

- `auth_soft_fail` `(bool: false)` - Don't fail the task on an auth failure.
  Attempt to continue without auth. If the Norca client configuration has an
  [`auth.helper`](#plugin_auth_helper) block, the helper will be tried for
  all images, including public images. If you mix private and public images,
  you will need to include `auth_soft_fail=true` in every job using a public
  image.

- `command` - (Optional) The command to run when starting the container.

  ```hcl
  config {
    command = "my-command"
  }
  ```

- `cpuset_cpus` <sup>Beta</sup> - (Optional) CPUs in which to allow execution
  (0-3, 0,1). Limit the specific CPUs or cores a container can use. A
  comma-separated list or hyphen-separated range of CPUs a container can use, if
  you have more than one CPU. The first CPU is numbered 0. A valid value might
  be 0-3 (to use the first, second, third, and fourth CPU) or 1,3 (to use the
  second and fourth CPU).

> [!NOTE]
> Note: `cpuset_cpus` pins the workload to the CPUs but **doesn't give the workload
> exclusive access to those CPUs.**

```hcl
config {
  cpuset_cpus = "0-3"
}
```

- `dns_search_domains` - (Optional) A list of DNS search domains for
  the container to use. If you are using bridge networking mode with a
  `network` block in the task group, you must set all DNS options in
  the `network.dns` block instead.

- `dns_options` - (Optional) A list of DNS options for the container
  to use. If you are using bridge networking mode with a `network`
  block in the task group, you must set all DNS options in the
  `network.dns` block instead.

- `dns_servers` - (Optional) A list of DNS servers for the container
  to use (e.g. ["8.8.8.8", "8.8.4.4"]). Requires Docker v1.10 or
  greater. If you are using bridge networking mode with a `network`
  block in the task group, you must set all DNS options in the
  `network.dns` block instead.

- `entrypoint` - (Optional) A string list overriding the image's entrypoint.

- `extra_hosts` - (Optional) A list of hosts, given as host:IP, to be added to
  `/etc/hosts`. This option may not work as expected in `bridge` network mode
  when there is more than one task within the same group.

- `force_pull` - (Optional) `true` or `false` (default). Always pull most recent image
  instead of using existing local image. Should be set to `true` if repository tags
  are mutable. If image's tag is `latest` or omitted, the image will always be pulled
  regardless of this setting.

- `group_add` - (Optional) A list of supplementary groups to be applied
  to the container user.

- `healthchecks` - (Optional) A configuration block for controlling how the
  docker driver manages HEALTHCHECK directives built into the container. Set
  `healthchecks.disable` to disable any built-in healthcheck.

  ```hcl
  config {
    healthchecks {
      disable = true
    }
  }
  ```

- `hostname` - (Optional) The hostname to assign to the container. When
  launching more than one of a task (using `count`) with this option set, every
  container the task starts will have the same hostname.

- `init` - (Optional) `true` or `false` (default). Enable init (tini) system when
   launching your container. When enabled, an init process will be used as the PID1
   in the container. Specifying an init process ensures the usual responsibilities
   of an init system, such as reaping zombie processes, are performed inside the
   created container.

   The default init process used is the first `docker-init` executable found in the
   system path of the Docker daemon process. This `docker-init` binary, included in
   the default installation, is backed by [tini][tini].

- `interactive` - (Optional) `true` or `false` (default). Keep STDIN open on
  the container.

- `isolation` - (Optional) One of `"hyper-v"`, `"process"`, or `"default"`
  (which is the same as `process`). Enables [Windows isolation][] modes.

- `sysctl` - (Optional) A key-value map of sysctl configurations to set to the
  containers on start.

  ```hcl
  config {
    sysctl = {
      "net.core.somaxconn" = "16384"
    }
  }
  ```

- `ulimit` - (Optional) A key-value map of ulimit configurations to set to the
  containers on start.

  ```hcl
  config {
    ulimit {
      nproc = "4242"
      nofile = "2048:4096"
    }
  }
  ```

- `privileged` - (Optional) `true` or `false` (default). Privileged mode gives
  the container access to devices on the host. Note that **this also requires the
  Norca agent and docker daemon to be configured to allow privileged
  containers.**

- `ipc_mode` - (Optional) The IPC mode to be used for the container. The default
  is `none` for a private IPC namespace. Other values are `host` for sharing
  the host IPC namespace, or [`container:<name>`](#namespaces-of-another-container)
  for that of another container. Note that **`host` also requires the docker
  plugin to allow privileged containers** ([`allow_privileged`](#plugin-options));
  without it the task is refused.

- `ipv4_address` - (Optional) The IPv4 address to be used for the container when
  using user defined networks. Requires Docker 1.13 or greater.

- `ipv6_address` - (Optional) The IPv6 address to be used for the container when
  using user defined networks. Requires Docker 1.13 or greater.

- `labels` - (Optional) A key-value map of labels to set to the containers on
  start.

  ```hcl
  config {
    labels {
      foo = "bar"
      zip = "zap"
    }
  }
  ```

- `load` - (Optional) Load an image from a `tar` archive file instead of from a
  remote repository. If you're using an `artifact` block to fetch the archive
  file, you'll need to ensure that Norca keeps the archive intact after download.

  ```hcl
  artifact {
    source = "http://path.to/redis.tar"
    options {
      archive = false
    }
  }
  config {
    load = "redis.tar"
    image = "redis"
  }
  ```

  The path is relative to the `local/` directory of the task. The archive must be a
  regular file in the directory of the task or in the shared one. **It may hold only
  the image that `image` names, or images without a name:** write it with
  `docker save <image>`. An archive with another name is refused, and so is one of
  Docker before 1.10.

  The archive is always the image of the task, also when the node has an image with
  that name. Only if `image` is an image ID or has a digest, the content that is there
  already is used; with [`verify_image_access`](#plugin-options) the archive is always
  used. **The image is for this task only:** Docker does not get its name,
  so `docker images` shows it as `<none>`, and another task can't use it by name.

- `logging` - (Optional) A key-value map of Docker logging options.
  Defaults to `json-file` with log rotation (`max-file=2` and `max-size=2m`).

  ```hcl
  config {
    logging {
      type = "fluentd"
      config {
        fluentd-address = "localhost:24224"
        tag = "your_tag"
      }
    }
  }
  ```

  The operator can limit the drivers with [`allow_log_drivers`](#plugin-options). A
  task with another driver, or with options but no `type`, then fails with the names
  that are allowed.

- `mac_address` - (Optional) The MAC address for the container to use (e.g.
  "02:68:b3:29:da:98").

- `memory_hard_limit` - (Optional) The maximum allowable amount of memory used
  (megabytes) by the container. If set, the [`memory`](/docs/job-specification/resources#memory)
  parameter of the task resource configuration becomes a soft limit passed to the
  docker driver as [`--memory_reservation`](https://docs.docker.com/config/containers/resource_constraints/#limit-a-containers-access-to-memory),
  and `memory_hard_limit` is passed as the [`--memory`](https://docs.docker.com/config/containers/resource_constraints/#limit-a-containers-access-to-memory)
  hard limit. When the host is under memory pressure, the behavior of soft limit
  activation is governed by the [Kernel](https://www.kernel.org/doc/Documentation/cgroup-v1/memory.txt).

  **The hard limit can't be above the memory that the scheduler gave the task:**
  [`memory_max`](/docs/job-specification/resources#memory_max), or `memory` when
  `memory_max` is not set or the cluster has no memory oversubscription. A task with a
  higher limit fails to start. To let a task use more than it reserves, set
  `memory_max` to the hard limit and turn on memory oversubscription.

- `network_aliases` - (Optional) A list of network-scoped aliases, provide a way for a
  container to be discovered by an alternate name by any other container within
  the scope of a particular network. Network-scoped alias is supported only for
  containers in user defined networks

  ```hcl
  config {
    network_mode = "user-network"
    network_aliases = [
      "${NORCA_TASK_NAME}",
      "${NORCA_TASK_NAME}-${NORCA_ALLOC_INDEX}"
    ]
  }
  ```

- `network_mode` - (Optional) The network mode to be used for the container. In
  order to support userspace networking plugins in Docker 1.9 this accepts any
  value. The default is `bridge` for all operating systems but Windows, which
  defaults to `nat`. Other networking modes may not work without additional
  configuration on the host (which is outside the scope of Norca). Valid values
  pre-docker 1.9 are `default`, `bridge`, `host`, `none`, or
  [`container:<name>`](#namespaces-of-another-container).

  **`network_mode = "host"` needs no permission of the operator**, unlike the other
  namespaces of the host. Such a task sees all network interfaces of the client and
  reaches services that listen only on its loopback address.

  The default `network_mode` for tasks that use group networking in [`bridge`]
  mode will be `container:<name>`, where the name is the container name of the
  parent container used to share network namespaces between tasks. If you set
  the group [`network.mode`][] to `"bridge"` **you should not set this Docker
  `network_mode` config**, otherwise the container will be unable to reach other
  containers in the task group. This will also prevent [Connect]-enabled tasks
  from reaching the Envoy sidecar proxy. You must also set any DNS options in
  the `network.dns` block and not in the task configuration.

  If you are in the process of migrating from the default Docker network to
  group-wide bridge networking, you may encounter issues preventing your
  containers from reaching networks outside of the bridge interface on systems with
  firewalld enabled. This behavior is often caused by the CNI plugin not registering the group
  network as trusted and can be resolved as described in the [network block] documentation.

- `pid_mode` - (Optional) `host`, [`container:<name>`](#namespaces-of-another-container)
  or not set (default). Set to `host` to share
  the PID namespace with the host. Note that **this also requires the docker
  plugin to allow privileged containers** ([`allow_privileged`](#plugin-options));
  without it the task is refused.

- `ports` - (Optional) A list of port labels to map into the container (see below).

- `port_map` - (Optional) _Deprecated_ A key-value map of port labels (see below).

- `security_opt` - (Optional) A list of string flags to pass directly to
  [`--security-opt`](https://docs.docker.com/engine/reference/run/#security-configuration).
  For example:

  ```hcl
  config {
    security_opt = [
      "no-new-privileges",
      "seccomp=/etc/norca/seccomp/web.json",
    ]
  }
  ```

  A task may have `no-new-privileges`, `apparmor=docker-default` and
  `seccomp=builtin`, the profile that comes with Docker. What the operator lists for
  seccomp profiles and domain accounts comes to that, see below. **Every other value
  needs [`allow_privileged`](#plugin-options)**, because it can take a protection of the
  container away: `seccomp=unconfined`, another AppArmor profile, and everything with
  `label`.

  A seccomp profile of your own must be a file on the client that the operator lists in
  [`allow_seccomp_profiles`](#plugin-options). Give the same absolute path. With
  `allow_privileged` a profile may also be given in the job itself, as `seccomp={...}`,
  or by a path relative to the directory of the task, such as
  `seccomp=local/profile.json`; one elsewhere on the host also needs
  `docker.volumes.enabled`. A profile is a regular file of at most 1 MiB.

  On Windows, `credentialspec` names the domain account (gMSA) that a task uses. The task
  can name one of those that the operator lists in
  [`allow_credential_specs`](#plugin-options):

  ```hcl
  config {
    security_opt = ["credentialspec=file://web.json"]
  }
  ```

  It is a file below the `CredentialSpecs` directory of Docker (`file://`) or a value in
  the registry (`registry://`). Upper and lower case do not matter. A spec in the job
  itself, `credentialspec=raw://{...}`, needs `allow_privileged`.

- `shm_size` - (Optional) The size (bytes) of `/dev/shm` for the container.

- `storage_opt` - (Optional) A key-value map of storage options set to the containers on start.
  This overrides the [host dockerd configuration](https://docs.docker.com/engine/reference/commandline/dockerd/#options-per-storage-driver).
  For example:

  ```hcl
  config {
    storage_opt = {
      size = "40G"
    }
  }
  ```

- `SSL` - (Optional) If this is set to true, Norca uses SSL to talk to the
  repository. The default value is `true`. **Deprecated as of 0.5.3**

- `tty` - (Optional) `true` or `false` (default). Allocate a pseudo-TTY for the
  container.

- `uts_mode` - (Optional) `host` or not set (default). Set to `host` to share
  the UTS namespace with the host. Note that **this also requires the docker
  plugin to allow privileged containers** ([`allow_privileged`](#plugin-options));
  without it the task is refused.

- `userns_mode` - (Optional) `host` or not set (default). Set to `host` to use
  the host's user namespace (effectively disabling user namespacing) when user
  namespace remapping is enabled on the docker daemon. This field has no
  effect if the docker daemon does not have user namespace remapping enabled.
  Note that **`host` also requires the docker plugin to allow privileged
  containers** ([`allow_privileged`](#plugin-options)); without it the task is
  refused.

- `volumes` - (Optional) A list of `host_path:container_path` strings to bind
  host paths to container paths. Mounting host paths outside of the [allocation
  working directory] **is prevented by default** and limits volumes to directories
  that exist inside the allocation working directory. You can allow mounting
  host paths outside of the [allocation working directory] on individual clients
  by setting the `docker.volumes.enabled` option to `true` in the
  [client's configuration](#client-requirements). We recommend using
  [`mount`](#mount) if you wish to have more control over volume definitions.

  The source may be a directory or a file in the directory of the task, such as
  `local`, in the shared one, such as `../alloc/shared`, or in that of another task of
  the group, such as `../db/local`. **The directory of the allocation itself and the
  whole directory of a task (`.`, `..`, `../db`) are refused**, because they hold the
  directories that Norca mounts into the containers. A relative path never leads out
  of the allocation, and neither does a link, also with `docker.volumes.enabled`: name
  a host path by its absolute path.

  ```hcl
  config {
    volumes = [
      # Use absolute paths to mount arbitrary paths on the host
      "/path/on/host:/path/in/container",

      # Use relative paths to rebind paths already in the allocation dir
      "relative/to/task:/also/in/container"
    ]
  }
  ```

  On Linux, a client that runs as root gives Docker a mount of its own for each source
  in the allocation. `docker inspect` shows it as `.docker-mounts-<task>`, and
  `docker cp` does not work with such a container: use
  [`norca alloc fs`](/docs/commands/alloc/fs) or `docker exec`.

- `volume_driver` - (Optional) The name of the volume driver used to mount
  volumes. Must be used along with `volumes`. If `volume_driver` is omitted,
  then relative paths will be mounted from inside the allocation dir. If a
  `"local"` or other driver is used, then they may be named volumes instead.
  If `docker.volumes.enabled` is false then volume drivers and paths outside the
  allocation directory are disallowed.

  ```hcl
  config {
    volumes = [
      # Use named volume created outside Norca.
      "name-of-the-volume:/path/in/container"
    ]
    # Name of the Docker Volume Driver used by the container
    volume_driver = "pxd"
  }
  ```

- `work_dir` - (Optional) The working directory inside the container.

- `mount` - _Since 1.0.1_ (Optional) Specify a
  [mount](https://docs.docker.com/engine/reference/commandline/service_create/#add-bind-mounts-volumes-or-memory-filesystems)
  to be mounted into the container. Volume, bind, and tmpfs type mounts are supported. May be specified multiple times.
  The source of a bind mount follows the rules of `volumes`; a mount of the type `volume` needs
  `docker.volumes.enabled`.

  ```hcl
  config {
    # sample volume mount
    mount {
      type = "volume"
      target = "/path/in/container"
      source = "name-of-volume"
      readonly = false
      volume_options {
        no_copy = false
        labels {
          foo = "bar"
        }
        driver_config {
          name = "pxd"
          options {
            foo = "bar"
          }
        }
      }
    }

    # sample bind mount
    mount {
      type = "bind"
      target = "/path/in/container"
      source = "/path/in/host"
      readonly = false
      bind_options {
        propagation = "rshared"
      }
    }

    # sample tmpfs mount
    mount {
      type = "tmpfs"
      target = "/path/in/container"
      readonly = false
      tmpfs_options {
        size = 100000 # size in bytes
      }
    }
  }
  ```

- `mounts` - (_deprecated_: Replaced by `mount` in 1.0.1) (Optional) A list of
  [mounts](https://docs.docker.com/engine/reference/commandline/service_create/#add-bind-mounts-volumes-or-memory-filesystems)
  to be mounted into the container. Volume, bind, and tmpfs type mounts are supported.

  ```hcl
  config {
    mounts = [
      # sample volume mount
      {
        type = "volume"
        target = "/path/in/container"
        source = "name-of-volume"
        readonly = false
        volume_options = {
          no_copy = false
          labels = {
            foo = "bar"
          }
          driver_config = {
            name = "pxd"
            options = {
              foo = "bar"
            }
          }
        }
      },
      # sample bind mount
      {
        type = "bind"
        target = "/path/in/container"
        source = "/path/in/host"
        readonly = false
        bind_options = {
          propagation = "rshared"
        }
      },
      # sample tmpfs mount
      {
        type = "tmpfs"
        target = "/path/in/container"
        readonly = false
        tmpfs_options = {
          size = 100000 # size in bytes
        }
      }
    ]
  }
  ```

- `devices` - (Optional) A list of
  [devices](https://docs.docker.com/engine/reference/commandline/run/#add-host-device-to-container-device)
  to be exposed the container. **`host_path` is the only required field.** By default, the container will be able to
  `read`, `write` and `mknod` these devices. Use the optional `cgroup_permissions` field to restrict permissions.

  **A job gets no device unless the operator lists it in [`allow_devices`](#plugin-options)** or sets
  `allow_privileged`; otherwise the task fails with the name of the device. The reason: a device can give a container
  as much power over the host as privileged mode, and the disk of the host is an example. Devices that the scheduler
  gives with a [`device`](/docs/job-specification/device) block, such as GPUs, need nothing.

  ```hcl
  config {
    devices = [
      {
        host_path = "/dev/ttyUSB0"
        container_path = "/dev/ttyS0"
        cgroup_permissions = "r"
      },
      {
        host_path = "/dev/ttyUSB1"
      }
    ]
  }
  ```

- `cap_add` - (Optional) A list of Linux capabilities as strings to pass
  directly to [`--cap-add`][]. Effective capabilities (computed from `cap_add`
  and `cap_drop`) must be a subset of the allowed capabilities configured with
  the [`allow_caps`][allow_caps] plugin option key in the client node's
  configuration. For example:

```hcl
config {
  cap_add = ["net_raw", "sys_time"]
}
```

- `cap_drop` - (Optional) A list of Linux capabilities as strings to pass
  directly to [`--cap-drop`][]. Effective capabilities (computed from `cap_add`
  and `cap_drop`) must be a subset of the allowed capabilities configured with
  the [`allow_caps`][allow_caps] plugin option key in the client node's
  configuration. For example:

```hcl
config {
  cap_drop = ["mknod"]
}
```

- `cpu_hard_limit` - (Optional) `true` or `false` (default). Use hard CPU
  limiting instead of soft limiting. **By default this is `false` which means
  soft limiting is used** and containers are able to burst above their CPU limit
  when there is idle capacity.

- `cpu_cfs_period` - (Optional) An integer value that specifies the duration in microseconds of the period
  during which the CPU usage quota is measured. The default is 100000 (0.1 second) and the maximum allowed
  value is 1000000 (1 second). See [here](https://access.redhat.com/documentation/en-us/red_hat_enterprise_linux/6/html/resource_management_guide/sec-cpu#sect-cfs)
  for more details.

- `advertise_ipv6_address` - (Optional) `true` or `false` (default). Use the container's
  IPv6 address (GlobalIPv6Address in Docker) when registering services and checks.
  See [IPv6 Docker containers](/docs/job-specification/service#ipv6-docker-containers) for details.

- `readonly_rootfs` - (Optional) `true` or `false` (default). Mount
  the container's filesystem as read only.

- `runtime` - (Optional) A string representing a configured runtime to pass to docker.
  This is equivalent to the `--runtime` argument in the docker CLI
  For example, to use gVisor:

  ```hcl
  config {
    # gVisor runtime is runsc
    runtime = "runsc"
  }
  ```

  The runtime for GPUs (`nvidia`, or the name in `nvidia_runtime` of the plugin) needs a
  GPU from the scheduler: ask for one with a
  [`device`](/docs/job-specification/device) block. The task then gets the runtime by
  itself. A task that names this runtime without having a GPU fails.

  **The driver sets `NVIDIA_VISIBLE_DEVICES` in each container**: to the GPUs that the
  scheduler gave the task, or to `void`, which is no GPU. A value from `env`, a
  `template` or the image has no effect, also when the NVIDIA runtime is the default one
  of Docker. A mount at or below `/var/run/nvidia-container-devices` is refused.

  The NVIDIA runtime reads more variables, and the driver leaves them as the job sets
  them. They count only for a task that has the runtime for GPUs:

  - `NVIDIA_IMEX_CHANNELS` gives the container channels for sharing the memory of GPUs
    between nodes. The scheduler does not count them. On clients that several teams share,
    set the feature flag `ignore-imex-channel-requests` of the NVIDIA toolkit.
  - `NVIDIA_MIG_CONFIG_DEVICES` and `NVIDIA_MIG_MONITOR_DEVICES` give the devices that
    manage the partitions of GPUs. They need the capability `SYS_ADMIN`, which the operator
    has to allow in [`allow_caps`](#plugin-options).
  - `NVIDIA_GDS` and `NVIDIA_MOFED` add the storage and the InfiniBand devices of the node.

  A task that watches all GPUs of a client, such as an exporter of metrics, takes none
  from the scheduler. It needs [`allow_privileged`](#plugin-options) in the plugin, but
  not `privileged = true` in the job. It names the runtime and the GPUs itself:

  ```hcl
  config {
    image   = "example/gpu-exporter:1"
    runtime = "nvidia"
  }

  env {
    NVIDIA_VISIBLE_DEVICES = "all"
  }
  ```

- `pids_limit` - (Optional) An integer value that specifies the pid limit for
  the container. Defaults to unlimited.

Additionally, the docker driver supports customization of the container's user through the task's [`user` option](/docs/job-specification/task#user).

### Container Name

Norca creates a container after pulling an image. Containers are named
`{taskName}-{allocId}`. This is necessary in order to place more than one
container from the same task on a host (e.g. with count > 1). This also means
that each container's name is unique across the cluster.

**This is not configurable.** The container is created by the ID of its image, so
`docker ps` shows this ID and not the name of the image; the name is in the job.

### Authentication

If you want to pull from a private repo (for example on dockerhub or quay.io),
you will need to specify credentials in your job via:

- the `auth` option in the task config.

- by storing explicit repository credentials or by specifying Docker
  `credHelpers` in a file and setting the auth [config](#plugin_auth_file)
  value on the client in the plugin options.

- by specifying an auth [helper](#plugin_auth_helper) on the client in the
  plugin options.

The `auth` object supports the following keys:

- `username` - (Optional) The account username.

- `password` - (Optional) The account password.

- `email` - (Optional) The account email.

- `server_address` - (Optional) The server domain/IP without the protocol.
  Docker Hub is used by default.

Example task-config:

```hcl
task "example" {
  driver = "docker"

  config {
    image = "secret/service"

    auth {
      username = "dockerhub_user"
      password = "dockerhub_password"
    }
  }
}
```

Example docker-config, using two helper scripts in `$PATH`,
"docker-credential-ecr-login" and "docker-credential-vault":

```json
{
  "auths": {
    "internal.repo": {
      "auth": "`echo -n '<username>:<password>' | base64 -w0`"
    }
  },
  "credHelpers": {
    "<XYZ>.dkr.ecr.<region>.amazonaws.com": "ecr-login"
  },
  "credsStore": "secretservice"
}
```

Example agent configuration, using a helper script
"docker-credential-ecr-login" in `$PATH`

```hcl
client {
  enabled = true
}

plugin "docker" {
  config {
    auth {
      # Norca will prepend "docker-credential-" to the helper value and call
      # that script name.
      helper = "ecr-login"
    }
  }
}
```

> [!CAUTION]
> **Be Careful!** At this time these credentials are stored in Norca in plain
> text.

## Networking

Docker supports a variety of networking configurations, including using host
interfaces, SDNs, etc. Norca uses `bridged` networking by default, like Docker.

You can specify other networking options, including custom networking plugins
in Docker 1.9. **You may need to perform additional configuration on the host
in order to make these work.** This additional configuration is outside the
scope of Norca.

### Allocating Ports

You can allocate ports to your task using the port syntax described on the
[networking page](/docs/job-specification/network/). Here is a recap:

```hcl
group {
  network {
    port "http" {}
    port "https" {}
  }
  task "example" {
    driver = "docker"
    config {
      ports = ["http", "https"]
    }
  }
}
```

### Forwarding and Exposing Ports

A Docker container typically specifies which port a service will listen on by
specifying the `EXPOSE` directive in the `Dockerfile`.

Because dynamic ports will not match the ports exposed in your Dockerfile,
**Norca will automatically expose any ports specified in the `ports` field.**

These ports will be identified via environment variables. For example:

```hcl
group {
  network {
    port "http" {}
  }
  task "api" {
    driver = "docker"
    config {
      ports = ["http"]
    }
  }
}
```

If Norca allocates port `23332` to your api task for `http`, `23332` will be
automatically exposed and forwarded to your container, and the driver will set
an environment variable `NORCA_PORT_http` with the value `23332` that you can
read inside your container.

This provides an easy way to use the `host` networking option for better
performance.

### Using the Port Map

If you prefer to use the traditional port-mapping method, you can specify
the `to` field in the port configuration. It looks like this:

```hcl
group "example" {
  network {
    port "redis" { to = 6379 }
  }
  task "example" {
    driver = "docker"

    config {
      image = "redis"
      ports = ["redis"]
    }
  }
}
```

If Norca allocates port `23332` to your allocation, the Docker driver will
automatically setup the port mapping from `23332` on the host to `6379` in your
container, so it will just work.

> [!NOTE]
> Note that **by default this only works with `bridged` networking mode.** It may
> also work with custom networking plugins which implement the same API for
> expose and port forwarding.

#### Deprecated `port_map` Syntax

Ports can also be specified in a task's resource block and set using the docker
`port_map` field. As more features have been added to the group network resource allocation, task based
network resources are deprecated. With it **the `port_map` field is also deprecated and can only be used
with task network resources.**

Users should migrate their jobs to define ports in the group network block and specified which ports
a task maps with the `ports` field.

### Advertising Container IPs

When using network plugins like `weave` that assign containers a routable IP
address, that address will automatically be used in any `service`
advertisements for the task. You may override what address is advertised by
using the `address_mode` parameter on a `service`. See
[service](/docs/job-specification/service/) for details.

### Networking Protocols

The Docker driver configures ports on both the `tcp` and `udp` protocols.

**This is not configurable.**

### Other Networking Modes

Some networking modes like `container` or `none` will require coordination
outside of Norca. First-class support for these options may be improved later
through Norca plugins or dynamic job configuration.

### Namespaces of Another Container

`container:<name>` in `network_mode`, `ipc_mode`, `pid_mode`, `uts_mode` or
`userns_mode` joins the namespace of another container of the same allocation. The
container of a task has the name `<task>-<allocation ID>`, for example
`container:db-${NORCA_ALLOC_ID}`, and must run already, so start it in an earlier
[`lifecycle`](/docs/job-specification/lifecycle) hook. **A container outside the
allocation needs [`allow_privileged`](#plugin-options)**, because its files, memory
and environment are in reach from its namespaces.

## Capabilities

The `docker` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation    |
| -------------------- | ----------------- |
| `norca alloc signal` | true              |
| `norca alloc exec`   | true              |
| filesystem isolation | image             |
| network isolation    | host, group, task |
| volume mounting      | all               |

## What a Job May Do

What a job asks for beyond its own container needs a permission of the operator, in
the [plugin options](#plugin-options) of the client. A task without the permission
fails with an error that names what is missing, and the client does not try it again.

| Option of the job | Without a permission | Permission for the rest |
| --- | --- | --- |
| `privileged` | no | `allow_privileged` |
| `volumes`, `mount` | directories in the allocation, except its root and whole task directories | `volumes.enabled` for host paths, volumes and volume drivers |
| `load` | an archive of the task or the shared directory with the name in `image` | none |
| `ipc_mode`, `pid_mode`, `uts_mode`, `userns_mode` = `host` | no | `allow_privileged` |
| `network_mode = "host"` | yes | none |
| `container:<name>` | containers of the same allocation | `allow_privileged` |
| `devices` | no | `allow_devices` or `allow_privileged` |
| `security_opt` | `no-new-privileges`, `apparmor=docker-default`, `seccomp=builtin` | `allow_privileged` |
| seccomp profile of your own | no | `allow_seccomp_profiles` or `allow_privileged` |
| `credentialspec` (Windows) | no | `allow_credential_specs`; `allow_privileged`, also for `raw://` |
| `logging` | every driver | `allow_log_drivers` limits them |
| an image that is on the client already | yes | `verify_image_access` asks the registry |
| `memory_hard_limit` | up to `memory_max` or `memory` | [memory oversubscription](/docs/job-specification/resources#memory-oversubscription) |
| `cap_add` | the capabilities in the default of `allow_caps` | `allow_caps` |
| `runtime` | `runc`; `nvidia` with a GPU from the scheduler | `allow_runtimes`; `allow_privileged` for `nvidia` without a GPU |

## Client Requirements

**Norca requires Docker to be installed and running on the host alongside the
Norca agent.** Norca was developed against Docker `1.8.2` and `1.9`.

### Docker socket access

By default Norca communicates with the Docker daemon using the daemon's Unix
socket. **Norca will need to be able to read/write to this socket.** If you do not
run Norca as root, make sure you add the Norca user to the Docker group so
Norca can communicate with the Docker daemon.

For example, on Ubuntu you can use the `usermod` command to add the `norca`
user to the `docker` group so you can run Norca without root:

```shell
$ sudo usermod -G docker -a norca
```

For the best performance and security features you should use recent versions
of the Linux Kernel and Docker daemon.

### Example plugin configuration

If you would like to change any of the options related to the `docker` driver
on a Norca client, you can modify them with the [plugin block][plugin-block]
syntax. Below is an example of a configuration (many of the values are the
default). See the next section for more information on the options.

```hcl
plugin "docker" {
  config {
    endpoint = "unix:///var/run/docker.sock"

    auth {
      config = "/etc/docker-auth.json"
      helper = "ecr-login"
    }

    tls {
      cert = "/etc/norca/norca.pub"
      key  = "/etc/norca/norca.pem"
      ca   = "/etc/norca/norca.cert"
    }

    extra_labels = ["job_name", "job_id", "task_group_name", "task_name", "namespace", "node_name"]

    gc {
      image       = true
      image_delay = "3m"
      container   = true

      dangling_containers {
        enabled        = true
        dry_run        = false
        period         = "5m"
        creation_grace = "5m"
      }
    }

    volumes {
      enabled      = true
      selinuxlabel = "z"
    }

    allow_privileged = false
    allow_caps       = ["chown", "net_raw"]
    allow_devices    = ["/dev/ttyUSB0"]

    allow_seccomp_profiles = ["/etc/norca/seccomp/web.json"]
    allow_log_drivers      = ["json-file", "local"]
    verify_image_access    = false
  }
}
```

## Plugin Options

(Norca) The [Norca deployer](/docs/deployer/configuration#driver-options) writes the options
that say what a job may do, and the credentials for registries, from `driver_options` of its
plan.

- `endpoint` - If using a non-standard socket, HTTP or another location, or if
  TLS is being used, `docker.endpoint` must be set. If unset, Norca will attempt
  to instantiate a Docker client using the `DOCKER_HOST` environment variable and
  then fall back to the default listen address for the given operating system.
  Defaults to `unix:///var/run/docker.sock` on Unix platforms and
  `npipe:////./pipe/docker_engine` for Windows.

- `allow_privileged` - **Defaults to `false`.** Changing this to true will allow
  containers to use privileged mode, which gives the containers full access to
  the host's devices. Note that **you must set a similar setting on the Docker
  daemon for this to work.** It also allows tasks to share a namespace of the
  host: `ipc_mode`, `pid_mode`, `uts_mode` or `userns_mode` set to `host`. Without
  it such a task is refused with an error such as:

  ```plaintext
  pid_mode = "host" shares a namespace of the host; the docker plugin allows it only with allow_privileged = true
  ```

  It allows all `devices` as well, all values of `security_opt`, `container:<name>` with
  a container outside the allocation, and the GPU runtime for a task without a GPU from
  the scheduler.

- `allow_devices` - A list of host paths of the devices that jobs may have with
  `devices`. Defaults to an empty list: no device. An entry is the absolute path of a
  device, or of a directory for all devices in it. Patterns are not supported. The path
  in the job and the device that it leads to must both be allowed; an entry that is a
  link, as in `/dev/serial/by-id`, covers its target.

  ```hcl
  plugin "docker" {
    config {
      allow_devices = ["/dev/ttyUSB0", "/dev/snd"]
    }
  }
  ```

  Every job on the node may use the listed devices, and one device can be given to
  several tasks at once. **Never list disks, `/dev/mem`, `/dev/kvm` or `/dev` unless you
  trust every job as much as the host:** `/dev` is as much as `allow_privileged = true`.
  Do not list GPUs either: the scheduler does not count those that a task gets this way.
  Jobs ask for them with a [`device`](/docs/job-specification/device) block.

- `allow_seccomp_profiles` - A list of absolute paths of seccomp profiles on the client
  that tasks may use in [`security_opt`](#security_opt). Defaults to an empty list. Each
  entry is one file; patterns and directories are not supported. A task names the same
  path. The file and all directories above it must belong to root, only root may write to
  them, and none may be a link. A file in the directory of an allocation is refused.
  **Do not list a file in a directory that containers mount**, such as a host volume:
  the root of a container can change it there.

  ```hcl
  plugin "docker" {
    config {
      allow_seccomp_profiles = ["/etc/norca/seccomp/web.json"]
    }
  }
  ```

- `allow_credential_specs` - A list of the credential specs that tasks on a Windows client
  may use in [`security_opt`](#security_opt). Defaults to an empty list: none. An entry is
  `file://` with the path of a file below the `CredentialSpecs` directory of Docker, or
  `registry://` with the name of a value in the registry. Patterns are not supported, and
  an entry of another form is an error at the start of the agent. On other systems the
  option has no effect.

  ```hcl
  plugin "docker" {
    config {
      allow_credential_specs = ["file://web.json", "registry://db"]
    }
  }
  ```

  A credential spec gives a container a domain account, and Active Directory checks only
  whether the client may use the account. **Every job on the client can use every entry.**
  If the jobs of other teams must not have an account:

  1. Put the clients that may use it into a [node pool](/docs/concepts/node-pools) of
     their own, and list the credential spec only there. The pool alone does not keep a job
     out, as each job names its pool itself.
  2. Refuse this pool, and the pool `all`, to the other namespaces with an
     [admission policy](/docs/other-specifications/admission-policy):

  ```hcl
  name = "pool-team-a"

  rule {
    expression = "job.Namespace == 'team-a' || !(job.NodePool in ['team-a-windows', 'all'])"
    message    = "The node pools team-a-windows and all are only for the namespace team-a."
  }
  ```

- `allow_log_drivers` - A list of the log drivers that tasks may choose with
  [`logging`](#logging), such as `["json-file", "local", "journald"]`. Defaults to an
  empty list: every driver. The Docker daemon itself connects to the address that the
  options of a driver name, so a list keeps jobs from choosing where the daemon connects
  to. The driver in the `logging` block of the plugin is for tasks without a `logging`
  block of their own and needs no entry.

- `verify_image_access` - Defaults to `false`. When `true`, each start of a task asks the
  registry whether it gives the image to the task, with the credentials of the task or
  those of the `auth` block of the plugin, also when the image is on the client already.
  Use it when jobs with different rights to private images share a client.

  The task runs the image that the registry has for the name at that moment, so a tag
  that has moved brings the new image. Without access the task fails and is not tried
  again. When the registry is away or does not answer within 30 seconds, the
  [`restart`](/docs/job-specification/restart) policy applies: **a start then needs the
  registry**, and each start costs a few requests, which can count against a rate limit.
  An image given by its ID is refused. An image from `load` is not asked about.

- `pull_activity_timeout` - Defaults to `2m`. If Norca receives no communication
  from the Docker engine during an image pull within this timeframe, Norca will
  time out the request that initiated the pull command. (Minimum of `1m`)

- `pids_limit` - Defaults to unlimited (`0`). An integer value that specifies
  the pid limit for all the Docker containers running on that Norca client. You
  can override this limit by setting [`pids_limit`] in your task config. If
  this value is greater than `0`, your task `pids_limit` must be less than or
  equal to the value defined here.

- `allow_caps` - A list of allowed Linux capabilities. Defaults to

```hcl
["audit_write", "chown", "dac_override", "fowner", "fsetid", "kill", "mknod",
 "net_bind_service", "setfcap", "setgid", "setpcap", "setuid", "sys_chroot"]
```

  which is the same list of capabilities allowed by [docker by
  default][docker_caps] (without `NET_RAW`). Allows the operator
  to control which capabilities can be obtained by tasks using
  [`cap_add`][cap_add] and [`cap_drop`][cap_drop] options. Supports the value
  `"all"` as a shortcut for allow-listing all capabilities supported by the
  operating system. Note that due to a limitation in Docker, **tasks running as
  non-root users cannot expand the capabilities set beyond the default.** They can
  only have their capabilities reduced.

> [!CAUTION]
> Allowing more capabilities beyond the default may lead to
> undesirable consequences, including untrusted tasks being able to compromise the
> host system.

- `allow_runtimes` - defaults to `["runc", "nvidia"]` - A list of the allowed
  docker runtimes a task may use. **Do not list a second runtime that gives containers
  GPUs**: the driver knows only the one in `nvidia_runtime`, and the scheduler does not
  count the GPUs that a task gets from another. With an empty list a task can't name a
  runtime, and a task with a GPU does not start, as it needs the runtime for GPUs in the
  list.

- `nvidia_runtime` - Defaults to `nvidia`. The name of the Docker
  [runtime](#runtime) that gives containers the GPUs of NVIDIA. It must be in
  `allow_runtimes` too.

- `auth` block: the credentials for tasks without an [`auth`](#authentication) block of their
  own. **Every job on the client can use them.**

  - `config`<a id="plugin_auth_file"></a> - Allows an operator to specify a
    JSON file which is in the dockercfg format containing authentication
    information for a private registry, from either (in order) `auths`,
    `credsStore` or `credHelpers`. The file is read for each pull; a changed one needs no
    restart of the agent.

  - `helper`<a id="plugin_auth_helper"></a> - Allows an operator to specify a
    [credsStore](https://docs.docker.com/engine/reference/commandline/login/#credential-helper-protocol)
    like script on `$PATH` to lookup authentication information from external
    sources. The script's name must begin with `docker-credential-` and this
    option should include only the basename of the script, not the path. It has one
    minute to answer; after that the start of the task fails and is tried again.

    **If you set an auth helper, it will be tried for all images, including
    public images.** If you mix private and public images, you will need to
    include [`auth_soft_fail=true`] in every job using a public image.

- `tls` block:

  - `cert` - Path to the server's certificate file (`.pem`). Specify this
    along with `key` and `ca` to use a TLS client to connect to the docker
    daemon. `endpoint` must also be specified or this setting will be ignored.

  - `key` - Path to the client's private key (`.pem`). Specify this along with
    `cert` and `ca` to use a TLS client to connect to the docker daemon.
    `endpoint` must also be specified or this setting will be ignored.

  - `ca` - Path to the server's CA file (`.pem`). Specify this along with
    `cert` and `key` to use a TLS client to connect to the docker daemon.
    `endpoint` must also be specified or this setting will be ignored.

- `disable_log_collection` - Defaults to `false`. Setting this to true will
  disable Norca logs collection of Docker tasks. If you don't rely on Norca log
  capabilities and exclusively use host based log aggregation, you may consider
  this option to disable Norca log collection overhead.

- `extra_labels` - Extra labels to add to Docker containers.
  Available options are `job_name`, `job_id`, `parent_job_id`, `task_group_name`,
  `task_name`, `namespace`, `node_name`. Globs are supported (e.g. `task*`). The IDs of
  the allocation and of the node are always there, in the labels
  `com.hashicorp.nomad.alloc_id` and `com.hashicorp.nomad.node_id`.

- `logging` block:

  - `type` - Defaults to `"json-file"`. Specifies the logging driver docker
    should use for all containers Norca starts. Note that for older versions
    of Docker, only `json-file` file or `journald` will allow Norca to read
    the driver's logs via the Docker API, and this will prevent commands such
    as `norca alloc logs` from functioning.

  - `config` - Defaults to `{ max-file = "2", max-size = "2m" }`. This option
    can also be used to pass further
    [configuration](https://docs.docker.com/config/containers/logging/configure/)
    to the logging driver.

- `gc` block:

  - `image` - Defaults to `true`. Changing this to `false` will prevent Norca
    from removing images from stopped tasks.

  - `image_delay` - A time duration, as [defined
    here](https://golang.org/pkg/time/#ParseDuration), that defaults to `3m`.
    The delay controls how long Norca will wait between an image being unused
    and deleting it. If a task is received that uses the same image within
    the delay, the image will be reused. If an image is referenced by more than
    one tag, **`image_delay` may not work correctly.**

  - `container` - Defaults to `true`. This option can be used to disable Norca
    from removing a container when the task exits. Under a name conflict,
    Norca may still remove the dead container.

  - `dangling_containers` block for controlling dangling container detection
    and cleanup. Stopped containers that could not be removed with their task are
    removed too, unless `container` is `false`:

    - `enabled` - Defaults to `true`. Enables dangling container handling.

    - `dry_run` - Defaults to `false`. Only log dangling containers without
      cleaning them up.

    - `period` - Defaults to `"5m"`. A time duration that controls interval
      between Norca scans for dangling containers.

    - `creation_grace` - Defaults to `"5m"`. Grace period after a container is
      created during which the GC ignores it. Only used to prevent the GC from
      removing newly created containers before they are registered with the
      GC. Should not need adjusting higher but may be adjusted lower to GC
      more aggressively.

- `volumes` block:

  - `enabled` - Defaults to `false`. Allows tasks to bind host paths
    (`volumes`) inside their container and use volume drivers
    (`volume_driver`). Binding relative paths is always allowed and will be
    resolved relative to the allocation's directory.

  - `selinuxlabel` - Allows the operator to set a SELinux label to the
    allocation and task local bind-mounts to containers. If used with
    `docker.volumes.enabled` set to false, the labels will still be applied to
    the standard binds in the container.

- `infra_image` - This is the Docker image to use when creating the parent
  container necessary when sharing network namespaces between tasks. Defaults to
  `gcr.io/google_containers/pause-<goarch>:3.1`. The image will only be pulled from
  the container registry if its tag is `latest` or the image doesn't yet exist locally.

- `infra_image_pull_timeout` - A time duration that controls how long Norca will
  wait before cancelling an in-progress pull of the Docker image as specified in
  `infra_image`. Defaults to `"5m"`.

## Client Configuration

> [!WARNING]
> Note: client configuration options will soon be deprecated. Please use
> [plugin options][plugin-options] instead. See the [plugin block][plugin-block]
> documentation for more information.

The `docker` driver has the following [client configuration
options](/docs/configuration/client#options):

- `docker.endpoint` - If using a non-standard socket, HTTP or another location,
  or if TLS is being used, `docker.endpoint` must be set. If unset, Norca will
  attempt to instantiate a Docker client using the `DOCKER_HOST` environment
  variable and then fall back to the default listen address for the given
  operating system. Defaults to `unix:///var/run/docker.sock` on Unix platforms
  and `npipe:////./pipe/docker_engine` for Windows.

- `docker.auth.config` <a id="auth_file"></a>- Allows an operator to specify a
  JSON file which is in the dockercfg format containing authentication
  information for a private registry, from either (in order) `auths`,
  `credsStore` or `credHelpers`.

- `docker.auth.helper` <a id="auth_helper"></a>- Allows an operator to specify a
  [credsStore](https://docs.docker.com/engine/reference/commandline/login/#credential-helper-protocol)
  -like script on \$PATH to lookup authentication information from external
  sources. The script's name must begin with `docker-credential-` and this
  option should include only the basename of the script, not the path.

- `docker.tls.cert` - Path to the server's certificate file (`.pem`). Specify
  this along with `docker.tls.key` and `docker.tls.ca` to use a TLS client to
  connect to the docker daemon. `docker.endpoint` must also be specified or this
  setting will be ignored.

- `docker.tls.key` - Path to the client's private key (`.pem`). Specify this
  along with `docker.tls.cert` and `docker.tls.ca` to use a TLS client to
  connect to the docker daemon. `docker.endpoint` must also be specified or this
  setting will be ignored.

- `docker.tls.ca` - Path to the server's CA file (`.pem`). Specify this along
  with `docker.tls.cert` and `docker.tls.key` to use a TLS client to connect to
  the docker daemon. `docker.endpoint` must also be specified or this setting
  will be ignored.

- `docker.cleanup.image` Defaults to `true`. Changing this to `false` will
  prevent Norca from removing images from stopped tasks.

- `docker.cleanup.image.delay` A time duration, as [defined
  here](https://golang.org/pkg/time/#ParseDuration), that defaults to `3m`. The
  delay controls how long Norca will wait between an image being unused and
  deleting it. If a task is received that uses the same image within the delay,
  the image will be reused.

- `docker.volumes.enabled`: Defaults to `false`. Allows tasks to bind host paths
  (`volumes`) inside their container and use volume drivers (`volume_driver`).
  Binding relative paths is always allowed and will be resolved relative to the
  allocation's directory.

- `docker.volumes.selinuxlabel`: Allows the operator to set a SELinux label to
  the allocation and task local bind-mounts to containers. If used with
  `docker.volumes.enabled` set to false, the labels will still be applied to the
  standard binds in the container.

- `docker.privileged.enabled` Defaults to `false`. Changing this to `true` will
  allow containers to use `privileged` mode, which gives the containers full
  access to the host's devices. Note that **you must set a similar setting on the
  Docker daemon for this to work.**

- `docker.caps.allowlist`: A list of allowed Linux capabilities. Defaults to
  `"CHOWN,DAC_OVERRIDE,FSETID,FOWNER,MKNOD,NET_RAW,SETGID,SETUID,SETFCAP, SETPCAP,NET_BIND_SERVICE,SYS_CHROOT,KILL,AUDIT_WRITE"`, which is the list of
  capabilities allowed by docker by default, as [defined
  here](https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities).
  Allows the operator to control which capabilities can be obtained by tasks
  using `cap_add` and `cap_drop` options. Supports the value `"ALL"` as a
  shortcut for allowlisting all capabilities.

- `docker.cleanup.container`: Defaults to `true`. This option can be used to
  disable Norca from removing a container when the task exits. Under a name
  conflict, Norca may still remove the dead container.

- `docker.nvidia_runtime`: Defaults to `nvidia`. This option allows operators to select the runtime that should be used in order to expose Nvidia GPUs to the container.

> [!NOTE]
> Note: When testing or using the `-dev` flag you can use `DOCKER_HOST`,
> `DOCKER_TLS_VERIFY`, and `DOCKER_CERT_PATH` to customize Norca's behavior. If
> `docker.endpoint` is set Norca will **only** read client configuration from the
> config file.

An example is given below:

```hcl
client {
  options {
    "docker.cleanup.image" = "false"
  }
}
```

## Client Attributes

The `docker` driver will set the following client attributes:

- `driver.docker` - This will be set to "1", indicating the driver is
  available.

- `driver.docker.bridge_ip` - The IP of the Docker bridge network if one
  exists.

- `driver.docker.version` - This will be set to version of the docker server.

Here is an example of using these properties in a job file:

```hcl
job "docs" {
  # Require docker version higher than 1.2.
  constraint {
    attribute = "${attr.driver.docker.version}"
    operator  = "version"
    value     = "> 1.2"
  }
}
```

## Resource Isolation

### CPU

**Norca limits containers' CPU based on CPU shares.** CPU shares allow containers
to burst past their CPU limits. **CPU limits will only be imposed when there is
contention for resources.** When the host is under load your process may be
throttled to stabilize QoS depending on how many shares it has. You can see how
many CPU shares are available to your process by reading [`NORCA_CPU_LIMIT`][runtime_env].
1000 shares are approximately equal to 1 GHz.

> [!IMPORTANT]
> Please keep the implications of CPU shares in mind when you load test workloads
> on Norca.

If resources [`cores`][cores] is set, the task is given an isolated reserved set of
CPU cores to make use of. The total set of cores the task may run on is the private
set combined with the variable set of unreserved cores. The private set of CPU cores
is available to your process by reading [`NORCA_CPU_CORES`][runtime_env].

### Memory

Norca limits containers' memory usage based on total virtual memory. This means
that **containers scheduled by Norca cannot use swap.** This is to ensure that a
swappy process does not degrade performance for other workloads on the same
host.

Since memory is not an elastic resource, **you will need to make sure your
container does not exceed the amount of memory allocated to it, or it will be
terminated or crash when it tries to malloc.** A process can inspect its memory
limit by reading [`NORCA_MEMORY_LIMIT`][runtime_env], but will need to track its own memory
usage. Memory limit is expressed in megabytes so 1024 = 1 GB.

### IO

Norca's Docker integration does not currently provide QoS around network or
filesystem IO. These will be added in a later release.

### Security

Docker provides resource isolation by way of
[cgroups and namespaces](https://docs.docker.com/introduction/understanding-docker/#the-underlying-technology).
Containers essentially have a virtual file system all to themselves. If you
need a higher degree of isolation between processes for security or other
reasons, **it is recommended to use full virtualization** like
[QEMU](/docs/drivers/qemu/).

## Caveats

### Dangling Containers

Norca has a detector and a reaper for dangling Docker containers,
containers that Norca starts yet does not manage or track. Though rare, they
lead to unexpectedly running services, potentially with stale versions.

When Docker daemon becomes unavailable as Norca starts a task, it is possible
for Docker to successfully start the container but return a 500 error code from
the API call. In such cases, Norca retries and eventually aims to kill such
containers. However, if the Docker Engine remains unhealthy, subsequent retries
and stop attempts may still fail, and the started container becomes a dangling
container that Norca no longer manages.

The reaper periodically scans for such containers. It only removes running containers
with the labels `com.hashicorp.nomad.alloc_id` and `com.hashicorp.nomad.node_id`, which
Norca sets on each container, and **only when the node ID is that of its own client.**
So several clients can use the same Docker daemon, and all other containers are left
alone.

> [!WARNING]
> **A client whose data directory was deleted gets a new node ID**, so it does not remove
> the containers that still run from before. Remove them by hand before you start
> the client again; `docker ps --filter label=com.hashicorp.nomad.alloc_id` lists them.
> Only a client with [`no_host_uuid = false`](/docs/configuration/client#no_host_uuid)
> keeps its node ID.

Operators can run the reaper in a dry-run mode, where it only logs dangling
container ids without killing them, or disable it by setting the
`gc.dangling_containers` config block.

### Restart of the Docker Daemon

When the Docker daemon is away while a task runs, for example during an upgrade with
`live-restore`, the task stays in the state running. Norca asks the daemon again until
it says that the container has ended. A stop of the task that did not reach the daemon
is made up for when it is back.

### Container Logs

The end of a task waits a few seconds at most for the last output of its
container. After a break of the connection to the Docker daemon, or a restart of
the agent, the collection goes on a little before the last line it has: **some
lines may be in the logs twice, and none is missing.**

### Container Settings in the Log of the Client

(Norca) At the level `debug` the log of the client has the command of a container, the number
of its arguments and the names of its labels, not their values.

### Docker for Windows

**Docker for Windows only supports running Windows containers.** Because Docker for
Windows is relatively new and rapidly evolving you may want to consult the
list of relevant issues on GitHub.

[plugin-options]: #plugin-options
[plugin-block]: /docs/configuration/plugin/
[allocation working directory]: /docs/runtime/environment#task-directories 'Task Directories'
[`auth_soft_fail=true`]: #auth_soft_fail
[cap_add]: /docs/drivers/docker#cap_add
[cap_drop]: /docs/drivers/docker#cap_drop
[tini]: https://github.com/krallin/tini
[docker_caps]: https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities
[allow_caps]: /docs/drivers/docker#allow_caps
[Connect]: /docs/job-specification/connect/
[`bridge`]: /docs/job-specification/network#bridge
[network block]: /docs/job-specification/network#bridge-mode
[`network.mode`]: /docs/job-specification/network#mode
[`pids_limit`]: /docs/drivers/docker#pids_limit
[Windows isolation]: https://learn.microsoft.com/en-us/virtualization/windowscontainers/manage-containers/hyperv-container
[cores]: /docs/job-specification/resources#cores
[runtime_env]: /docs/runtime/environment#job-related-variables
[`--cap-add`]: https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities
[`--cap-drop`]: https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities
