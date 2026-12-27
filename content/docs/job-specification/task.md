---
title: "task Block"
linkTitle: "task"
description: "The \"task\" block creates an individual unit of work, such as a Docker container, web application, or batch processing."
upstream:
  path: "website/content/docs/job-specification/task.mdx"
---

**Placement:** `job -> group -> task`

The `task` block creates an individual unit of work, such as a Docker
container, web application, or batch processing.

```hcl
job "docs" {
  group "example" {
    task "server" {
      # ...
    }
  }
}
```

The name of a task is the name of its directory in the
[allocation directory](/docs/concepts/filesystem). A name with a `/` is refused, and so are names of dots only and the
names that the client uses there itself: `alloc`, `.containers` and `.templates`.

## `task` Parameters

- `artifact` <code>([Artifact][]: nil)</code> - Defines an artifact to download
  before running the task. This may be specified multiple times to download
  multiple artifacts.

- `config` `(map<string|string>: nil)` - Specifies the driver configuration,
  which is passed directly to the driver to start the task. The details of
  configurations are specific to each driver, so please see specific driver
  documentation for more information.

- `constraint` <code>([Constraint][]: nil)</code> - Specifies user-defined
  constraints on the task. This can be provided multiple times to define
  additional constraints.

- `affinity` <code>([Affinity][]: nil)</code> - This can be provided
  multiple times to define preferred placement criteria.

- `dispatch_payload` <code>([DispatchPayload][]: nil)</code> - Configures the
  task to have access to dispatch payloads.

- `driver` - Specifies the task driver that should be used to run the
  task. See the [driver documentation](/docs/drivers/) for what
  is available. Examples include `docker`, `qemu`, `java` and `exec`.

- `env` <code>([Env][]: nil)</code> - Specifies environment variables that will
  be passed to the running process.

- `identity` <code>([Identity][]: nil)</code> - Expose [Workload Identity][] to
  the task.

- `kill_timeout` `(string: "5s")` - Specifies the duration to wait for an
  application to gracefully quit before force-killing. Norca first sends a
  [`kill_signal`][kill_signal]. If the task does not exit before the configured
  timeout, `SIGKILL` is sent to the task.

  > [!NOTE]
  > Note that **the value set here is capped
  > at the value set for [`max_kill_timeout`][max_kill]** on the agent running the
  > task, which has a default value of 30 seconds.

  A new value counts for a running task too, and so does a new `kill_signal`.

