---
title: "reschedule Block"
linkTitle: "reschedule"
description: "The \"reschedule\" block specifies the group's rescheduling strategy upon allocation failures. Norca will only attempt to reschedule failed allocations on to another node only after any local [restarts](/docs/job-specification/restart/) have been exceeded."
upstream:
  path: "website/content/docs/job-specification/reschedule.mdx"
---

**Placement:**

- `job -> reschedule`
- `job -> group -> reschedule`

The `reschedule` block specifies the group's rescheduling strategy. If specified at the job
level, the configuration will apply to all groups within the job. If the
reschedule block is present on both the job and the group, they are merged with
the group block taking the highest precedence and then the job.

Norca will attempt to schedule the allocation on another node if any of its
task statuses become `failed`. The scheduler prefers to create a replacement
allocation on a node that was not used by a previous allocation.

```hcl
job "docs" {
  group "example" {
    reschedule {
      attempts       = 15
      interval       = "1h"
      delay          = "30s"
      delay_function = "exponential"
      max_delay      = "120s"
      unlimited      = false
    }
  }
}
```

> [!WARNING]
> The reschedule block does not apply to `system` or `sysbatch` jobs because
> they run on every node. A `system` job with the block is refused, a `sysbatch` job accepts it
> with a warning and without any effect.

## `reschedule` Parameters

- `attempts` `(int: <varies>)` - Specifies the number of reschedule attempts
  allowed in the configured interval. Defaults vary by job type, see below
  for more information.

- `interval` `(string: <varies>)` - Specifies the sliding window which begins
  when the first reschedule attempt starts and ensures that only `attempts`
  number of reschedule happen within it. If more than `attempts` number of
  failures happen with this interval, **Norca will not reschedule any more.**
  The delay before an attempt may be as long as the interval, but not longer.

- `delay` `(string: <varies>)` - Specifies the duration to wait before attempting
  to reschedule a failed task. This is specified using a label suffix like `"30s"` or `"1h"`.
  **Delay cannot be less than 5 seconds.**

- `delay_function` `(string: <varies>)` - Specifies the function that is used to
  calculate subsequent reschedule delays. The initial delay is specified by the delay parameter.
  `delay_function` has three possible values which are described below.

  - `constant` - The delay between reschedule attempts stays constant at the `delay` value.
  - `exponential` - The delay between reschedule attempts doubles.
  - `fibonacci` - The delay between reschedule attempts is calculated by adding the two most recent
    delays applied. For example if `delay` is set to 5 seconds, the next five reschedule attempts will be
    delayed by 5 seconds, 5 seconds, 10 seconds, 15 seconds, and 25 seconds respectively.

- `max_delay` `(string: <varies>)` - is an upper bound on the delay beyond which it will not increase. This parameter
  is used when `delay_function` is `exponential` or `fibonacci`, and is ignored when `constant` delay is used.
  - **After a run longer than `max_delay` the delays start at `delay` again.** The run is the
    time from the placement of the allocation by a reschedule until it failed.
  - An allocation whose tasks never started did not run: its next delay is not
    set back.
  - `attempts` and `interval` are counted as before.

- `unlimited` `(boolean:<varies>)` - `unlimited` enables unlimited reschedule attempts. If this is set to true
  the `attempts` and `interval` fields are not used.

- `interrupted` `(string: "rerun")` - Only for batch jobs. Specifies what becomes of work that was
  started and then stopped before its end: because its node was drained or lost, because it
  was preempted, moved or stopped by an operator, or because its client stopped it.

  - `rerun` - The work is done again from the start.
  - `fail` - The work is not done again. See [Work that must not run twice](#work-that-must-not-run-twice).

  A task that fails by itself is not interrupted: the other parameters decide about it.
  In a `sysbatch` job `fail` has no effect and gives a warning.

Information about reschedule attempts are displayed in the CLI and API for
allocations. **Rescheduling is enabled by default for service and batch jobs**
with the options shown below.

### `reschedule` Parameter Defaults

The values for the `reschedule` parameters vary by job type. Below are the
defaults by job type:

- The default batch reschedule policy is:

  ```hcl
  reschedule {
    attempts       = 1
    interval       = "24h"
    unlimited      = false
    delay          = "5s"
    delay_function = "constant"
  }
  ```

- The default service reschedule policy is:

  ```hcl
  reschedule {
   delay          = "30s"
   delay_function = "exponential"
   max_delay      = "1h"
   unlimited      = true
  }
  ```

### Work that must not run twice

Norca runs the work of a batch job [at least once](/docs/concepts/schedulers#batch). For work that
must not be started a second time, such as a payment or a mail to customers, use
`interrupted = "fail"`:

```hcl
job "invoices" {
  type = "batch"

  group "send" {
    count = 3

    reschedule {
      attempts    = 0
      unlimited   = false
      interrupted = "fail"
    }

    restart {
      attempts = 0
      mode     = "fail"
    }

    task "send" {
      driver = "docker"
      config {
        image = "example/invoices:1.4"
      }
    }
  }
}
```

`attempts = 0` in both blocks keeps a task that fails by itself from running again.

- **The place of an interrupted allocation stays held.** No later evaluation places it again, and
  no node is bought for it.
- An allocation that surely never started is placed again. While the client has not reported,
  the allocation may have started, and its place is held.
- [`norca job status`](/docs/commands/job/status) counts the interrupted work, and
  [`norca alloc status`](/docs/commands/alloc/status) of the allocation says that it does not run
  again.

**The work runs again only when somebody asks for it:**

- [`norca job eval -force-reschedule`](/docs/commands/job/eval) does the interrupted work of the job
  again, also with `attempts = 0`.
- [`norca job run -rerun`](/docs/commands/job/run) does all work of the job again.
- A new version with other tasks is new work. So is one with `interrupted = "rerun"`: it does the
  interrupted work again.

A new version with the same tasks, for example with another `count`, does not end the hold. Neither
does [`norca job stop`](/docs/commands/job/stop) followed by `norca job run` of the same file.
A new version whose `constraint` the node of a running allocation does not meet replaces that
allocation, and its work starts again. While the client of the allocation is disconnected, its place
is held instead.

### Disabling rescheduling

To disable rescheduling, set the **`attempts` parameter to zero and `unlimited` to false.**

```hcl
job "docs" {
  group "example" {
    reschedule {
      attempts  = 0
      unlimited = false
    }
  }
}
```
