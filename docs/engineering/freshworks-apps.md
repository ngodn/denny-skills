## What it does

`freshworks-apps` is a working reference for building, testing, and publishing apps on the Freshworks Developer Platform across Freshservice, Freshdesk, Freshdesk Omni, Freshcaller, and Freshchat. It covers Platform 3.0 and 3.1 module placement, serverless timeouts and VM sandbox quirks, request templates and app-only OAuth, key-value vs entity storage and scheduled events, local simulation vs real Custom App failures, FDK 10.x coverage gates, Marketplace review, account handoff, and trial traps.

One package installed in a product account only receives the modules belonging to that product SKU, and key-value storage is isolated per installation. Everything about multi-product architecture, dual installs, and avoiding silent local-vs-production surprises follows from that fact.

## When to reach for it

Type `/freshworks-apps`, or the agent reaches for it automatically when the task fits.

Reach for it before writing a Platform 3.0 `manifest.json`, before deciding whether one install can span Freshdesk Omni and Freshcaller, when wiring 2-legged OAuth or secure iparams, when sizing reads against the 50 req/min SMI and KV ceilings, when `fdk run` throws unexpected VM sandbox errors, or when `fdk pack` rejects a build on coverage.

| Situation | Reach for |
|---|---|
| Designing a Platform 3.0 manifest or multi-product install | `freshworks-apps`, [MODULES-AND-EVENTS.md](../../skills/engineering/freshworks-apps/MODULES-AND-EVENTS.md) |
| Mapping Freshdesk Omni or Freshcaller agent status events without misclassifying `status: 2` | `freshworks-apps`, [MODULES-AND-EVENTS.md](../../skills/engineering/freshworks-apps/MODULES-AND-EVENTS.md) |
| Wiring request templates, app-only `client_credentials` OAuth, KV caching, or scheduled events | `freshworks-apps`, [REQUESTS-AND-STORAGE.md](../../skills/engineering/freshworks-apps/REQUESTS-AND-STORAGE.md) |
| Debugging FDK VM sandbox errors, CloudFront CORS, iframe clipboard blocks, or `fdk pack` coverage gates | `freshworks-apps`, [TESTING-AND-SHIPPING.md](../../skills/engineering/freshworks-apps/TESTING-AND-SHIPPING.md) |
| Planning Custom App vs Marketplace submission, handing off to another account, or hitting voice trial blocks | `freshworks-apps`, [TESTING-AND-SHIPPING.md](../../skills/engineering/freshworks-apps/TESTING-AND-SHIPPING.md) |
| Building an Atlassian Forge app instead | [forge-apps](../engineering/forge-apps.md) |

## Module isolation and the sandbox reality

Local simulation (`fdk run`) hides the two constraints that break multi-product Freshworks apps in production. First, `/system_settings` lets you tick every module together, while a live Freshdesk Omni install silently strips `caller_agent` and `call` modules down to `support_agent` only, and `full_page_app` cannot render in standalone Freshcaller. An app that needs both voice events and a Freshdesk UI ships as one package installed in both product accounts, branching runtime responsibilities on `payload.currentHost.subscribed_modules` and keeping each installation's `$db` independent.

Second, FDK 10.x runs serverless code in a stricter VM sandbox than standard Node 24: `Buffer`, `TextEncoder`, `URL`, `URLSearchParams`, `node:crypto`, and `module` are missing globals, relative `require()` appends `.js` unconditionally (breaking `.cjs` imports), and `$db` and `$schedule` are undefined during custom installation page execution.

Three sibling files hold the reference tables: [MODULES-AND-EVENTS.md](../../skills/engineering/freshworks-apps/MODULES-AND-EVENTS.md) for product module registries and live Omni/Freshcaller payload discrepancies, [REQUESTS-AND-STORAGE.md](../../skills/engineering/freshworks-apps/REQUESTS-AND-STORAGE.md) for request template substitutions, fixed egress IPs, OAuth workarounds, KV vs Entity Storage, and schedules, and [TESTING-AND-SHIPPING.md](../../skills/engineering/freshworks-apps/TESTING-AND-SHIPPING.md) for coverage gates, iframe traps, review rules, handoff, and trial quirks.

## Common questions

**Why did my multi-module app never receive `onAgentUpdate` after installing it in Freshdesk Omni?**

Freshdesk Omni filters the manifest at install time and only grants `subscribed_modules: ["support_agent"]`, dropping `caller_agent` and `call`. Install the same package in the linked Freshcaller account as well so the Freshcaller install handles `onAgentUpdate` and call events while the Freshdesk Omni install serves the `full_page_app` UI.

**Why does `oauth_config.json` fail when I try to configure Microsoft Graph app-only `client_credentials`?**

`config/oauth_config.json` supports 3-legged Authorization Code flow only (`account` or `agent` consent). Store the tenant ID, client ID, and client secret in secure iparams, request the token from serverless code, cache it in `$db` with a TTL shorter than `expires_in`, and proxy frontend calls through SMI so the bearer token stays off the browser.

**Why did `fdk pack` fail even though my unit tests passed?**

Since FDK 10.1.9, `fdk pack` enforces two independent thresholds across all four metrics (statements, branches, functions, and lines): 80% unit test coverage from `fdk unit-test` and 50% local simulation coverage from `fdk run`. Missing either gate aborts packaging unless `--skip-coverage` is passed for a throwaway local build.

**Why did `npm install @freshworks/crayons` install an outdated 2022 release?**

The npm `latest` tag on `@freshworks/crayons` is stuck at `2.13.4`. Pin `@freshworks/crayons@v4` (`4.2.0`) via jsDelivr or npm (never `unpkg`, which Freshworks discontinued), or use `@freshworks/dew-styles` for Freshdesk light/dark theme alignment.

**Why can't I buy a phone number on a Freshcaller trial to test live calls even after adding Voice credits?**

Freshcaller trial accounts stay in `restrictedTrial` with `customerDocumentVerified: false` even after Voice credits are purchased, so `POST /numbers` returns HTTP 403 until Freshcaller support verifies the account. Without a provisioned number, the softphone widget stays locked on its welcome screen.

## It's working if

- A multi-product app branches on `currentHost.subscribed_modules` instead of assuming one install receives both Freshdesk and Freshcaller events, and never reads another SKU's `$db` keys.
- Every secret lives in `secure: true` iparams (or `__meta.secure` in `iparams.html`) and never appears in frontend code, localStorage, or a Request Template host/path/query.
- Serverless code avoids Node-only globals (`Buffer`, `TextEncoder`, `node:crypto`, `module`) or bundles pure-ECMAScript helpers named `.js`, and passes `fdk run` without `ReferenceError`.
- High-viewer pages split slow-changing directory data from compact dynamic polling behind an atomic `$db` lock so SMI and KV calls stay below 50 ops/min.
- `fdk validate`, `fdk unit-test`, `fdk run` simulation, and `fdk pack` all pass without `--skip-coverage`.

## Where it fits

`freshworks-apps` is a **reach-for-it-anytime standalone** platform reference for building apps on the Freshworks Developer Platform. Its closest peer is [forge-apps](../engineering/forge-apps.md), which fills the same role for Atlassian Forge. Pair it with [verifying-claims](../engineering/verifying-claims.md) when checking undocumented payload shapes or event delivery against a live tenant. For the whole map, see [ask-denny](../engineering/ask-denny.md).
