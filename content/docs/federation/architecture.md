---
title: "How federation works"
linkTitle: "How it works"
weight: 1
description: "The transport of a federation: a leaf node tree of the system bus with the origin as hub, the accounts FEDERATION and FEDLINK, the JetStream domain of each region, the streams and buckets, durable sourcing between regions, how the leaders keep sources and mirrors, how a lost message is healed, and retention."
---

A federation runs on the [system bus](/docs/features/system-bus), the NATS server with JetStream that is
embedded in the servers of every region. The regions are joined by **NATS leaf node links** in a **tree
with the origin region as its hub**. Only the federation's own accounts are linked: the account `NORCA`,
which holds the events, the telemetry and the KV of a region, has no link to another region.

## The leaf node tree

```mermaid
flowchart TB
    subgraph EU["Region eu: origin, the hub (domain fed-eu)"]
        direction TB
        EUF["Account FEDERATION<br/>OBJ_fed-packages: source<br/>KV_fed-config: source<br/>FED_CAPACITY_eu, FED_REGISTRY_eu: sources<br/>FED_CAPACITY_us/_ap, FED_REGISTRY_us/_ap: mirrors"]
        EUL["Account FEDLINK<br/>(no JetStream)"]
        EUN["Account NORCA<br/>(regional only)"]
    end
    subgraph US["Region us: spoke (domain fed-us)"]
        direction TB
        USF["Account FEDERATION<br/>fed-packages, fed-config: mirrors<br/>FED_CAPACITY_us, FED_REGISTRY_us: sources<br/>_eu, _ap: mirrors"]
        USL["Account FEDLINK"]
        USN["Account NORCA"]
    end
    subgraph AP["Region ap: spoke (domain fed-ap)"]
        direction TB
        APF["Account FEDERATION<br/>fed-packages, fed-config: mirrors<br/>FED_CAPACITY_ap, FED_REGISTRY_ap: sources<br/>_eu, _us: mirrors"]
        APL["Account FEDLINK"]
        APN["Account NORCA"]
    end
    USL -->|"leaf link: every server of us dials eu"| EUL
    APL -->|"leaf link: every server of ap dials eu"| EUL
```

- **A tree, not a mesh.** NATS closes a loop of leaf links within one account, so the links must form a
  tree. Every other region (a **spoke**) dials the origin; the origin dials nobody. A spoke mirrors
  another spoke's streams **through the hub**: the JetStream API of a domain is reachable over several
  hops.
- **Leaf links, not gateways.** Gateways join clusters into one supercluster with one JetStream meta group
  and carry every account. Leaf links keep the JetStream of each region separate and are bound to one
  account on both ends.
- **Every server of a spoke dials**, not only the Raft leader: a mirror whose stream leader sits on any
  server of the region reaches the origin through that server's own link.
- **The addresses of the origin** come from Serf: each server of the origin announces its leaf port in the
  Serf tag `bus_leaf`, and a spoke's remote holds the address of every origin server that is alive or
  failed (one that left is dropped). A server added to the origin needs no change in the spokes. The
  static list `origin_servers` of the [configuration](/docs/federation/configuration) overrides Serf.
- **Certificates both ways.** The origin takes a link only with a certificate that names
  `server.<r>.norca` for exactly one region `r` of the list, other than its own. The spoke takes the hub
  only when its certificate names `server.<origin>.norca`.

## Accounts and domains

| Name | What |
| --- | --- |
| Account `NORCA` | The region's own bus: events, telemetry, KV, change data capture. **Never linked to another region** |
| Account `FEDERATION` | The streams and buckets of the federation. Only the server's own connection enters it; no token can connect to it |
| Account `FEDLINK` | The link account. Both ends of every leaf link bind to it. It has no JetStream and holds no stream: `FEDERATION` exports to it only the JetStream API calls the mirrors need |
| Domain `fed-<region>` | The JetStream domain of each region, set whenever the bus runs, with or without the `federation` block, so adding the block later does not change it |

`FEDERATION` and `FEDLINK` are declared on every server. Without the `federation` block, `FEDERATION` has a
storage limit of 0 and holds nothing.

**Why a separate link account.** NATS checks the subject of a message that comes over a leaf link, never
its reply subject. If the links were bound to `FEDERATION` itself, a region could make another region's
JetStream answer into a subject of its choice, past the link's deny list. `FEDLINK` holds no stream, and
NATS answers a service import on a reply subject of the importing account that the caller can't choose,
so a reply subject can't cause a write.

## Streams and buckets