- `kill_exit_done` `(bool: false)` - Says that exit code 0 after the kill signal means that the
  work is done. **Set it for a task that finishes its work, or saves it, when it gets the
  signal.** Without it, a task of a batch job that is stopped has not done its work, whatever its
  exit code is, and the work [runs again](/docs/concepts/schedulers#batch).

  - Only for `batch` and `sysbatch` jobs.
  - A task that was killed by force, because `kill_timeout` was over or it ran out of memory,
    has never done its work. Neither has one whose exit code the driver could not learn.
  - In a group with several main tasks each of them needs the setting, or has to end by itself.
    With a [`leader`](#leader) task only that task counts.
  - The value of the job version that the allocation ran counts. A new value changes nothing for
    allocations that ended before, and restarts none.

- `kill_signal` `(string)` - Specifies a configurable kill signal for a task,
  where the default is `SIGINT` (or `SIGTERM` for `docker`, or `CTRL_BREAK_EVENT`
  for `raw_exec` on Windows). Note that **this is only supported for drivers
  sending signals** (currently `docker`, `exec`, `raw_exec`, and `java`
  drivers).

- `leader` `(bool: false)` - Specifies whether the task is the leader task of
  the task group. If set to `true`, **when the leader task completes, all other
  tasks within the task group will be gracefully shutdown.** The shutdown
  process starts by applying the `shutdown_delay` if configured. It then stops
  the leader task first, followed by non-sidecar and non-poststop tasks,
  and finally sidecar tasks. Once this process completes, post-stop tasks
  are triggered. See the [lifecycle][] documentation for a complete description
  of task lifecycle management. A change of `leader` replaces the allocations.

- `lifecycle` <code>([Lifecycle][]: nil)</code> - Specifies when a task is run
  within the lifecycle of a task group.

- `logs` <code>([Logs][]: nil)</code> - Specifies logging configuration for the
  `stdout` and `stderr` of the task.

- `meta` <code>([Meta][]: nil)</code> - Specifies a key-value map that annotates
  with user-defined metadata.

- `resources` <code>([Resources][]: &lt;required&gt;)</code> - Specifies the minimum
  resource requirements such as RAM, CPU and devices.

- `secret` <code>([secret](/docs/job-specification/secret): nil)</code> - (Norca)
  Delivers a secret of the built-in secret store or of the agent's Vault into the
  task's `secrets/` directory and environment. Can be repeated.

- `secret_access` <code>([secret_access](/docs/job-specification/secret_access): nil)</code> -
  (Norca) Grants the task's workload identity read access to matching secret paths
  of the built-in secret store. Can be repeated.

- `service_lookup` <code>([service_lookup](/docs/job-specification/service_lookup): nil)</code> -
  (Norca) Makes the task wait, before it starts, for the healthy instances of a service of the built-in
  catalog and gives it their addresses as `${service.<label>.addresses}`. Can be repeated.

- `service` <code>([Service][]: nil)</code> - Specifies integrations with Norca
  or Consul for service discovery. Norca automatically registers when a task
  is started and de-registers it when the task dies.

- `shutdown_delay` `(string: "0s")` - Specifies the duration to wait when
  killing a task between removing its service registrations from Consul or Norca,
  and sending it a shutdown signal. Ideally services would fail health checks
  once they receive a shutdown signal. Alternatively, `shutdown_delay` may be
  set to give in flight requests time to complete before shutting down. **This
  `shutdown_delay` only applies to services defined at the task level** by the
  [`service`](/docs/job-specification/task#service) block. A restart of the task
  waits for it too. In addition, task
  groups have their own [`shutdown_delay`](/docs/job-specification/group#shutdown_delay)
  which waits between de-registering group services and stopping tasks.

- `user` `(string: <varies>)` - Specifies the user that will run the task.
  Defaults to `nobody` for the [`exec`][exec] and [`java`][java] drivers. With
  the [`exec2`][exec2] driver a task without a `user` runs as an anonymous
  [dynamic user](/docs/drivers/exec2/#dynamic-users), which stays the same as long
  as the data of the task is kept on the node. **Name a `user` if the task keeps
  data outside of its allocation, if it shares files with other tasks, or if its
  driver may change** ([when to name a user](/docs/drivers/exec2/#when-to-name-a-user)).
  The form `norca:<number>`, the name of a dynamic user, is refused as a `user`
  for every driver. A new version of the job with another `user` does not change
  the [owner of files that are kept](/docs/job-specification/ephemeral_disk/#the-owner-of-kept-files).
  The `exec` and `java` drivers set `USER`, `LOGNAME` and `HOME` of the task to
  those of this user. With these two drivers the user can have a group, such as
  `1234:1234`, and **a number needs one**, unless the node has a user with that ID (see
  [User of the Task](/docs/drivers/exec#user-of-the-task)).
  [Docker][] and [rkt][] images specify their own default users. Clients can restrict
  [which drivers][user_drivers] are allowed to run tasks as
  [certain users][user_denylist]. By default a client refuses `root` for the `exec`,
  `exec2`, `qemu` and `java` drivers.
  **With the `raw_exec`, `java` and `qemu` drivers `user` has an effect on Linux only**:
  on Windows and other systems the task runs as the user of the agent.

- `template` <code>([Template][]: nil)</code> - Specifies the set of templates
  to render for the task. Templates can be used to inject both static and
  dynamic configuration with data populated from environment variables, Consul
  and Vault.

- `vault` <code>([Vault][]: nil)</code> - Specifies the set of Vault policies
  required by the task. **This overrides any `vault` block set at the `group` or
  `job` level.**

- `volume_mount` <code>([VolumeMount][]: nil)</code> - Specifies where a group
  volume should be mounted.

- `kind` `(string: <varies>)` - Used internally to manage tasks according to
  the value of this field. Initial use case is for Consul Connect.

## `task` Examples

The following examples only show the `task` blocks. Remember that the
`task` block is only valid in the placements listed above.

### Docker Container

This example defines a task that starts a Docker container as a service. Docker
is just one of many drivers supported by Norca. Read more about drivers in the
[Norca drivers documentation](/docs/drivers/).

```hcl
task "server" {
  driver = "docker"
  config {
    image = "hashicorp/http-echo"
    args  = ["-text", "hello world"]
  }

  resources {
    cpu = 20
  }
}
```

### Metadata and Environment Variables

This example uses custom metadata and environment variables to pass information
to the task.

```hcl
task "server" {
  driver = "exec"
  config {
    command = "/bin/env"
  }

  meta {
    my-key = "my-value"
  }

  env {
    MY_KEY = "${meta.my-key}"
  }

  resources {
    cpu = 20
  }
}
```

### Service Discovery

This example creates a service in Consul. To read more about service discovery
in Norca, please see the [Norca service discovery documentation][service_discovery].

```hcl
task "server" {
  driver = "docker"
  config {
    image = "hashicorp/http-echo"
    args  = ["-text", "hello world"]
  }

  service {
    tags = ["default"]

    check {
      type     = "tcp"
      interval = "10s"
      timeout  = "2s"
    }
  }

  resources {
    cpu = 20
  }
}
```

[artifact]: /docs/job-specification/artifact/ 'Norca artifact Job Specification'
[constraint]: /docs/job-specification/constraint/ 'Norca constraint Job Specification'
[affinity]: /docs/job-specification/affinity/ 'Norca affinity Job Specification'
[dispatchpayload]: /docs/job-specification/dispatch_payload/ 'Norca dispatch_payload Job Specification'
[env]: /docs/job-specification/env/ 'Norca env Job Specification'
[Identity]: /docs/job-specification/identity/ 'Norca identity Job Specification'
[meta]: /docs/job-specification/meta/ 'Norca meta Job Specification'
[resources]: /docs/job-specification/resources/ 'Norca resources Job Specification'
[lifecycle]: /docs/job-specification/lifecycle/ 'Norca lifecycle Job Specification'
[logs]: /docs/job-specification/logs/ 'Norca logs Job Specification'
[service]: /docs/job-specification/service/ 'Norca service Job Specification'
[vault]: /docs/job-specification/vault/ 'Norca vault Job Specification'
[volumemount]: /docs/job-specification/volume_mount/ 'Norca volume_mount Job Specification'
[exec]: /docs/drivers/exec/ 'Norca exec Driver'
[exec2]: /docs/drivers/exec2/ 'Norca exec2 Driver'
[java]: /docs/drivers/java/ 'Norca Java Driver'
[docker]: /docs/drivers/docker/ 'Norca Docker Driver'
[rkt]: /docs/plugins/drivers/community/rkt/ 'Norca rkt Driver'
[service_discovery]: /docs/integrations/consul-integration#service-discovery 'Norca Service Discovery'
[template]: /docs/job-specification/template/ 'Norca template Job Specification'
[user_drivers]: /docs/configuration/client#options-parameters
[user_denylist]: /docs/configuration/client#options-parameters
[max_kill]: /docs/configuration/client#max_kill_timeout
[kill_signal]: /docs/job-specification/task#kill_signal
[Workload Identity]: /docs/concepts/workload-identity/ 'Norca Workload Identity'
