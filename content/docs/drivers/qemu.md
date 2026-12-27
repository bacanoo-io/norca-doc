---
title: "QEMU Driver"
linkTitle: "Drivers: QEMU"
description: "The QEMU task driver is used to run virtual machines using QEMU/KVM."
upstream:
  path: "website/content/docs/drivers/qemu.mdx"
---

Name: `qemu`

The `qemu` driver provides a generic virtual machine runner. QEMU can utilize
the KVM kernel module to utilize hardware virtualization features and provide
great performance. Currently the `qemu` driver can map a set of ports from the
host machine to the guest virtual machine, and provides configuration for
resource allocation.

The `qemu` driver can execute any regular `qemu` image (e.g. `qcow`, `img`,
`iso`), and is currently invoked with `qemu-system-x86_64`.

**The driver requires the image to be accessible from the Norca client via the
[`artifact` downloader](/docs/job-specification/artifact/).**

## Task Configuration

```hcl
task "webservice" {
  driver = "qemu"

  config {
    image_path        = "/path/to/my/linux.img"
    accelerator       = "kvm"
    graceful_shutdown = true
    args              = ["-nodefaults", "-nodefconfig"]
  }
}
```

The `qemu` driver supports the following configuration in the job spec:

- `image_path` - The path to the downloaded image. In most cases this will just
  be the name of the image. However, if the supplied artifact is an archive that
  contains the image in a subfolder, the path will need to be the relative path
  (`subdir/from_archive/my.img`). A relative path is relative to the task directory.

