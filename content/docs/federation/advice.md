---
title: "Capacity and placement advice"
linkTitle: "Advice"
weight: 7
description: "What a federation advises and how: the capacity summary each region publishes, ranking the regions where a job fits with norca-federation place, the variant of a job for one region, and proposals of changed region files."
---

> [!IMPORTANT]
> **Planned.** The capacity summaries, `GET /v1/federation/capacity`, `place` and `propose` are not built
> yet; `norca-federation` has neither command today. The streams that will carry the summaries between the
> regions exist already ([streams and buckets](/docs/federation/architecture#streams-and-buckets)), and the
> `labels` and `weight` of the [`federation` block](/docs/federation/configuration) are checked and kept.
> This page describes the agreed design.

A federation **advises; it never decides**. It tells an operator how much each region has and uses, and in
which region a job fits. A person reads the advice and acts in the region of their choice.

## Capacity summaries

The leader of each region writes one message on `norca.federation.capacity.<region>` **every minute, and
when a value changes by more than 5 %**:

- `computed_at`, the time of the summary;
- per node pool: the ready nodes, the CPU, memory and disk allocatable and allocated, the drivers present,
  and the names of the datacenters its ready nodes are in;
- per quota specification: the limits and the use;
- the labels and the weight of the region, from its [`federation` block](/docs/federation/configuration).

**A summary holds sums, never a job, a deployment or an allocation.** It is computed from the region's own
state. The stream `FED_CAPACITY_<region>` keeps the last message, and every other region mirrors it, so
any region can answer for all of them.

## Placing a job

```shell
norca-federation place web.norca.hcl -label tier=gold
```

`place`:

1. reads the summaries of every region through `GET /v1/federation/capacity` of any one region, with a
   token whose `federation` rule is `read`;
2. **skips a summary older than 5 minutes** and shows that region as `stale`. A lost region keeps its last
   summary in the mirrors, so an old summary is never taken for a live one;
3. renders the job file (HCL2 with variables, as `norca job run` would);
4. ranks the regions where it fits: the resources the job asks for against the free capacity of the node
   pools it names, its drivers, and the quota of its namespace; filtered by `-label` and `-not-region`,
   ordered by weight;
5. prints the ranked list and **the reason each other region was left out**. It submits nothing.

### The variant for one region

`-write <region> -out <file>` writes the rendered job, adapted to one region, as a JSON job file:

```shell
norca-federation place web.norca.hcl -write us -out web.us.json
# review web.us.json, then with a token of us:
norca job run -json -region us web.us.json
```

- **What it changes:** `region`, and `datacenters` and `node_pool` from the region's summary: the node pool
  that ranked first, or the one the job names when that pool exists there. The count, the resources and
  everything else stay as written.
- **One region per call.** A region the ranking left out is refused, with its reason.
- **It writes a file and nothing else:** no submit, and no read of a job, a deployment or an allocation in
  any region.
- **A job from a stack is out of scope.** Its owner changes the stack's region file instead (the
  variables of `datacenters` and `node_pool`); `-write` prints that hint.

```mermaid
flowchart LR
    J["Job file"] --> P["norca-federation place"]
    C["GET /v1/federation/capacity<br/>(any region, read token)"] --> P
    P --> L["Ranked regions<br/>and reasons"]
    P -->|"-write us -out f.json"| F["Job variant for us"]
    F --> H["A person reviews"]
    H --> R["norca job run -json<br/>in us, with a token of us"]
```

## Proposals

```shell
norca-federation propose -out ./proposal
```

`propose` compares the summaries with the target of the federation: **each of N regions keeps room for
1/(N-1) of the largest other one**, so that the workloads of a lost region could be started in the others.
It writes changed region files next to the current package: quota limits, and the bounds of a
`NodeGroup`. A summary of what changed and why comes with them. A person reviews the files and
[publishes](/docs/federation/packages#publishing-a-version) them.

## When a region is lost

Nothing moves by itself: **a region can't tell a region that is down from a link that is cut**, and a
workload started on that guess may run twice. Volumes, Variables and secrets are regional, so an
application with state moves only when it replicates its own data. The patterns:

| Pattern | How | Needs |
| --- | --- | --- |
| **Standing presence** (recommended) | The application is a job in each region it serves, always running; the region that is left scales on its own load | Spare capacity or node scaling in each region (`propose` helps to size it) |
| **Cold standby** | The job is registered in the second region behind the [approval gate](/docs/job-specification/gate); an operator opens it with `norca deployment run <id>` | Nothing new |
| **A new region for the job** | The owner asks `place`, writes the job's variant for the chosen region with `-write` (or changes the stack's region file), reviews it and submits it there | `place` |
