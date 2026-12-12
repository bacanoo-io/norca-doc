---
title: Documentation
linkTitle: Documentation
description: The Norca documentation.
---

Norca is an independent, open source workload scheduler and orchestrator. It is built on the MPL 2.0 source
code of HashiCorp Nomad v1.6.5 and extends it with its own features. Norca is not a product of HashiCorp or
IBM and is not affiliated with them.

> [!IMPORTANT]
> **Norca is not a drop-in replacement for Nomad.** It started from the Nomad v1.6.5 source. Its HTTP API
> grew out of the Nomad 1.6.5 API and many endpoints keep that shape, but it is Norca's own API, extended
> and changed; clients written for the Nomad API are not tested with Norca. The rest is Norca's own too:
> the `norca` binary and CLI, `NORCA_*` environment variables (also in workloads), the
> `.norca.hcl` job file suffix, the `.norca` domain of the built-in DNS and of the TLS and mTLS names, and
> the Norca features that change behaviour and configuration. See
> [compatibility](/docs/introduction/compatibility).

{{< cards >}}
  {{< card link="introduction" title="Introduction" icon="information-circle" subtitle="What Norca is, its relation to Nomad 1.6.5, compatibility, licence." >}}
  {{< card link="getting-started" title="Getting started" icon="play" subtitle="Build or install the binary, run a dev agent, follow the deployment examples." >}}
  {{< card link="features" title="Norca features" icon="sparkles" subtitle="Every feature Norca adds, with examples, configuration and diagrams." >}}
  {{< card link="concepts" title="Concepts" icon="light-bulb" subtitle="Architecture, scheduling, consensus, gossip, Norca concepts." >}}
  {{< card link="job-specification" title="Job specification" icon="document-text" subtitle="Every block of a job file, including the Norca blocks." >}}
  {{< card link="configuration" title="Agent configuration" icon="cog" subtitle="Server and client configuration, including the Norca blocks." >}}
  {{< card link="commands" title="Commands (CLI)" icon="terminal" subtitle="The `norca` command line." >}}
  {{< card link="api" title="HTTP API" icon="code" subtitle="The Norca HTTP API: the endpoints that grew out of Nomad 1.6.5 and the Norca endpoints." >}}
  {{< card link="deployer" title="Deployer" icon="cloud-upload" subtitle="Install and maintain clusters from a declarative plan: servers and clients over SSH, rolling restarts, TLS, ACLs, packages, Rigger stacks, secrets." >}}
  {{< card link="federation" title="Federation" icon="globe-alt" subtitle="Regions that share one platform configuration over the system bus: the leaf node tree, the origin, the boundaries, packages, the deployer and Rigger." >}}
  {{< card link="operations" title="Operations" icon="server" subtitle="Backups, seal and unseal, upgrades, monitoring." >}}
  {{< card link="design" title="Design" icon="pencil" subtitle="The design documents of the Norca features, with their status." >}}
{{< /cards >}}

## Conventions

- The binary and the CLI are called `norca`. A copy or symlink named `nomad` behaves identically
  ([compatibility alias](/docs/getting-started/install#the-nomad-compatibility-alias)).
- Some names inherited from the Nomad code base are unchanged: the `X-Nomad-Token` header and the
  `provider = "nomad"` service provider.
- Pages marked at the bottom as adapted from the Nomad v1.6.5 documentation keep that text's MPL 2.0
  licence; see [licence and attribution](/docs/introduction/license).