| Name | What | Source | Elsewhere |
| --- | --- | --- | --- |
| Object store `fed-packages` (stream `OBJ_fed-packages`) | The envelopes of the [configuration packages](/docs/federation/packages), one object per version, named `<epoch>.<version>-<digest>` | Origin | Mirror |
| KV bucket `fed-config` (stream `KV_fed-config`) | The key `current`: the pointer `{epoch, version, digest, object}`; the keys `history.<epoch>.<version>`, each created once: signer, message, time; the key `lineage`, the [lineage](/docs/federation/origin#the-lineage-of-the-configuration) of the configuration | Origin | Mirror |
| Stream `FED_CAPACITY_<region>` | `norca.federation.capacity.<region>`: the [capacity summary](/docs/federation/advice#capacity-summaries) of the region, one message kept | The region itself | Mirror in every other region |
| Stream `FED_REGISTRY_<region>` | `norca.federation.registry.<region>`: registry change notices, one message per subject kept | The region itself | Mirror in every other region |

- **File storage**, with the replicas of the bus: 1 in a single-server region, otherwise the number of
  servers up to 3.
- **`KV_fed-config`** keeps one message per key, denies deletes and detects duplicates within 2 minutes. It
  records the epoch of the origin in its metadata (`norca.federation.epoch`), and the lineage it was made
  with (`norca.federation.lineage`).
- **The capacity source of a region whose `fed-config` is a source** records its epoch, the version of
  its pointer while it holds the object of that version, and the epoch that version was published in
  (`norca.federation.epoch`, `norca.federation.version`, `norca.federation.version_epoch`), for the
  [move of the origin](/docs/federation/origin#the-old-origin-and-the-spokes-wait-for-the-new-one). **The
  capacity source of every region** records the lineage of the `fed-config` it holds, source or mirror
  (`norca.federation.lineage`). A spoke whose copy does not follow the origin it names records the pair
  of that copy and the region it follows (`norca.federation.copy_epoch`, `norca.federation.copy_version`,
  `norca.federation.copy_of`).
- **The capacity and registry sources** carry a generation (`norca.federation.generation`). A mirroring
  region that sees a new generation recreates its mirror, so a source that was made again is followed
  from its start.
- **The pointer** is ordered by `(epoch, version)`; the digest and the object never decide. A pointer is
  valid only with an epoch and a version of at least 1, a digest `sha256:` with 64 lowercase hex digits, and
  an object name whose version and digest equal the pointer's and whose epoch is not above it.
- **Every reader takes only what validates.** A message that does not decode or validate is ignored, and
  the last valid value is kept.

> [!NOTE]
> **The packages, the pointer and the history are written** by
> [`norca-federation publish`](/docs/federation/packages#publishing-a-version), through the publish
> endpoint of the origin's leader, and every region reads them from its own copy and
> [applies](/docs/federation/applying) them. The capacity and
> registry messages come with the [advice](/docs/federation/advice) and the registry notices, which are
> planned: their streams exist, are linked, mirrored and kept healthy, and nothing writes into them yet.

## Durable sourcing

A mirror does not create a consumer in the source region. **The source region keeps one durable push
consumer per mirroring region**, and the mirror names it:

```mermaid
sequenceDiagram
    autonumber
    participant US as Leader of us (spoke)
    participant L as Leaf links via FEDLINK
    participant EU as Leader of eu (origin)
    EU->>EU: create durable FEDM_eu_us on OBJ_fed-packages, KV_fed-config, FED_CAPACITY_eu, FED_REGISTRY_eu
    US->>L: STREAM.INFO FED_CAPACITY_eu (is eu there?)
    L->>EU: service import of FEDLINK
    EU-->>US: answer on a reply subject of the import
    US->>L: CONSUMER.RESET of its own durable FEDM_eu_us to sequence 1
    US->>US: create the mirror, naming the durable FEDM_eu_us
    EU-->>US: deliveries on _NORCA_FEDD.eu.us.#lt;stream#gt;, with flow control
    Note over US,EU: a mirror never creates, lists or deletes a consumer in another region
```

- **Names.** The durable of the pair source `s`, destination `d` is `FEDM_<s>_<d>`; it delivers to
  `_NORCA_FEDD.<s>.<d>.<stream>` with flow control and a heartbeat every second.
- **Lifecycle.** The source creates the durables from its region list and **deletes one only when its
  region leaves the list**. A Serf change, an outage or an error never deletes one. When the server
  refuses an update of a durable, the durable is deleted and made again.
- **What a link carries:** stream info of the federation streams, the reset of the region's own durable,
  the deliveries and flow-control answers of its own pairs, and the answers of the service imports.
  **A link never carries a consumer create, delete or list.** `$O.>`, `$KV.>` and `norca.federation.>` are
  denied on every link, both ways.
- **Region names** are restricted to letters, digits, dashes and underscores, and two pairs of regions must
  not join to the same `<s>_<d>` text (for example `a_b` to `c` and `a` to `b_c`): the agent refuses such a
  list.

## What each leader keeps

The **Raft leader of every region** reconciles the streams from its `federation` block every 30 seconds and
at once after a change:

| In the origin | In a spoke | In every region |
| --- | --- | --- |
| `OBJ_fed-packages` and `KV_fed-config` as sources; a mirror of them is promoted first ([the origin](/docs/federation/origin#moving-the-origin)) | `OBJ_fed-packages` and `KV_fed-config` as mirrors of the origin | Its own `FED_CAPACITY_<region>` and `FED_REGISTRY_<region>` as sources; the durables `FEDM_<own>_<other>` on every stream it is the source of; mirrors of the capacity and registry streams of every other region of the list |

```mermaid
flowchart TD
    T["Every 30 s, or a change of the block"] --> Lead{"Raft leader?"}
    Lead -- no --> X["nothing"]
    Lead -- yes --> O{"Own region is the origin?"}
    O -- yes --> OS["Keep fed-packages and fed-config as sources<br/>(promote a mirror, raise the epoch)"]
    O -- no --> OM{"Gate: does FED_CAPACITY_origin answer?"}
    OM -- no --> W["wait for the next pass"]
    OM -- yes --> RS["Reset the own durable FEDM_origin_own,<br/>then keep the mirrors of the origin"]
    OS --> Own["Keep the own capacity and registry sources<br/>and the durables for every other region"]
    RS --> Own
    Own --> Oth["Mirror the capacity and registry streams<br/>of every other listed region"]
    Oth --> H["Health: errors, stalls, lost messages"]
```

- **A mirror is created only when its source answers.** Before it is created, the region resets its
  durable to sequence 1. A mirror that follows another source or durable is replaced only once the new
  durable can be reset; the old mirror stays until then.
- **A mirror that reports an error** has its durable reset to its last sequence plus one, once per pass.
- **A region that leaves the list:** its mirrors and its durables are deleted. **A region that is only down**
  keeps everything.

## Lost messages heal

A mirror drops what is not above the last sequence it holds, so a message lost on the way would never
come again. The leader therefore compares a caught-up mirror with its source: when the mirror lacks
subjects its source holds (of those the pruning keeps) on **two passes in a row**, it is deleted and
**rebuilt from the first sequence**. A mirror is rebuilt at most once in 10 minutes, and the check is
skipped for a source with more than 10,000 subjects. See [operations](/docs/federation/operations#health-checks).

**A rebuild holds only what the source holds.** The origin prunes by its own pins, so it may have removed
the object a region still keeps because it applied it last. Before it rebuilds the mirror of the
packages, the leader therefore looks at what the rebuild would drop:

- **the mirror holds a kept object its source holds no more** (the object the region last applied, or the
  object of `current`), and the loss is in another version than the current one: the mirror is **kept as
  it is**, with a warning that names the objects. The loss heals once the region has applied a version
  whose object the source holds;
- **the mirror lacks messages of the current version:** the region can apply that version only from a
  rebuilt mirror, so the mirror **is rebuilt**, and a warning names the objects the rebuild drops. The
  heal of drift can't apply a dropped object again; the next apply moves the pin.

> [!NOTE]
> **Known limit: a region more than 10 versions behind.** The origin does not know which object a region
> last applied, and removes it once ten newer versions exist. The mirror of such a region still holds it,
> but a mirror that is made again (after a move of the origin, after a rebuild for the current version, or
> in a region that comes back without its store) holds only what the source holds: until the region
> applies a newer version, a drift of its configuration can't be healed from the package.

## Retention and storage

NATS has no limit of "the last N objects", and deletes are not carried to a mirror. So the **leader of
every region prunes its own copy**, source or mirror, every minute:

- it keeps the **10 newest** objects of `fed-packages` and the 10 newest `history.*` keys, ordered by
  `(epoch, version)`;
- it **always keeps** the object that `current` names, and **the object the region last applied**: the
  package object of the newest successful apply of the stack `federation` in `norca-system` that names
  one, because healing a drift applies it again. The retention of Rigger operations keeps that apply at
  any age;
- it never removes a name or key it can't parse, nor a history entry that is not valid, and prunes nothing
  while `current` holds no valid pointer.

The capacity and registry streams keep one message per subject.

**Storage.** The account `FEDERATION` has its own JetStream limit, `bus.federation_max_bytes` (default
1 GiB), which the [storage plan of the bus](/docs/configuration/bus) counts only when the `federation`
block is set. NATS counts it once per replica, so a region with 3 replicas holds about a third of it as
data. In a clustered region NATS does not hold mirrors to the limit: the leader warns when the account
stores more than it.
