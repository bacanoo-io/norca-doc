---
title: "Client Libraries & SDKs"
linkTitle: "Libraries and SDKs"
description: "Client libraries for the Norca HTTP API: the Go API package of Norca."
upstream:
  path: "website/content/api-docs/libraries-and-sdks.mdx"
---

The programming libraries listed on this page can be used to consume the API
more conveniently. **The Go package of Norca is the client library of the Norca
HTTP API, and the only one that covers the Norca additions.**

## Norca Library

- `api` - The Go client for the Norca HTTP API, in the
  [`norca/api`](https://github.com/bacanoo-io/norca/tree/main/norca/api) directory of the Norca repository. Its Go
  module path is `github.com/bacanoo-io/norca/norca/api`. It refuses, before
  sending, a request whose path has a `.` or `..` segment or an empty segment
  before the end: a server or a proxy would resolve such a path to another
  endpoint or object.

## Libraries written for the Nomad API

Libraries written for the Nomad HTTP API may work with the Norca endpoints that
kept their shape, but they are not tested with Norca (see
[Compatibility](/docs/introduction/compatibility#http-api)).
