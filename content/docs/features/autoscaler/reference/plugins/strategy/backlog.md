---
title: "Backlog Strategy Plugin"
linkTitle: "Backlog"
description: "The \"backlog\" strategy plugin divides a backlog that all instances share by what one instance carries."
---

The `backlog` strategy plugin is for a value that **every instance sees whole**:
the length of a shared queue, the lag of a consumer group, the number of jobs
that wait for a worker. The value is a total, not a value per instance, so the
strategy divides it by what one instance can carry and asks for that many
instances:

```
new_count = ceil(backlog / target)
```

The result does not depend on the current count, **and it works from a count of
0**: a group with `min = 0` empties when the backlog is `0` and wakes up on the
first item. With a `target` of `100`, a backlog of `1240` asks for `13` instances
(`ceil(12.4)`), whatever number run now. **The backlog the strategy sees is an
average,** so the count reaches `13` in steps; see
[How fast the count follows](#how-fast-the-count-follows).

## Backlog and target-value

[`target-value`](/docs/features/autoscaler/reference/plugins/strategy/target-value)
assumes that **more instances lower the value**, and multiplies the ratio of the
value to the target by the current count. A shared backlog does not fall because
the instances are more, so `target-value` overshoots. A backlog of `1000` with a
`target` of `100` and a count of `2`:

| Strategy | Calculation | Asks for |
| --- | --- | --- |
| `backlog` | `ceil(1000 / 100)` | **10** |
| `target-value` | `1000 / 100 x 2` | **20** |

At 20 instances and a backlog of 900, `target-value` asks for `180`, and so on up
to `max`. `backlog` asks for `9`.

## How fast the count follows

The `backlog` strategy gets the **average of the reported values** of the check's
`query_window`, never longer than the time to live of the value (see
[reported values](/docs/features/autoscaler#values-reported-by-an-operator)); with
`query_window = "instant"` it gets the newest report, without an average. **A
change of the backlog therefore reaches the new count over about one
`query_window`, at most one time to live, in steps:**

- **Up:** a queue that jumps from 0 to 1240 may take the group to 5, then 10,
  then 13. Each step waits for the `cooldown_on_scale_up` of the policy.
- **Down:** an empty queue takes the group down the same way, for example 13, 10,
  then 0, and each step waits for the `cooldown`. The last step to 0 comes
  when the window holds no more of the old backlog.
- **Faster:** a shorter `query_window` of the check, or `instant`, makes the
  count follow sooner, and so does a reporter that sends a shorter `TTL` with
  its values. The default time to live is three evaluation intervals of the
  policy.

## Direction

The strategy compares the new count with the count of the group:

- **Up** when the new count is above the count.
- **Down** when the new count is below the count **and** the load of the
  instances that run is below `1 - threshold`:

  ```
  backlog / (count x target) < 1 - threshold
  ```

  With the default `threshold` of `0.1`, 13 instances that each carry 100 are
  lowered only when the backlog is below `1170`: a backlog of `1190` asks for
  `12`, and the group stays at 13. A backlog of `1000` asks for 10, and the
  group goes down.
- **None** otherwise. **The strategy never scales down from a count of 0.**

The threshold is a band under the count, and it keeps a backlog that moves a
little around a multiple of `target` from changing the count on every
evaluation. A scale-up has no band: any backlog above what the count carries
asks for more instances.

## Where the value comes from

The usual source is a [value reported by an operator](/docs/features/autoscaler#values-reported-by-an-operator),
`reported.<name>`. A task value that every worker reports the same way (the
average is then the backlog), or the value of another group through the
`/<group>/<job>@<namespace>` suffix, work too. **The value is used as it is** for
any source: it is not laid on the count that was asked for, as a value per
instance is, and `metric_scope` makes no difference. A rate over all instances works
the same way: 500 requests per second with a `target` of 100 need 5.

**A backlog that is negative or not a finite number is an error,** not a
backlog. The check fails like any check that cannot be evaluated, and
[`on_check_error`](/docs/features/autoscaler/reference/policy) decides: with
`fail` nothing is scaled and the count is held, with `ignore` the other checks may
raise the count but not lower it.

## Server Configuration Options

The `backlog` strategy is built into Norca and always available under its own
name; it needs no `strategy` block in the server's
[`autoscaler` block](/docs/configuration/autoscaler).

> [!NOTE]
> **`backlog` is a reserved name.** **A `strategy` block named `backlog` is
> refused** when the server configuration is validated, whatever its `driver`
> (`backlog is a built-in strategy name; give the block another name`), so a
> check that names `backlog` always gets the built-in one. A plugin binary of
> that name in the `plugin_dir` of the autoscaler is shadowed by the built-in
> strategy too.

## Policy Configuration Options

```hcl
# Typed form
check "queue" {
  metric   = "reported.queue_depth"
  strategy = "backlog"
  target   = 100
}

# Block form
check "queue" {
  metric = "reported.queue_depth"
  strategy "backlog" {
    target         = 100
    threshold      = 0.1
    max_scale_up   = 10
    max_scale_down = 5
  }
}
```

- `target` `(float: <required>)` - What one instance carries, in the unit of the
  backlog: items, seconds of lag. A finite number **above 0**; validated at job
  submission.

- `threshold` `(float: 0.1)` - How far under the count the load of the
  instances has to fall before the count is lowered. A number of 0 or more and
  **below 1**. `0` lowers the count as soon as fewer instances carry the
  backlog.

- `max_scale_up` `(int: <none>)` - The maximum number of instances added by one
  scaling action. An integer **above 0**.

- `max_scale_down` `(int: <none>)` - The maximum number of instances removed by
  one scaling action. An integer **above 0**.

The count is also held between the `min` and `max` of the policy, and the other
safeguards of the policy (cooldown, deployment gate, quota ceiling) apply as for
every strategy. A policy that scales a queue from zero usually sets a short
`cooldown_on_scale_up`, so that the group grows while the queue fills, and a
longer `cooldown` for the way down:

```hcl
group "queue-worker" {
  count = 0

  scaling {
    enabled = true
    min     = 0
    max     = 20

    policy {
      cooldown             = "5m"
      cooldown_on_scale_up = "15s"

      check "queue" {
        metric = "reported.queue_depth"
        strategy "backlog" {
          target = 100
        }
      }
    }
  }

  # ...
}
```

The operator reports `queue_depth` every few seconds. A queue of `1240` settles
the group at `13` instances; when the queue is empty the group goes back to 0.
Both changes reach the count in steps, as described above.
