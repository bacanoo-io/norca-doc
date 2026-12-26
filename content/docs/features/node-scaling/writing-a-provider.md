---
title: "Writing a node provider"
linkTitle: "Writing a provider"
weight: 3
description: "How to write a node provider for a platform: the HTTP contract the node scaling operator calls, what the operator relies on, the registration and the heartbeat, a provider in Go, and the contract checks it runs."
---

A **node provider** is an application outside the core that creates and deletes the machines of one
platform (a cloud, a hosting provider, the VMs of a lab) for the node scaling operator. The operator
decides how many machines a [node group](/docs/features/node-scaling/nodegroup) needs and calls the
provider that the group names; the provider talks to the platform with its own credentials, which
never enter the cluster. This page is for writing one. The objects are described in
[NodeProvider](/docs/features/node-scaling/nodeprovider) and [NodeGroup](/docs/features/node-scaling/nodegroup).

A provider is usually a **type of `norca-provider`**, the provider application in the repository
`norca-platform`: one package per platform under `providers/`, which can serve node groups and
[load balancer classes](/docs/features/operator-framework/loadbalancer-providers) with the same
credentials. The Go packages: `provider/node` (the contract, the HTTP handler and the client),
`provider/registrar` (the registration and the heartbeat of `NodeProvider` and `LoadBalancerClass`
objects), `provider/node/providertest` (the contract checks), `provider` (the type registry, the
configuration and the server of `norca-provider`), and two providers to start from:
`providers/mock` (in memory) and `providers/docker` (containers on one host, for the lab).

## The contract

The operator calls the provider over HTTP, with the token of the provider as a bearer token:

| Request | Answer |
| --- | --- |
| `GET /v1/groups/{group}` | The group: `name`, the `capacity` of one machine (`cpu` in MHz, `memory` and `disk` in MB) and its `instances`. The query string has the `parameters` of the node group, as strings. |
| `POST /v1/groups/{group}/instances` | Creates the instances of a request; the answer lists them (`instances`). |
| `DELETE /v1/groups/{group}/instances/{id}` | Deletes one instance. |
| `GET /v1/health` | `200` while the provider runs; it needs no token. |

A create request:

```json
{
  "request_id": "eu/workers-dc2/7",
  "instances": [
    { "name": "eu-workers-dc2-7-1", "bootstrap": { "user_data": "#cloud-config\n..." } }
  ],
  "parameters": { "size": "cx32", "image": "norca-worker-4" },
  "labels": {
    "norca.region": "eu", "norca.node_group": "workers-dc2", "norca.pool": "workers",
    "norca.datacenter": "dc2", "norca.class": "", "norca.request": "eu/workers-dc2/7",
    "norca.join_revision": "..."
  }
}
```

`norca.join_revision` stands for the template of the group and its `join.resume_generation`. Return it
like the other labels: the operator counts the join failures only of the instances whose label is that
of the group. An instance without the label counts.

An instance:

```json
{
  "id": "hz-58213077", "name": "eu-workers-dc2-7-1", "state": "running",
  "request_id": "eu/workers-dc2/7", "labels": { "norca.node_group": "workers-dc2", "...": "..." },
  "addresses": ["10.77.2.14"], "created_at": "2026-11-06T10:42:00Z"
}
```

`state` is `creating`, `running`, `deleting` or `failed`; a failed instance says why in `reason`
and `message`. A request that cannot be served is answered with an error body `{"reason": ...,
"error": ...}`:

- `invalid` (status 400; an unknown group is 404),
- `quota` or `no_capacity` (422),
- or `error` (500).

With `node.NewHandler` a provider returns Go errors and the handler writes them. The
load balancer contract answers its failures in the same shape.

## What the operator relies on

**The operator keeps no state of its own about the machines: what it knows is what the provider
lists**, and, from the status of the group, how many instances a request made that the listing has
not shown yet. These rules are what make that safe.

