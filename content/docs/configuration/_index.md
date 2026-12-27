---
title: "Agent configuration"
linkTitle: "Agent configuration"
description: "Learn about the configuration options available for the Norca agent."
upstream:
  path: "website/content/docs/configuration/index.mdx"
weight: 6
---

Norca agents have a variety of parameters that can be specified via
configuration files or command-line flags. Configuration files are written in
[HCL][hcl]. Norca can read and combine parameters from multiple configuration
files or directories to configure the Norca agent.

## Load Order and Merging

The Norca agent supports multiple configuration files, which can be provided
using the `-config` CLI flag. The flag can accept either a file or folder. In
the case of a folder, any `.hcl` and `.json` files in the folder will be loaded
and merged in lexicographical order. **Directories are not loaded recursively.**

For example:

```shell
$ norca agent -config=server.conf -config=/etc/norca.d -config=extra.json
```

This will load configuration from `server.conf`, from `.hcl` and `.json` files
under `/etc/norca.d`, and finally from `extra.json`.

As each file is processed, its contents are merged into the existing
configuration. When merging, any non-empty values from the latest config file
will append or replace parameters in the current configuration. An empty value
means `""` for strings, `0` for integer or float values, and `false` for
booleans. **Since empty values are ignored you cannot disable a parameter like
`server` mode once you've enabled it.**

**An unknown key stops the start of the agent**, in every block, with an error that
names it.

> [!NOTE]
> Please note that `plugin` blocks for a given plugin always replace and
> override each other, rather than being merged.

Here is an example Norca agent configuration that runs in both client and server
mode.

```hcl
data_dir  = "/var/lib/norca"

bind_addr = "0.0.0.0" # the default

advertise {
  # Defaults to the first private IP address.
  http = "1.2.3.4"
  rpc  = "1.2.3.4"
  serf = "1.2.3.4:5648" # non-default ports may be specified
}

server {
  enabled          = true
  bootstrap_expect = 3
}

client {
  enabled       = true
}

plugin "raw_exec" {
  config {
    enabled = true
  }
}

consul {
  address = "1.2.3.4:8500"
}

```

> [!WARNING]
> Note that it is strongly recommended **not** to operate a node as both
> `client` and `server`, although this is supported to simplify development and
> testing.

## General Parameters

- `acl` `(`[`ACL`]`: nil)` - Specifies configuration which is specific to ACLs.

