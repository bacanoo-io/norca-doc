---
title: "Synchronized clocks"
linkTitle: "Clocks"
description: "Norca needs synchronized clocks on all servers and clients, and warns when one differs."
weight: 8
---

**The clocks of all servers and clients of a region have to be synchronized.** Run a time
service such as chrony or systemd-timesyncd on every machine, and let all of them use the
same time sources. This is your task: Norca corrects no clock, and it refuses nothing
because of one. It only tells you when a clock differs.

The regions of a [region link](/docs/networking/region-links) need synchronized clocks too,
as they check the certificates of each other. The warning compares the machines of one
region only.

## What goes wrong with a clock that is off

- **Certificates.** A certificate that the servers issue for a service or a DNS name is valid
  from one minute before it is issued. A machine whose clock is behind by more than that
  refuses it as long as it is new, and one whose clock is ahead takes a certificate for
  expired too early. Connections between the agents and between services can fail.
- **Tokens.** ACL tokens with an expiration time, workload identities and tokens of an
  identity provider begin or end too early or too late.
- **Rescheduling and timeouts.** When a failed allocation is replaced is counted from the time
  at which its client saw it fail. With a client clock that is ahead the replacement comes
  late, with one that is behind the delay is cut short. After a change of the leader, times
  that the leader before wrote are read with the clock of the new one, such as for
  [`max_client_disconnect`](/docs/job-specification/group#max_client_disconnect).
- **Periodic jobs** start by the clock of the leader. With another leader they can start at
  another time.
- **Logs, events and metrics** of several machines cannot be put into one order.

## The warning

The leader compares its clock with that of every client and every other server of the
region. It uses the heartbeats of the clients and its health check of the servers, so there
is no additional traffic.

**A clock counts as different when it is more than one second ahead or behind**, in two
measurements in a row. It agrees again when the difference is below half a second. The limit
cannot be changed: a time service keeps clocks within a few milliseconds.

Each measurement takes into account how long the answer took. When an answer is so slow that
the difference could come from that, the measurement does not count. A slow network or a
machine that was suspended gives no warning by itself. A machine whose clock is really wrong
after it was resumed gives one, until its time service has set the clock.

| Where | What you see |
| --- | --- |
| Node events | `Clock differs from that of the leader` when it begins, `Clock agrees with that of the leader again` when it is over, with the subsystem `Clock`. They are in [`norca node status <node>`](/docs/commands/node/status), on the page of the client in the web UI, and in the [event stream](/docs/api/events) (topic `Node`, type `NodeStreamEvent`). `norca node status -verbose <node>` also shows the difference and the name of the leader that measured it. |
| Log of the client | `the clock of this node differs from that of the leader`, and `the clock of this node agrees with that of the leader again` when it is over |
| Log of the leader | `the clocks of nodes differ from that of this server`, with the first ten nodes and the number of all; `the clock of a server differs from that of this server` |
| Servers | [`norca operator autopilot health`](/docs/commands/operator/autopilot/health), and the [health API](/docs/api/operator/autopilot#read-health) |
| Metrics | `norca.server.clock.*`, see the [metrics reference](/docs/operations/metrics-reference), and `norca.cluster.clock_*` in the [metrics store](/docs/configuration/metrics_store) |

**The warning of a client can take a few heartbeats.** In a region with thousands of clients a
heartbeat comes every few minutes, so it can take ten minutes and more. When many clients
differ, their events are written little by little, at most 50 in ten seconds; the metrics
count all of them at once. When a clock goes wrong again shortly after it agreed, the next
event is written ten minutes after the last one at the earliest.

## What to do

1. Look at the time service of the machine that is named, for example with `chronyc tracking`
   or `timedatectl`.
2. **When the log of the leader says `its own clock seems to be off`**, look at the leader
   first. Most clients differ from it in the same direction, so its clock is the likely
   cause, and no events are written for the clients. This needs at least five clients. In a
   smaller region, or when `norca operator autopilot health` shows a difference for all other
   servers, compare the leader by hand: every difference is measured against the clock of the
   leader.
3. Set the clock right. The warning ends by itself after the next heartbeats. No restart is
   needed.

A suggestion for an alert: `norca.server.clock.nodes_differing` or
`norca.server.clock.servers_differing` above 0 for ten minutes.
