---
title: "Placement and proxies"
linkTitle: "Placement and proxies"
weight: 10
description: "Where the deployer runs decides how it reaches the cluster and the Git hosts: the placements local, proxy and node, HTTP CONNECT and SOCKS5 proxies, SSH bastions, TLS names behind load balancers, and connect test, which probes the way and remembers it."
---

Where the tool runs decides how it reaches the cluster. The **startup configuration** of the workbook commands
says it once, and the workbook commands, `gitops run` and `gitops daemon` (with `--workbook-config`) and `workbook watch`
follow it.

## Placements

| Placement | Where the tool runs | How it reaches the API |
| --- | --- | --- |
| `local` | on a machine with a Norca agent | the agent at `127.0.0.1`, no proxy |
| `proxy` | a workstation, a CI runner, a management host | the region's `address`, directly or through a proxy |
| `node` | on a client node of the cluster (an OS service, or a job) | the node's agent at `127.0.0.1`, which must be a client |

**`auto`** (the default) is `node` inside a Norca task (`NORCA_ALLOC_ID` is set), `local` for a loopback
address, `proxy` otherwise. `local` and `node` with a remote address, or with a proxy, are refused.

```mermaid
flowchart LR
    subgraph WS["Workstation or CI runner: proxy"]
        T1["norca-deployer"]
    end
    subgraph Mgmt["Management host"]
        P["HTTP / SOCKS5 proxy<br/>or SSH bastion"]
    end
    subgraph Cl["Cluster"]
        API["Servers: HTTPS API"]
        subgraph Node["Client node: node"]
            T2["norca-deployer<br/>(service or job)"]
            Ag["Norca agent<br/>127.0.0.1:4646"]
        end
    end
    T1 -- "CONNECT / SOCKS5 / direct-tcpip" --> P
    P -- "TLS end to end" --> API
    T2 --> Ag --> API
```

| | `local` | `proxy` | `node` |
| --- | --- | --- | --- |
| Source changes | webhook on loopback or a reverse proxy, or polling | polling, unless an inbound path exists | polling, or a webhook through the node |
| Token | the file of the deployer's ACL bootstrap | `!enc:` in the startup configuration, a file, a variable | a local token file, or the workload identity of a job |
| High availability | none | [the operator form](/docs/gitops/operator) | [the operator form](/docs/gitops/operator) |
| Main risk | the host is the single point | proxy limits: timeouts, body size, ports | the tool dies with the cluster |

## Configuration

```hcl
placement {
  type    = "proxy"   # auto | local | proxy | node
  proxy   = "corp"    # a proxy block below; none: direct
  inbound = "none"    # can a webhook reach the daemon? direct | none (polling only)
}

proxy "corp" {
  type         = "http"                      # HTTP CONNECT
  url          = "http://proxy.corp.example:3128"
  username     = "svc-norca"
  password     = "!enc:v1:aes-gcm:..."       # decrypted with the master key
  no_proxy     = ["127.0.0.1", "*.internal", "10.0.0.0/8"]
  ca_cert      = "certs/proxy-ca.pem"        # a TLS proxy, or one that inspects TLS
  idle_timeout = "60s"                       # what the proxy cuts, if known
}

proxy "socks" {
  type       = "socks5"
  url        = "socks5://10.0.0.5:1080"
  remote_dns = true                          # the proxy resolves the names (default)
}

proxy "bastion" {
  type              = "ssh"
  host              = "bastion.example.com"
  ssh_user          = "deploy"
  ssh_key_path      = "~/.ssh/norca_deployer"
  host_key_checking = "strict"               # strict | tofu (with tofu_file) | off
  known_hosts_file  = "known_hosts"
}

git {
  proxy = "none"      # the Git servers of the GitOps bindings; often outside the cluster's proxy
}

region "eu-1" {
  address = "https://10.0.0.11:4646"   # as the bastion's network sees it, for an ssh proxy
  placement {
    proxy           = "bastion"
    tls_server_name = "server.eu-1.norca"  # an address by IP, a load balancer, a tunnel end
  }
}
```

