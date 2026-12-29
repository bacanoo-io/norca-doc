---
title: "Norca Deployer"
linkTitle: "Deployer"
description: "Install and maintain Norca clusters from a declarative plan: servers and clients over SSH, rolling restarts, TLS and ACLs, packages, Rigger stacks and secrets."
weight: 9
origin: "norca-deployer/README.md"
---

A single-binary installer and lifecycle tool for [Norca](https://github.com/bacanoo-io/norca) clusters. It reads a declarative deployment plan (YAML or HCL), connects to the nodes over SSH (or runs locally) and installs, configures and upgrades the Norca agents idempotently. Nothing has to be preinstalled on the nodes.

## Features

- **Servers and clients** on Linux (Debian, Ubuntu, RHEL and its rebuilds, Alpine) and Windows nodes, per-node datacenter, several regions, each its own cluster. The deployer finds out each node's family, package manager and init system (systemd, OpenRC) before it changes anything.
- **Rolling restarts:** only changed nodes restart. Servers restart one at a time, only while all other servers are healthy, and the deployer waits until each one is healthy, has a leader and sees all Raft peers. Clients restart in batches. A new cluster starts all servers at once.
- **Security:** an internal CA with mTLS certificates (`server.<region>.norca`, `client.<region>.norca`), gossip encryption (`AUTO_GENERATE`), ACL bootstrap with the management token stored locally, encrypted with AES-256-GCM when a master key exists. Optional SPIFFE IDs in all certificates, and intermediate CAs for systems with a PKI of their own. Secrets in the plan can be inline `!enc:v1:...` values.
- **Artifacts:** the Norca binary (the musl build on Alpine) and the CNI plugins are downloaded on the deployer machine (SHA-256 verified and cached) or taken from local files, then copied to the nodes. The nodes need no internet access.
- **Host packages** in one block per package manager: APT repositories (deb822 with `Signed-By` keyring, pin priority, repository auth) and local `.deb` files, with `apt-mark hold`; dnf repositories (`gpgcheck`, priority, package filters, auth) and local `.rpm` files, with versionlock; apk repositories (their RSA keys, tagged repositories) and local `.apk` files, with the version in `/etc/apk/world` as the hold. Versions are pinned in every block.
- **Programs** that are one file, from an `https` URL or from the operator machine: downloaded once, compared with their SHA-256 and placed in a directory of the nodes that only root can write.
- **Scripts** in the phases `pre_install`, `post_packages` and `post_install`: bash or sh on Linux nodes, Windows PowerShell on Windows nodes, with a timeout and an environment that may hold secrets. A script runs again only when the script, its environment or a program that it names changed.
- **Network exposure:** by default the agent listens only on each node's cluster address (and on loopback for the local CLI). Firewall rules on Linux nodes (ufw, firewalld, nftables or iptables) limit the API, the cluster ports and the allocation ports to given CIDRs; `default_deny` denies the rest without locking out SSH.
- **Tuning:** sysctl, kernel modules and log rotation.
- **Node labels and resources:** meta labels and node class (with cluster-wide `client_defaults`), node pools, host networks, reserved resources, drain on shutdown, the dynamic port range (kept in step with the firewall), and `extra` for other agent settings.
- **Plan and status:** `plan` reads the nodes and the cluster and shows each change before an `apply` makes it. `status` shows nodes, servers, clients, certificates and the last backup at a glance, with an exit code for a monitoring system.
- **Node lifecycle:** new nodes are installed by adding them to the plan; `inventory.decommission` drains or removes nodes from Raft and uninstalls them. A list of installed nodes stops an apply when a node was only deleted from the plan.
- **Bootstrap secrets and policies:** after the cluster is up, the namespaces (always `norca-system`, where the operator modules run and keep their tokens, and those of the plan), secrets of the built-in secret store and Variables (plain, encrypted, from files, or generated once: passwords, NATS NKeys) and ACL policies bound to jobs.
- **Rigger stacks:** packs a stack of Rigger modules with the Rigger library of Norca and sends the package to the servers through the first server; the servers evaluate and apply it.
- **GitOps:** applies Rigger stacks straight from Forgejo, Gitea, GitHub and GitLab repositories, read into memory: once with `gitops run`, on every `apply`, and on every push with the `gitops daemon` webhook listener (HMAC-verified, debounced). The servers plan the stack and apply it as an operation that the deployer follows; a binding that applies, or that a push or the poll runs, requires a signed commit or tag unless the servers evaluate stacks in a process of their own (the run asks them); one that only plans, run by hand, does not. The daemon can also compare the nodes with the plan at an interval and report the differences.
- **SSH host keys:** trust on first use (`tofu`), `strict` or `off`.

## Build

Requires Go 1.27.4 or newer.

```sh
go build -o bin/norca-deployer ./cmd/norca-deployer
```

The deployer runs on Linux, macOS and Windows (amd64 and arm64) and needs no cgo. For a build for another system, turn cgo off:

```sh
CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o bin/norca-deployer-linux-amd64 ./cmd/norca-deployer
```

`connection.mode: local` (installing on the machine the deployer runs on) needs a Linux host with systemd or OpenRC.

## Quick start

```sh
# 1. Create a sample plan (or start from one of the examples)
norca-deployer init -c cluster-deploy.yaml

# 2. Optional: create a master key to encrypt secrets and the ACL token
norca-deployer secret create-key
norca-deployer secret encrypt 'my-ssh-password'   # prints "!enc:v1:aes-gcm:...": paste it with the quotes

# 3. Check the plan and see what will happen
norca-deployer validate -c cluster-deploy.yaml
norca-deployer plan -c cluster-deploy.yaml     # connects to the nodes and changes nothing

# 4. Install or update the cluster (safe to run again)
norca-deployer apply -c cluster-deploy.yaml

# 5. See how the cluster is
norca-deployer status -c cluster-deploy.yaml
```

## Commands

| Command | Description |
| --- | --- |
| `init [--force]` | Write a sample plan; `--force` overwrites an existing file |
| `validate [-o json]` | Check the syntax and the logical constraints of the plan |
| `plan [--offline] [-o json]` | Compare the nodes and the cluster with the plan and show what `apply` will change, without changing anything ([See the changes first](/docs/deployer/how-apply-works#see-the-changes-first-with-plan)). With `--offline` it connects to nothing and shows the content of the plan and the list of installed nodes |
| `status [-o json]` | Show how the nodes, the cluster, the certificates and the last backup are ([Status of a cluster](/docs/deployer/status)) |
| `apply [--force-restart]` | Provision the nodes and roll the changes out; `--force-restart` restarts every agent (rolling) even when nothing changed |
| `secret create-key` | Create a 256-bit master key (`.norca-deployer.key`); never overwrites an existing key |
| `secret encrypt {<text> \| --file <path>}` | Encrypt a value for the plan (`!enc:v1:aes-gcm:...`), or the whole content of a file for a file that the plan names |
| `pki issue-intermediate --name <name>` | Issue an intermediate CA signed by the cluster CA, for a system with a PKI of its own |
| `pki issue-node-ca [--region <region>]` | Issue the name-constrained intermediate CA of a region, with which an operator signs the certificates of nodes that join by themselves |
| `pki rotate-link-root [--immediately]` | Prepare the next link root of region links now, or with `--immediately` replace a compromised one at once |
| `node-scaling install-script [--arch <arch>]` | Print the POSIX sh script that installs the norca binary, the CNI plugins, `norca-join` and the agent unit on a machine of the node scaling operator (for its image, or run at the first boot) |
| `gitops run\|daemon\|status\|...` | Rigger stacks applied from Git repositories ([GitOps](/docs/gitops/stack-bindings)) |
| `workbook init\|validate\|plan\|apply\|import\|watch\|...` | The objects of a running platform from a workbook (a directory of files), applied as Rigger stacks ([Platform workbook](/docs/gitops/platform-workbook)) |
| `version` | Print the version |

`-o json` prints a JSON document on stdout for scripts. Errors go to stderr as `[ERROR] ...`, never to stdout. Exit codes:

- `0` success,
- `1` a failure while the command ran,
- `2` a wrong command line (unknown command or flag, missing argument), changes that `plan --detailed-exitcode` found, or a warning or an error that `status` found,
- `3` `plan --detailed-exitcode` found that an `apply` will stop,
- `130` the command was interrupted (Ctrl-C) and stopped between two steps.

Global flags: `-c, --config` (plan file, `.yaml`/`.yml` or `.hcl`; default `cluster-deploy.yaml`), `--secret-key`, `--secret-key-file`. The master key can also be given in `NORCA_DEPLOYER_SECRET_KEY`.

## Examples

Complete plans with a comment on every setting are in the [examples](/docs/deployer/examples/) section, in YAML and HCL.

## Local state

`apply` keeps its state next to the plan. **Keep these files private and do not commit them:**

| Path | Content |
| --- | --- |
| `certs/` | The cluster CA, the client pool and operator certificates |
| `.norca-deployer/gossip.key` | Gossip encryption key |
| `.norca-deployer/management-token-<region>` | ACL management token of the region (encrypted when a master key exists) |
| `.norca-deployer/nodes-<region>.json` | Installed nodes (role, node definition, release, state) |
| `.norca-deployer/generated/`, `nkeys/` | Generated passwords and NATS NKeys |
| `.norca-deployer/known_hosts` | Trusted SSH host keys |
| `.norca-deployer/cache/` | Downloaded Norca and CNI artifacts |
| `.norca-deployer.key` | Master encryption key (created by `secret create-key` in the current directory) |

On the nodes the deployer keeps its markers under `/var/lib/norca-deployer/`.

## The plan as a library

The model of a deployment plan is the public package
[`pkg/plan`](https://github.com/bacanoo-io/norca-deployer/tree/main/pkg/plan): its types, loading from a file or from memory (YAML,
HCL, JSON), the defaults and the validation. Other programs (an operator, a
user interface, another tool) embed it to read, check and write plans
without the deployer; it makes no connection and has no state.

```go
import "github.com/bacanoo-io/norca-deployer/pkg/plan"

p, err := plan.Parse(data, plan.FormatYAML, "")
```

The rest of the deployer (the installation over SSH, the state, the
commands) stays internal.

## Testing

```sh
go test ./...
```

The end-to-end test runs against a real Debian node over SSH (needs `openssh-server`, `sudo` and internet access for the APT part):

```sh
NORCA_E2E_SSH=127.0.0.1:2222 NORCA_E2E_USER=deploy NORCA_E2E_PASSWORD=... \
  go test -tags e2e ./internal/e2e/
```

## Documentation

{{< cards >}}
  {{< card link="getting-started" title="Getting started" icon="play" >}}
  {{< card link="how-apply-works" title="How apply works" icon="refresh" >}}
  {{< card link="status" title="Status of a cluster" icon="chart-bar" >}}
  {{< card link="configuration" title="Configuration reference" icon="adjustments" >}}
  {{< card link="inventory" title="Inventory directory" icon="folder" >}}
  {{< card link="security" title="Security" icon="shield-check" >}}
  {{< card link="supported-platforms" title="Supported systems" icon="server" >}}
  {{< card link="host-packages-and-scripts" title="Host packages and scripts" icon="cube" >}}
  {{< card link="libvirt" title="libvirt on the hosts" icon="chip" >}}
  {{< card link="networking-and-tuning" title="Networking and tuning" icon="globe-alt" >}}
  {{< card link="node-labels-and-pools" title="Node labels and pools" icon="tag" >}}
  {{< card link="adding-and-removing-nodes" title="Adding and removing nodes" icon="switch-horizontal" >}}
  {{< card link="secrets-and-policies" title="Secrets and ACL policies" icon="key" >}}
  {{< card link="rigger" title="Rigger stacks" icon="cube" >}}
  {{< card link="server-roles" title="Server roles" icon="user-group" >}}
  {{< card link="multi-datacenter" title="Several datacenters" icon="server" >}}
  {{< card link="multi-region" title="Multi-region" icon="globe" >}}
  {{< card link="windows" title="Windows nodes" icon="desktop-computer" >}}
  {{< card link="node-scaling-machines" title="Scaled machines" icon="cloud-upload" >}}
  {{< card link="examples" title="Examples" icon="document-text" >}}
  {{< card link="/docs/gitops" title="GitOps and the platform workbook" icon="code" >}}
{{< /cards >}}

## Architecture in one picture

```mermaid
flowchart LR
    subgraph Operator machine
        Plan["Plan (YAML / HCL)"] --> Engine["Deployer engine"]
        Key["Master key (optional)"] --> Engine
        Engine --> State["Local state<br/>certs/, .norca-deployer/"]
        Engine --> Cache["Artifact cache<br/>Norca, CNI"]
    end
    Engine -- "SSH / SFTP" --> S1["Server nodes"]
    Engine -- "SSH / SFTP" --> C1["Client nodes"]
    Engine -- "norca CLI on the first server" --> API["Norca HTTP API<br/>ACL bootstrap, secrets, Rigger stack"]
```

- **Plan:** one file per region, whose machines may be in an [inventory directory](/docs/deployer/inventory). YAML and HCL use the same keys.
- **Engine:** validates the plan, prepares every node in parallel, restarts what changed in a safe order and finishes with the post-cluster tasks: ACL bootstrap, secrets, the Rigger stack and GitOps.
- **Transport:** native Go SSH and SFTP. On Linux, `become` runs commands through `sudo`; on Windows, commands run as PowerShell.
- **Local state:** the CA, the gossip key, the ACL management token, trusted host keys and downloaded artifacts live next to the plan file.
