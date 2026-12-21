---
title: "Command: operator rebalancer"
linkTitle: "rebalancer"
description: "The operator rebalancer command groups the tools for the rebalancer of the leader: its status and the manual move of a node."
---

The `operator rebalancer` command groups the subcommands for the
[rebalancer](/docs/features/rebalancer): the subsystem of the leader that
drains underused nodes of fragmented node pools, configured in the server's
[`rebalancer` block](/docs/configuration/rebalancer).

## Usage

Usage: `norca operator rebalancer <subcommand> [options]`

| Subcommand | Description |
| --- | --- |
| [`status`](/docs/commands/operator/rebalancer/status) | Display the status of the rebalancer |
| [`move`](/docs/commands/operator/rebalancer/move) | Move the work off a node by hand |