- `format` - (Optional) (Norca) The format of the image, such as `raw` or `qcow2`. Without
  it QEMU finds it out from the image. **Required when the operator has set
  [`image_paths`](#image_paths)**, which also limits the formats.

- `drive_interface` - (Optional) This option defines on which type of interface
  the drive is connected. Available types are: `ide`, `scsi`, `sd`, `mtd`,
  `floppy`, `pflash`, `virtio` and `none`. Default is `ide`.

- `accelerator` - (Optional) The type of accelerator to use in the invocation.
  If the host machine has `qemu` installed with KVM support, users can specify
  `kvm` for the `accelerator`. Default is `tcg`. The value is one of `hax`, `hvf`,
  `kvm`, `mshv`, `nitro`, `nvmm`, `tcg`, `whpx` and `xen`, or several of them with a
  colon in between, such as `kvm:tcg`: QEMU then uses the first one that works.

- `graceful_shutdown` `(bool: false)` - Using the [qemu
  monitor](https://en.wikibooks.org/wiki/QEMU/Monitor), send an ACPI shutdown
  signal to virtual machines rather than simply terminating them. This emulates
  a physical power button press, and gives instances a chance to shut down
  cleanly. **If the VM is still running after `kill_timeout`, it will be
  forcefully terminated.** This feature uses a Unix socket that is placed within
  the task directory and operating systems may impose a limit on how long these
  paths can be. **This feature is currently not supported on Windows.**

- `guest_agent` `(bool: false)` - Enable support for the [QEMU Guest
  Agent](https://wiki.qemu.org/Features/GuestAgent) for this virtual machine.
  This will add the necessary virtual hardware and create a `qa.sock` file in
  the task's working directory for interacting with the agent. **The QEMU Guest
  Agent must be running in the guest VM.** **This feature is currently not
  supported on Windows.**

- `port_map` - (Optional) A key-value map of port labels.

  ```hcl
  config {
    # Forward the host port with the label "db" to the guest VM's port 6539.
    port_map {
      db = 6539
    }
  }
  ```

- `args` - (Optional) A list of strings that is passed to QEMU as command line
  options. (Norca) Refused on a node whose plugin has `image_paths` but no
  `args_allowlist`.

## Examples

A simple config block to run a `qemu` image:

```
task "virtual" {
  driver = "qemu"

  config {
    image_path  = "local/linux.img"
    accelerator = "kvm"
    args        = ["-nodefaults", "-nodefconfig"]
  }

  # Specifying an artifact is required with the "qemu"
  # driver. This is the mechanism to ship the image to be run.
  artifact {
    source = "https://internal.file.server/linux.img"

    options {
      checksum = "md5:123445555555555"
    }
  }
}
```

## Capabilities

The `qemu` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation |
| -------------------- | -------------- |
| `norca alloc signal` | false          |
| `norca alloc exec`   | false          |
| filesystem isolation | image          |
| network isolation    | none           |
| volume mounting      | none           |

## Client Requirements

- The `qemu` driver requires QEMU to be installed and in your system's `$PATH`.
- **The task must also specify at least one artifact to download**, as this is the only
  way to retrieve the image being run.

## Client Attributes

The `qemu` driver will set the following client attributes:

- `driver.qemu` - Set to `1` if QEMU is found on the host node. Norca determines
  this by executing `qemu-system-x86_64 -version` on the host and parsing the output
- `driver.qemu.version` - Version of `qemu-system-x86_64`, ex: `2.4.0`

Here is an example of using these properties in a job file:

```hcl
job "docs" {
  # Only run this job where the qemu version is higher than 1.2.3.
  constraint {
    attribute = "${attr.driver.qemu.version}"
    operator  = ">"
    value     = "1.2.3"
  }
}
```

## Plugin Options

(Norca) The [Norca deployer](/docs/deployer/configuration#driver-options) writes these
options from `driver_options` of its plan.

```hcl
plugin "qemu" {
  config {
    image_paths    = ["/mnt/image/paths"]
    args_allowlist = ["-smp", "-nodefaults"]
  }
}
```

- `image_paths` (`[]string`: `[]`) - Specifies the host paths the QEMU
  driver is allowed to load images from, beside the images in the allocation. (Norca)
  When it is set:
  - **Every task has to give the [`format`](#format) of its image**, and only `raw`,
    `vdi`, `vhdx` and `vpc` are allowed, because an image of another format can name
    further files. Convert it with `qemu-img convert -O raw`.
  - A task can have [`args`] only when `args_allowlist` is set too, because an argument can
    name another image.
- `args_allowlist` (`[]string`: `[]`) - Specifies the command line
  flags that the [`args`] option is permitted to pass to QEMU. If
  unset, **a job submitter can pass any command line flag into QEMU**,
  including flags that provide the VM with access to host devices such
  as USB drives. Refer to the [QEMU documentation] for the available
  flags. When it is set, every entry of `args` has to be an allowed flag or the value
  of one.

  (Norca) **An option on the list is allowed with every value.** One that opens files, such
  as `-drive`, `-blockdev`, `-hda`, `-cdrom`, `-kernel`, `-fsdev` or `-readconfig`, lets a
  job use any file that the user of the task can open, also outside of `image_paths`. Leave
  these out when `image_paths` is to hold.

(Norca) **With `image_paths` or `args_allowlist` set, QEMU gets only the environment
variables that begin with `NORCA_`**, and none that the job sets with
[`env`](/docs/job-specification/env), a `template` or a secret, because a variable can make
a program load other code. The log of the client names those that are left out. The guest
never sees the variables of QEMU: give it values through a file, such as one in its image.

## Resource Isolation

Norca uses QEMU to provide full software virtualization for virtual machine
workloads. Norca can use QEMU KVM's hardware-assisted virtualization to deliver
better performance.

Virtualization provides the highest level of isolation for workloads that
require additional security, and resource use is constrained by the QEMU
hypervisor rather than the host kernel. VM network traffic still flows through
the host's interface(s).

> [!IMPORTANT]
> Note that **the strong isolation provided by virtualization only applies
> to the workload once the VM is started.** Operators should use the
> `args_allowlist` and `image_paths` options to prevent job submitters from accessing
> devices and resources they are not allowed to access.

[`args`]: /docs/drivers/qemu#args
[QEMU documentation]: https://www.qemu.org/docs/master/system/invocation.html
