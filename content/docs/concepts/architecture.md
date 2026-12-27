---
title: "Architecture"
description: "Learn about the internal architecture of Norca."
upstream:
  path: "website/content/docs/concepts/architecture.mdx"
---

Norca is a complex system that has many different pieces. To help both users and developers of Norca
build a mental model of how it works, this page documents the system architecture.

Refer to the [glossary][] for more details on some of the terms discussed here.

> [!WARNING]
> **Advanced Topic!** This page covers technical details
> of Norca. You do not need to understand these details to
> effectively use Norca. The details are documented here for
> those who wish to learn about them without having to go
> spelunking through the source code.

## High-Level Overview

Looking at only a single region, at a high level Norca looks like this:

```mermaid
flowchart TB
  subgraph R["Region"]
    direction TB
    subgraph SV["Servers"]
      direction LR
      S1["Server (leader)"] <-->|"Raft"| S2["Server"]
      S2 <-->|"Raft"| S3["Server"]
      S1 <-->|"Raft"| S3
    end
    subgraph DC1["Datacenter dc1"]
      C1["Client"]
      C2["Client"]
    end
    subgraph DC2["Datacenter dc2"]
      C3["Client"]
      C4["Client"]
    end
    C1 & C2 & C3 & C4 -->|"RPC"| SV
  end
```

Within each region, we have both clients and servers. Servers are responsible for
accepting jobs from users, managing clients, and [computing task placements](/docs/concepts/scheduling/scheduling/).
Each region may have clients from multiple datacenters, allowing a small number of servers
to handle very large clusters.

**The clocks of all servers and clients have to be synchronized**, for example with chrony. See
[Synchronized clocks](/docs/operations/clocks).

> [!NOTE]
> A Norca `datacenter` is not the same as a Consul datacenter. A Norca datacenter
> groups clients that are located together, under the servers of one region; a
> Consul datacenter has its own servers, so it corresponds more closely to a
> Norca region.

### Multiple regions

In some cases, for either availability or scalability, you may need to run multiple
regions. **Every region is its own cluster**, operated through an address of that region.
At a high level, this setup looks like this:

```mermaid
flowchart LR
  subgraph R1["Region us-east"]
    S1["Servers"] --- C1["Clients"]
  end
  subgraph R2["Region eu-west"]
    S2["Servers"] --- C2["Clients"]
  end
  subgraph R3["Region ap-south"]
    S3["Servers"] --- C3["Clients"]
  end
  U["CLI, UI, API clients"] -->|"address of us-east"| S1
  U -->|"address of eu-west"| S2
  U -->|"address of ap-south"| S3
```

Regions are fully independent from each other, and do not share jobs, clients,
state, tokens or certificate authorities. The servers of a region gossip only
with each other: a server refuses a gossip member of another region, so a join
across regions fails with an error that names both regions. **Data is _not_
replicated between regions, and requests are not forwarded:** a request that
names another region (`-region`, `?region=`) is refused with `400` and
`region <b> is not served here: every region is its own cluster; send the request
to an address of region <b>`.

### Servers and consensus

The servers in each region are all part of a single consensus group. This means
that they work together to elect a single leader which has extra duties. The leader
is responsible for processing all queries and transactions. Norca is optimistically
concurrent, meaning all servers participate in making scheduling decisions in parallel.
The leader provides the additional coordination necessary to do this safely and
to ensure clients are not oversubscribed.

**Each region is expected to have either three or five servers.** This strikes a balance
between availability in the case of failure and performance, as consensus gets
progressively slower as more servers are added. However, **there is no limit to the number
of clients per region.**

The three or five servers are the voters. A region can hold more servers that
do not vote: [observers](/docs/features/server-roles) for reads, scheduling and
backups, and standbys that take the place of a failed voter. They do not
enlarge the quorum.

### Clients

Clients are configured to communicate with their regional servers and communicate
using remote procedure calls (RPC) to register themselves, send heartbeats for liveness,
wait for new allocations, and update the status of allocations. A client registers
with the servers to provide the resources available, attributes, and installed drivers.
Servers use this information for scheduling decisions and create allocations to assign
work to clients.

**The RPCs of a client stay in its region**: registration, heartbeats, allocation pulls and
updates, node events, and the tokens, volume claims and certificates of its allocations. A server
refuses such a request when it names another region than the server's own, so a client must use the
servers of its own [`region`](/docs/configuration#region). With RPC TLS and
[`verify_server_hostname`](/docs/configuration/tls#verify_server_hostname), the connection must also
carry a client or server certificate of the server's region.

### Jobs and scheduling

Users make use of the Norca CLI or API to submit jobs to the servers. A job represents
a desired state and provides the set of tasks that should be run. The servers are
responsible for scheduling the tasks, which is done by finding an optimal placement for
each task such that resource utilization is maximized while satisfying all constraints
specified by the job. **Resource utilization is maximized by bin packing**, in which
the scheduling tries to make use of all the resources of a machine without
exhausting any dimension. Job constraints can be used to ensure an application is
running in an appropriate environment. Constraints can be technical requirements based
on hardware features such as architecture and availability of GPUs, or software features
like operating system and kernel version, or they can be business constraints like
ensuring PCI compliant workloads run on appropriate servers.

## Getting in Depth

This has been a brief high-level overview of the architecture of Norca. There
are more details available for each of the sub-systems. The [consensus protocol](/docs/concepts/consensus/),
[gossip protocol](/docs/concepts/gossip/), and [scheduler design](/docs/concepts/scheduling/scheduling/)
are all documented in more detail.

For other details, either consult the code, open an issue on
GitHub, or ask a question in the community forum.

[glossary]: /docs/glossary/
