---
title: "GitOps examples"
linkTitle: "Examples"
weight: 13
description: "End-to-end walkthroughs with complete files: the example platform workbook of norca-deployer applied by hand, a stack binding from plan-only to apply, checks of pull requests in CI, and workbook watch running as a Norca job with its workload identity."
---

The files on this page are the examples of the `norca-deployer` repository
([`examples/workbook`](https://github.com/bacanoo-io/norca-deployer/tree/main/examples/workbook)), shown in full.

## The example workbook

A small workbook for `norca-deployer workbook`:

- `cluster-config/cluster/`: the namespaces `apps` and `web`, an ACL policy, an ACL role, an OIDC auth method and
  a binding rule, a quota, a node pool, an admin network policy, an admission policy, an object kind, and a part
  of the scheduler and of the autopilot configuration of the region, applied as the stack `workbook-cluster`;
- `cluster-config/kv/`: keys of the built-in Consul KV (a `sync` prefix with a JSON file, a `create-only` prefix
  with an inline entry), applied with `workbook-cluster`;
- `cluster-config/namespaces/apps/`: a job, a Variable, a secret, an object of the kind, an external service, a
  network policy and an intention, applied as the stack `workbook-ns-apps`. It has no CSI volume: a volume is
  registered only with a running CSI plugin and storage that exists, which a development agent does not have;
- `cluster-config/stacks/web-settings/`: a Rigger stack written by hand, which uses the shared module
  `cluster-config/modules/settings/` and takes `replicas` from the startup configuration;
- `norca-workbook.hcl`: the startup configuration, outside the workbook;
- `watch/`: the watcher of the workbook as a Norca job ([below](#the-watcher-as-a-norca-job)).

```text
examples/workbook/
├── norca-workbook.hcl
├── cluster-config/
│   ├── workbook.hcl
│   ├── cluster/
│   │   ├── acl/auth-methods/sso.auth.hcl
│   │   ├── acl/binding-rules/apps-developers.binding.hcl
│   │   ├── acl/policies/apps-developer.acl.hcl
│   │   ├── acl/roles/apps-developer.role.hcl
│   │   ├── admission-policies/apps-baseline.admission.hcl
│   │   ├── namespaces/apps.namespace.hcl
│   │   ├── network-policies/no-metadata.admin-network.hcl
│   │   ├── namespaces/web.namespace.hcl
│   │   ├── node-pools/apps.pool.hcl
│   │   ├── object-kinds/database-example-com.kind.hcl
│   │   ├── operator/default.autopilot.hcl
│   │   ├── operator/default.scheduler.hcl
│   │   └── quotas/apps-quota.quota.hcl
│   ├── kv/
│   │   ├── _kv.hcl
│   │   └── app/db.json
│   ├── namespaces/apps/
│   │   ├── intentions/web-to-api.intention.hcl
│   │   ├── jobs/api.norca.hcl
│   │   ├── network-policies/api-ingress.network.hcl
│   │   ├── objects/orders-db.object.hcl
│   │   ├── secrets/api/db.hcl
│   │   ├── services/billing.external.hcl
│   │   └── variables/api-config.var.hcl
│   ├── stacks/web-settings/
│   │   ├── stack.hcl
│   │   ├── variables.hcl
│   │   └── values/default.vars.hcl
│   └── modules/settings/
│       ├── metadata.hcl
│       ├── settings.var.hcl
│       └── variables.hcl
└── watch/
    ├── norca-workbook.hcl
    ├── norca-platform.norca.hcl
    └── workbook-watch.acl.hcl
```

### Walkthrough

Against a development agent with ACLs (the workbook has ACL kinds, which need ACLs and a management token):

```shell
norca agent -dev -acl-enabled &
export NORCA_TOKEN=$(norca acl bootstrap -json | jq -r .SecretID)
export APP_DB_PASSWORD=example APP_OIDC_CLIENT_SECRET=example-client-secret
cd examples/workbook
norca-deployer workbook validate -d cluster-config
norca-deployer workbook plan -d cluster-config --detailed-exitcode   # 2: changes pending
norca-deployer workbook apply -d cluster-config
norca-deployer workbook plan -d cluster-config --detailed-exitcode   # 0: in sync
norca-deployer workbook status -d cluster-config
```

```text
$ norca-deployer workbook validate -d cluster-config
Workbook example is valid: 3 stacks (workbook-cluster, workbook-ns-apps, web-settings)

$ norca-deployer workbook graph -d cluster-config
1. workbook-cluster
   - workbook-cluster
2. workbook-ns-apps
   - workbook-apps
3. web-settings
   - settings
```

- `APP_DB_PASSWORD` is read by the secret `api/db` with `!env:`, which `values.env = ["APP_*"]` of the startup
  configuration allows. Without it, `validate` stops:
  `namespaces/apps/secrets/api/db.hcl: item password: !env:APP_DB_PASSWORD: the environment variable is not set`.
- `APP_OIDC_CLIENT_SECRET` is the client secret of the auth method `sso`, read the same way. It goes to the
  servers as a sensitive value and is in no file of the stack and in no revision of the release.
- Without ACLs the servers refuse the ACL kinds (`ACL support disabled`), and `workbook-cluster` is rolled back.
- The job uses the Docker driver, an image of a private registry and bridge networking: replace the image, and
  give the agent the CNI plugins of bridge mode, or expect the release `workbook-apps` to wait for a deployment
  that never becomes healthy.
- **The job needs bridge mode because the network policies of `apps` select it**: a policy is enforced only on
  allocations with a network namespace of their own, and with the default enforcement `required` the scheduler
  places no selected task group in host mode. For the same reason the admin policy `no-metadata` selects `apps`
  only; with `namespaces = ["*"]` no host-mode job of the cluster could be placed.
- `workbook-cluster` comes first: it sets the fields of the scheduler and the autopilot configuration that its
  files name, creates the namespaces, registers the object kind that the object of `namespaces/apps/`
  needs, and writes the keys `app/db.json` and `feature/dark-mode` of `kv/` (backend `auto`: the bucket of the
  system bus when the agent runs one, else Variables below `consul/kv`). `stack_order` puts `workbook-ns-apps` right after it; the written stack `web-settings`
  follows.
- The written stack takes `color` from its `values/default.vars.hcl` and `replicas = 3` from the region block
  of `norca-workbook.hcl`, which wins over the file's `replicas = 1`.

Then try a change and a delete:

```shell
sed -i 's/count = 1/count = 2/' cluster-config/namespaces/apps/jobs/api.norca.hcl
norca-deployer workbook plan -d cluster-config                       # workbook-ns-apps: job api update
rm cluster-config/namespaces/apps/services/billing.external.hcl
norca-deployer workbook plan -d cluster-config                       # blocked: the delete needs --prune
norca-deployer workbook apply -d cluster-config --prune
```

Removing `cluster/operator/default.scheduler.hcl` and applying with `--prune` writes nothing: the plan shows the
delete with the warning `scheduler-config "region" leaves the release: nothing is written, its values stay as
they are`, and the scheduler keeps the `spread` algorithm.

### The manifest and the startup configuration

`cluster-config/workbook.hcl`:

```hcl
# The manifest of the workbook: what the files mean. How the program reaches the
# cluster is in the startup configuration (../norca-workbook.hcl), outside the workbook.
workbook {
  name        = "example"
  version     = "norca.io/workbook/v1alpha1"
  environment = "dev"
}

# Applied right after workbook-cluster; the written stack web-settings follows.
stack_order = ["workbook-ns-apps"]
```

`norca-workbook.hcl`, next to the workbook and not in it:

```hcl
# The startup configuration of the example: how this process reaches the
# cluster and what it may do. It lives outside the workbook (cluster-config/), so
# a commit can never widen it, and it holds no token itself: NORCA_TOKEN.
region "global" {
  address   = "http://127.0.0.1:4646"
  token_env = "NORCA_TOKEN"

  # Over values/default.vars.hcl of the written stacks.
  values = {
    replicas = 3
  }
}

values {
  env = ["APP_*"]
}

limits {
  max_changes = 20
}
```

### cluster/

{{< tabs >}}
{{< tab name="namespaces" >}}

`cluster/namespaces/apps.namespace.hcl`:

```hcl
namespace "apps" {
  description = "The applications of the example workbook"
}
```

`cluster/namespaces/web.namespace.hcl`:

```hcl
namespace "web" {
  description = "The settings the written stack web-settings keeps"
}
```

{{< /tab >}}
{{< tab name="quota" >}}

`cluster/quotas/apps-quota.quota.hcl`:

```hcl
# The resources the namespace apps may use in the region, in the file
# format of norca quota init.
quota "apps-quota" {
  description = "The resources of the namespace apps"

  limit {
    region = "global"

    region_limit {
      cpu    = 4000
      memory = 4096
    }
  }
}
```

{{< /tab >}}
{{< tab name="node pool" >}}

`cluster/node-pools/apps.pool.hcl`:

```hcl
# The clients that run the jobs of the namespace apps join this pool
# (node_pool = "apps" in their client block). A pool is removed from the
# workbook only after its nodes and jobs have left it: the servers refuse
# to delete a pool in use.
node_pool "apps" {
  description = "Clients of the namespace apps"

  meta {
    team = "apps"
  }
}
```

{{< /tab >}}
{{< tab name="ACL policy" >}}

`cluster/acl/policies/apps-developer.acl.hcl`:

```hcl
# The developers of the namespace apps: read and submit jobs, read and write
# its Variables.
policy "apps-developer" {
  name        = "apps-developer"
  description = "Developers of the namespace apps"

  rules {
    namespace "apps" {
      capabilities = ["read-job", "submit-job", "dispatch-job", "read-logs"]

      variables {
        path "*" {
          capabilities = ["read", "write", "list"]
        }
      }
    }
  }
}
```

{{< /tab >}}
{{< tab name="ACL role" >}}

`cluster/acl/roles/apps-developer.role.hcl`:

```hcl
# The role of the developers of the namespace apps: the policy
# apps-developer (../policies). A token that an auth method makes for a
# member of the group developers takes this role (../binding-rules).
role "apps-developer" {
  description = "Developers of the namespace apps"
  policies    = ["apps-developer"]
}
```

{{< /tab >}}
{{< tab name="auth method" >}}

`cluster/acl/auth-methods/sso.auth.hcl`:

```hcl
# Single sign-on through an OIDC provider. The client secret is not in the
# workbook: the deployer reads it from the environment variable
# APP_OIDC_CLIENT_SECRET (values.env of norca-workbook.hcl allows APP_*)
# and sends it as a sensitive value. The servers apply it and never store
# it in a release: it is in no plan, revision or answer.
auth_method "sso" {
  type          = "OIDC"
  max_token_ttl = "8h"
  default       = true

  config {
    oidc_discovery_url    = "https://sso.example.com"
    oidc_client_id        = "norca"
    oidc_client_secret    = "!env:APP_OIDC_CLIENT_SECRET"
    bound_audiences       = ["norca"]
    allowed_redirect_uris = ["https://norca.example.com/ui/settings/tokens"]
    list_claim_mappings = {
      groups = "groups"
    }
  }
}
```

{{< /tab >}}
{{< tab name="binding rule" >}}

`cluster/acl/binding-rules/apps-developers.binding.hcl`:

```hcl
# A member of the group developers who signs in through sso gets the role
# apps-developer. A binding rule has no name in Norca: the release knows it
# by its auth method, bind type, bind name and selector, so a change of one
# of them makes a new rule (the old one is deleted after it); the
# description changes in place.
binding_rule "apps-developers" {
  description = "Developers sign in with the role apps-developer"
  auth_method = "sso"
  selector    = "\"developers\" in list.groups"
  bind_type   = "role"
  bind_name   = "apps-developer"
}
```

{{< /tab >}}
{{< tab name="admin network policy" >}}

`cluster/network-policies/no-metadata.admin-network.hcl`:

```hcl
# No workload of the namespace apps reaches the metadata service of the
# cloud, in the format of norca network-policy apply -admin. Admin policies
# are stored per region. A policy is enforced only on allocations with a
# network namespace of their own (bridge, cni/*): with the default
# enforcement "required" the scheduler places no task group of a selected
# namespace in host mode. Hence apps only: namespaces = ["*"] would stop
# every host-mode job of the cluster, the system jobs of default included.
admin_network_policy "no-metadata" {
  description = "No workload of apps reaches the metadata service"
  priority    = 10
  namespaces  = ["apps"]

  egress {
    name   = "metadata"
    action = "deny"

    to {
      cidr = ["169.254.169.254/32"]
    }
  }
}
```

{{< /tab >}}
{{< tab name="admission policy" >}}

`cluster/admission-policies/apps-baseline.admission.hcl`:

```hcl
# Checked by the servers on every job of the namespace apps. In a module the
# match and the rules are attributes (as workbook import writes them).
admission "apps-baseline" {
  description = "Baseline rules for the jobs of the apps namespace"
  action      = "warn" # report the violations; "deny" rejects the job

  match = {
    namespaces = ["apps"]
  }

  rules = [{
    expression = "job.TaskGroups.all(g, g.Count <= 10)"
    message    = "A task group of the apps namespace may have at most 10 instances."
  }]
}
```

{{< /tab >}}
{{< tab name="object kind" >}}

`cluster/object-kinds/database-example-com.kind.hcl`:

```hcl
# A kind of custom objects: databases the team asks for. The label is the
# file name; name is the kind itself.
kind "database-example-com" {
  name        = "Database"
  group       = "example.com"
  description = "A database a team asks for"
  namespaced  = true
  schema      = <<-JSON
    {
      "type": "object",
      "properties": {
        "spec": {
          "type": "object",
          "properties": {
            "engine": {"type": "string", "enum": ["postgres", "mysql"]},
            "size_gb": {"type": "integer", "minimum": 1}
          },
          "required": ["engine"]
        }
      }
    }
  JSON

  rule {
    expression = "self.spec.size_gb <= 100"
    message    = "A database is at most 100 GB."
  }

  columns {
    column "Engine" {
      path = "spec.engine"
    }
  }
}
```

{{< /tab >}}
{{< tab name="scheduler configuration" >}}

`cluster/operator/default.scheduler.hcl`:

```hcl
# The scheduler configuration of the region, in part: the workbook owns the
# fields set here, the others keep their values and are never compared.
# Removing the file leaves the values as they are.
scheduler_config {
  scheduler_algorithm = "spread"

  preemption_config {
    service_scheduler_enabled = true
  }
}
```

{{< /tab >}}
{{< tab name="autopilot configuration" >}}

`cluster/operator/default.autopilot.hcl`:

```hcl
# The autopilot configuration of the region, in part. It also holds the
# standby settings (target_voters, standby_failover_after): a change of them
# changes how the servers fail over.
autopilot_config {
  cleanup_dead_servers   = true
  last_contact_threshold = "500ms"
}
```

{{< /tab >}}
{{< /tabs >}}

### kv/

{{< tabs >}}
{{< tab name="_kv.hcl" >}}

`kv/_kv.hcl`:

```hcl
# The keys of the built-in Consul KV the workbook manages (the stack
# workbook-cluster): the key space of the clients' kv block, and the prefixes.
namespace = "default"
path      = "consul/kv"

prefix "app/" {
  mode = "sync"
}

prefix "feature/" {
  mode = "create-only"
}

entry "feature/dark-mode" {
  value = "false"
}
```

{{< /tab >}}
{{< tab name="app/db.json" >}}

`kv/app/db.json`, the value of the key `app/db.json`:

```json
{
  "pool_size": 10,
  "timeout": "5s"
}
```

{{< /tab >}}
{{< /tabs >}}

A change of `app/db.json` by hand is drift, which the next apply writes back; `feature/dark-mode` is created once
and then left to the application. Read the keys with `curl http://127.0.0.1:8500/v1/kv/app/db.json?raw` on a
client with [`consul_compat`](/docs/configuration/consul_compat), or from the servers with
[`GET /v1/consul-kv`](/docs/api/consul-kv).

### namespaces/apps/

{{< tabs >}}
{{< tab name="job" >}}

`namespaces/apps/jobs/api.norca.hcl`:

```hcl
# The namespace comes from the path (namespaces/apps/): the job sets none.
job "api" {
  type        = "service"
  datacenters = ["*"]

  # The selector of the network policy api-ingress.
  meta {
    app = "api"
  }

  group "api" {
    count = 1

    # Bridge mode: the network policies of apps (api-ingress, the admin
    # policy no-metadata) are enforced only on allocations with a network
    # namespace of their own, and the scheduler places no task group they
    # select in host mode.
    network {
      mode = "bridge"

      port "http" {
        to = 8080
      }
    }

    task "api" {
      driver = "docker"

      config {
        image = "registry.internal/apps/api:1.4.2"
      }

      resources {
        cpu    = 100
        memory = 128
      }
    }
  }
}
```

{{< /tab >}}
{{< tab name="Variable" >}}

`namespaces/apps/variables/api-config.var.hcl`:

```hcl
variable "api-config" {
  path = "apps/api/config"

  items {
    log_level = "info"
    region    = "eu-1"
  }
}
```

{{< /tab >}}
{{< tab name="secret" >}}

`namespaces/apps/secrets/api/db.hcl`:

```hcl
# The secret api/db of the namespace apps. No value is written here in plain
# text: the deployer resolves the forms and sends the values with the request
# only, as sensitive variables of the stack.
items = {
  user     = "api"
  password = "!env:APP_DB_PASSWORD"   # an environment variable that values.env allows
  token    = "!generate:api-db-token" # made once by the servers and kept
}
```

{{< /tab >}}
{{< tab name="external service" >}}

`namespaces/apps/services/billing.external.hcl`:

```hcl
# A service outside the cluster, registered in its catalog so that the jobs
# of apps find it by name; in the file format of norca service apply. The
# name of the service is the label.
external "billing" {
  address = "10.0.0.5"
  port    = 8443
  tags    = ["billing", "https"]
}
```

{{< /tab >}}
{{< tab name="network policy" >}}

`namespaces/apps/network-policies/api-ingress.network.hcl`:

```hcl
# The allocations of the api take connections only on their HTTP port, in
# the format of norca network-policy apply. The selector matches the meta
# of the job and of its group; the namespace is the directory's.
network_policy "api-ingress" {
  description = "Connections to the api only on its HTTP port"

  selector {
    app = "api"
  }

  ingress {
    from {
      cidr = ["10.0.0.0/8"]
    }

    ports = ["8080/tcp"]
  }
}
```

{{< /tab >}}
{{< tab name="intention" >}}

`namespaces/apps/intentions/web-to-api.intention.hcl`:

```hcl
# The service site of the namespace web may call the service api of this
# namespace through the mesh. An intention has no name in Norca: the release
# knows it by its namespace, source namespace, source and destination, so a
# change of one of them makes a new intention (the old one is deleted after
# it); the action and the description change in place.
intention "web-to-api" {
  description      = "The site calls the api"
  source_namespace = "web"
  source           = "site"
  destination      = "api"
  action           = "allow"
}
```

{{< /tab >}}
{{< tab name="object" >}}

`namespaces/apps/objects/orders-db.object.hcl`:

```hcl
# An object of the kind of cluster/object-kinds/: workbook-cluster, applied
# before this namespace, registers the kind.
object "orders-db" {
  kind = "example.com/Database"

  labels = {
    team = "apps"
  }

  spec = {
    engine  = "postgres"
    size_gb = 20
  }
}
```

{{< /tab >}}
{{< /tabs >}}

### stacks/web-settings/ and modules/settings/

{{< tabs >}}
{{< tab name="stack.hcl" >}}

`stacks/web-settings/stack.hcl`:

```hcl
# A Rigger stack written by hand. Its name is its directory's; its namespace
# and region are those of the rigger block (a stack without a region is of
# the region of the run). The module ./modules/settings is not in this directory: the
# deployer copies it from the workbook's modules/.
rigger {
  name      = "web-settings"
  namespace = "web"
  region    = "global"
}

module "settings" {
  source = "./modules/settings"

  values = {
    color    = var.color
    replicas = var.replicas
  }
}
```

{{< /tab >}}
{{< tab name="variables.hcl" >}}

`stacks/web-settings/variables.hcl`:

```hcl
variable "color" {
  type    = string
  default = "red"
}

variable "replicas" {
  type = number
}
```

{{< /tab >}}
{{< tab name="values" >}}

`stacks/web-settings/values/default.vars.hcl`:

```hcl
# The values of the stack; the values of the region block of the startup
# configuration win per variable (replicas there).
color    = "green"
replicas = 1
```

{{< /tab >}}
{{< tab name="modules/settings" >}}

`modules/settings/metadata.hcl`:

```hcl
# A local module the written stacks of the workbook share. A module of a stack's
# own needs no version.
module {
  name        = "settings"
  description = "The settings of a web service, kept in a Variable"
}
```

`modules/settings/variables.hcl`:

```hcl
variable "color" {
  type = string
}

variable "replicas" {
  type = number
}
```

`modules/settings/settings.var.hcl`:

```hcl
variable "settings" {
  path = "web/settings"

  items {
    color    = var.color
    replicas = tostring(var.replicas)
  }
}
```

{{< /tab >}}
{{< /tabs >}}

## A stack binding, from plan-only to apply

A repository `acme/shop-env` on Forgejo holds the stack of a shop, with its lock file:

```text
shop-env/
└── deploy/
    ├── stack.hcl                # rigger { name = "shop", namespace = "shop", region = "eu-1" }
    ├── variables.hcl
    ├── rigger.lock.hcl
    └── values/
        └── prod.vars.hcl
```

{{% steps %}}

### Plan only, with a read token

The binding starts with `mode = "plan-only"` and a token that can only read. The daemon runs it on pushes and
polls, and the servers evaluate the code of the stack to plan it, so it gets a `verify` block from the start
(on servers that evaluate stacks in a process of their own it would run without one, see
[unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks), but then everyone who can push would apply
once it applies): export the public keys of the people who may change the shop into the plan's directory.

```hcl
rigger {
  gitops {
    enabled = true

    binding "shop" {
      namespace    = "shop"
      region       = "eu-1"
      values_files = ["values/prod.vars.hcl"]

      forgejo {
        url         = "https://forgejo.example.com/acme/shop-env.git"
        branch      = "main"
        subpath     = "deploy"
        auth_secret = "!enc:v1:aes-gcm:..."
      }

      verify {
        public_keys = ["!file:keys/shop-team.asc"]
      }

      webhook {
        secret_key = "!enc:v1:aes-gcm:..."
      }

      policy {
        mode = "plan-only"
      }
    }
  }
}
```

```shell
export NORCA_ADDR=https://10.0.0.11:4646 NORCA_TOKEN=$SHOP_READ_TOKEN
norca-deployer -c cluster-deploy.hcl gitops run --binding shop          # one run, the plan is printed
NORCA_GITOPS_API_TOKEN=... norca-deployer -c cluster-deploy.hcl gitops daemon
```

In Forgejo, add a webhook to the repository: URL `https://gitops.example.com:9095/v1/gitops/webhook?binding=shop`,
content type `application/json`, the secret of the binding, the push event.

**Check:** `gitops status` shows `OutOfSync` after a commit with changes, and `gitops logs shop` the plan.

### Apply

Give the binding a token that may write the releases of the namespace `shop`, and switch to `apply`:

```hcl
      policy {
        mode         = "apply"
        max_failures = 3
        drift        = "heal"
        window       = "Mon-Fri 07:00-19:00 Europe/Budapest"
        test         = "after-apply"
      }
```

Restart the daemon with the new plan and the write token. From now on every signed push to `main` is applied
inside the window, tested, and its drift healed.

**Check:** a push of an unsigned commit fails at `VERIFY`; a signed one is `InSync` with its operation in
`gitops status`.

### Notify

```hcl
    notification "shop-team" {
      url      = "!file:secrets/mattermost-webhook"
      format   = "mattermost"
      events   = ["failed", "degraded", "drifted", "healed"]
      bindings = ["shop"]
    }
```

{{% /steps %}}

## Checks of a pull request

The checks a pull request of a workbook runs in CI, with a read-only token; the merge job applies the saved plan:

```shell
# On the pull request
norca-deployer workbook fmt -d cluster-config --check
norca-deployer workbook validate -d cluster-config --changed-since origin/main --format json > validate.json
NORCA_TOKEN=$PLAN_TOKEN norca-deployer workbook plan -d cluster-config \
  --detailed-exitcode --format json --out plan.json
case $? in
  0) echo "no change" ;;
  2) echo "changes: see plan.json" ;;
  3) echo "blocked by a guard"; exit 1 ;;
  *) exit 1 ;;
esac

# After the merge, with the plan of the pull request
NORCA_TOKEN=$APPLY_TOKEN norca-deployer workbook apply -d cluster-config plan.json
```

For a stack binding, Rigger does the same: `rigger fmt --check .`, `rigger stack validate`, and
`norca rigger stack plan` with exit codes 0, 2 and 1 ([stack bindings](/docs/gitops/stack-bindings#pull-requests-checks-in-ci)).

## The watcher as a Norca job

`workbook watch` as a service job of the cluster it manages: the platform watches itself from inside. One
instance; two would both apply. Its token is its **workload identity** (`NORCA_TOKEN`), with the policy of
`workbook-watch.acl.hcl` bound to it. The startup configuration and the files it names come from the Variable
`nomad/jobs/norca-platform`, never from the job file.

{{% steps %}}

### The startup configuration

`watch/norca-workbook.hcl`: how the watcher reaches the cluster and the one workbook binding it runs. It starts as
`plan-only`.

```hcl
# The startup configuration of workbook watch: how the watcher reaches the
# cluster and the one workbook binding it runs. It lives outside the workbook, so a
# commit can never widen what the watcher may do.
region "global" {
  address   = "https://127.0.0.1:4646"
  ca_cert   = "/secrets/norca-ca.pem"
  token_env = "NORCA_TOKEN" # the workload identity of the watcher's job
}

values {
  env = ["APP_*"]
}

limits {
  max_changes = 20
  prune       = false # the watcher never prunes
}

watch {
  listen        = ":9096"
  api_token_env = "NORCA_WORKBOOK_API_TOKEN"
  debounce      = "10s"

  # The watcher's own job: never applied, healed or pruned by the watcher.
  # Running as a Norca job, it would also find it in its task environment.
  self {
    namespace = "platform"
    job       = "norca-platform"
  }

  binding "platform" {
    forgejo {
      url         = "https://git.example.com/acme/platform.git"
      branch      = "main"
      subpath     = "cluster-config"
      auth_secret = "!file:/secrets/git-token"
    }

    verify {
      public_keys = ["!file:/secrets/ops.asc"]
    }

    webhook {
      secret_key      = "!file:/secrets/webhook-secret"
      filter_branches = ["main"]
    }

    policy {
      mode          = "plan-only" # raise to apply once the plans look right
      poll_interval = "60s"
      auto_apply    = ["job", "data", "external-service", "custom-object"]
      heal          = ["admission-policy"]
      max_failures  = 3
    }
  }

  notification "ops" {
    url    = "!file:/secrets/chat-webhook"
    format = "slack"
    events = ["failed", "degraded", "drifted"]
  }
}
```

### The ACL policy

`watch/workbook-watch.acl.hcl`: the policy of the watcher's job, for a binding whose `auto_apply` names jobs,
Variables, external services and objects in the namespaces `apps` and `web`. It may not write namespaces,
quotas or ACL policies, so `workbook-cluster` stays a manual `workbook apply`. The file has the form of the ACL policy
files of a workbook: put it below `cluster/acl/policies/` of the workbook and apply `workbook-cluster` by hand
(`workbook apply --stack workbook-cluster`, with the management token), which also binds it to the job with `job_acl`.

```hcl
# The policy of the watcher's job (bound to its workload identity by
# job_acl), for a binding whose auto_apply names jobs, Variables, external
# services and objects in the namespaces apps and web. It may write the
# releases there and what they hold; it may not write namespaces, quotas or
# ACL policies, so workbook-cluster stays a manual workbook apply. A plan-only
# watcher needs only the read capabilities.
policy "workbook-watch" {
  name        = "workbook-watch"
  description = "workbook watch: the releases of the namespaces apps and web"

  rules {
    namespace "apps" {
      capabilities = ["read-job", "submit-job", "list-jobs"]

      object "rigger.norca.io/*" {
        capabilities = ["read", "write"]
      }

      variables {
        path "*" {
          capabilities = ["read", "write", "list"]
        }
      }
    }

    namespace "web" {
      capabilities = ["read-job", "submit-job", "list-jobs"]

      object "rigger.norca.io/*" {
        capabilities = ["read", "write"]
      }

      variables {
        path "*" {
          capabilities = ["read", "write", "list"]
        }
      }
    }

    # The binding status of the watcher: the Variable gitops/platform/status
    # of the namespace default (a workbook binding has no namespace of its own).
    namespace "default" {
      variables {
        path "gitops/*" {
          capabilities = ["read", "write", "list"]
        }
      }
    }

    # The version preflight.
    agent {
      policy = "read"
    }

    node {
      policy = "read"
    }
  }

  job_acl {
    namespace = "platform"
    job_id    = "norca-platform"
  }
}
```

### The Variable of the job

The job reads its files from the Variable `nomad/jobs/norca-platform` of the namespace `platform`, which must
exist (add `platform.namespace.hcl` to `cluster/namespaces/` of the workbook, next to the policy). With
[`norca var put`](/docs/commands/var/put), an `@` value reads a file as it is:

```shell
norca var put -namespace platform nomad/jobs/norca-platform \
  config=@watch/norca-workbook.hcl \
  ca_cert=@certs/norca-ca.pem \
  git_token=@secrets/git-token \
  signers_key=@keys/ops.asc \
  webhook_secret=@secrets/webhook-secret \
  chat_webhook=@secrets/chat-webhook \
  api_token=@secrets/api-token
```

The job writes each item to the file under `/secrets/` that the startup configuration names: `ca_cert` to
`norca-ca.pem`, `signers_key` (the public keys of the signers) to `ops.asc`, `chat_webhook` (the address of the
chat webhook) to `chat-webhook`.

### The job

`watch/norca-platform.norca.hcl`:

```hcl
# workbook watch as a Norca job: the platform watches itself from inside. One
# instance; two would both apply. Its token is its workload identity
# (NORCA_TOKEN), with the policy of workbook-watch.acl.hcl bound to it. The
# startup configuration and every file it names (the CA of the cluster, the
# Git token, the public key of the signers, the webhook secret, the address
# of the chat webhook) come from the Variable nomad/jobs/norca-platform,
# never from the job file. Its items: config, ca_cert, git_token,
# signers_key, webhook_secret, chat_webhook, api_token.
job "norca-platform" {
  namespace   = "platform"
  datacenters = ["*"]
  type        = "service"

  group "watch" {
    count = 1

    network {
      port "http" {
        to = 9096
      }
    }

    service {
      name = "norca-platform"
      port = "http"

      check {
        type     = "http"
        path     = "/healthz"
        interval = "10s"
        timeout  = "2s"
      }
    }

    task "watch" {
      driver = "docker"

      config {
        image = "registry.example.com/norca-deployer:0.9"
        ports = ["http"]
        args  = ["workbook", "watch", "--config", "/secrets/norca-workbook.hcl"]
      }

      identity {
        env = true # NORCA_TOKEN: no static management token
      }

      template {
        destination = "secrets/norca-workbook.hcl"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .config }}{{ end }}"
      }

      template {
        destination = "secrets/norca-ca.pem"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .ca_cert }}{{ end }}"
      }

      template {
        destination = "secrets/git-token"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .git_token }}{{ end }}"
      }

      template {
        destination = "secrets/ops.asc"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .signers_key }}{{ end }}"
      }

      template {
        destination = "secrets/webhook-secret"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .webhook_secret }}{{ end }}"
      }

      template {
        destination = "secrets/chat-webhook"
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}{{ .chat_webhook }}{{ end }}"
      }

      template {
        destination = "secrets/env"
        env         = true
        data        = "{{ with nomadVar \"nomad/jobs/norca-platform\" }}NORCA_WORKBOOK_API_TOKEN={{ .api_token }}{{ end }}"
      }

      resources {
        cpu    = 200
        memory = 256
      }
    }
  }
}
```

```shell
norca job run watch/norca-platform.norca.hcl
norca job status -namespace platform norca-platform
```

{{% /steps %}}

- The service check calls `GET /healthz` of the watcher, which needs no token.
- `auto` placement is `node` inside the task, so the watcher talks to the agent of its node at
  `https://127.0.0.1:4646`.
- The watcher never applies, heals or prunes its own job `platform/norca-platform`, whatever the workbook holds
  ([the watcher's own job](/docs/gitops/workbook-watch#the-watchers-own-job)).
- Keep a second watcher **outside** the cluster as the break-glass path; both may run only if one is `plan-only`.