- `addresses` `(Addresses: see below)` - Specifies the bind address for
  individual network services. Any values configured in this block take
  precedence over the default [bind_addr](#bind_addr). These values should be
  specified in IP format without a port (ex. `"0.0.0.0"`). To set the port,
  see the [`ports`](#ports) field. The values support [go-sockaddr/template
  format][go-sockaddr/template].

  - `http` - The address the HTTP server is bound to. This is the most
    common bind address to change. The `http` field accepts multiple
    values, separated by spaces, to bind to multiple addresses.

  - `rpc` - The address to bind the internal RPC interfaces to. Should be
    exposed only to other cluster members if possible.

  - `serf` - The address used to bind the gossip layer to. Both a TCP and UDP
    listener will be exposed on this address. Should be exposed only to other
    cluster members if possible.

- `advertise` `(Advertise: see below)` - Specifies the advertise address for
  individual network services. This can be used to advertise a different address
  to the peers of a server or a client node to support more complex network
  configurations such as NAT. This configuration is optional, and defaults to
  the bind address of the specific network service if it is not provided. Any
  values configured in this block take precedence over the default
  [bind_addr](#bind_addr).

  If the bind address is `0.0.0.0` then the IP address of the default private
  network interface is advertised. The `advertise` values may include an
  alternate port, but otherwise default to the port used by the bind address.
  The values support [go-sockaddr/template format][go-sockaddr/template].

  - `http` - The address to advertise for the HTTP interface. This should be
    reachable by all the nodes from which end users are going to use the Norca
    CLI tools.

  - `rpc` - The address used to advertise to Norca clients for connecting to Norca
    servers for RPC. This allows Norca clients to connect to Norca servers from
    behind a NAT gateway. **This address must be reachable by all Norca client nodes.**
    When set, the Norca servers will use the `advertise.serf` address for RPC
    connections amongst themselves. Setting this value on a Norca client has no
    effect.

  - `serf` - The address advertised for the gossip layer. **This address must be
    reachable from all server nodes.** It is not required that clients can reach
    this address. Norca servers will communicate to each other over RPC using
    the advertised Serf IP and advertised RPC Port.

- `bind_addr` `(string: "0.0.0.0")` - Specifies which address the Norca
  agent should bind to for network services, including the HTTP interface as
  well as the internal gossip protocol and RPC mechanism. This should be
  specified in IP format, and can be used to easily bind all network services to
  the same address. It is also possible to bind the individual services to
  different addresses using the [addresses](#addresses) configuration option.
  Dev mode (`-dev`) defaults to localhost.
  The value supports [go-sockaddr/template format][go-sockaddr/template].

- `client` `(`[`Client`]`: nil)` - Specifies configuration which is specific
  to the Norca client.

- `consul` `(`[`Consul`]`: nil)` - Specifies configuration for
  connecting to Consul.

- `datacenter` `(string: "dc1")` - Specifies the data center of the local agent. A datacenter is an abstract grouping of clients within a region. Clients are not required to be in the same datacenter as the servers they are joined with, but do need to be in the same region.

- `data_dir` `(string: required)` - Specifies a local directory used to store
  agent state. Client nodes use this directory by default to store temporary
  allocation data as well as cluster information. Server nodes use this
  directory to store cluster state, including the replicated log and snapshot
  data. **This must be specified as an absolute path.**

  <a id="free-disk-space"></a>**The disk needs free space.** An agent does not
  start when fewer than 256 MiB are free on the disk of its server or client
  state, and says so in the error. While it runs, it logs a warning when fewer
  than 1 GiB are free, once and then every hour, and a message when there is
  space again. The gauge `norca.agent.state_disk.free_bytes` has the free
  bytes, with the label `part` (`server` or `client`). A dev agent does not
  check it. On a full disk a server can't store new Raft entries: the writes
  fail or wait, and the server may stop, since it can't vote without a
  write either. **Nothing that was confirmed is lost;** the server goes on, or
  starts again, when there is space.

- `disable_anonymous_signature` `(bool: false)` - Accepted and has no
  effect: Norca does not contact
  any update or security bulletin service.

- `disable_update_check` `(bool: false)` - Accepted and has no
  effect: Norca does not check for
  updates or security bulletins.

- `enable_debug` `(bool: false)` - Specifies if the debugging HTTP endpoints
  should be enabled. These endpoints can be used with profiling tools to dump
  diagnostic information about Norca's internals.

- `enable_syslog` `(bool: false)` - Specifies if the agent should log to syslog.
  **This option only works on Unix based systems.** The log level inherits from
  the Norca agent log set in `log_level`; the entries are tagged `norca`.

- `http_api_response_headers` `(map<string|string>: nil)` - Specifies
  user-defined headers to add to the HTTP API responses.

- `leave_on_interrupt` `(bool: false)` - Specifies if the agent should leave
  when receiving the interrupt signal. By default, any stop signal to an agent
  (interrupt or terminate) will cause the agent to exit after ensuring its
  internal state is committed to disk as needed.
  - If this value is set to `true` on
    a server agent, the server will notify other servers of their intention to
    leave the peer set. **You should only set this value to `true` on server agents if
    the terminated server will never join the cluster again.**
  - If this value is set
    to `true` on a client agent and the client is configured with
    [`drain_on_shutdown`][], the client will drain its workloads before shutting
    down.

- `leave_on_terminate` `(bool: false)` - Specifies if the agent should leave
  when receiving the terminate signal. By default, any stop signal to an agent
  (interrupt or terminate) will cause the agent to exit after ensuring its
  internal state is committed to disk as needed.
  - If this value is set to `true` on
    a server agent, the server will notify other servers of their intention to
    leave the peer set. **You should only set this value to `true` on server agents if
    the terminated server will never join the cluster again.**
  - If this value is set
    to `true` on a client agent and the client is configured with
    [`drain_on_shutdown`][], the client will drain its workloads before shutting
    down.

- `limits` - A nested object that configures limits that are enforced by the
  agent. The following parameters are available:

  - `https_handshake_timeout` `(string: "5s")` - Configures the limit for how
    long the HTTPS server in both client and server agents will wait for a
    client to complete a TLS handshake. This should be kept conservative as it
    limits how many connections an unauthenticated attacker can open if
    [`tls.http = true`][tls] is being used (strongly recommended in
    production). Default value is `5s`. `0` disables HTTP handshake timeouts.
    (Norca) It also bounds the `429` answer to an HTTPS connection over
    `http_max_conns_per_client`, see below.

  - `http_max_conns_per_client` `(int: 100)` - Configures a limit of how many
    concurrent TCP connections a single client IP address is allowed to open to
    the agent's HTTP server. This affects the HTTP servers in both client and
    server agents. Default value is `100`. `0` disables HTTP connection limits.
    **An IPv6 client is counted by its /64** (Norca): a host has a whole /64 to
    connect from, so all addresses of a /64 share one limit. IPv4 and
    IPv4-mapped IPv6 addresses are counted by the address.
    **A connection that a request took over counts until it is closed**
    (Norca): the WebSocket of `alloc exec`, from the CLI or the web UI, keeps
    its place in the limit. Exec sessions that reach the agent from one
    address, for example through one proxy or from behind one NAT, share the
    limit with the other requests of that address.
    **A connection over the limit is answered with `429 Too Many Requests`
    and closed** (Norca), for HTTPS after the TLS handshake: the client has
    `https_handshake_timeout` for the handshake and the answer together (5
    seconds when that timeout is `0`), and is closed when it is over. The
    answer is HTTP/1.1; the handshake of such a connection offers only
    `http/1.1`. When more than 10 such answers a second are due (after a
    burst of 100), or for HTTPS more than 100 are on their way at a time,
    the connection is closed without an answer.

  - `exec_max_frame_bytes` `(int: 1048576)` - (Norca) The largest input frame
    of an [`alloc exec`](/docs/commands/alloc/exec) session that the agent
    reads from the client, in bytes: one WebSocket message, a JSON object with
    the input in base64, so about three quarters of it are input. A session
    that sends a larger frame is closed with the WebSocket status `1009`
    (message too big), and the exec ends. The frames are read while the exec
    request is still checking the ACL token, so this is what a client without
    a valid token can make the agent buffer. Default value is `1048576` (1
    MiB). `0` disables the limit; a negative value or a value under `4096`
    stops the agent at start with an error. The output of the task is not
    limited by it.
    - The `norca alloc exec` command sends its input in frames of at most
      about 2.7 KiB, so it is never affected.
    - The web UI sends a paste as one frame: under the default, a paste of up
      to about 768 KiB goes through.

  - `rpc_handshake_timeout` `(string: "5s")` - Configures the limit for how
    long servers will wait after a client TCP connection is established before
    they complete the connection handshake. When TLS is used, the same timeout
    applies to the TLS handshake separately from the initial protocol
    negotiation. All Norca clients should perform this immediately on
    establishing a new connection. This should be kept conservative as it
    limits how many connections an unauthenticated attacker can open if
    TLS is being used to authenticate clients (strongly recommended in
    production). When `tls.rpc` is true on servers, this limits how long the
    connection and associated goroutines will be held open before the client
    successfully authenticates. Default value is `5s`. `0` disables RPC handshake
    timeouts.

  - `rpc_max_conns_per_client` `(int: 100)` - Configures a limit of how
    many concurrent TCP connections a single source IP address is allowed
    to open to a single server. Client agents do not accept RPC TCP connections
    directly and therefore are not affected. It affects both clients connections
    and other server connections.
    - **An IPv6 source is counted by its /64** (Norca), for the streaming
      connections too: all addresses of a /64 share one limit. IPv4 and
      IPv4-mapped IPv6 addresses are counted by the address.
    - The port of the [system bus](/docs/configuration/bus) has the same limit,
      counted for itself.
    - Norca clients multiplex many RPC calls over a
      single TCP connection, except for streaming endpoints such as [log
      streaming][log-api] which require their own connection when routed through
      servers.
    - A server needs at least 2 TCP connections (1 Raft, 1 RPC) per peer
      server of the region. Servers also need a TCP connection
      per routed streaming endpoint concurrently in use. Only operators use streaming
      endpoints; the client code does not.
    - A reasonably low limit
      significantly reduces the ability of an unauthenticated attacker to consume
      unbounded resources by holding open many connections. You may need to
      increase this if servers connect via proxies or NAT gateways
      or similar causing many legitimate connections from a single source IP.

    Default value is `100` which is designed to support the majority of users.
    `0` disables RPC connection limits. **`26` is the minimum** as `20` connections
    are always reserved for non-streaming connections (Raft and RPC) to ensure
    streaming RPCs do not prevent normal server operation. This minimum may be
    lowered in the future when streaming RPCs no longer require their own TCP
    connection.

  - `token_read_requests_per_second` and `token_write_requests_per_second`
    `(int: 0)` - Limit the read (`GET`, `HEAD`) and the write requests of one
    ACL token on the HTTP API of a **server** (Norca). Each token has its own
    limit, by its accessor ID; **requests without a known ACL token (anonymous
    requests, unknown or expired tokens, workload identities, and every
    request while ACLs are off) are limited per client address**, so random
    tokens do not get a limit each and one client can't use up the requests
    of the others. A request over the limit
    gets `429 Too Many Requests` with a `Retry-After` header in seconds, and
    the counter `norca.http.rate_limited` (label `kind`: `read` or `write`)
    grows. `0` disables the limit. Client agents are not limited. The limits
    apply from the start of the agent.

    - **The client address** is the address of the connection: an IPv4
      address, or the /64 of an IPv6 address. `X-Forwarded-For` and similar
      headers are not read, so behind a reverse proxy or a NAT all clients
      share the limit of the proxy's address.
    - **An IPv6 client is also limited by its /48**, with 16 times the rate
      and the burst of a client, shared by all /64s of the /48. A request
      takes from both limits; one that the /48 refuses is given back to the
      /64. A /48 is a common assignment to one site, so a site whose hosts
      send from several /64s has room, while the 65536 /64s of a /48
      together get no more than 16 clients' worth of requests. IPv4 clients
      have no such second level, and requests with a known token are limited
      by the token only.
    - **At most 16384 tokens, 16384 client addresses and 16384 IPv6 /48s**
      have a limit of their own at a time. A new one beyond that takes the
      place of the least recently used one **whose limit is full**: giving
      back a full limit changes nothing for anyone, the next request starts
      with a full limit again. Only when it finds no such entry among the
      least recently used ones does the new one share a single limit with
      the others beyond the cap. A token, an address or a /48 that sends
      nothing for ten minutes is dropped **once its limit is full again**,
      so waiting gives back no more than the rate refills.
    - **Never limited:** `/v1/agent/health`, `/v1/status/leader` and
      `/v1/status/peers`, which load balancers and health checks probe.

  - `token_read_burst` and `token_write_burst` `(int: 0)` - The requests a
    token, or a client address, may send at once above its rate. `0` is the rate itself (at least
    1). The burst of an IPv6 /48 is 16 times this value.

  - `parse_max_memory` `(string: "512MiB")` <a id="parse_max_memory"></a> - (Norca) An
    agent parses each job file and each file of external services that a request
    brings ([`/v1/jobs/parse`](/docs/api/jobs#parse-job),
    [`/v1/service/external/parse`](/docs/api/external-services#parse-and-format)) in a
    process of its own, so a file that needs too much ends its request and not
    the agent. This is the memory of one such process, at least `"64MiB"`. With the default, a usual job file of
    3 MB still fits. On systems other than Linux a process may take more for a moment.

    The four `parse_max_*` limits count on the agent that gets the request, a server or a client.
    **None of them can be turned off**, and the agent does not start with a value that is not allowed.
    A new value counts after a restart of the agent.

  - `parse_max_time` `(string: "10s")` - (Norca) How long one file may take. A request
    waits up to twice this time for its turn, and gets `429 Too Many Requests` after that.

  - `parse_max_concurrent` `(int: 4)` - (Norca) How many files the agent parses at the
    same time. **All together may take this number times `parse_max_memory`**, and two threads each.

  - `parse_max_request_size` `(string: "8MiB")` - (Norca) The largest request with a file. The
    answer may be four times as large.

- `log_level` `(string: "INFO")` - Specifies the verbosity of logs the Norca
  agent will output. Valid log levels include `WARN`, `INFO`, or `DEBUG` in
  increasing order of verbosity.

- `log_include_location` `(bool: false)` - Include file and line information in
  each log line.

- `log_json` `(bool: false)` - Output logs in a JSON format. The layout of
  the log lines and their keys are described in
  [Logging](/docs/operations/logging).

- `log_file` `(string: "")` - Specifies the path for logging. If the path
  does not include a filename, the filename defaults to `norca.log`. This
  setting can be combined with `log_rotate_bytes` and `log_rotate_duration` for
  a fine-grained log rotation control.

- `log_rotate_bytes` `(int: 0)` - Specifies the number of bytes that should be
  written to a log before it needs to be rotated. Unless specified, there is no
  limit to the number of bytes that can be written to a log file.

- `log_rotate_duration` `(duration: "24h")` - Specifies the maximum duration a
  log should be written to before it needs to be rotated. Must be a duration
  value such as `30s`.

- `log_rotate_max_files` `(int: 0)` - Specifies the maximum number of older
  log file archives to keep, not including the log file currently being
  written. If set to `0` no files are ever deleted.

  > [!NOTE]
  > Note that the total number
  > of log files, for each of `stderr` and `stdout`, will be 1 greater than the
  > `log_rotate_max_files` value.

- `name` `(string: [hostname])` - Specifies the name of the local node. This
  value is used to identify individual agents. **When specified on a server, the
  name must be unique within the region.**

- `plugin_dir` `(string: "[data_dir]/plugins")` - Specifies the directory to
  use for looking up plugins. By default, this is the top-level
  [data_dir](#data_dir) suffixed with "plugins", like `"/opt/norca/plugins"`.
  This must be an absolute path.

- `plugin` `(`[`Plugin`]`: nil)` - Specifies configuration for a
  specific plugin. The plugin block may be repeated, once for each plugin being
  configured. The key of the block is the plugin's executable name relative to
  the [plugin_dir](#plugin_dir).

- `ports` `(Port: see below)` - Specifies the network ports used for different
  services required by the Norca agent.

  - `http` - The port used to run the HTTP server.

  - `rpc` - The port used for internal RPC communication between
    agents and servers, and for inter-server traffic for the consensus algorithm
    (raft).

  - `serf` - The port used for the gossip protocol for cluster
    membership. Both TCP and UDP should be routable between the server nodes on
    this port.

  - `bus` - (Norca) The port of the client connections of the
    [system bus](/docs/configuration/bus) of a server: nodes and ACL tokens
    with bus rights connect to it.

  - `bus_cluster` - (Norca) The port of the routes of the system bus between
    the servers of a region. It should be routable between the server nodes.

  - `bus_leafnode` - (Norca) The port of the leaf nodes of the system bus
    ([change data capture](/docs/features/change-data-capture#through-a-leaf-node)),
    used when `server { bus { leafnodes { enabled = true } } }`.

    The default values are:

    ```hcl
    ports {
      http        = 4646
      rpc         = 4647
      serf        = 4648
      bus          = 4649
      bus_cluster  = 4650
      bus_leafnode = 4652
    }
    ```

- `region` `(string: "global")` - Specifies the region the Norca agent is a
  member of. A region typically maps to a geographic region, for example `us`,
  with potentially multiple availability zones, which map to
  [datacenters](#datacenter) such as `us-west` and `us-east`. **Every region
  is its own cluster:** the servers of a region join only each other, and a
  request for another region is refused. A region name may not contain `/` or
  NUL (`Region contains invalid characters (null or '/')`): it names the
  server TLS names, URL paths and the [region files](/docs/rigger/stack-language#values-per-region)
  of Rigger.

  > [!CAUTION]
  > Changing the `region` of an agent with data stored in its
  > `data_dir` may result in overwrite and data loss in the new region so avoid
  > modifying this value after the agent starts. If you must change it, make sure
  > no local state remains from the previous region before running the agent
  > again.

- `server` `(`[`Server`]`: nil)` - Specifies configuration which is specific
  to the Norca server.

- `syslog_facility` `(string: "LOCAL0")` - Specifies the syslog facility to
  write to. This has no effect unless `enable_syslog` is true.

- `tls` `(`[`TLS`][tls]`: nil)` - Specifies configuration for TLS.

- `vault` `(`[`Vault`]`: nil)` - Specifies configuration for
  connecting to Vault.

## Configuration Reload

You can send the Norca process a `SIGHUP` signal to reload a limited subset of
its configuration. The fields that currently support reloading are:

- [`log_level`](#log_level): the log level is reloaded but not any other
  logging configuration value.
- [`tls`][tls-reload]: note this only reloads the TLS configuration between
  Norca agents (servers and clients), and not the TLS configuration for
  communication with Consul or Vault.
- [`vault`][vault-reload]: note this only reloads the TLS configuration
  between Norca and Vault, but not other configuration values.

**In order to reload any other configuration values, you must restart the Norca
agent.**

> [!WARNING]
> If the Norca agent receives a `SIGHUP` during initialization, it may crash.
> Ensure that the Norca agent is able to receive RPC traffic
> before attempting to reload its configuration.

## Examples

### Custom Region and Datacenter

This example shows configuring a custom region and data center for the Norca
agent:

```hcl
region     = "europe"
datacenter = "ams"
```

### Enable CORS

This example shows how to enable CORS on the HTTP API endpoints:

```hcl
http_api_response_headers {
  "Access-Control-Allow-Origin" = "*"
}
```

[`acl`]: /docs/configuration/acl/ 'Norca Agent ACL Configuration'
[`client`]: /docs/configuration/client/ 'Norca Agent client Configuration'
[`consul`]: /docs/configuration/consul/ 'Norca Agent consul Configuration'
[`plugin`]: /docs/configuration/plugin/ 'Norca Agent Plugin Configuration'
[`server`]: /docs/configuration/server/ 'Norca Agent server Configuration'
[tls]: /docs/configuration/tls/ 'Norca Agent tls Configuration'
[`vault`]: /docs/configuration/vault/ 'Norca Agent vault Configuration'
[go-sockaddr/template]: https://godoc.org/github.com/hashicorp/go-sockaddr/template
[log-api]: /docs/api/client#stream-logs
[hcl]: https://github.com/hashicorp/hcl 'HashiCorp Configuration Language'
[tls-reload]: /docs/configuration/tls#tls-configuration-reloads
[vault-reload]: /docs/configuration/vault#vault-configuration-reloads
[`drain_on_shutdown`]: /docs/configuration/client#drain_on_shutdown
