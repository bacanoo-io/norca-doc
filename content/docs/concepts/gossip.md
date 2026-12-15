---
title: "Gossip Protocol"
description: "Norca uses a gossip protocol to manage membership. All of this is provided through the use of the Serf library."
upstream:
  path: "website/content/docs/concepts/gossip.mdx"
---

Norca uses a [gossip protocol](https://en.wikipedia.org/wiki/Gossip_protocol)
to manage membership. This is provided through the use of the [Serf library](https://www.serf.io/).
The gossip protocol used by Serf is based on
["SWIM: Scalable Weakly-consistent Infection-style Process Group Membership Protocol"](https://www.cs.cornell.edu/projects/Quicksilver/public_pdfs/SWIM.pdf),
with a few minor adaptations. There are more details about [Serf's protocol here](https://www.serf.io/docs/concepts/gossip.html).

> [!WARNING]
> **Advanced Topic!** This page covers technical details of
> the internals of Norca. You do not need to know these details to effectively
> operate and use Norca. These details are documented here for those who wish
> to learn about them without having to go spelunking through the source code.

## Gossip in Norca

**Every region has a gossip pool of its own, which the servers of that region participate
in** (with Serf's WAN timing, so that the servers of a region may span datacenters). Every
region is its own cluster: a server refuses a gossip member of another region, so a join
across regions fails with an error that names both regions. The gossip protocol is used to
detect the servers of the region to perform automatic clustering via the
[consensus protocol](/docs/concepts/consensus/), and its failure detection lets Norca handle
a server that loses connectivity.

All of these features are provided by leveraging [Serf](https://www.serf.io/). It
is used as an embedded library to provide these features. From a user perspective,
this is not important, since the abstraction should be masked by Norca. It can be useful
however as a developer to understand how this library is leveraged.
