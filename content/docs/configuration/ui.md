---
title: "ui Block"
linkTitle: "ui"
description: "The \"ui\" block configures the Norca agent's web UI."
upstream:
  path: "website/content/docs/configuration/ui.mdx"
---

**Placement:** `ui`

The `ui` block configures the Norca agent's web UI.

```hcl
ui {
  enabled =  true

  content_security_policy {
    connect_src     = ["*"]
    default_src     = ["'none'"]
    form_action     = ["'none'"]
    frame_ancestors = ["'none'"]
    img_src         = ["'self'","data:"]
    script_src      = ["'self'"]
    style_src       = ["'self'","'unsafe-inline'"]
  }

  consul {
    ui_url = "https://consul.example.com:8501/ui"
  }

  vault {
    ui_url = "https://vault.example.com:8200/ui"
  }

  label {
    text             = "Staging Cluster"
    background_color = "yellow"
    text_color       = "#000000"
  }

  region_urls = {
    "eu-2" = "https://10.0.1.11:4646/ui"
  }
}
```

A default `ui` block is automatically merged with all Norca agent
configurations. **Write `enabled = true` in every `ui` block:** the `enabled`
of a `ui` block replaces the default, so a block that leaves it out, for
example one with `region_urls` only, turns the web UI off.

> [!NOTE]
> Note that the UI can be served from any Norca agent,
> and **the configuration is individual to each agent.**

## `ui` Parameters

- `enabled` `(bool: true)` - Specifies whether the web UI is
  enabled. If disabled, the `/ui/` path will return an empty web page.

- `consul` <code>([Consul]: nil)</code> - Configures integrations
  between the Norca web UI and the Consul web UI.

- `vault` <code>([Vault]: nil)</code> - Configures integrations
  between the Norca web UI and the Vault web UI.

- `label` <code>([Label]: nil)</code> - Configures a user-defined
  label to display in the Norca Web UI header.

- `region_urls` `(map[string]string: nil)` - The web UIs of the other
  regions, by region name: the region switcher in the top bar of the UI
  links to them. Every region is its own cluster with its own tokens, so a
  link opens the UI of that region in the same tab, where you sign in with a
  token of that region; the UI never asks one region about another. Each URL
  must be an absolute `http` or `https` URL. An entry of the agent's own
  region is ignored, so every region can carry the same map. Without
  entries the UI shows no switcher. The UI reads the links from
  `/v1/agent/self`, so a token without `agent:read` sees no switcher.

  ```hcl
  ui {
    enabled = true

    region_urls = {
      "eu-1" = "https://10.0.0.11:4646/ui"
      "eu-2" = "https://10.0.1.11:4646/ui"
    }
  }
  ```

  The agent refuses to start with `ui.region_urls: a region name is empty`
  or `ui.region_urls: the URL of region "<region>" ("<url>") is not an
  absolute http or https URL`.

## `content_security_policy` Parameters

The `content_security_policy` block configures the HTTP
[Content-Security-Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/CSP)
header sent with the web UI response.

- `connect_src` `(array<string>: ["*"])` - Specifies the valid sources for
  `connect-src` in the Content Security Policy header.
- `default_src` `(array<string>: ["'none'"])` - Specifies the valid sources for
  `default-src` in the Content Security Policy header.
- `form_action` `(array<string>: ["'none'"])` - Specifies the valid sources for
  `form-action` in the Content Security Policy header.
- `frame_ancestors` `(array<string>: ["'none'"])` - Specifies the valid sources
  for `frame-ancestors` in the Content Security Policy header.
- `img_src` `(array<string>: ["'self'", "data:"])` - Specifies the valid sources
  for `img-src` in the Content Security Policy header.
- `script_src` `(array<string>: ["'self'"])` - Specifies the valid sources for
  `script-src` in the Content Security Policy header.
- `style_src` `(array<string>: ["'self'","'unsafe-inline'"])` - Specifies the
  valid sources for `style-src` in the Content Security Policy header.

## `consul` Parameters

- `ui_url` `(string: "")` - Specifies the full base URL to a Consul
  web UI (for example: `https://consul.example.com:8501/ui`). This URL
  is used to build links from the Norca web UI to a Consul web
  UI.

  > [!NOTE]
  > Note that this URL will not typically be the same one used for
  > the agent's [`consul.address`]; the `consul.address` is the URL used
  > by Norca to communicate with Consul, whereas the
  > `ui.consul.ui_url` is the URL you'll visit in your browser.

  **If this field is omitted, this integration will be disabled.**

## `vault` Parameters

- `ui_url` `(string: "")` - Specifies the full base URL to a Vault
  web UI (for example: `https://vault.example.com:8200/ui`). This URL
  is used to build links from the Norca web UI to a Vault web
  UI.

  > [!NOTE]
  > Note that this URL will not typically be the same one used for
  > the agent's [`vault.address`]; the `vault.address` is the URL used
  > by Norca to communicate with Vault, whereas the
  > `ui.vault.ui_url` is the URL you'll visit in your browser.

  **If this field is omitted, this integration will be disabled.**

## `label` Parameters

- `text` `(string: "")` - Specifies the text of the label that will be
  displayed in the header of the Web UI.
- `background_color` `(string: "")` - The background color of the label to
  be displayed. The Web UI will default to a black background. HEX values  
  may be used.
- `text_color` `(string: "")` - The text color of the label to be displayed.
  The Web UI will default to white text. HEX values may be used.

[Consul]: /docs/configuration/ui#consul-parameters
[Vault]: /docs/configuration/ui#vault-parameters
[Label]: /docs/configuration/ui#label-parameters
[`consul.address`]: /docs/configuration/consul#address
[`vault.address`]: /docs/configuration/vault#address