| Block | Key | Description |
| --- | --- | --- |
| `placement` (top level or in a `region`) | `type` | `auto`, `local`, `proxy` or `node` |
| | `proxy` | The name of a `proxy` block, or `none` |
| | `inbound` | `direct` or `none`: whether a webhook can reach the daemon |
| | `tls_server_name` | The name the API's certificate is checked against (in a `region` block) |
| `proxy "<name>"`, `type = "http"` or `"socks5"` | `url` | The proxy (`http://`, `https://`, `socks5://`) |
| | `use_env` | Read `HTTPS_PROXY` and `NO_PROXY` of the environment instead of `url` |
| | `username`, `password` | Basic authentication; `password` may be `!enc:` |
| | `no_proxy` | Hosts, patterns and CIDRs reached directly |
| | `ca_cert` | The CA of a TLS proxy, or of one that inspects TLS |
| | `remote_dns` | `socks5` only: the proxy resolves the names (default `true`) |
| `proxy "<name>"`, `type = "ssh"` | `host`, `ssh_port`, `ssh_user` | The bastion |
| | `ssh_key_path` or `ssh_password` | The credential; `ssh_password` may be `!enc:` |
| | `host_key_checking` | `strict` (with `known_hosts_file`), `tofu` (records the key in `tofu_file`) or `off` |
| any proxy | `idle_timeout` | How long the proxy keeps an idle connection, if known; the probes use it |
| `git` | `proxy` | The proxy of the Git hosts of the bindings, or `none` |

## How a connection is chosen

- **TLS stays end to end** through every hop: the proxy sees only `host:port`. The certificate is checked
  against `tls_server_name`, else the host of the address.
- **The order:** `--proxy NAME` (or `none`), then the region's placement, then the process's. `--placement`
  overrides the type for one run.
- **The environment** (`HTTPS_PROXY`, `NO_PROXY`) is read only by a proxy with `use_env = true`. A configuration
  without `placement`, `proxy` and `git` blocks changes nothing: the flows connect directly, or through the
  variables of the environment.
- **A bastion** is one SSH session per region with a keepalive; each request is a `direct-tcpip` channel. The
  bastion needs no SFTP. A session that broke is opened again at the next request. The `address` of the region
  is as the bastion's network sees it.
- **The Git hosts** of the bindings take `git.proxy`, which is often not the cluster's proxy: a Git host on the
  internet behind the corporate proxy, the cluster through a bastion.
- **The sources of the stacks on the Git host of a binding** (a `module`, a `part` or a `registry` at the same
  host name, any port) take `git.proxy` too, as the fetch of the binding does; the binding's CA and
  `insecure_skip_verify` still cover only its own scheme, host and port. Sources on other hosts connect as
  before.
  - The hop takes `https://` and `http://` sources only: **a source over ssh on that host**
    (`git@git.internal:o/r`) **is refused**, naming the hop. Write it as an `https://` URL of the same
    repository.
  - An OCI source on that host (`oci://git.internal/...`) does not take the hop: it is fetched directly.
- **Not supported:** NTLM and Kerberos proxy authentication, and PAC scripts (Basic only; use an SSH bastion or
  a reverse proxy). A reverse proxy or a load balancer in front of the API is no hop: give its address, and
  `tls_server_name` when it terminates TLS.

## Probing the connection

```shell
norca-deployer workbook connect test [--region R] [--wait D] [--format json] [--no-cache]
```

`workbook connect test` probes each region through its placement, read-only:

| Probe | Why |
| --- | --- |
| TLS name | a wrong `tls_server_name` is the most common failure behind a load balancer; the probe names the fix |
| identity | the endpoint is of the region; for `node`, the local agent is a client |
| blocking query | held past the proxy's `idle_timeout` (20s when not known; `--wait`): a proxy that cuts idle answers is found |
| event stream | a buffering proxy swallows its heartbeats |

The results go into `placement.json` in the cache directory of the user, by region, and `workbook status` shows how
the last probe reached the region; a changed placement makes the record stale. A probe that failed exits with 1.

## Recipes

**A CI runner behind a corporate proxy, the cluster reachable through it, Git on the internet:**

```hcl
placement {
  type  = "proxy"
  proxy = "corp"
}

proxy "corp" {
  type     = "http"
  url      = "http://proxy.corp.example:3128"
  no_proxy = ["*.internal"]
}

git {
  proxy = "corp"
}
```

**An operator workstation reaching a private cluster through a bastion, polling only:**

```hcl
placement {
  type    = "proxy"
  inbound = "none"
}

proxy "bastion" {
  type              = "ssh"
  host              = "bastion.example.com"
  ssh_user          = "ops"
  ssh_key_path      = "~/.ssh/id_ed25519"
  host_key_checking = "tofu"
  tofu_file         = "bastion_known_hosts"
}

region "prod" {
  address = "https://10.20.0.11:4646"
  placement {
    proxy           = "bastion"
    tls_server_name = "server.prod.norca"
  }
}
```

**The watcher as a Norca job:** nothing to configure. `auto` is `node` inside a task, and the address of the
region is the local agent (`https://127.0.0.1:4646` in the [example](/docs/gitops/examples#the-watcher-as-a-norca-job)).
