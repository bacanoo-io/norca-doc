---
title: "Scaling policies"
linkTitle: "Scaling policies"
weight: 10
description: "Scaling policies describe the desired state of a task group and how the built-in autoscaler computes the count that reaches it."
upstream:
  path: "website/content/tools/autoscaling/policy.mdx"
---

Scaling policies of the built-in autoscaler are written in the
[`scaling` block][jobspec_scaling_block] of a task group. There are no policy
files on disk: every policy belongs to a job and is stored by the servers. A
policy is evaluated by the built-in autoscaler when its engine is `builtin`;
policies of the `external` engine are opaque to Norca and are left to an
external autoscaler.

The servers parse the policy into typed fields when the job is planned or
submitted, apply the defaults of the [`autoscaler` server block][server_block]
and **reject invalid policies, so errors show up in `norca job plan` and
`norca job run` instead of a log.**

## Top Level Options

- `enabled` - A boolean flag that allows operators to administratively disable a
  policy from active evaluation. Defaults to `true`.

- `min` - The minimum count of the task group. This can be 0 or any positive
  integer. Defaults to the `count` of the group.

- `max` - The maximum count of the task group. This can be 0 or any positive
  integer, and must not be lower than `min`.

- `engine` - (Norca) `builtin` or `external`. Defaults to the `default_engine`
  of the servers.

## `policy` Options

- `cooldown` - A time interval after a scaling action during which no additional
  scaling will be performed on the task group. It should be provided as a
  duration (e.g.: `"5s"`, `"1m"`). If omitted the server's
  [`default_cooldown`][server_block] (default `5m`) is used. Must not be lower
  than the server's `min_cooldown`, so it cannot be `0`.

- `cooldown_on_scale_up` - The cooldown after a scale up action. Defaults to 2
  minutes, or to `cooldown` when that is shorter; the same lower bound applies. A
  scale down after a scale up waits for the whole `cooldown` all the same.

- `evaluation_interval` - Defines how often the policy is evaluated. It should
  be provided as a duration (e.g.: `"5s"`, `"1m"`). If omitted the server's
  [`default_evaluation_interval`][server_block] (default `10s`) is used. Must not
  be lower than the server's `min_eval_interval`, so it cannot be `0`.

