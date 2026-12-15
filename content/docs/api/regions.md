---
title: "Regions HTTP API"
linkTitle: "Regions"
description: "The /regions endpoint answers the region of the agent: every region is its own cluster."
upstream:
  path: "website/content/api-docs/regions.mdx"
---

The `/regions` endpoint answers the region of the agent. **Every region is its own cluster:** the
servers of a region know only their own region, so the list has one entry. A client or a tool learns
the region of the address it talks to from it, without a token.

## List Regions

| Method | Path          | Produces           |
| ------ | ------------- | ------------------ |
| `GET`  | `/v1/regions` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `none`       |

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/regions
```

### Sample Response

```json
["eu-1"]
```
