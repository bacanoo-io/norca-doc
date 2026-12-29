---
title: "Deployer"
linkTitle: "Deployer"
description: "norca-deployer installs and maintains Norca clusters on your own machines from a declarative plan: servers and clients over SSH, rolling restarts, TLS and ACLs, firewall, packages, secrets and Rigger stacks."
weight: 65
---

## What and why

A Norca cluster on bare metal or virtual machines needs the same steps on every
node: the binary and the CNI plugins, the agent configuration, TLS
certificates, gossip encryption, the ACL bootstrap, systemd units, firewall
rules, and afterwards careful rolling upgrades. `norca-deployer` does all of it
from one declarative plan (YAML or HCL), so a cluster can be created,
extended, upgraded and shrunk by editing the plan and running it again.

It is a separate single binary that runs on the operator's machine (Linux,
macOS or Windows) and reaches the nodes over SSH; **nothing has to be
preinstalled on them, and they need no internet access.**

## How it works

```shell
norca-deployer init   -c cluster-deploy.yaml   # a sample plan
norca-deployer plan   -c cluster-deploy.yaml   # read the nodes and show what an apply will change
norca-deployer apply  -c cluster-deploy.yaml   # install or update, safe to run again
norca-deployer status -c cluster-deploy.yaml   # how the cluster is
```

**`apply` compares every node with the plan and changes only what differs.**

- Changed servers restart one at a time, and the deployer waits until each is
  healthy, has a leader and sees all Raft peers;
- clients restart in batches.

After the cluster is up it writes the bootstrap secrets and ACL policies, and
applies the Rigger stack of the plan.

## What it covers

| Area | |
| --- | --- |
| Nodes | Servers and clients on Linux and Windows, a datacenter per node, several regions, each its own cluster (one plan per region) |
| Security | Internal CA with mTLS certificates, optional SPIFFE IDs, gossip encryption, ACL bootstrap, encrypted secrets in the plan |
| Artifacts | Norca and CNI downloaded once and checksum-verified on the operator's machine, or local files; copied to the nodes |
| Host setup | APT repositories and `.deb` packages, scripts in install phases, sysctl, kernel modules, log rotation |
| VM hosts | The `libvirt` block: libvirt, QEMU/KVM and RBD drivers for the coming built-in VM driver, live migration over TLS with a CA per region |
| Network | Agents listen on the cluster address only; firewall rules (ufw, firewalld, iptables) for the API, cluster and allocation ports |
| Scheduling labels | Node meta and class, node pools, host networks, reserved resources, drain on shutdown |
| Checks | `plan` shows the changes on the nodes and in the cluster before an `apply`, `status` shows the health of the cluster and the ends of the certificates, and the GitOps daemon can compare the nodes with the plan on a schedule |
| Lifecycle | Adding nodes, decommissioning (drain, Raft removal, uninstall), a record of the installed nodes |
| After the bootstrap | Secrets and Variables (also generated passwords and NATS NKeys), ACL policies bound to jobs, a stack of Rigger modules |
| GitOps | Rigger stacks applied from Forgejo, Gitea, GitHub and GitLab repositories, read into memory: on demand, on `apply` and on webhooks; a binding that applies needs signed commits or tags |
| Platform workbook | The objects of a running platform (namespaces, policies, jobs, Variables, secrets, objects) kept in a directory of files and applied as Rigger stacks, by hand or continuously from Git with `workbook watch` |

## Learn more

The [Deployer](/docs/deployer) chapter is the full documentation:
[getting started](/docs/deployer/getting-started),
[how apply works](/docs/deployer/how-apply-works),
the [configuration reference](/docs/deployer/configuration), [GitOps](/docs/gitops) and complete
[example plans](/docs/deployer/examples/), among them
[one region over several datacenters](/docs/deployer/multi-datacenter)
and [multi-region](/docs/deployer/multi-region).
