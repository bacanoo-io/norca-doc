---
title: "Regional federation"
description: "Three regions in the regional mode, each its own cluster with its own ACLs: eu is the origin that publishes the configuration package, us and ap mirror it. The package is a Rigger stack with a local module that makes a namespace and an ACL policy, and a values file for one region."
weight: 7
origin: "norca-deployer/examples/federation/README.md"
---

Three regions in the regional mode: `eu` is the origin, which publishes the configuration package, and `us` and `ap` mirror it. Every region is its own cluster with its own Raft quorum, its own ACLs and its own token.

- `eu.hcl`, `us.hcl`, `ap.hcl`: the plan of each region. They differ in the region, the name and datacenter, the addresses, the `labels` and the `join` list. Keep them in one directory: `validate` and `apply` compare each plan with the others there.
- `package/`: the configuration package, a Rigger stack with one local module that makes the namespace `team` and an ACL policy. `regions/us.vars.hcl` holds the values of region `us`; a region without a file takes the defaults when it applies the package (in a later release; today the regions only mirror it).

The addresses are from the documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24); replace them with yours. The keys are described in [the regional mode of the multi-region guide](/docs/deployer/multi-region#regional-mode).

## Before the first setup

The regions must trust each other, so they share one CA. The example ships none: you supply it.

1. Create the CA certificate and its key, for example `certs/ca.pem` and `certs/ca.key`, in this directory (`certs/` is ignored by git).
2. Use the same `security.pki.spiffe.trust_domain` in every plan. It is written out, not derived from the name of the plan.
3. Create the signing key of the packages: an encrypted private key in the format of Rigger's package signing (the format of cosign). Its password goes in `NORCA_FEDERATION_KEY_PASSWORD`. Keep the key away from the repository.

> [!IMPORTANT]
> `validate` refuses a plan whose CA certificate differs in content from the CA of another plan in the directory. Never commit `ca.key`.

## First setup, in order

1. Validate each plan:

   ```
   norca-deployer validate -c examples/federation/eu.hcl
   norca-deployer validate -c examples/federation/us.hcl
   norca-deployer validate -c examples/federation/ap.hcl
   ```

2. Apply the origin first, then the mirrors, one region after the other:

   ```
   norca-deployer apply -c examples/federation/eu.hcl
   norca-deployer apply -c examples/federation/us.hcl
   norca-deployer apply -c examples/federation/ap.hcl
   ```

   Each `apply` bootstraps the ACLs of its own region, writes its policies, node pools and namespaces, and opens the Serf WAN, RPC and bus leaf ports to `federation.cidrs`. The `us` and `ap` plans join the server of `eu`. **Each region's management token is in a file of its own:** `.norca-deployer/management-token-eu`, `-us` and `-ap` (encrypted when a master key exists).

3. Publish the package to the origin, with the management token of `eu` (`NORCA_ADDR`, `NORCA_TOKEN` and `NORCA_REGION=eu` in the environment):

   ```
   norca-federation publish examples/federation/package -key federation.key -message "first package"
   ```

   The command checks the package for every region (once without values and once with each `regions/<region>.vars.hcl`), signs it, and sends it to `eu`; the other regions mirror it.

   **For now the regions mirror the pointer to the package, and nothing applies it:** the namespace `team` and the policy of the package do not appear in any region yet. Applying the package in each region, by its configuration binding, comes in a later release. `norca-federation status` shows what is there now: the region and its role (origin or mirror), the origin, the regions, the pointer (its version, digest and object) and the version the next publish takes.

4. Look at the state of the federation:

   ```
   norca-federation status
   norca-federation history
   ```

   Each command asks one region with the token in `NORCA_TOKEN`, and a token is valid in its own region only: to see region `us`, run `norca-federation status -region us` with the management token of `us`. `norca-federation origin check -to <r>` takes one `-region-token <region>=<file>` per region, each with that region's token.

> [!NOTE]
> The configuration binding of each region is what applies the package (in a later release), with a management token. `apply` already makes that token once and stores it in the secret `norca-system/federation-binding`, in its item `token`. Each region has its own token, because each region bootstraps its own ACLs; no token leaves its region.

> [!NOTE]
> A package renders configuration only: no job, no secret, no generated value. A region file changes values; it cannot make something exist in one region and not in the others.

## The plans

{{< tabs >}}
{{< tab name="eu (origin)" >}}

`eu.hcl`:

```hcl
# Region eu of a federation of three regions in the regional mode: eu is the
# origin, which publishes the configuration package; us and ap mirror it.
# The three plans (eu.hcl, us.hcl, ap.hcl) are in one directory and differ
# in the region, the addresses and the join list only; see README.md.
#
#   norca-deployer validate -c examples/federation/eu.hcl
#   norca-deployer apply    -c examples/federation/eu.hcl

metadata {
  name       = "norca-eu"
  region     = "eu"
  datacenter = "eu-1"
}

release {
  version = "v0.2.0"
  source  = "official"
}

tuning {
  apply_sysctl         = true
  apply_firewall_rules = true

  firewall {
    # The own network of the region: the Raft, Serf LAN and API ports.
    cluster_cidrs = ["192.0.2.0/24"]
    api_cidrs     = ["192.0.2.0/24"]
    default_deny  = true
  }
}

security {
  tls_enabled           = true
  gossip_encryption_key = "AUTO_GENERATE"

  pki {
    # The CA of the federation: the same files in every plan (the regions
    # must trust each other). Put them in certs/ next to the plans.
    ca_cert_path = "certs/ca.pem"
    ca_key_path  = "certs/ca.key"

    spiffe {
      enabled      = true
      trust_domain = "fed.example.com"  # Written out and the same in every region.
    }
  }

  acl {
    enabled        = true
    auto_bootstrap = true  # The region bootstraps its own ACLs.
  }
}

federation {
  origin  = "eu"
  regions = ["eu", "us", "ap"]
  weight  = 1

  labels = {
    tier = "primary"
  }

  # The networks of the regions, open to Serf WAN, RPC and the bus leaf port
  # of the servers.
  cidrs = ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"]

  # The first region has no one to join; the other plans join this server.
}

inventory {
  masters {
    host     = "192.0.2.10"
    hostname = "eu-server"

    connection {
      mode         = "ssh"
      ssh_user     = "devops"
      ssh_key_path = "~/.ssh/norca_deployer"
      become       = true
    }
  }
}
```

{{< /tab >}}
{{< tab name="us" >}}

`us.hcl`:

```hcl
# Region us of the federation: a mirror of the configuration package of the
# origin eu. Same as eu.hcl but for the region, its addresses and the join
# list; see README.md.
#
#   norca-deployer validate -c examples/federation/us.hcl
#   norca-deployer apply    -c examples/federation/us.hcl

metadata {
  name       = "norca-us"
  region     = "us"
  datacenter = "us-1"
}

release {
  version = "v0.2.0"
  source  = "official"
}

tuning {
  apply_sysctl         = true
  apply_firewall_rules = true

  firewall {
    cluster_cidrs = ["198.51.100.0/24"]
    api_cidrs     = ["198.51.100.0/24"]
    default_deny  = true
  }
}

security {
  tls_enabled           = true
  gossip_encryption_key = "AUTO_GENERATE"

  pki {
    ca_cert_path = "certs/ca.pem"
    ca_key_path  = "certs/ca.key"

    spiffe {
      enabled      = true
      trust_domain = "fed.example.com"
    }
  }

  acl {
    enabled        = true
    auto_bootstrap = true
  }
}

federation {
  origin  = "eu"
  regions = ["eu", "us", "ap"]
  weight  = 1

  labels = {
    tier = "mirror"
  }

  cidrs = ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"]

  join = ["192.0.2.10"]  # The server of the origin.
}

inventory {
  masters {
    host     = "198.51.100.10"
    hostname = "us-server"

    connection {
      mode         = "ssh"
      ssh_user     = "devops"
      ssh_key_path = "~/.ssh/norca_deployer"
      become       = true
    }
  }
}
```

{{< /tab >}}
{{< tab name="ap" >}}

`ap.hcl`:

```hcl
# Region ap of the federation: a mirror of the configuration package of the
# origin eu. Same as eu.hcl but for the region, its addresses and the join
# list; see README.md.
#
#   norca-deployer validate -c examples/federation/ap.hcl
#   norca-deployer apply    -c examples/federation/ap.hcl

metadata {
  name       = "norca-ap"
  region     = "ap"
  datacenter = "ap-1"
}

release {
  version = "v0.2.0"
  source  = "official"
}

tuning {
  apply_sysctl         = true
  apply_firewall_rules = true

  firewall {
    cluster_cidrs = ["203.0.113.0/24"]
    api_cidrs     = ["203.0.113.0/24"]
    default_deny  = true
  }
}

security {
  tls_enabled           = true
  gossip_encryption_key = "AUTO_GENERATE"

  pki {
    ca_cert_path = "certs/ca.pem"
    ca_key_path  = "certs/ca.key"

    spiffe {
      enabled      = true
      trust_domain = "fed.example.com"
    }
  }

  acl {
    enabled        = true
    auto_bootstrap = true
  }
}

federation {
  origin  = "eu"
  regions = ["eu", "us", "ap"]
  weight  = 1

  labels = {
    tier = "mirror"
  }

  cidrs = ["192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"]

  join = ["192.0.2.10"]  # The server of the origin.
}

inventory {
  masters {
    host     = "203.0.113.10"
    hostname = "ap-server"

    connection {
      mode         = "ssh"
      ssh_user     = "devops"
      ssh_key_path = "~/.ssh/norca_deployer"
      become       = true
    }
  }
}
```

{{< /tab >}}
{{< /tabs >}}

## package/stack.hcl

```hcl
# The configuration package of the federation: a Rigger stack that renders
# configuration only (a namespace and an ACL policy), no job and no secret.
# Each region installs it with its own values, regions/<region>.vars.hcl.

rigger {
  name      = "federation-config"
  namespace = "default"
}

module "team" {
  source = "./modules/team"

  values = {
    description = var.team_description
    read_only   = var.team_read_only
  }
}
```

## package/variables.hcl

```hcl
# Every variable has a default: the package is checked once without the
# values of a region.
variable "team_description" {
  type    = string
  default = "The team of the federation"
}

variable "team_read_only" {
  type    = bool
  default = false
}
```

## package/regions/us.vars.hcl

```hcl
# The values of region us. A region file changes configuration values only;
# it never makes a job exist in one region and not in the others.
team_description = "The team, as the region us sees it"
team_read_only   = true
```

## package/modules/team/metadata.hcl

```hcl
module {
  name        = "team"
  version     = "1.0.0"
  description = "The namespace team and the ACL policy of its members."
}
```

## package/modules/team/variables.hcl

```hcl
variable "description" {
  type    = string
  default = "The team"
}

variable "read_only" {
  type    = bool
  default = false
}
```

## package/modules/team/team.namespace.hcl

```hcl
namespace "team" {
  description = var.description
}
```

## package/modules/team/team.acl.hcl

```hcl
policy "team" {
  name        = "team"
  description = "The members of the namespace team"

  rules {
    namespace "team" {
      capabilities = var.read_only ? ["read-job", "read-logs"] : ["read-job", "read-logs", "submit-job"]
    }
  }
}
```
