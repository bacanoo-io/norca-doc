---
title: HTTP/2 on the HTTPS API
description: The HTTPS listener of the agent offers HTTP/2, so the web UI and other clients send their requests over one connection.
weight: 4
---

The HTTPS listener of the agent serves the HTTP API and the [web UI](/docs/features/web-ui). It was
inherited from Nomad v1.6.5, and offered only HTTP/1.1. Norca offers HTTP/2 on it as well.

| Area | Change | Status |
| --- | --- | --- |
| HTTPS listener | Offers `h2` next to `http/1.1` in the TLS handshake (ALPN) | Done |
| Web UI | The requests of a page share one connection | Done |
| WebSocket (`exec`) | Stays on HTTP/1.1 | Unchanged |
| Plain HTTP (no TLS) | HTTP/1.1 only, no cleartext HTTP/2 (`h2c`) | Unchanged |

## Why

A browser opens at most six HTTP/1.1 connections to one host. A page of the web UI keeps several of
them busy for minutes:
- the event stream;
- the blocking queries of the page, such as the job, its allocations, evaluations, deployment,
  summary and scale, and the allocation statistics.

Each blocking query holds its connection for up to five minutes. A request that came after them waited
in the browser until one returned. An example: the usage history of a task group kept its spinner for
more than a minute, although the API answered its requests in a few milliseconds.

With HTTP/2 all requests of a page are streams of one connection, so no request waits for a free
connection.

## What changed

- **Negotiation.** The client and the agent agree on the protocol in the TLS handshake. A client that
  offers `h2` gets HTTP/2. HTTP/1.1 clients, such as `curl --http1.1`, older tools and scripts, work as
  before.
- **Cipher suites.** HTTP/2 refuses TLS 1.2 cipher suites without forward secrecy or AEAD. The agent
  offers HTTP/2 only when every suite in [`tls_cipher_suites`](/docs/configuration/tls) is an ECDHE
  suite with AES-GCM or ChaCha20-Poly1305. The default suites qualify. With another suite in the list,
  the listener offers HTTP/1.1 only.
- **Handshake timeout.** The handshake timeout of the `limits` block of the
  [agent configuration](/docs/configuration) still bounds the TLS handshake. It does not close an
  HTTP/2 connection after the handshake.
- **Connection limit.** A client over `http_max_conns_per_client` gets its `429 Too Many Requests` as
  an HTTP/1.1 answer, whatever it offered.
- **WebSocket.** `exec` sessions upgrade over HTTP/1.1. The browser opens a separate HTTP/1.1
  connection for them, because the agent does not offer WebSocket over HTTP/2 (extended `CONNECT`).

## Nothing to configure

HTTP/2 needs no setting: it is on whenever the HTTP API uses TLS (`tls { http = true }`) with qualifying
cipher suites. To check it:

```shell-session
$ curl -s --cacert ca.pem -o /dev/null -w '%{http_version}\n' https://127.0.0.1:4646/v1/agent/health
2
```

## Tests

- `TestHTTP_HTTP2` makes an HTTP/2 request, and uses the same connection again after three times the
  handshake timeout. HTTP/1.1 clients still work.
- `TestHTTP2CipherSuites` covers which cipher suite lists allow HTTP/2.
