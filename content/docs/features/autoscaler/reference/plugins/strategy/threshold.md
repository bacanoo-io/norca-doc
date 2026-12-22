---
title: "Threshold Strategy Plugin"
linkTitle: "Threshold"
description: "The \"threshold\" strategy plugin uses metric value tiers to define scaling actions."
upstream:
  path: "website/content/tools/autoscaling/plugins/strategy/threshold.mdx"
---

The `threshold` strategy defines a range of metric values with a lower and an
upper bound, and an action to take when the current metric value is considered
to be within bounds.

Multiple tiers can be defined by declaring more than one `check` in the
same scaling policy. If there is any overlap between the bounds, the safest
`check` will be used.

> [!WARNING]
> When using the `threshold` strategy with multiple checks make sure
>   they all have the same [`group`][policy_group] value, otherwise your target
>   may not be able to scale down.

## Server Configuration Options

The `threshold` strategy is built into Norca and always available under its own
name; it needs no `strategy` block in the server's
[`autoscaler` block](/docs/configuration/autoscaler).

## Policy Configuration Options

```hcl
policy {
  # ...
  check "high-memory-usage" {
    # ...
    group = "memory-usage"

    strategy "threshold" {
      upper_bound = 100
      lower_bound = 70
      delta       = 1
    }
  }

  check "low-memory-usage" {
    # ...
    group = "memory-usage"

    # Typed form; upper and lower are short names of upper_bound and
    # lower_bound.
    strategy = "threshold"
    upper    = 30
    lower    = 0
    delta    = -1
  }
  # ...
}
```

- `lower_bound` `(float: <optional>)` - The minimum value a metric must have
  to be considered within bounds. In the typed form `lower` may be used instead.

- `upper_bound` `(float: <optional>)` - The maximum value a metric must have
  to be considered within bounds. In the typed form `upper` may be used instead.

- `delta` `(int: <optional>)` - Specifies the relative amount to add (positive
  value) or remove (negative value) from the current target count. Conflicts
  with `percentage` and `value`.

- `percentage` `(float: <optional>)` - Specifies a percentage value by which
  the current count should be increased (positive value) or decreased (negative
  value). A finite number. Conflicts with `delta` and `value`.

- `value` `(int: <optional>)` - Specifies an absolute value that should be set
  as the new target count. Conflicts with `delta` and `percentage`.

- `within_bounds_trigger` `(int: 5, or 1)` - The number of data points in the
  query result time series that must be within the bound values to trigger the
  action. At least `1`. The default is `1` on a source that gives one data point,
  and a higher value is refused there; see [data points](#data-points).

At least one of `lower_bound` or `upper_bound` must be defined. If
`lower_bound` is not defined, any value below `upper_bound` is considered
within bounds. Similarly, if `upper_bound` is not defined, any value above
`lower_bound` will be considered within bounds. When both are set,
`lower_bound` must be below `upper_bound`; neither may be `NaN`.

**One, and only one, of `delta`, `percentage`, or `value` must be defined.** These
rules are validated when the job is submitted.

## Data points

How many data points a check gets depends on its source:

| Source | Data points | `within_bounds_trigger` left out |
| --- | --- | --- |
| The built-in metrics: `metric` with any name (`norca.*`, `group.*`, `app.*`, `reported.*`), and every query of [`nomad-apm`](/docs/features/autoscaler/reference/plugins/apm/nomad) | one, over the whole query window | 1 |
| The capacity of the cluster, `source = "norca"` | one, over the whole query window | 1 |
| Any source with `query_window = "instant"` | one, the latest | 1 |
| A range query of [Prometheus](/docs/features/autoscaler/reference/plugins/apm/prometheus) | a series, one point for each second of the window | 5 |
| An [external plugin](/docs/features/autoscaler/reference/plugins) | what the plugin returns | 5 |

So a check on a built-in metric acts as soon as its value is within the bounds:

```hcl
check "high-cpu" {
  metric   = "norca.cpu"
  strategy = "threshold"
  lower    = 80
  delta    = 1
}
```

**Where a source gives one data point, a value above 1 could never be met. It is
refused when the job is submitted**, with the key and the source in the error. A
policy that is stored with such a value all the same, or a
[node group](/docs/features/node-scaling/nodegroup) that has one, is evaluated, but
the check fails each time and
[`on_check_error`](/docs/features/autoscaler/reference/policy) decides what
happens: by default the check is left out and the count is not lowered. The status
of the policy names the key and the source, and a `ScalingCheckNoData` event tells
it once.

## Latencies and queues

The bounds are compared with the value laid on the count that was asked for. **For a
latency, the length of a queue or another value about the whole group, set
`metric_scope = "group"`**, so that they are compared with the value as measured:

```hcl
check "latency" {
  source       = "prometheus"
  query        = "histogram_quantile(0.95, sum(rate(http_request_seconds_bucket{job=\"api\"}[1m])) by (le)) >= 0 or vector(0)"
  metric_scope = "group"
  strategy     = "threshold"
  lower        = 0.3
  delta        = 1
}
```

Such a check raises the count again after each cooldown until enough instances run,
up to `max`; see
[what a value is about](/docs/features/autoscaler#what-a-value-is-about).

- **`>= 0 or vector(0)`** gives 0 for a service without traffic, whose quantile is
  `NaN`. Without it the check has no value then, and the count is not lowered. Use it
  only where an empty result really means idle; see
  [no data](/docs/features/autoscaler#no-data-and-the-count-held).
- **Give the check the same `group` as the check that lowers the count.** Outside its
  bounds it votes for no change, and outside a group that vote wins over a lower
  count.

[policy_group]: /docs/features/autoscaler/reference/policy#check-options