- **A create is idempotent by its `request_id`, also after a restart of the provider.** The operator
  repeats a request after a failure or a restart of its own, and must get the instances of the first
  one back, not new ones. The same request can also come from two instances of the operator around
  a change of leader: a deposed leader makes no new call, but one it made just before can still
  arrive. Keep the request ID on the platform (a tag or a label of the machine), not in memory.
  **The rule is about the instances the provider has, not about the entries of the request.** While
  the provider has an instance with the `request_id` (in any state), a request with that ID is
  answered with the instances of the ID it has, and nothing is created from its entries, also when
  it has fewer of them than the request names: a create that failed part of the way, or instances
  deleted since. **Do not bring a repeated request up to the number it names.** The request the
  operator makes again names only instances of the request no listing has shown it, and no more of
  them than the group is short of, so its entries can be fewer than, and other than, the instances
  the provider has of the ID; the answer is still the instances it has. What a group is short of
  beyond that, the operator asks for with a new `request_id`. A provider that has no instance left
  with the `request_id` treats the request as a new one and creates its instances; it need not
  remember the IDs of requests whose instances are gone.
- **List from the platform, not from memory.** A restarted provider lists the same instances as
  before. The lab restarts its provider to change its limits, and the docker provider finds its
  containers again by their labels.
- **A listing may show a new instance late.** The operator counts the instances of a request the
  provider answered for up to its `-list-grace` (2 minutes by default) while the listing does not
  show them, and matches the listing with the request by the `request_id` of the instances. After
  that time, if the group is short, it makes the request again with the same `request_id`: by the
  first rule the answer is the instances of that request, and the listing must come to show each
  of them once. The request made again is not a copy of the first: the operator renders the
  bootstraps anew each time (a new certificate and key, or a new join token), and an instance that
  a listing has shown, or (with the
  [join endpoint](/docs/features/node-scaling/nodegroup#nodes-that-make-their-own-keys)) whose
  node has joined, is not named in the repeated request. The operator relies
  on the first rule here: a provider that has any instance of the `request_id` answers with them
  and creates nothing from the entries of the repeated request. If it has none left, the request is
  new and every entry is created. The repeated request names only instances no listing has shown,
  each with a bootstrap, and no more than the group is short of: a provider that has no instance
  of the `request_id` left creates exactly those. See
  [instances the provider does not list yet](/docs/features/node-scaling/nodegroup#instances-the-provider-does-not-list-yet).
- **Keep the name.** The machine is named after `name` (the platform's name of the machine, and the
  node name). The node registers with it in its meta (`norca.instance`), which is how the operator
  matches a node with its instance. The name starts with the region and the group
  (`eu-workers-dc2-7-1`), is a DNS label of at most 63 characters (lower case letters, digits,
  dashes), and is unique across the groups and regions that use the provider; a platform that needs
  unique machine names can use it as it is. See
  [the names of the instances](/docs/features/node-scaling/nodegroup#the-names-of-the-instances).
- **Keep the labels of the request on the instance.** The operator picks the instances of a group by
  `norca.node_group` and `norca.region`: an instance without them is not seen at all. The orphan
  sweep reads `norca.datacenter`, `norca.pool` and `norca.class` too.
- **Pass the bootstrap on unchanged** as the user data of the machine. It holds the configuration of
  the agent and either its certificate or a one-time join token; do not log it.
- **Report the capacity of a machine also when the group has no instance.** The scaler sizes its
  decisions with it, also before the first node of a group has joined.
- **Say why a create fails, and do not retry for ever.** `quota` for a limit of the platform or of
  the group, `no_capacity` when the zone has no machine of the kind now, `invalid` for a wrong
  request or parameter. The operator backs off, reports the reason in the conditions of the group,
  and tries another group or a smaller step. **The answer of a create that fails is the error
  alone, without instances.** A request refused before anything was made (`invalid`, `quota`)
  leaves nothing. A create that fails part of the way may leave the instances it made, with the
  `request_id`, in the listing, or remove them: the operator finds those that are left in the
  listing and asks for the rest with a new `request_id`; the same `request_id` again makes nothing
  more. A rolling replacement whose new node is refused keeps
  the old node; see [the rolling replacement](/docs/features/node-scaling/nodegroup#the-rolling-replacement-of-nodes).
- **Report a machine that did not come up as `failed`,** with a message (the docker provider puts the
  last lines of the container's output there). The operator deletes it and asks for another; a row
  of failures stops the group (`JoinFailing`).
- **Report the `addresses` of an instance** if the platform knows them (optional): every IP address
  the node's traffic to the operator can come from, its own and the public address of a NAT in front
  of it. The [join endpoint](/docs/features/node-scaling/nodegroup#nodes-that-make-their-own-keys)
  accepts the join and the renewals of the node only from them; without addresses there is no
  address binding. Return them already from the create when you can: the first join of a node waits
  until the operator has them, or until the instance is `running` without any. A list replaces the
  one before; an empty list does not clear it. The docker provider reports the container's bridge
  address and the host's (its parameter `host_addresses`, by default the address of its endpoint):
  its containers reach other machines from the host's address.
- **Delete is idempotent:** deleting an instance that is gone is not an error.
- **Set `created_at`.** It is shown in the status of the group, and a scale down takes the newest of
  the instances that have not joined. The time to join and the age of an
  orphan count from when the operator saw the instance first, by its own clock.
- **The `max` of a group is the provider's quota.** The operator may ask for one more machine than
  the scale during a rolling replacement (`max_surge`); a provider that refuses it with `quota` is
  handled, one that overcommits the platform is not.

## Registration and heartbeat

A provider registers itself by writing its `NodeProvider` object (its `endpoint`, the
`token_variable`, the `groups` with their `max` and `parameters`) and keeps `status.heartbeat`
current. The operator takes a provider whose heartbeat is older than `-provider-ttl` (3 minutes) for
unavailable, so **a heartbeat every 10–30 seconds is right.**

- The operator calls only `https://` endpoints, unless it runs with `-provider-allow-http` (the
  `provider_allow_http` variable of the module, for a lab).
- The token is the item `token` of the Variable `token_variable` names. The operator reads it with
  its own policy: the `nodescaler-operator` module grants read on `nodescaler/*` in the namespace of
  the bootstrap (the namespace of its job by default), so put it there (for example
  `nodescaler/providers/<name>`).
- The provider writes its object and its status with a token of its own, which needs write and
  write-status on the kind `norca.io/NodeProvider`.
- Deregister on a clean exit, so the operator reports the provider as unknown at once instead of
  waiting for the heartbeat to run out.

## A provider in Go

A provider implements `node.Provider` (`Group`, `Create`, `Delete`) and registers its platform as a
type of `norca-provider`. `norca-provider` serves it with `node.NewHandler` at
`advertise_url` + `/providers/<name>`, checks the token, and registers the `NodeProvider` object with
the generic registrar; the platform only talks to its API:

```go
type cloud struct{ api *cloudAPI } // the platform's client, with its credentials

func (c *cloud) Group(ctx context.Context, group string, params map[string]any) (*node.Group, error) {
	zone, ok := c.api.Zone(group)
	if !ok {
		return nil, node.ErrUnknownGroup
	}
	size, err := c.api.MachineType(ctx, params["size"])
	if err != nil {
		return nil, node.Fail(node.ReasonInvalid, "size: %v", err)
	}
	machines, err := c.api.List(ctx, zone, "norca.node_group") // by label, from the platform
	if err != nil {
		return nil, err
	}
	g := &node.Group{Name: group, Capacity: &node.Capacity{CPU: size.MHz, Memory: size.MB, Disk: size.DiskMB},
		Instances: []node.Instance{}}
	for _, m := range machines {
		g.Instances = append(g.Instances, toInstance(m)) // ID, name, state, labels, request ID, created
	}
	return g, nil
}

func (c *cloud) Create(ctx context.Context, group string, req node.CreateRequest) ([]node.Instance, error) {
	if done, err := c.api.ListByLabel(ctx, "norca.request", req.RequestID); err != nil || len(done) > 0 {
		// The same request again: the instances of it the platform still has, nothing new, also
		// when they are fewer than asked for. None left: a new request, created below.
		return toInstances(done), err
	}
	// Check the request (node.ReasonInvalid), then the quota (node.ReasonQuota) before creating
	// anything, and create one machine per instance with its name, the labels of the request and
	// the bootstrap as the user data.
	...
}

func (c *cloud) Delete(ctx context.Context, group, id string) error {
	err := c.api.Delete(ctx, id)
	if errors.Is(err, errNotFound) {
		return nil // gone already
	}
	return err
}

// The parameters the node and the load balancer side of the platform share, and those of a group.
var shared = []params.Param{
	{Name: "token", Type: params.ParamString, Required: true, Secret: true, Description: "API token"},
}
var groupParams = []params.Param{
	{Name: "location", Type: params.ParamString, Required: true, Description: "the zone of the group"},
}

func init() {
	provider.Register(provider.Type{
		ID: "mycloud", Description: "My Cloud", Params: shared,
		Node: &provider.NodeSpec{
			GroupParams: groupParams,
			New: func(cfg provider.NodeConfig) (node.Provider, error) {
				// cfg.Values: the shared and node parameters; cfg.Groups: name, max, parameters.
				return &cloud{api: newCloudAPI(cfg.Values.String("token"), cfg.Groups)}, nil
			},
		},
		// LB: &provider.LBSpec{...} for load balancers of the same platform.
	})
}
```

With a blank import in `providers/all`, the type is configured in the file of `norca-provider`:

```json
{
  "listen": ":8443",
  "tls": { "cert": "/secrets/tls.crt", "key": "/secrets/tls.key" },
  "advertise_url": "https://norca-provider.service.eu.norca:8443",
  "providers": [{
    "name": "mycloud-eu", "type": "mycloud",
    "params": { "token": "env:MYCLOUD_TOKEN" },
    "token_file": "/secrets/provider-token",
    "token_variable": "nodescaler/providers/mycloud-eu",
    "node": { "groups": [{ "name": "fsn1", "max": 20, "params": { "location": "fsn1" } }] }
  }]
}
```

The `NodeProvider` object `mycloud-eu` then has the endpoint
`https://norca-provider.service.eu.norca:8443/providers/mycloud-eu`, its groups with `max` and the
parameters that are not secret, and the heartbeat of the process. A type without a node section in
its code fails at start when the file asks for one. `norca-provider types` lists the linked types
and their parameters; the `norca-provider` module of the Norca registry runs it as a job.

An application of its own can use the packages directly: `node.NewHandler` for the server and
`registrar.Registrar` with `registrar.NodeProvider(name, endpoint, tokenVariable, groups, parameters)`
in its `Registrations` for the object and the heartbeat.

The calls of `cloudAPI` stand for the platform's API; a dependency must be on the allowed license
list of the repository.

## The contract checks

`provider/node/providertest` checks a provider the way the operator uses it: it serves the
provider with `node.NewHandler`, calls it with the operator's client over HTTP, and checks:

- the capacity of a group without instances,
- the idempotent create (names, labels, request IDs),
- a request made again: nothing is created while an instance of it is left, also after one was
  deleted; once none is left it is a new request,
- invalid requests and unknown groups,
- the quota reason of a full group,
- the delete,
- a restart that loses nothing,
- and the token.

The mock and the docker provider run it in their tests; a provider for a
cloud runs it against a test account, with groups of its own:

```go
func TestContract(t *testing.T) {
	providertest.Run(t, providertest.Config{
		New:        func(t *testing.T) node.Provider { return newTestProvider(t) },
		Restart:    func(t *testing.T, _ node.Provider) node.Provider { return newTestProvider(t) },
		Group:      "fsn1",
		Params:     map[string]any{"size": "cx22"},
		QuotaGroup: "fsn1-small", QuotaMax: 2,
		Settle:     time.Minute, // the lists of the platform lag behind its writes
	})
}
```

`Restart` returns a new provider of the same platform, as after a restart of the application;
`Settle` lets a check wait for a list that shows a change late; `Bootstrap` gives a real bootstrap to
a provider that reads it.

## Where it runs

**A provider runs outside the pools it scales, and outside the failure domain it serves**: not on the
nodes it creates, and reachable from the operator at the address it registers. The rules are those of
[where to run a controller](/docs/features/operator-framework/controllers#where-to-run-a-controller).
