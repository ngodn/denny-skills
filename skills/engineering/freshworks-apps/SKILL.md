---
name: freshworks-apps
description: Working reference for building, testing, and publishing apps on the Freshworks Developer Platform (Freshservice, Freshdesk, Freshdesk Omni, Freshcaller, Freshchat). Use when designing a Platform 3.0 manifest or multi-product install, wiring serverless events or request templates, handling OAuth or secure iparams, sizing against KV/schedule/SMI limits, debugging FDK VM sandbox or iframe failures, hitting coverage gates during `fdk pack`, submitting a Custom vs Marketplace app, handing an app to another account, or hitting Freshworks trial limits.
---

# Freshworks Apps

Reference for building production apps on the Freshworks Developer Platform (Platform 3.0+, FDK 10.x). The single fact that reshapes multi-product architecture: **one app package installed in one product account only receives the modules belonging to that product SKU, and key-value storage is isolated per installation.** Verify version-sensitive numbers against `developers.freshworks.com` when shipping; docs below were checked 2026-12-14, and live trial observations are marked separately.

## Toolchain and platform baseline (checked 2026-12-14)

- **FDK and Node:** FDK `10.1.10` runs on **Node.js `24.11.x`** with the npm bundled with Node (Node 18 was deprecated March 2026). Install via `npm install https://cdn.freshdev.io/fdk/latest-v24.tgz -g` or `freshworks-developers/homebrew-tap`.
- **Platform version:** Use `"platform-version": "3.0"` by default (v2.3 creation was deprecated in FDK 9.8.0). Use `"3.1"` only if you need more than 3 OAuth configurations (up to 5) or multi-account OAuth.
- **Unit tests:** `fdk test` was deprecated July 9, 2026 (FDK 10.1.7). Use `fdk unit-test` (Vitest/Jest via `manifest.json` `"scripts": { "fdk-unit-test": "..." }`).

## Runtime limits (documented, checked 2026-12-14)

| Surface | Timeout | Payload | Rate / count limit |
|---|---|---|---|
| Serverless events, setup events, scheduled events, SMI | 20 s (40 s if Request Method timeout is extended to 20, 25, or 30 s) | Product events 256 KB; SMI 100 KB; External events 100 KB; Scheduled 4 KB (non-extendable) | SMI 50 req/min (extendable); External events 250 req/min (extendable); Product event rate limit undocumented |
| Request Method (`$request.invokeTemplate`) | 15 s (extendable to 30 s in 5 s steps) | 100 KB request, 6 MB response | 50 req/min per install (extendable); max 100 templates |
| Background Jobs (`$job`) | 2 min (extendable per install) | 100 KB | Max 15 concurrent jobs; 50 req/min on status calls |
| Lambda memory | 128 MB RAM (extendable; CPU scales with RAM) | n/a | n/a |
| Key-value store (`$db` / `client.db`) | n/a | 40 KB combined key + value; 60-char key | 50 ops/min combined (`get`/`set`/`update`/`delete`, extendable) |
| Scheduled events (`$schedule`) | 20 s (40 s extended) | 4 KB (non-extendable) | **1 recurring** and **1,000 one-time** per install (neither extendable) |

Product event delivery retries and FIFO ordering are undocumented. Persist the last-processed event timestamp per entity in `$db` and discard older events on arrival so rapid transitions never overwrite newer state.

## Modules, events, and multi-product installs

Every Platform 3.0 manifest pairs `modules.common` (common placeholders such as `full_page_app`, setup/scheduled/external events, `requests`, SMI `functions`) with at least one product module. Product events belong under `modules.<product_module>.events`, never `modules.common.events`.

Two live-verified constraints (2026-12-01 Freshdesk Omni + Freshcaller trial):

- **Product accounts filter modules at install time.** Uploading one multi-module package (`support_agent` + `caller_agent` + `call`) into Freshdesk Omni granted `subscribed_modules: ["support_agent"]` only; `caller_agent` and `call` events never fired there. Installing the same package in the linked Freshcaller account granted `["call", "caller_agent"]` and delivered `onAgentUpdate` for every status change made in Freshdesk Omni (~1 s after `onAgentAvailabilityUpdate`).
- **`full_page_app` cannot render in standalone Freshcaller.** `caller_agent` and `call` have no front-end placeholders.

