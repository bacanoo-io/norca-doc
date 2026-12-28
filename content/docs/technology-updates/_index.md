---
title: Technology updates
description: Planned changes of the libraries Norca is built on, with the measurements that decide them.
weight: 21
---

Norca started from Nomad v1.6.5 and its dependencies. Some of these are replaced or updated where a
newer or different library serves Norca better. Each change is planned here first, with its scope, its
risks and the measurements that show whether it was worth it: a baseline is measured before the change
and compared with the same measurements after it.

| Document | Covers | Status |
| --- | --- | --- |
| [Storage update](/docs/technology-updates/storage-update) | Baseline performance test; MessagePack kept; the `bacanoo-io/raft` fork updated; Badger as the default store of the raft log and the client state, with profiles; BoltDB as an option | Done |
| [Raft protocol](/docs/technology-updates/raft) | The raft fork and its store, protocol 3 only, consistent reads, the Raft metrics of every server; the "v4" extension evaluated and not taken | Done |
| [Container storage (CSI)](/docs/technology-updates/csi) | The CSI specification completed in phases (volume usage and condition, capacity, live state, access modes); claims, mounts and plugins reviewed; raw_exec plugins; the SeaweedFS CSI driver and its modules | Done |
| [HTTP/2 on the HTTPS API](/docs/technology-updates/http2) | The HTTPS listener offers HTTP/2, so the requests of the web UI share one connection instead of waiting behind long polls; conditions and limits | Done |

> [!NOTE]
> A plan here describes intended work. Until its status says otherwise, Norca runs on the libraries
> listed under [licence and attribution](/docs/introduction/license) and in `THIRD_PARTY_NOTICES.md`.
