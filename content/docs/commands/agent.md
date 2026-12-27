---
title: "Command: agent"
linkTitle: "agent"
description: "The agent command is the main entrypoint to running a Norca client or server."
upstream:
  path: "website/content/docs/commands/agent.mdx"
---

The agent command is the heart of Norca: it runs the agent that handles client
or server functionality, including exposing interfaces for client consumption
and running jobs.

Due to the power and flexibility of this command, the Norca agent is documented
in its own section. See the [Norca agent](/docs/operations/nomad-agent) page and the
[Configuration](/docs/configuration) documentation section for more information on how to use this command and the
options it has.

> [!NOTE]
> If you are running Norca on Linux, you'll need to run client agents
> as root (or with `sudo`) so that cpuset accounting and network namespaces work
> correctly.

## Command-line Options

A subset of the available Norca agent configuration can optionally be passed in
via CLI arguments. The `agent` command accepts the following arguments:

- `-alloc-dir=<path>`: Equivalent to the Client [alloc_dir] config
  option.

- `-acl-enabled`: Equivalent to the ACL [enabled] config option.

- `-bind=<address>`: Equivalent to the [bind_addr] config option.

- `-bootstrap-expect=<num>`: Equivalent to the
  [bootstrap_expect] config option.

- `-client`: Enable client mode on the local agent.

