---
title: "Autoscaler telemetry"
linkTitle: "Telemetry"
weight: 40
description: "The runtime metrics of the built-in autoscaler and of dynamic admission control."
upstream:
  path: "website/content/tools/autoscaling/telemetry.mdx"
---

The built-in autoscaler runs inside the server, so its metrics are part of the
server's telemetry: they are configured with the agent's
[`telemetry` block](/docs/configuration/telemetry), are available from the
[`/v1/metrics`](/docs/api/metrics) endpoint, and are dumped to `stderr` when
the agent receives `USR1` (on Windows `BREAK`) like every other agent metric.
**There is no separate autoscaler process and no separate telemetry
configuration.**

The metrics are emitted by the leader, which runs the autoscaler. With the
default telemetry settings their names start with `norca.autoscaler.`.

## Policy metrics

| Metric | Description | Unit | Type |
| --- | --- | --- | --- |
| `norca.autoscaler.policies` | The number of `builtin` policies being evaluated | Number of policies | Gauge |
| `norca.autoscaler.policy.invalid` | Policies that could not be loaded for evaluation | Number of policies | Counter |
| `norca.autoscaler.queue` | Policies waiting for a free evaluation worker | Number of policies | Gauge |
| `norca.autoscaler.evaluate` | Time taken to evaluate one policy | Milliseconds | Timer |
| `norca.autoscaler.evaluate.skipped` | Evaluations skipped because of a cooldown or a suspension | Number of evaluations | Counter |
| `norca.autoscaler.evaluate.deployment` | Evaluations skipped because of an active deployment | Number of evaluations | Counter |

## Plugin metrics

| Metric | Description | Unit | Type | Labels |
| --- | --- | --- | --- | --- |
| `norca.autoscaler.apm.query` | Time taken by an APM query | Milliseconds | Timer | `plugin_name` (the check source) |
| `norca.autoscaler.strategy.run` | Time taken by a strategy | Milliseconds | Timer | `plugin_name` (the strategy) |
| `norca.autoscaler.plugin.exited` | External plugin processes that exited unexpectedly | Number of exits | Counter | `plugin_name` |
| `norca.autoscaler.plugin.hung` | External plugin processes stopped after three calls in a row ran out of the call timeout | Number of stops | Counter | `plugin_name` |

## Scaling action metrics

| Metric | Description | Unit | Type |
| --- | --- | --- | --- |
| `norca.autoscaler.scale.invoke` | Time taken by a scaling action | Milliseconds | Timer |
| `norca.autoscaler.scale.success` | Successful scaling actions | Number of actions | Counter |
| `norca.autoscaler.scale.error` | Failed scaling actions | Number of actions | Counter |
| `norca.autoscaler.scale.noop` | Actions skipped because the job had an active deployment | Number of actions | Counter |
| `norca.autoscaler.scale.rate_limited` | Actions dropped by the cluster-wide rate limit | Number of actions | Counter |
| `norca.autoscaler.scale.quota_capped` | Scale ups capped by the namespace quota | Number of actions | Counter |
| `norca.autoscaler.oscillation.suspended` | Task groups suspended by the oscillation protection | Number of suspensions | Counter |

## Usage collector metrics

| Metric | Description | Unit | Type |
| --- | --- | --- | --- |
| `norca.autoscaler.usage.groups` | Task groups with usage data on the leader | Number of task groups | Gauge |
| `norca.autoscaler.usage.dropped` | Usage reports dropped because the collector holds its maximum of 100,000 task groups | Number of reports | Counter |
| `norca.autoscaler.usage.dropped_reported_names` | Reported values dropped because the group already holds 16 reported names | Number of values | Counter |

## Admission control metrics

[Dynamic admission control](/docs/features/admission-control) also runs on the
leader and emits:

| Metric | Description | Unit | Type | Labels |
| --- | --- | --- | --- | --- |
| `norca.server.admission.denied` | Jobs and Variables writes rejected | Number of rejections | Counter | `controller` (`policy` or `webhook`), `name` |
| `norca.server.admission.webhook.calls` | Calls of an admission webhook | Number of calls | Counter | `webhook` |
| `norca.server.admission.webhook.errors` | Failed calls of an admission webhook | Number of calls | Counter | `webhook` |
| `norca.server.admission.webhook.latency` | Time taken by an admission webhook call | Milliseconds | Timer | `webhook` |
