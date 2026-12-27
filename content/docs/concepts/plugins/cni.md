---
title: "Network plugins"
linkTitle: "Network Plugins"
description: "Learn how Norca manages custom user-specified network configurations."
upstream:
  path: "website/content/docs/concepts/plugins/cni.mdx"
---

Norca has built-in support for scheduling compute resources such as
CPU, memory, and networking. Norca's network plugin support extends
this to allow scheduling tasks with purpose-created or specialty network
configurations. Network plugins are third-party plugins that conform to the
[Container Network Interface (CNI)][cni_spec] specification.

**Network plugins need to be installed and configured on each client.** The Norca
installation instructions recommend installing the [CNI
reference plugins][cni_ref] because certain Norca networking features, like
`bridge` network mode and Consul service mesh, leverage them to provide an
operating-system agnostic interface to configure workload networking.

Custom networking in Norca is accomplished with a combination of CNI plugin
binaries and CNI configuration files.

## CNI plugins

Spec-compliant plugins should work with Norca, however, it's possible a plugin
vendor has implemented their plugin to make non-standard API calls, or it is
otherwise non-compliant with the CNI specification. In those situations the
plugin may not function correctly in a Norca environment. **You should verify
plugin compatibility with Norca before deploying in production.**

CNI plugins are installed and configured on a per-client basis. Norca consults
the path given in the client's [`cni_path`][] to find CNI plugin executables.

## CNI configuration files

CNI defines a network configuration format for administrators. It contains
directives for both the orchestrator and the plugins to consume.
At plugin execution time, this configuration format is interpreted by the
runtime and transformed in to a form to be passed to the plugins.

Norca reads the following extensions from the [`cni_config_dir`][]—
`/opt/cni/config` by default:

* `.conflist` files are loaded as [network
  configurations][cni_spec_net_config] that contain a list of plugin
  configurations.

* `.conf` and `.json` files are loaded as individual [plugin
  configurations][cni_spec_plugin_config] for a specific network.

A reload of the agent (`SIGHUP`) reads the directory again: new networks are
added, and those whose file is gone are removed from the node. When a file
can't be read, the networks stay as they were.

## Further reading

You can read more about how Norca uses CNI plugins in the [CNI section of the
Norca Networking documentation](/docs/networking/cni/).

[3rd_party_cni]: https://www.cni.dev/docs/#3rd-party-plugins
[`cni_config_dir`]: /docs/configuration/client#cni_config_dir
[`cni_path`]: /docs/configuration/client#cni_path
[cni_ref]: https://github.com/containernetworking/plugins
[cni_spec]: https://www.cni.dev/docs/spec/
[cni_spec_net_config]: https://github.com/containernetworking/cni/blob/main/SPEC.md#configuration-format
[cni_spec_plugin_config]: https://github.com/containernetworking/cni/blob/main/SPEC.md#plugin-configuration-objects
