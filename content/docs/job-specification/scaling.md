---
title: "scaling Block"
linkTitle: "scaling"
description: "The \"scaling\" block specifies the scaling policy of a task group, evaluated by the built-in autoscaler of Norca or by an external autoscaler."
upstream:
  path: "website/content/docs/job-specification/scaling.mdx"
---

**Placement:**

- `job -> group -> scaling`
- `job -> group -> task -> scaling`

The `scaling` block configures the scaling options of a `group` or a `task`:
the bounds that Norca honors for `norca job scale` and job updates, and the
autoscaling policy. The policy of a group is evaluated either by the
[built-in autoscaler](/docs/features/autoscaler) of the servers (engine
`builtin`, the default) or by an external autoscaler (engine `external`).
**This block is not supported within jobs of type `system`.** In a job of type
`sysbatch`, which runs once on each node, the built-in autoscaler does not scale a
group: a policy with checks is refused, and `min` and `max` alone are accepted.

When placed at the `group` level, the scaling policy is of type horizontal
application scaling and controls the value of [`count`][] for the group.

```hcl
job "example" {
  datacenters = ["dc1"]

  group "cache" {
    count = 1

    scaling {
      enabled = true
      engine  = "builtin"
      min     = 1
      max     = 10

      policy {
        evaluation_interval = "30s"
        cooldown            = "2m"

        check "cpu" {
          metric   = "norca.cpu"
          strategy = "target-value"
          target   = 70
        }
      }
    }
    # ...
  }
}
```

When placed at the `task` level, the block must have a label indicating which
resource it relates to (`cpu` or `mem`); such policies describe vertical sizing
of the task's [`resources`][]. Norca keeps task level policies in the job (they
are visible in `norca job inspect` and the job API), but **it does not list them in
the scaling policies API and does not evaluate them:** the built-in
autoscaler only performs horizontal scaling, and **a task level policy with
`engine = "builtin"` is rejected.**

```hcl
task "redis" {
  # ...
  scaling "cpu" {
    enabled = true
    min     = 100
    max     = 500

    policy {
      # ...
    }
  }
}
```

**A `scaling` block without a check only bounds the count:** without a `check`
(and without a `target` block) in its `policy`, no engine evaluates it, whatever
its `engine`. Its `min` and `max` still bound `norca job scale` and job updates,
and it needs neither the built-in autoscaler nor the validation of the `builtin`
engine.

## `scaling` Parameters

