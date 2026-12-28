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
> with a warning and without any effect. A failed allocation of a `system` job is
> [tried again on its node](/docs/features/system-jobs#an-agent-that-must-not-stay-down).

## `reschedule` Parameters

- `attempts` `(int: <varies>)` - Specifies the number of reschedule attempts
  allowed in the configured interval. Defaults vary by job type, see below
  for more information. A negative number is refused. Use `0` with `unlimited = false`
  for no reschedule attempts.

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

  A task that fails by itself is not interrupted: the other parameters say how often it is tried
  again. With `fail`, **work that has no attempt left does not start again in a new version of the
  job either.** In a `sysbatch` job the parameter has no effect, and any value of it gives a warning.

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

Both blocks need `attempts = 0`: the `restart` block starts a failed task again on its node, and the
`reschedule` block starts its work on another one.

- **The place of interrupted work stays held, and so does that of work that failed for good.** No
  later evaluation places it again, and no node is bought for it.
- **How the main tasks ended decides,** or the [`leader`](/docs/job-specification/task#leader) alone. When
  they were stopped, another task that fails afterwards, for example a `poststop` task, does not make
  it failed work. When they ended by themselves, a task that fails afterwards makes it failed work, which
  uses an attempt. When a main task failed by itself, the work failed, also when the client killed the
  others for that.
- An allocation that surely never started is placed again. While the client has not reported,
  the allocation may have started, and its place is held.
- **A new version that leaves the tasks alone does not stop what runs,** also when the node does
  not meet a `constraint` of the group any more. The allocation gets the new version where it runs,
  with the resources, ports and volumes that it has. A change of these, or of the size of the
  `ephemeral_disk`, is a change of the tasks: the group runs again. A drain, a preemption or
  [`norca alloc stop`](/docs/commands/alloc/stop) still ends the work.
- [`norca job status`](/docs/commands/job/status) counts the held work, and the description in
  [`norca alloc status`](/docs/commands/alloc/status) says that it is not done again.

#### What becomes of the work

Work that is done stays done with every combination. The rest depends on the settings of the group:

| Settings | Work that was interrupted | Work that failed |
| --- | --- | --- |
| The defaults: `attempts = 1`, `interrupted = "rerun"` | Runs again. | Runs again once in 24 hours, then waits. A new version of the job runs it again. |
| `attempts = 0` | Runs again. | Waits. A new version of the job runs it again. |
| `unlimited = true` | Runs again. | Runs again after each failure. |
| `interrupted = "fail"`, `attempts = 1` | **Held.** | Runs again once in 24 hours, then **held**, also in a new version. |
| `interrupted = "fail"`, `attempts = 0` | **Held.** | **Held,** also in a new version. |
| `interrupted = "fail"`, `unlimited = true` | **Held.** | Runs again after each failure. |

Two settings next to the block make interrupted work rarer:

- With [`kill_exit_done = true`](/docs/job-specification/task#kill_exit_done) in the task, a task that
  ends with exit code 0 after the kill signal has done its work. **Set it only for a task that
  finishes its work, or saves it, when it gets the signal.** Any other end of a stopped task is
  interrupted work, also when nobody knows the exit code.
- With [`preemptible = false`](/docs/job-specification/group#preemptible) in the group, no other job
  preempts the work. A drain or a lost node still interrupts it.

For a payment: `attempts = 0` in both blocks, `interrupted = "fail"` and `preemptible = false`. Add
`kill_exit_done = true` when the program ends cleanly on the signal.

#### Run held work again

**The work runs again only when somebody asks for it.** Look first what the task has done, for example
in its log or in the system that it writes to.

- [`norca job eval -force-reschedule`](/docs/commands/job/eval) runs the held work of the job again, also
  with `attempts = 0`. **It starts all held work, and the failed work of the groups with attempts,** in
  every group of the job: you cannot choose one instance. Failed work of a group with `attempts = 0`
  and `interrupted = "rerun"` is not held, and is left out.
- [`norca job run -rerun`](/docs/commands/job/run) does **all** work of the job again, also what is done.
- A new version with other tasks is new work: the whole group runs again, also what is done.
- A new version with `interrupted = "rerun"` runs all held work of the group again.
- A new version with more `attempts` runs the failed work again that has an attempt left by the new
  number. Interrupted work stays held. A new version with fewer `attempts` never starts work.

Nothing else ends the hold: not a new version with another `count` or `priority`, and not
[`norca job stop`](/docs/commands/job/stop) followed by `norca job run` of the same file.

> [!WARNING]
> The servers know of the work only as long as they have the job. A stopped or finished job is
> garbage collected 4 hours after its last evaluation by default
> ([`job_gc_threshold`](/docs/configuration/server#job_gc_threshold)), and
> `norca job stop -purge` removes it at once. **After that `norca job run` does all work again.**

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
