---
title: "Validate HTTP API"
linkTitle: "Validate"
description: "The /validate endpoints are used to validate object structs, fields, and types."
upstream:
  path: "website/content/api-docs/validate.mdx"
---

The `/validate` endpoints are used to validate object structs, fields, and
types.

## Validate Job

This endpoint validates a Norca job file. The local Norca agent forwards the
request to the leader.

> [!WARNING]
> This endpoint accepts a **JSON job file**, not an HCL job file.

| Method | Path               | Produces           |
| ------ | ------------------ | ------------------ |
| `POST` | `/v1/validate/job` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required         |
| ---------------- | -------------------- |
| `NO`             | `namespace:read-job` |

The servers check the token before they look at the job: without `read-job` the
request fails with `403`, whatever is wrong with the job.

### Parameters

There are no parameters, but the request _body_ contains the entire job file.

### Sample Payload

```text
(any valid nomad job IN JSON FORMAT)
```

### Sample Request

```shell
$ curl \
    --request POST \
    --data @my-job.nomad.json \
    https://localhost:4646/v1/validate/job
```

### Sample Response

```json
{
  "DriverConfigValidated": true,
  "ValidationErrors": [
    "Task group cache validation failed: 1 error(s) occurred:\n\n* Task redis validation failed: 1 error(s) occurred:\n\n* 1 error(s) occurred:\n\n* minimum CPU value is 20; got 1"
  ],
  "Warnings": "1 warning(s):\n\n* Group \"cache\" has warnings: 1 error(s) occurred:\n\n* Update max parallel count is greater than task group count (13 > 1). A destructive change would result in the simultaneous replacement of all allocations.",
  "Error": "1 error(s) occurred:\n\n* Task group cache validation failed: 1 error(s) occurred:\n\n* Task redis validation failed: 1 error(s) occurred:\n\n* 1 error(s) occurred:\n\n* minimum CPU value is 20; got 1"
}
```