- `on_check_error` - Defines how to handle errors during check evaluation.
  Possible values are `"fail"` or `"ignore"`. If set to `"fail"` the policy
  evaluation will stop if any [`check`](#check-options) returns an error and no
  scaling action will take place. If set to `"ignore"` a `check` that returns an
  error, or has no data, is left out when computing the scaling action, and
  **while one is left out the others may raise the count or keep it, but not
  lower it** (see [no data](/docs/features/autoscaler#no-data-and-the-count-held)).
  This value may be overridden individually by setting `on_error`. Defaults to
  `"ignore"`.

- `scale_during_deployment` - (Norca) `"up_only"` allows scaling up during
  an active deployment of the job, but not scaling down and not while canaries
  wait for promotion. `"never"` holds the count while a deployment is active.
  A policy of the built-in engine that does not set it is `"up_only"`; a
  policy of the external engine is `"never"`.

- `schedule` - Restricts the evaluation of the policy to a recurring time window,
  see [`schedule` options](#schedule-options).

- `target` - Optional. Without it the policy scales its own task group. The
  built-in engine knows `nomad-target` and `custom-object`. Detailed
  information can be found on the [Targets][target_plugin_docs] page.

- `check` - Specifies one or more checks to be executed when determining if a
  scaling action is required. Check names must be unique. **A policy without a
  check only bounds the count:** no engine evaluates it (a policy with a
  `target` block needs at least one check).

## `check` Options

A check is written either in the typed form, where `strategy` is an attribute
and the strategy parameters are the other attributes of the check, or in the
form of the external autoscaler, where a labeled `strategy` block holds the
parameters. **Both forms can be mixed in one policy, but not in one check.**

- `metric` - (Norca) A built-in metric computed by the leader from the usage the
  clients report: `norca.cpu`, `norca.memory`, `norca.cpu_mhz` or
  `norca.memory_mb`. The other forms are the `group.*` names of these and of
  more usage values, `app.<name>` and `group.app.<name>` for a value of the
  application, `reported.<name>` and `group.reported.<name>` for a value an
  operator reported, and a suffix `/<group>/<job>@<namespace>` on any of them to
  read another group; see
  [Application values](/docs/features/autoscaler#application-values). It needs no
  query and cannot be combined with `query`. See the [`nomad-apm`][nomad_apm]
  page.

- `source` - The APM that should handle the metric query: `nomad-apm` (the
  default) or the name of an [`apm` block][server_block] of the server
  configuration.

- `query` - The query to run against the specified APM. The query should return
  a single value. Detailed information on the configuration options can be found
  on the [APM Plugins][apm_plugin_docs] page. Required unless `metric` is set or
  the strategy is `fixed-value`.

- `query_window` - Defines how far back to query the APM for metrics. It should
  be provided as a duration (e.g.: `"5s"`, `"1m"`), or as `"instant"` to query
  only the latest value. Defaults to `1m`.

- `query_window_offset` - Shifts the end of the query window into the past. It
  should be provided as a duration. Defaults to `0s`.

- `query_max_age` - (Norca) How old the newest point of the query may be, counted from
  the end of its range. An older point is no value: the check has
  [no data](/docs/features/autoscaler#no-data-and-the-count-held), and `on_error`
  decides. So a source that has stopped does not scale the group on its last value.
  Defaults to `5m`, or to 3 evaluation intervals when that is longer, and must not be
  below 3 evaluation intervals. **Set it for a source
  that writes less often than every 5 minutes.** It has no effect on the built-in
  sources (`nomad-apm` and `norca`). A point that an external plugin sends without a
  time is taken as current.

- `metric_scope` - (Norca) What the value is about: `"instance"`, the default, is a
  load per instance, and is laid on the count that was asked for; `"group"` is a
  value about the whole group, such as a latency, and is used as measured. For a
  query to another source than the built-in ones and for `app.<name>`; the other
  built-in metrics refuse it. See
  [what a value is about](/docs/features/autoscaler#what-a-value-is-about).

- `group` - Specifies which checks should be treated as correlated when the policy
  is evaluated. Refer to [Check Grouping][concepts_grouping] for more
  information.

- `on_error` - Defines how to handle errors during the `check` evaluation.
  Possible values are `"fail"` or `"ignore"`. If set to `"fail"` the policy
  evaluation will stop in case an error occurs and no scaling action will take
  place. If set to `"ignore"` this `check` is left out when computing the scaling
  action, and the other checks do not lower the count until it has a result
  again. If not set the value of `on_check_error` will be used.

- `schedule` - Restricts the check to a recurring time window. Outside the
  window the check is left out of the evaluation, and the other checks decide
  without it, also for a lower count.

- `strategy` - The strategy used to calculate the desired count from the current
  count and the metric. In the typed form it is the name of the strategy; in
  the block form the label is the name and the body holds the parameters.
  Detailed information can be found on the [Strategy Plugins][strategy_plugin_docs]
  page.

### `schedule` Options

```hcl
schedule {
  start    = "0 8 * * 1-5"
  duration = "10h"
}
```

- `start` - A cron expression in the strict 5-field format (minute, hour, day of
  month, month, day of week), evaluated in UTC. Required.

- `end` - A cron expression that ends the window. Exactly one of `end` and
  `duration` must be set.

- `duration` - The length of the window after each `start`.

A `start` or `end` that no year has, such as `"0 0 30 2 *"` (30 February), is refused.

### Example in a Job

```hcl
job "example" {
  group "app" {
    scaling {
      enabled = true
      engine  = "builtin"
      min     = 2
      max     = 10

      policy {
        evaluation_interval = "30s"
        cooldown            = "1m"

        # Typed form with a built-in metric.
        check "cpu" {
          metric   = "norca.cpu"
          strategy = "target-value"
          target   = 70
        }

        # Block form with a Prometheus APM named "prometheus" in the
        # server's autoscaler block.
        check "active_connections" {
          source = "prometheus"
          query  = "scalar(open_connections_example_cache)"

          strategy "target-value" {
            target = 10
          }
        }
      }
    }
  }
}
```

## Validation

For the `builtin` engine a policy is rejected at submission if, among others:

- `min` is negative or larger than `max`, or the policy type is not `horizontal`;
- there is no check, or two checks have the same name;
- a check has no strategy, uses an unknown strategy or source (the available
  ones are listed in the error), or misses a required strategy parameter;
- a check sets both `metric` and `query`, uses an unknown built-in metric, or
  has no query although its strategy needs metrics;
- `metric_scope` is not `instance` or `group`, or is set for a built-in metric
  whose scope is known, or is written into the `strategy` block;
- `query_max_age` is negative or below 3 evaluation intervals, or is written into the
  `strategy` block;
- the job is of type `sysbatch`, unless the policy has no check or scales a custom
  object;
- `evaluation_interval`, `cooldown` or `cooldown_on_scale_up` is `0`, negative or
  below the server's lower bound (leave the option out for its default);
- `on_check_error`, `on_error` or `scale_during_deployment` has an unknown value;
- the `target` block is not `nomad-target` or `custom-object` (a target of an external
  autoscaler needs `engine = "external"`);
- a `schedule` is invalid, or its `start` or `end` is a time that never comes;
- a `threshold` check has a `within_bounds_trigger` above 1 on a source that gives
  one data point (see [`threshold`](/docs/features/autoscaler/reference/plugins/strategy/threshold#data-points));
- the built-in autoscaler is not enabled on the servers and the policy is
  enabled.

## Not applicable to Norca

The external autoscaler also reads policy files from a `policy_dir` and scales
clusters through cloud target plugins, and its enterprise edition sizes task
resources (Dynamic Application Sizing). None of these exist in the built-in
autoscaler: policies come only from jobs, the only targets are the task group
and custom objects, and task level `scaling "cpu"` and `scaling "mem"` blocks
are stored but not evaluated.

[concepts_grouping]: /docs/features/autoscaler/reference/concepts/policy-eval/checks#check-grouping
[server_block]: /docs/configuration/autoscaler
[target_plugin_docs]: /docs/features/autoscaler/reference/plugins/target/
[strategy_plugin_docs]: /docs/features/autoscaler/reference/plugins/strategy/
[apm_plugin_docs]: /docs/features/autoscaler/reference/plugins/apm/
[nomad_apm]: /docs/features/autoscaler/reference/plugins/apm/nomad
[jobspec_scaling_block]: /docs/job-specification/scaling/
