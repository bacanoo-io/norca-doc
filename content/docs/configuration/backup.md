---
title: "backup Block"
linkTitle: "backup"
description: "The \"backup\" block configures the scheduled, encrypted backups of a region's state and keyring into S3-compatible stores and directories."
---

**Placement:** `server -> backup`

The `backup` block configures the scheduled backups that the leader of a
region takes of the Raft state and the keyring into one or more
S3-compatible stores (AWS S3, RustFS, MinIO and other stores with the S3
API) and directories of the servers' filesystem. **Every object is encrypted
with [age](https://github.com/FiloSottile/age) public keys before it is
written.** See
[Backup and restore](/docs/features/backup-restore) for the concepts and
[Backup and restore operations](/docs/operations/backup-restore) for a
runbook.

```hcl
server {
  backup {
    enabled  = true
    schedule = "0 * * * *" # hourly, cron syntax, UTC

    destination "rustfs" {
      type             = "s3"
      endpoint         = "http://10.0.0.10:9000"
      bucket           = "norca-backup"
      prefix           = "norca/${region}"
      region           = "us-east-1"
      force_path_style = true
      credentials_file = "/etc/norca.d/backup-credentials"
    }

    encryption {
      recipients = ["age1..."]
    }

    retention {
      keep_hourly  = 24
      keep_daily   = 7
      keep_weekly  = 4
      keep_monthly = 3
    }
  }
}
```

- The block is read on every server, but **only the leader takes scheduled
  backups.**
- Manual backups, browsing and restores need a `destination` and the
  `encryption` block, not `enabled`.
- The block is applied again on a
  configuration reload (`SIGHUP`), and `norca config validate` checks it as the
  agent does when it starts.

## `backup` Parameters

- `enabled` `(bool: false)` - Starts the scheduled backups on the leader. At
  least one `destination` is required when it is `true`.

- `interval` `(string: "1h")` - The time between two scheduled backups, as a
  duration of at least `1m`. The scheduled times are aligned to the Unix epoch
  and shifted by the region's `jitter` offset. Mutually exclusive with
  `schedule`.

- `schedule` `(string: "")` - A cron expression, evaluated in UTC, for the
  scheduled times, for example `"0 */6 * * *"`. Mutually exclusive with
  `interval`. An expression that has no time to come (`"0 0 30 2 *"`, a past
  year) is refused when the agent starts.

  `interval` and `schedule` are one setting: when several configuration
  files are merged, a later file that sets one of them replaces the other
  one of an earlier file. Both in one file is an error.

- `jitter` `(string: "5m")` - The upper bound of a per-region offset of the
  scheduled times. The offset is derived from the region name, so a region
  always backs up at the same minutes and regions that share a store don't
  upload at the same time. `"0s"` turns the offset off.

- `timeout` `(string: "1h")` - The maximum duration of a whole backup run.

- `retry_interval` `(string: "10m")` - The wait after a failed scheduled
  backup before it is tried again. One that failed because of a panic of the server is not
  tried again: the next one is that of the schedule.

- `part_size` `(string: "16MiB")` - The part size of the multipart upload,
  between `5MiB` and `5GiB`. The default allows objects of up to 160 GB.

- `upload_concurrency` `(int: 4)` - The number of parts buffered and uploaded
  in parallel, between 1 and 64. The memory used by an upload is
  `part_size` times `upload_concurrency`.

- `include_keyring` `(bool: true)` - Adds the keyring (the root keys of
  Variables and workload identities) and the key of the built-in secret store
  to every backup. **Without them the Variables and secrets of a restored
  backup can't be decrypted in a new cluster.**

- `prefer_observer` `(bool: false)` - The leader asks an
  [observer server](/docs/configuration/server#role) to take the scheduled and
  manual backups (Norca). The leader picks a healthy observer, the most caught
  up first; the observer takes the snapshot from its own copy of the state,
  uploads the backup and returns its record, which the leader writes to Raft
  and applies the retention to. An observer takes a backup only when its
  `backup` block names the same destinations, encryption and signing key as the
  leader's (compared by a fingerprint, credentials excluded) and its keyring is
  ready;
  **an observer without a matching `backup` block never takes one.** The leader
  takes the backup itself when no observer can, when the observer's backup
  fails, and always for the automatic backup before a full restore. The
  record says which server took a backup (`TakenBy`). With a `directory`
  destination the observer writes to its own mount, so the directory must be
  shared storage, as for leader changes.

- `verify_checksum` `(bool: false)` - Downloads every uploaded object again
  and compares its SHA-256 checksum. Without it only the size of the uploaded
  object is verified.

- `browse_cache_ttl` `(string: "5m")` - How long a backup that was downloaded
  and decrypted for browsing stays loaded in the memory of the server. `"0s"`
  disables the cache.

- `require_approval` `(bool: true)` - Requires a second administrator to
  approve every full restore. **Two-person approval is mandatory, so this value
  can't be set to `false`.**

- `approval_ttl` `(string: "1h")` - How long a full restore request waits for
  its approval, between `1m` and `168h`.

- `destination` <code>([Destination](#destination-parameters))</code> - An
  S3-compatible store or a directory, labeled with its name. Can be repeated,
  and both types can be mixed: every backup is written to all destinations in
  parallel, and **one failing destination does not stop the others.**

- `encryption` <code>([Encryption](#encryption-parameters))</code> - The
  client-side encryption of the backups. **Required as soon as a destination is
  configured.**

- `retention` <code>([Retention](#retention-parameters))</code> - Which
  backups the leader keeps.

- `signing` <code>([Signing](#signing-parameters))</code> - Signs every backup,
  and checks who signed a backup that the region has no record of.

### `destination` Parameters

```hcl
destination "aws" {
  bucket = "company-norca-backup"
  region = "eu-central-1"
  sse    = "aws:kms"
}

destination "nfs" {
  type = "directory"
  path = "/mnt/norca-backup"
}
```

The parameters of both types:

- `type` `(string: "s3")` - The type of the destination: `"s3"` for AWS S3
  and S3-compatible stores, `"directory"` for a directory of the servers'
  filesystem.

- `prefix` `(string: "norca/${region}")` - The prefix of the backups: the
  object prefix in the bucket, or the subdirectory below `path`. `${region}`
  is the only interpolation; it keeps the backups of regions that share a
  store apart. A directory destination rejects a prefix with `..`.

- `encryption` <code>([Encryption](#encryption-parameters))</code> - Overrides
  the client-side encryption for this destination, for example a disaster
  recovery copy encrypted for other recipients.

- `prune` `(bool: true)` - Lets the retention, and `norca operator backup
  delete`, delete backups on this destination. Turn it off where the servers
  may only write, and expire the objects with lifecycle rules of the store or
  a cleanup job of the file server. A new leader also removes what an
  unfinished backup left on a destination with `prune`: objects that have
  neither a manifest nor a record, once they are older than two `timeout`s.

#### `type = "directory"`

- `path` `(string: <required>)` - The absolute path of the directory. Norca
  creates it, and the folders below it, if they don't exist. The backups are
  in `<path>/<prefix>/<yyyy>/<mm>/<dd>/<backup ID>/`, with `latest.json` in
  `<path>/<prefix>/`: the same layout as in a bucket.

> [!WARNING]
> Backups are taken by the leader of the region, and the leader changes. A
> `directory` destination therefore only works if its `path` is **the same
> storage on every server of the region**: a shared mount (NFS, SMB, a
> cluster filesystem) mounted at the same path on every server. A region with
> a single server can use a local directory. With a separate local directory
> on each server, every new leader writes its own backups and can't read,
> restore or prune those of the previous leader. Norca detects it: the new
> leader logs a warning, browsing and restoring such a backup fail with an
> error that names this requirement, and the retention keeps its record
> instead of dropping it.

- **Every file is written crash-safely:** into a temporary file in the target
  folder, which is synced to disk and then renamed; the folder is synced after
  the rename where the operating system supports it (not on Windows).
- A server
  that crashes in the middle of a backup leaves only temporary files
  (`.<name>.norca-tmp-*`), which the leader removes before its first
  scheduled backup, as it aborts the incomplete multipart uploads of a store.
- Files are created with mode `0600` and folders with `0700`; on Windows they
  inherit the access control list of `path`, so **restrict that directory to the
  account of the agent.**
- A directory destination has no download URLs, and **it
  takes none of the S3 parameters below:** `norca config validate` and the agent
  reject them.

#### `type = "s3"`

- `endpoint` `(string: "")` - The address of the store, as `host[:port]` or a
  URL. An `http://` URL disables TLS. Empty means AWS S3.

- `bucket` `(string: <required>)` - The bucket. **Norca never creates it.**

- `region` `(string: "")` - The region of the bucket. S3-compatible stores
  usually expect the region they are configured with, for example
  `"us-east-1"`.

- `force_path_style` `(bool: false)` - Uses path-style bucket addressing
  (`https://host/bucket/key`), which most S3-compatible stores need.

- `access_key`, `secret_key` `(string: "")` - Static credentials. They must be
  set together and can't be combined with `credentials_file`. The secret key
  is redacted in the output of the agent self endpoint.

- `session_token` `(string: "")` - The session token of temporary static
  credentials.

- `credentials_file` `(string: "")` - An AWS shared credentials file, for
  example:

  ```ini
  [default]
  aws_access_key_id     = norca-backup
  aws_secret_access_key = <secret key>
  ```

- `profile` `(string: "")` - The profile of the shared credentials file.

  Without static keys and without `credentials_file`, the credentials come
  from the environment of the agent (`AWS_ACCESS_KEY_ID` and
  `AWS_SECRET_ACCESS_KEY`, or `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY`), the
  default shared credentials file, and the instance profile of the machine.

- `ca_file` `(string: "")` - A PEM bundle of CAs to trust for the endpoint.

- `sse` `(string: "")` - Server-side encryption of the store: `""`,
  `"AES256"` or `"aws:kms"`. It is applied in addition to the client-side
  encryption.

- `kms_key` `(string: "")` - The KMS key of `sse = "aws:kms"`.

### `encryption` Parameters

- `mode` `(string: "age")` - The encryption mode. `"age"` is the only mode
  that can be used; `"kms"` is reserved and rejected.

- `recipients` `(array<string>: <required>)` - The age public keys
  (`age1...`) the backups are encrypted for. **The private keys (identities)
  are kept by the administrators outside the cluster** and are only needed to
  browse and restore backups.

- `kms_key` `(string: "")` - Reserved for the `kms` mode.

### `retention` Parameters

The retention follows a grandfather-father-son scheme, in UTC: the newest
backup of each of the last `keep_hourly` hours, `keep_daily` days,
`keep_weekly` ISO weeks and `keep_monthly` months is kept. **Pinned backups are
never deleted.** The leader applies the retention after every backup, and only
within the prefix of its own region.

- `keep_hourly` `(int: 24)` - Hourly backups to keep.

- `keep_daily` `(int: 14)` - Daily backups to keep.

- `keep_weekly` `(int: 8)` - Weekly backups to keep.

- `keep_monthly` `(int: 12)` - Monthly backups to keep.

- `min_keep` `(int: 3)` - The number of newest usable backups that are never
  deleted, by the retention or by hand, even if the schedule has not run for
  a long time. Backups that [lack a key](/docs/features/backup-restore#taking-a-backup)
  are counted apart, here and in the numbers above: they never push out a
  complete one.

- `keep_failed` `(int: 10)` - The number of records of failed backups to
  keep.

### `signing` Parameters

```hcl
signing {
  key_file     = "/etc/norca.d/backup-signing.key"
  trusted_keys = [<<EOT
-----BEGIN PUBLIC KEY-----
...
-----END PUBLIC KEY-----
EOT
  ]
}
```

The public keys of the `encryption` block keep a backup secret, but they do not
say who wrote it. A signature does. The block is optional. **Without signing,
write access to the store is as good as management of a cluster that is restored
from it.** [Sign the backups](/docs/operations/backup-restore#sign-the-backups)
has the steps.

- `key_file` `(string: "")` - The file with the private key (PEM) that signs
  the manifest of every backup, which has the checksums of its objects. It is a
  key of `norca rigger key generate` or `cosign generate-key-pair`, whose
  password the server reads from the environment variable `RIGGER_KEY_PASSWORD`,
  or a PKCS#8 or SEC 1 key without a password. **Every server of the region needs
  the same key**, as each of them can become the leader; a server without it
  takes backups that are not signed.

- `trusted_keys` `(array<string>: [])` - Public keys (PEM). A backup that has no
  record in the region, for example one of a lost state or of another region, is
  read only when one of these keys signed it. Without trusted keys such a backup
  is read, and every restore from it warns that its origin was not checked.
  While you change the key, list the old and the new one.

The [Norca deployer](/docs/deployer/configuration#signed-backups) uploads the key to the
servers and writes this block from `backup.signing` of its plan.

## `backup` Examples

### Two clouds

The primary destination in the same cloud, and a disaster recovery copy in
another cloud that the servers may only write to, encrypted for a separate
key that is kept offline:

```hcl
server {
  backup {
    enabled  = true
    interval = "1h"

    destination "primary" {
      bucket = "company-norca-backup-eu"
      region = "eu-central-1"
      sse    = "aws:kms"
      kms_key = "arn:aws:kms:eu-central-1:111111111111:key/example"
    }

    destination "dr" {
      endpoint         = "https://s3.other-cloud.example.com"
      bucket           = "norca-backup-dr"
      force_path_style = true
      credentials_file = "/etc/norca.d/backup-dr-credentials"
      prune            = false

      encryption {
        recipients = ["age1...dr"]
      }
    }

    encryption {
      recipients = ["age1...ops", "age1...security"]
    }
  }
}
```

### A shared directory and an off-site store

A file server mounted at the same path on every server, for fast restores,
and an S3 store in another site for disasters:

```hcl
server {
  backup {
    enabled  = true
    interval = "1h"

    destination "nfs" {
      type = "directory"
      path = "/mnt/norca-backup" # the same NFS export on every server
    }

    destination "offsite" {
      endpoint         = "https://s3.other-site.example.com"
      bucket           = "norca-backup"
      force_path_style = true
      credentials_file = "/etc/norca.d/backup-credentials"
    }

    encryption {
      recipients = ["age1...ops", "age1...security"]
    }
  }
}
```

### RustFS on the same machine

The configuration of the [single node example](/docs/getting-started/examples/02-single-node)
backs up to a RustFS store deployed with the `rustfs` module of the
[Norca registry](/docs/rigger/norca-registry); see the
[runbook](/docs/operations/backup-restore#set-up-the-store) for the steps.
