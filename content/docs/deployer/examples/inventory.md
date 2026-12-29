---
title: "Inventory directory"
description: "Two regions whose machines are in one inventory directory: defaults for all regions and for one, and files per region. The plan here is the one of us-east."
weight: 7
origin: "norca-deployer/examples/inventory/us-east/cluster.hcl"
---

Two regions whose machines are in one inventory directory: defaults for all regions and for one, and files per region. The plan here is the one of us-east.

`cluster.hcl`:

```hcl
# The plan of the region us-east. Its nodes are in ../inventory/us-east.
#
#   norca-deployer plan  -c examples/inventory/us-east/cluster.hcl   # --offline: without the nodes
#   norca-deployer apply -c examples/inventory/us-east/cluster.hcl

metadata {
  name       = "shop-us-east"
  region     = "us-east"               # The directory that is read below inventory.dir.
  datacenter = "us-east-a"
}

release {
  version = "v0.2.0"
}

security {
  tls_enabled           = true
  gossip_encryption_key = "AUTO_GENERATE"
}

inventory {
  dir = "../inventory"                 # Relative to this file.
}
```

## inventory/defaults.hcl

```hcl
# What the nodes of every region have.

node {                                 # Servers and clients.
  connection {
    ssh_user     = "deploy"
    ssh_key_path = "~/.ssh/norca-deploy"
    become       = true
  }
}

clients {                              # Clients only.
  client_settings {
    drivers = ["docker", "exec"]
    reserved {
      cpu    = 500
      memory = 512
    }
  }
}
```

## inventory/us-east/defaults.hcl

```hcl
# What the nodes of us-east have, over ../defaults.hcl.

clients {
  client_settings {
    node_pool = "general"
    meta {
      region = "us-east"
    }
  }
}
```

## inventory/us-east/servers.hcl

```hcl
masters {
  hostname = "us-east-server-1"
  host     = "10.1.0.11"
}

masters {
  hostname = "us-east-server-2"
  host     = "10.1.0.12"
}

masters {
  hostname = "us-east-server-3"
  host     = "10.1.0.13"
}
```

## inventory/us-east/clients-db.hcl

```hcl
clients {
  hostname = "us-east-db-1"
  host     = "10.1.0.31"

  client_settings {
    node_pool = "storage"              # Over the pool of the defaults.
    drivers   = ["exec"]               # A list replaces the one of the defaults.
    meta {
      disk = "nvme"                    # Joined with the meta of the defaults.
    }
  }
}
```

## inventory/us-east/clients-web.hcl

```hcl
clients {
  hostname = "us-east-web-1"
  host     = "10.1.0.21"
}

clients {
  hostname   = "us-east-web-2"
  host       = "10.1.0.22"
  datacenter = "us-east-b"             # Over the datacenter of the plan.
}
```

## eu-west/cluster.hcl

```hcl
# The plan of the region eu-west. Its nodes are in ../inventory/eu-west.
#
#   norca-deployer apply -c examples/inventory/eu-west/cluster.hcl

metadata {
  name       = "shop-eu-west"
  region     = "eu-west"
  datacenter = "eu-west-a"
}

release {
  version = "v0.2.0"
}

security {
  tls_enabled           = true
  gossip_encryption_key = "AUTO_GENERATE"
}

inventory {
  dir = "../inventory"
}
```

## inventory/eu-west/nodes.yaml

```yaml
# A small region: all its nodes in one file, here in YAML.
masters:
  - hostname: eu-west-server-1
    host: 10.2.0.11

clients:
  - hostname: eu-west-web-1
    host: 10.2.0.21
    connection:
      ssh_user: root
      become: false        # A written false counts, also over a true of the defaults.
```
