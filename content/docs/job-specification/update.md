---
title: "update Block"
linkTitle: "update"
description: "The \"update\" block specifies the group's update strategy. The update strategy is used to control things like rolling upgrades and canary deployments. If omitted, a default update strategy is applied."
upstream:
  path: "website/content/docs/job-specification/update.mdx"
---

**Placement:**

- `job -> update`
- `job -> group -> update`

The `update` block specifies the group's update strategy. The update strategy
is used to control things like rolling upgrades and canary
deployments. If omitted, a default update strategy is applied to service jobs, and a
`system` job is updated on all nodes at once. If
specified at the job level, the configuration will apply to all groups within
the job. If multiple `update` blocks are specified, they are merged with the
group block taking the highest precedence and then the job.

```hcl
job "docs" {
  update {
    max_parallel      = 3
    health_check      = "checks"
    min_healthy_time  = "10s"
    healthy_deadline  = "5m"
    progress_deadline = "10m"
    auto_revert       = true
    auto_promote      = true
    canary            = 1
    stagger           = "30s"
  }
}
```

> [!WARNING]
> For `system` jobs, only [`max_parallel`](#max_parallel) and
> [`stagger`](#stagger) are enforced, for each group. **At most `max_parallel` allocations
> of a group are replaced within `stagger`**, whatever evaluates the job in the meantime.
> The other parameters are accepted with a warning and have no effect. A `sysbatch` job may
> not have an `update` block.
>
> An allocation for whose new version its node has no room keeps running in the old
> version. It does not count against `max_parallel`, and it is updated when there is room.
> An allocation on a node that the constraints of the new version leave out is stopped, and
> counts.
>
> **When the new version has room only after other old allocations of the job are gone, the
> update waits** and the old version keeps running: a larger version while the quota of the
> namespace is used up, or one large allocation that needs the room of two old ones. Stop the
> job first, or raise the quota.
>
> The claims of the job's own old version on a CSI volume are not in the way. The update waits,
> and the old version keeps running, when another job holds the claim.

## `update` Parameters

- `max_parallel` `(int: 1)` - Specifies the number of allocations within a task group that can be
  updated at the same time. The task groups themselves are updated in parallel.

  - An allocation of the deployment that is lost, or that migrates before it is healthy,
    takes one of these places until its replacement is healthy. So does a place that
    [`stop_after_client_disconnect`](/docs/job-specification/group#stop_after_client_disconnect)
    holds.

  - Allocations that already migrate when the new version is registered are replaced with
    the new version beside the first `max_parallel` updates.

  - An allocation for whose new version no node has room keeps running in the old one, and
    another allocation of the group is updated in its place.

  - `max_parallel = 0` - Specifies that the allocation should use forced updates instead of deployments

- `health_check` `(string: "checks")` - Specifies the mechanism in which
  allocations health is determined. The potential values are:

  - `"checks"` - Specifies that the allocation should be considered healthy when
    all of its tasks are running and their associated [checks][] are healthy,
    and unhealthy if any of the tasks fail or not all checks become healthy.
    This is a superset of `"task_states"` mode.

  - `"task_states"` - Specifies that the allocation should be considered healthy when
    all its tasks are running and unhealthy if tasks fail.

  - `"manual"` - Specifies that Norca should not automatically determine health
    and that the operator will specify allocation health using the [HTTP
    API](/docs/api/deployments#set-allocation-health-in-deployment).

- `min_healthy_time` `(string: "10s")` - Specifies the minimum time the
  allocation must be in the healthy state before it is marked as healthy and
  unblocks further allocations from being updated. This is specified using a
  label suffix like `"30s"` or `"15m"`. The time counts from the moment when all
  tasks run and all checks pass, and begins again when a task starts again. With
  `"0s"` the allocation is healthy as soon as all tasks run and each check has
  passed once.

- `healthy_deadline` `(string: "5m")` - Specifies the deadline in which the
  allocation must be marked as healthy after which the allocation is
  automatically transitioned to unhealthy. This is specified using a label suffix
  like `"2m"` or `"1h"`. **If [`progress_deadline`](#progress_deadline) is non-zero, it
  must be greater than `healthy_deadline`.** Otherwise the `progress_deadline` may
  fail a deployment before an allocation reaches its `healthy_deadline`. The event of
  an allocation that did not become healthy names the checks that did not pass.

- `progress_deadline` `(string: "10m")` - Specifies the deadline in which an
  allocation must be marked as healthy.
  - The deadline begins when the first
    allocation for the deployment is created and is reset whenever an allocation
    as part of the deployment transitions to a healthy state or when a
    deployment is manually promoted.
  - **If no allocation transitions to the healthy
    state before the progress deadline, the deployment is marked as failed.**
  - If the `progress_deadline` is set to `0`, the first allocation to be marked as
    unhealthy causes the deployment to fail.
  - A paused deployment does not fail on its deadline. When it is resumed, its
    deadline begins again.
  - When a healthy allocation of the deployment is lost, moved or stopped, the one in its
    place has the whole time from then on.
  - **The deadline does not end while allocations of the task group wait for a node that
    [node scaling](/docs/features/node-scaling) has on its way**, for one hour at most. An
    allocation that is placed later than the others has the whole time from its placement on.
    The replacement of a failed allocation has not. Neither holds once an allocation of the
    group has failed or become unhealthy in the deployment: then the deadline runs as usual.
  - An allocation that was healthy and fails while the deployment runs is rescheduled as its
    [`reschedule`](/docs/job-specification/reschedule) block says. The deployment waits for
    its replacement, and fails when no attempt is left.
  - A healthy allocation whose client is disconnected
    ([`max_client_disconnect`](/docs/job-specification/group#max_client_disconnect)) still
    counts as healthy, until it is lost or replaced.
  - A task group whose canaries are all healthy and wait for their promotion has no
    deadline.

  This is specified using a label
  suffix like `"2m"` or `"1h"`.

- `auto_revert` `(bool: false)` - Specifies if the job should auto-revert to the
  last stable job on deployment failure. A job is marked as stable if all the
  allocations as part of its deployment were marked healthy. A deployment is
  successful only when all its allocations that run are healthy: one that was healthy
  and is lost does not count for its replacement. (Norca) For a
  job with ACL policies associated with it, marking versions stable, failing
  the deployment and setting the health of its allocations need a token that
  holds those policies; with the server option
  [`auto_revert_bound_policies = "strict"`](/docs/configuration/server#auto_revert_bound_policies)
  the revert goes only to a stable version registered after those policies
  last changed. See [changing a job with associated
  policies](/docs/concepts/workload-identity#changing-a-job-with-associated-policies).
  (Norca) A request that can steer the revert also needs the scaling rights
  in other namespaces of the version the revert goes to; see
  [the automatic revert follows the same rights](/docs/features/autoscaler#the-automatic-revert-follows-the-same-rights).

  **Without `auto_revert`, a deployment that fails leaves the allocations that run as they are.**
  - From then on, an allocation that is lost, drained, preempted, rescheduled or added by scaling
    gets the last version that served the task group, not the one that failed. A version served
    when its deployment did not fail, its canaries were promoted and its gate was approved. When no
    older version is known to have served, the current one is used.
  - [`norca alloc move`](/docs/commands/alloc/move) and the rebalancer do not move the allocations
    of the group.
  - It ends with the next version of the job, or when the job is reverted. **Registering the same
    job again does not start the deployment again.** To try the same version once more, change a
    value in `meta`.

- `auto_promote` `(bool: false)` - Specifies if the job should auto-promote to
  the canary version when all canaries become healthy during a
  deployment. Defaults to false which means canaries must be manually updated
  with the `norca deployment promote` command. **If a job has multiple task
  groups, all must be set to `auto_promote = true`** in order for the deployment
  to be promoted automatically.

- `canary` `(int: 0)` - Specifies that changes to the job that would result in
  destructive updates should create the specified number of canaries
  ([largest value](/docs/job-specification/resources#largest-values)) without
  stopping any previous allocations. Once the operator determines the canaries
  are healthy, they can be promoted which unblocks a rolling update of the
  remaining allocations at a rate of `max_parallel`. Allocations that migrate when
  the new version is registered are part of the update: the canaries are placed first,
  and until the promotion the allocations migrate with the version they run.
  **Canary deployments cannot be used with volumes when `per_alloc = true`.**

  An allocation that fails while the canaries wait for their promotion is rescheduled as its
  [`reschedule`](/docs/job-specification/reschedule) block says. With `unlimited = true` and
  a constant `delay` that has no end, because each replacement that becomes healthy starts the
  `progress_deadline` again. Use `delay_function = "exponential"` or a number of `attempts`.

- `stagger` `(string: "30s")` - Specifies the delay between each set of
  [`max_parallel`](#max_parallel) updates when updating system jobs. **This
  setting doesn't apply to service jobs** which use
  deployments instead, with the equivalent parameter being [`min_healthy_time`](#min_healthy_time).

## Changes Without a Restart

Most changes of a task replace its allocation. These are taken over by the running tasks:

- [`restart`](/docs/job-specification/restart), except `render_templates`: the next failure
  is judged by the new policy. The restarts of the current interval still count.
- `kill_timeout`, `kill_signal` and `shutdown_delay`: they count when the task is stopped
  the next time, also when a later update stops it.
- `max_files` and `max_file_size` of [`logs`](/docs/job-specification/logs): files above the
  new number are removed at once.
- `stop_after_client_disconnect`, [`preemptible`](/docs/job-specification/group#preemptible) and
  [`kill_exit_done`](/docs/job-specification/task#kill_exit_done).
- `service` blocks: they are registered again. A changed `check` that Norca runs itself uses its
  new settings at once. The last result stays until the check has run with them, and
  `success_before_passing` and `failures_before_critical` count from the start. A change of `connect` or `mtls` can need a new
  allocation. A change of the names or local ports of the
  [`upstreams`](/docs/job-specification/upstreams) of `connect` always does.

These change only where the next allocation is placed: `affinity` and `spread`, the
`affinity` of a `device`, and `sticky` and `migrate` of `ephemeral_disk`. A new
`constraint` replaces only the allocations whose node does not meet it.

`lifecycle` and `leader` replace the allocations, as they set the order in which the tasks
of the group run. [`norca job plan`](/docs/commands/job/plan) shows what a change does.

## `update` Examples

The following examples only show the `update` blocks. Remember that the
`update` block is only valid in the placements listed above.

### Parallel Upgrades Based on Checks

This example performs 3 upgrades at a time and requires the allocations be
healthy for a minimum of 30 seconds before continuing the rolling upgrade. Each
allocation is given at most 2 minutes to determine its health before it is
automatically marked unhealthy and the deployment is failed.

```hcl
update {
  max_parallel     = 3
  min_healthy_time = "30s"
  healthy_deadline = "2m"
}
```

### Parallel Upgrades Based on Task State

This example is the same as the last but only requires the tasks to be healthy
and does not require registered service checks to be healthy.

```hcl
update {
  max_parallel     = 3
  min_healthy_time = "30s"
  healthy_deadline = "2m"
  health_check     = "task_states"
}
```

### Canary Upgrades

This example creates a canary allocation when the job is updated. The canary is
created without stopping any previous allocations from the job and allows
operators to determine if the new version of the job should be rolled out.

```hcl
update {
  canary       = 1
  max_parallel = 3
}
```

Once the operator has determined the new job should be deployed, the deployment
can be promoted and a rolling update will occur performing 3 updates at a time
until the remainder of the groups allocations have been rolled to the new
version.

```text
# Promote the canaries for the job.
$ norca job promote <job-id>
```

### Blue/Green Upgrades

By setting the canary count equal to that of the task group, blue/green
deployments can be achieved. When a new version of the job is submitted, instead
of doing a rolling upgrade of the existing allocations, the new version of the
group is deployed along side the existing set. While this duplicates the
resources required during the upgrade process, it allows very safe deployments
as the original version of the group is untouched.

```hcl
group "api-server" {
    count = 3

    update {
      canary       = 3
      max_parallel = 3
    }
    ...
}
```

Once the operator is satisfied that the new version of the group is stable, the
group can be promoted which will result in all allocations for the old versions
of the group to be shutdown. This completes the upgrade from blue to green, or
old to new version.

```text
# Promote the canaries for the job.
$ norca job promote <job-id>
```

### Serial Upgrades

This example uses a serial upgrade strategy, meaning exactly one task group will
be updated at a time. The allocation must be healthy for the default
`min_healthy_time` of 10 seconds.

```hcl
update {
  max_parallel = 1
}
```

### Update Block Inheritance

This example shows how inheritance can simplify the job when there are multiple
task groups.

```hcl
job "example" {
  ...

  update {
    max_parallel     = 2
    health_check     = "task_states"
    healthy_deadline = "10m"
  }

  group "one" {
    ...

    update {
      canary = 1
    }
  }

  group "two" {
    ...

    update {
      min_healthy_time = "3m"
    }
  }
}
```

By placing the shared parameters in the job's update block, each groups update
block may be kept to a minimum. The merged update blocks for each group
becomes:

```hcl
group "one" {
  update {
    canary           = 1
    max_parallel     = 2
    health_check     = "task_states"
    healthy_deadline = "10m"
  }
}

group "two" {
  update {
    min_healthy_time = "3m"
    max_parallel     = 2
    health_check     = "task_states"
    healthy_deadline = "10m"
  }
}
```

[checks]: /docs/job-specification/check#check-parameters 'Norca check Job Specification'
