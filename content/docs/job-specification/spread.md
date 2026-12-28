---
title: "spread Block"
linkTitle: "spread"
description: "The \"spread\" block is used to spread placements across a certain node attributes such as datacenter. Spread may be specified at the job or group levels for ultimate flexibility. More than one spread block may be specified with relative weights between each."
upstream:
  path: "website/content/docs/job-specification/spread.mdx"
---

**Placement:**

- `job -> spread`
- `job -> group -> spread`

> [!WARNING]
> **A `system` job may not have a `spread` block, and in a `sysbatch` job it has no effect:** the
> job runs on every suitable node all the same, and a warning says so. Use a constraint, a node
> pool or the datacenters to [choose the nodes](/docs/features/system-jobs#not-possible).

The `spread` block allows operators to increase the failure tolerance of their
applications by specifying a node attribute that allocations should be spread
over. This allows operators to spread allocations over attributes such as
datacenter, availability zone, or even rack in a physical datacenter. By
default, when using spread the scheduler will attempt to place allocations
equally among the available values of the given target.

```hcl
job "docs" {
  # Spread allocations over all datacenter
  spread {
    attribute = "${node.datacenter}"
  }

  group "example" {
    # Spread allocations over each rack based on desired percentage
      spread {
        attribute = "${meta.rack}"
        target "r1" {
          percent = 60
        }
        target "r2" {
          percent = 40
        }
      }
  }
}
```

Nodes are scored according to how closely they match the desired target percentage defined in the
spread block. **Without a `target`, a node whose value has fewer allocations than the others gets a
higher score, from `1` down to `-1`, and all values get `0` while they are even.** A value without
any allocation, for example a new datacenter, gets `1` when others have some.

Spread scores are combined with other scoring factors such as bin packing and affinities
([the final score](/docs/job-specification/affinity#example-placement-metadata)). A spread does not
decide alone, so the values can stay a little uneven when the nodes of one are fuller.

Values whose nodes are all down or not eligible do not count. **When several values can take nothing
because their nodes are full or excluded by a constraint, and have different numbers of allocations,
the others can become less even**, as all of them share the range of the score.

A job or task group can have more than one spread criteria, with weights to express relative preference.

**Spread criteria are treated as a soft preference by the Norca
scheduler. If no nodes match a given spread criteria, placement is
still successful.** To avoid scoring every node for every placement,
allocations may not be perfectly spread. Spread works best on
attributes with similar number of nodes: identically configured racks
or similarly configured datacenters.

A change of only the spread criteria of a group does not replace its
allocations: they are updated in place and stay on their nodes, and the
new criteria apply to the allocations placed after it.

Spread may be expressed on [attributes][interpolation] or [client metadata][client-meta].
Additionally, spread may be specified at the [job][job] and [group][group] levels for ultimate flexibility. **Job level spread criteria are inherited by all task groups in the job.** They count beside those of the group, each by its `weight`, also when both name the same attribute.

## `spread` Parameters

- `attribute` `(string: "")` - Specifies the name or reference of the attribute
  to use. This can be any of the [Norca interpolated
  values](/docs/runtime/interpolation#interpreted_node_vars).
  An `attribute` that starts with `${` must be one reference to a node field, an attribute, a
  metadata key or a device. A job with any other is refused.

- `target` <code>([target](#target-parameters): nil)</code> - Specifies one or more target
  percentages for each value of the `attribute` in the spread block. If this is omitted,
  Norca will spread allocations evenly across all values of the attribute.

- `weight` `(integer:50)` - Specifies a weight for the spread block, an integer from 1 to 100.
  When more than one spread block applies to a group, each counts by its part of the sum of their
  weights, with and without `target`. The weights are not compared with those of `affinity`
  blocks: all spread blocks together make one score, and all affinities another.

## `target` Parameters

- `value` `(string:"")` - Specifies a target value of the attribute from a `spread` block.

- `percent` `(integer:0)` - Specifies the percentage associated with the target value, from 0 to
  100. The sum of all targets can be at most 100. What is left is one common share for all other
  values: Norca does not balance these among each other. `0` gives the value the lowest score of
  the spread, whatever the `weight` of the block, so allocations go there only when the other
  nodes have no room or other scores, such as an affinity, prefer it.

## `spread` Examples

The following examples show different ways to use the `spread` block.

### Even Spread Across Data Center

This example shows a spread block across the node's `datacenter` attribute. If we have
two datacenters `us-east1` and `us-west1`, and a task group of `count = 10`,
Norca will attempt to place 5 allocations in each datacenter.

```hcl
spread {
  attribute = "${node.datacenter}"
  weight    = 100
}
```

### Spread With Target Percentages

This example shows a spread block that specifies one target percentage. If we
have three datacenters `us-east1`, `us-east2`, and `us-west1`, and a task group
of `count = 10`, Norca will attempt to place 5 of the allocations in `"us-east1"`,
and the other 5 in the other two datacenters together, in any proportion. To balance
those too, give each a `target`.

```hcl
spread {
  attribute = "${node.datacenter}"
  weight    = 100

  target "us-east1" {
    percent = 50
  }
}
```

This example shows a spread block that specifies target percentages for two
different datacenters. If we have two datacenters `us-east1` and `us-west1`,
and a task group of `count = 10`, Norca will attempt to place 6 allocations
in `us-east1` and 4 in `us-west1`.

```hcl
spread {
  attribute = "${node.datacenter}"
  weight    = 100

  target "us-east1" {
    percent = 60
  }

  target "us-west1" {
      percent = 40
  }
}
```

### Spread Across Multiple Attributes

This example shows spread blocks with multiple attributes. Consider a Norca cluster
where there are two datacenters `us-east1` and `us-west1`, and each datacenter has nodes
with `${meta.rack}` being `r1` or `r2`. With the following spread blocks used on a job with `count=12`, Norca
will attempt to place 6 allocations in each datacenter, and 6 on nodes of each rack name.
**Each attribute is balanced by itself**: Norca does not balance the racks inside each datacenter.
When `r1` of `us-east1` and `r1` of `us-west1` are different racks, give them different names.

```hcl
spread {
  attribute = "${node.datacenter}"
  weight    = 50
}
spread {
  attribute = "${meta.rack}"
  weight    = 50
}
```

[job]: /docs/job-specification/job/ 'Norca job Job Specification'
[group]: /docs/job-specification/group/ 'Norca group Job Specification'
[client-meta]: /docs/configuration/client#meta 'Norca meta Job Specification'
[task]: /docs/job-specification/task/ 'Norca task Job Specification'
[interpolation]: /docs/runtime/interpolation/ 'Norca interpolation'
[node-variables]: /docs/runtime/interpolation#node-variables- 'Norca interpolation-Node variables'
[constraint]: /docs/job-specification/constraint/ 'Norca Constraint job Specification'