- `min` - <code>(int: nil)</code> - The minimum acceptable count for the task group.
  This is honored by the autoscaler, and by Norca during job updates and
  scaling operations. Defaults to the specified task group [`count`][], and
  has the same [largest value](/docs/job-specification/resources#largest-values).

- `max` - <code>(int: &lt;required&gt;)</code> - The maximum acceptable count for the
  task group. This is honored by the autoscaler, and by Norca during job updates
  and scaling operations. It has the same
  [largest value](/docs/job-specification/resources#largest-values) as [`count`][].
  (Norca) **Choose `max` so that you can bear it.** The usage and the
  [application values](/docs/features/autoscaler#application-values) come from the client
  that runs the allocation. The usage of CPU and memory counts with at most what its
  node has, but nothing limits an application value, so a wrong one can raise the group
  to its `max`.

- `enabled` - <code>(bool: true)</code> - Whether the scaling policy is enabled.
  This allows temporarily disabling an autoscaling policy without removing it.

- `engine` - <code>(string: "")</code> - (Norca) The autoscaler responsible for
  the policy: `builtin` (the built-in autoscaler of the servers) or `external`
  (an external autoscaler agent). When empty, the
  [`default_engine`](/docs/configuration/autoscaler#autoscaler-parameters) of the servers
  applies, which is **`builtin` unless configured otherwise.** A policy of the
  `builtin` engine is validated when the job is planned or submitted, and an
  enabled one is rejected while the built-in autoscaler is not enabled on the
  servers. A `scaling` block for an external autoscaler sets
  `engine = "external"`.

- `policy` - <code>(block: nil)</code> - The autoscaling policy. For the
  `builtin` engine it is a typed policy, described below and in
  [scaling policies][autoscaling_policy]. For the `external` engine it is opaque
  to Norca and passed unchanged to the external autoscaler.

## Norca typed policy

For the `builtin` engine the servers parse the `policy` block into typed fields,
apply the defaults of the [`autoscaler` server block](/docs/configuration/autoscaler)
and validate it. The parsed policy is returned by
[`GET /v1/scaling/policy/:id`](/docs/api/scaling-policies#read-scaling-policy)
next to the original document. The attributes of the `policy` block are:

- `evaluation_interval` `(string: <server default>)` - How often the policy is
  evaluated. Must not be lower than the server's `min_eval_interval` (default
  `10s`), so it cannot be `0`; leave it out for the default.

- `cooldown` `(string: <server default>)` - How long no further action is taken
  after a scaling action. Must not be lower than the server's `min_cooldown`
  (default `10s`), so it cannot be `0`; leave it out for the default.

- `cooldown_on_scale_up` `(string: "2m")` - How long no further action is taken
  after a scale up. The default is `cooldown` when that is shorter than 2 minutes.
  The same lower bound applies. **A scale down after a scale up always waits for the
  whole `cooldown`**, whatever is set here: the group follows a growing load fast,
  and does not give the instances back in each short break of it.

- `on_check_error` `(string: "ignore")` - `fail` stops the evaluation when a
  check returns an error; `ignore` leaves the failed check out. **While a check is
  left out, the others may raise the count but not lower it** (see
  [no data](/docs/features/autoscaler#no-data-and-the-count-held)).

- `scale_during_deployment` `(string: "up_only")` - `up_only` allows scaling up
  during a deployment of the job, but not scaling down and not while canaries
  wait for promotion; `never` holds the count while a deployment is active.
  **The default applies to the built-in autoscaler's own scaling:** a scale by
  hand (`norca job scale`, the API) is held during a deployment unless the
  policy sets `up_only`. See
  [scaling and the versions of a job](/docs/features/autoscaler#scaling-and-the-versions-of-a-job).

- `schedule` <code>(block: nil)</code> - Restricts the evaluation to a time
  window: `start` (a 5-field cron expression, UTC) and exactly one of `end` (a
  cron expression) or `duration`. A time that no year has, such as 30 February, is
  refused.

- `target` <code>(block: nil)</code> - Optional. `target "nomad-target"` is the
  task group, the default; `target "custom-object"` scales a custom object instead of
  the group. Both accept `dry-run = "true"`. **Any other target is refused:** one of an
  external autoscaler needs `engine = "external"`. See
  [targets](/docs/features/autoscaler/reference/plugins/target).

- `check "<name>"` <code>(block: nil)</code> - One or more checks, at most 20; a job
  with more is refused. A policy without a check only bounds the count and is not
  evaluated.

### `check` Parameters

A `check` block is written in one of two forms:

```hcl
# Typed form: the strategy is an attribute, its parameters are the
# other attributes of the check.
check "cpu" {
  metric   = "norca.cpu"
  group    = "load"
  strategy = "target-value"
  target   = 70
}

# Autoscaler form: a labeled strategy block holds the parameters.
check "latency" {
  source       = "prometheus"
  query        = "histogram_quantile(0.95, sum(rate(http_request_seconds_bucket{job=\"api\"}[1m])) by (le)) >= 0 or vector(0)"
  metric_scope = "group"
  group        = "load"

  strategy "threshold" {
    lower_bound = 0.3
    delta       = 1
  }
}
```

The query ends with `>= 0 or vector(0)` because a quantile without traffic is `NaN`,
and a check without a value keeps the count up; see
[when to use it](/docs/features/autoscaler#no-data-and-the-count-held). The two
checks share a `group`, since a `threshold` check outside its bounds votes for no
change, and outside a group that vote wins over a lower count.

- `metric` `(string: "")` - A built-in metric: `norca.cpu`, `norca.memory`
  (percent of the reservation), `norca.cpu_mhz` or `norca.memory_mb`. The
  other forms are the `group.*` names of these and of more usage values (for
  example `group.cpu_throttled` and `group.allocs_running`), `app.<name>` and
  `group.app.<name>` for a value of the application, `reported.<name>` and
  `group.reported.<name>` for a value an operator reported, and a suffix
  `/<group>/<job>@<namespace>` on any of them to read another group (another
  namespace needs `read-job` there, see [Other namespaces](#other-namespaces)).
  They are listed in [Application values](/docs/features/autoscaler#application-values).
  Cannot be combined with `query`.

- `source` `(string: "nomad-apm")` - The APM that runs `query`: `nomad-apm` or
  the name of an `apm` block of the server configuration. The operator can open a source
  to some namespaces only (`namespaces` of the
  [`apm` block](/docs/configuration/autoscaler#apm-block)).

- `query` `(string: "")` - The query sent to the APM. Required unless `metric`
  is set or the strategy is `fixed-value`.

- `query_window` `(string: "1m")` - The time range of the query, or `instant`
  for the latest value only.

- `query_window_offset` `(string: "0s")` - Shifts the query window into the past.

- `query_max_age` `(string: "5m")` - How old the newest point of the query may be. An
  older one is no value, and `on_error` decides. Must be at least 3 evaluation
  intervals. **Set it for a source that writes less often than every 5 minutes.** See
  [`check` options](/docs/features/autoscaler/reference/policy#check-options).

- `metric_scope` `(string: "instance")` - What the value is about. `instance` is a
  load per instance, which is laid on the count that was asked for; `group` is a
  value about the whole group, such as a latency, which is used as measured. **Only
  for a value the autoscaler does not know:** a query to another source, or
  `app.<name>`; the other built-in metrics refuse it. Which one fits which value and
  strategy is in [what a value is about](/docs/features/autoscaler#what-a-value-is-about).

- `group` `(string: "")` - Groups checks with correlated metrics.

- `on_error` `(string: <on_check_error>)` - Overrides `on_check_error` for this
  check.

- `schedule` <code>(block: nil)</code> - A time window of the check, like the
  policy level `schedule`.

- `strategy` `(string or block: <required>)` - A built-in strategy
  (`target-value`, `threshold`, `fixed-value`, `pass-through`, `backlog`) or the
  name of a `strategy` block of the server configuration. In the typed form, the
  `threshold` strategy also accepts `upper` and `lower` as short names of
  `upper_bound` and `lower_bound`.

### Other namespaces

**A check that reads another namespace, a `target` block that names the group
of another namespace and a custom object target in another namespace need
rights in that namespace when the job is submitted**: `read-job` for a
check, `read-job` and `scale-job` for a target block, `read-job` and the
`write` capability on the kind for an object. The server sets the target of a
group's policy to the job's own namespace, job and group. A job that arms
[`auto_revert`](/docs/job-specification/update#auto_revert) needs the same
rights for the version a revert would go to. The details, and the limits, are
in [other namespaces and the rights they need](/docs/features/autoscaler#other-namespaces-and-the-rights-they-need).

**A job that is dispatched or launched periodically writes no policy of its
own**: the `scaling` block of the parameterized or periodic job applies.

### Validation

The validation at submission checks, among others: `min <= max`, a known
strategy and source, the required parameters of the built-in strategies (for
example `target` for `target-value`), a known target, a source that is open to the
namespace, at least one check when the policy has a `target` block, at most 20 checks,
unique check names, the lower bounds of the intervals, valid
schedules, and that a `threshold` check does not ask for more than one data point
(`within_bounds_trigger`) from
[a source that gives one](/docs/features/autoscaler/reference/plugins/strategy/threshold#data-points),
that `metric_scope` is not set for a built-in metric whose scope is known, that
`query_max_age` is at least 3 evaluation intervals, and that neither of the two is
inside the `strategy` block.

[autoscaling_policy]: /docs/features/autoscaler/reference/policy/
[`count`]: /docs/job-specification/group#count 'Task Group specification'
[`resources`]: /docs/job-specification/task#resources 'Task specification'