- `-config=<path>`: Specifies the path to a configuration file or a directory of
  configuration files to load. Can be specified multiple times.

  (Norca) **Keep the configuration in a directory of its own**, such as `/etc/norca.d`: that
  one is [hidden](/docs/configuration/client#chroot_env-parameters) from the tasks of the
  `exec` and `java` drivers. On Linux the agent warns at its start about each file in a
  directory that other programs use too, such as `/etc/norca.hcl`, that has a secret in it,
  such as a token or the `encrypt` key. A task of `exec` or `java` that runs as `root` can
  read such a file whatever its mode is. Tasks of `raw_exec` and `exec2` have no chroot, so
  give the file the mode 0600 too.

- `-consul-address=<addr>`: Equivalent to the [address] config option.

- `-consul-auth=<auth>`: Equivalent to the [auth] config option.

- `-consul-auto-advertise`: Equivalent to the [auto_advertise] config option.

- `-consul-ca-file=<path>`: Equivalent to the [ca_file] config option.

- `-consul-cert-file=<path>`: Equivalent to the [cert_file] config option.

- `-consul-checks-use-advertise`: Equivalent to the [checks_use_advertise]
  config option.

- `-consul-client-auto-join`: Equivalent to the [client_auto_join] config
  option.

- `-consul-client-service-name=<name>`: Equivalent to the [client_service_name]
  config option.

- `-consul-client-http-check-name=<name>`: Equivalent to the
  [client_http_check_name] config option.

- `-consul-key-file=<path>`: Equivalent to the [key_file] config option.

- `-consul-server-service-name=<name>`: Equivalent to the [server_service_name]
  config option.

- `-consul-server-http-check-name=<name>`: Equivalent to the
  [server_http_check_name] config option.

- `-consul-server-serf-check-name=<name>`: Equivalent to the
  [server_serf_check_name] config option.

- `-consul-server-rpc-check-name=<name>`: Equivalent to the
  [server_rpc_check_name] config option.

- `-consul-server-auto-join`: Equivalent to the [server_auto_join] config
  option.

- `-consul-ssl`: Equivalent to the [ssl] config option.

- `-consul-token=<token>`: Equivalent to the [token] config option.

- `-consul-verify-ssl`: Equivalent to the [verify_ssl] config option.

- `-data-dir=<path>`: Equivalent to the [data_dir] config option.

- `-dc=<datacenter>`: Equivalent to the [datacenter] config option.

- `-dev`: Start the agent in development mode. This enables a pre-configured
  dual-role agent (client + server) which is useful for developing or testing
  Norca. No other configuration is required to start the agent in this mode.

- `-dev-connect`: Start the agent in development mode, but bind to a public
  network interface rather than localhost for using Consul Connect. This mode
  is supported only on Linux as root.

- `-encrypt`: Set the Serf encryption key. Equivalent to the server
  [`encrypt`](/docs/configuration/server#encrypt) config option.

- `-join=<address>`: Address of another agent to join upon starting up. This can
  be specified multiple times to specify multiple agents to join.

- `-log-level=<level>`: Equivalent to the [log_level] config option.

- `-log-include-location`: Equivalent to the [log_include_location] config option.

- `-log-json`: Equivalent to the [log_json] config option.

- `-meta=<key=value>`: Equivalent to the Client [meta] config option.

- `-network-interface=<interface>`: Equivalent to the Client
  [network_interface] config option.

- `-network-speed=<mbits>`: The link speed of the fingerprinted network
  interface in MBits. Overrides the detected speed. Equivalent to the Client
  [`network_speed`](/docs/configuration/client#network_speed) config option.

- `-node=<name>`: Equivalent to the [name] config option.

- `-node-class=<class>`: Equivalent to the Client [node_class]
  config option.

- `-node-pool=<node-pool>`: Equivalent to the Client [node_pool]
  config option.

- `-plugin-dir=<path>`: Equivalent to the [plugin_dir] config option.

- `-region=<region>`: Equivalent to the [region] config option.

- `-rejoin`: Equivalent to the [rejoin_after_leave] config option.

- `-retry-interval`: Equivalent to the [retry_interval] config option.

- `-retry-join`: Similar to `-join` but allows retrying a join if the first
  attempt fails.

  ```shell
  $ norca agent -retry-join "127.0.0.1:4648"
  ```

  **`retry-join` can be defined as a command line flag only for servers. Clients
  can configure `retry-join` only in configuration files.**

- `-retry-max`: Similar to the [retry_max] config option.

- `-server`: Enable server mode on the local agent.

- `-servers=<host:port>`: Equivalent to the Client [servers] config
  option.

- `-state-dir=<path>`: Equivalent to the Client [state_dir] config
  option.

- `-vault-enabled`: Whether to enable or disable Vault integration.

- `-vault-address=<addr>`: The address to communicate with Vault.

- `-vault-token=<token>`: The Vault token used to derive tokens. Only needs to
  be set on Servers. Overrides the Vault token read from the `VAULT_TOKEN`
  environment variable.

- `-vault-create-from-role=<role>`: The role name to create tokens for tasks
  from.

- `-vault-ca-file=<path>`: Path to a PEM-encoded CA cert file used to verify the
  Vault server SSL certificate.

- `-vault-ca-path=<path>`: Path to a directory of PEM-encoded CA cert files used
  to verify the Vault server SSL certificate.

- `-vault-cert-file=<path>`: The path to the certificate for Vault communication.

- `-vault-key-file=<path>`: The path to the private key for Vault communication.

- `-vault-namespace=<namespace>`: The Vault namespace used for the integration.
  **Required for servers and clients.** Overrides the Vault namespace read from the
  `VAULT_NAMESPACE` environment variable.

- `-vault-tls-skip-verify`: A boolean that determines whether to skip SSL
  certificate verification.

- `-vault-tls-server-name=<name>`: Used to set the SNI host when connecting to
  Vault over TLS.

[address]: /docs/configuration/consul#address
[alloc_dir]: /docs/configuration/client#alloc_dir
[auth]: /docs/configuration/consul#auth
[auto_advertise]: /docs/configuration/consul#auto_advertise
[bind_addr]: /docs/configuration#bind_addr
[bootstrap_expect]: /docs/configuration/server#bootstrap_expect
[ca_file]: /docs/configuration/consul#ca_file
[cert_file]: /docs/configuration/consul#cert_file
[checks_use_advertise]: /docs/configuration/consul#checks_use_advertise
[client_auto_join]: /docs/configuration/consul#client_auto_join
[client_http_check_name]: /docs/configuration/consul#client_http_check_name
[client_service_name]: /docs/configuration/consul#client_service_name
[configuration]: /docs/configuration/
[data_dir]: /docs/configuration#data_dir
[datacenter]: /docs/configuration#datacenter
[enabled]: /docs/configuration/acl#enabled
[key_file]: /docs/configuration/consul#key_file
[log_include_location]: /docs/configuration#log_include_location
[log_json]: /docs/configuration#log_json
[log_level]: /docs/configuration#log_level
[meta]: /docs/configuration/client#meta
[name]: /docs/configuration#name
[network_interface]: /docs/configuration/client#network_interface
[node_class]: /docs/configuration/client#node_class
[node_pool]: /docs/configuration/client#node_pool
[nomad agent]: /docs/operations/nomad-agent/
[plugin_dir]: /docs/configuration#plugin_dir
[region]: /docs/configuration#region
[rejoin_after_leave]: /docs/configuration/server#rejoin_after_leave
[retry_interval]: /docs/configuration/server#retry_interval
[retry_max]: /docs/configuration/server#retry_max
[server_auto_join]: /docs/configuration/consul#server_auto_join
[server_http_check_name]: /docs/configuration/consul#server_http_check_name
[server_rpc_check_name]: /docs/configuration/consul#server_rpc_check_name
[server_serf_check_name]: /docs/configuration/consul#server_serf_check_name
[server_service_name]: /docs/configuration/consul#server_service_name
[servers]: /docs/configuration/client#servers
[ssl]: /docs/configuration/consul#ssl
[state_dir]: /docs/configuration/client#state_dir
[token]: /docs/configuration/consul#token
[verify_ssl]: /docs/configuration/consul#verify_ssl