When an app needs both voice/call events and a Freshdesk UI, ship one package installed in both product accounts, branch runtime behaviour on `payload.currentHost.subscribed_modules` (and `currentHost.product_types.freshdesk` for `DEFAULT` vs `UNIFIED_OMNI`), and keep each install's `$db` self-contained. Module tables per product (Freshservice, Freshdesk, Omni, Freshcaller, Freshchat) and live status-payload traps are in [MODULES-AND-EVENTS.md](MODULES-AND-EVENTS.md).

## Serverless sandbox traps

The docs note that `setTimeout` and `setInterval` are blocked in serverless code. Live FDK `10.1.10` testing (`fdk run`) surfaced four stricter VM sandbox constraints:

- **No `module` global and no Node built-in globals.** `Buffer`, `TextEncoder`, `URL`, `URLSearchParams`, and `node:crypto` throw `ReferenceError` in the sandbox. Export helpers via `Object.assign(exports, ...)` and use pure-ECMAScript implementations or npm packages declared in `manifest.json` `"dependencies"`.
- **Relative `require()` appends `.js` unconditionally.** Requiring a `.cjs` file throws `Cannot find module`; name bundled helper files `.js`.
- **`$db` and `$schedule` are undefined during custom installation page execution.** Guard setup-adjacent helpers with `typeof $db === 'undefined'`.
- **Every SMI function must be allowlisted** under `modules.common.functions`, or `client.request.invoke()` fails with `Requested function not found or registered`.

## Request templates, OAuth, and secrets

- **`whitelisted-domains` is gone in Platform 3.0+.** Declare outbound FQDNs in `config/requests.json` (`HTTPS` only in production, no raw IP addresses, no trailing slashes) and list every template name in `manifest.json` under `modules.common.requests`. Hosts may be dynamic via non-secure `iparam`, `context`, or `current_host.endpoint_urls.<product>`, never a secure iparam.
- **Keep secrets out of the browser.** Mark credentials `secure: true` in `config/iparams.json`, or list their keys inside `__meta.secure` returned by `postConfigs()` in custom `config/iparams.html`. Secure iparams are injectable only into Request Template `headers` (`<%= iparam.x %>` / `<%= encode(iparam.x) %>`) and readable in serverless `payload.iparams`; `client.iparams.get()` strips them on the frontend.
- **No native 2-legged OAuth (`client_credentials`).** `config/oauth_config.json` only supports Authorization Code flow (`token_type: "account"` or `"agent"`). For app-only APIs (such as Microsoft Graph), store client credentials in secure iparams, fetch tokens in serverless, cache them in `$db` with a TTL shorter than `expires_in`, and proxy frontend reads through SMI.

Request template rules, fixed regional egress IPs, KV vs Entity Storage tradeoffs, chunked caching with atomic locks, scheduled event minimums, and `iparams` details are in [REQUESTS-AND-STORAGE.md](REQUESTS-AND-STORAGE.md).

## Local testing vs real installs, packaging, and shipping

Local `fdk run` (`http://localhost:10001`) hides production failures that only surface after uploading a real Custom App: cross-SKU `$db` isolation, `subscribed_modules` filtering, portal `In Development` visibility for multi-module apps, CloudFront iframe CORS origins, blocked `navigator.clipboard.writeText`, and real event payload differences from documented samples.

`fdk pack` (5 MB ZIP max, 2 MB per file) has enforced code coverage since FDK `10.1.9` (Aug 2026): **50%** local simulation coverage (`fdk run`) and, when unit tests are configured, **80%** unit test coverage (`fdk unit-test`), individually across statements, branches, functions, and lines. Use `--skip-coverage` only for throwaway local builds; Marketplace submissions enforce coverage.

Custom apps bypass Marketplace review (live within ~30 minutes, up to 25 per account by default), while Public Marketplace apps undergo code, security, and content review. Handing a custom app to another customer means uploading the package under their target product account; transferring a Public Marketplace app or developer account requires Freshworks developer support (no self-serve transfer UI). Full checklist, live-vs-local failure matrix, Crayons/DEW traps, and trial expiry / Freshcaller verification traps are in [TESTING-AND-SHIPPING.md](TESTING-AND-SHIPPING.md).
