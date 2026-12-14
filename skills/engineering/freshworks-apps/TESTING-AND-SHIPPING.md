# Local testing, real installs, packaging, review, handoff, and trials

Read alongside [SKILL.md](SKILL.md). Documentation facts were verified on `developers.freshworks.com` on 2026-12-14; live observations come from a Freshdesk Omni + Freshcaller trial on 2026-12-01 and 2026-12-02.

## Local testing (`fdk run`) vs real Custom App install

`fdk run` serves locally on `http://localhost:10001`:

- `http://localhost:10001/system_settings`: pick subscribed modules, Freshdesk variant (`DEFAULT` vs `UNIFIED_OMNI`), and endpoint URLs.
- `http://localhost:10001/custom_configs`: set local iparams.
- `http://localhost:10001/web/test`: simulate serverless events using JSON fixtures in `server/test_data/<module>/<event>.json` (simulation only; does not create real records in the product).
- Append `?dev=true` to a live product URL in Chrome to load local frontend placeholders (may require allowing insecure localhost content in the browser).

### What only fails or behaves differently in a real install

| Area | Local `fdk run` behaviour | Real install reality (observed / documented) |
|---|---|---|
| Multi-module subscription | `/system_settings` lets you enable `support_agent`, `caller_agent`, and `call` together. | Freshdesk Omni strips `caller_agent` and `call`, granting `subscribed_modules: ["support_agent"]` only (live trial, 2026-12-01). |
| Cross-SKU `$db` | Single local store hides isolation. | KV is isolated per product install; cross-SKU reads break in production (documented). |
| Multi-module `In Development` visibility | Local test always renders. | In live trial (2026-12-01), a multi-module Custom App saved via **Save and Test** did not appear in Freshdesk Omni's `In Development` tab; **Promote to Live** appeared immediately under `Custom` and installed cleanly. A single-module `support_agent` app worked in `In Development`. |
| Iframe CORS origin | Served from `localhost:10001`. | Served from a Freshworks CloudFront origin (observed `https://d3h0owdjgzys62.cloudfront.net` in trial). Any external service the browser calls directly (such as SSE or an external relay) must allow that origin. |
| Clipboard access | Works on `localhost`. | Host iframe omits `clipboard-write`, so `navigator.clipboard.writeText` throws `NotAllowedError`. Live Chromium test (2026-12-02) confirmed `document.execCommand("copy")` still works inside the Freshdesk Omni iframe; pair it with a click-to-select `readonly` input fallback. |
| SDK phone/dialer triggers | Not fully enforced locally. | `client.interface.trigger` phone/dial/softphone calls were rejected in a Freshdesk Omni `full_page_app` while `showNotify` succeeded (live trial, 2026-12-02). |
| External CDNs | Easy to overlook in dev. | `unpkg` CDN is discontinued for Freshworks apps (documented); load external libraries over HTTPS from `jsDelivr` or bundle them. Never load Freshworks platform API code from a CDN, and never embed external webpages/apps inside iframes. |
| Crayons npm tag | Easy to install bare package. | `@freshworks/crayons` npm `latest` tag is stuck at `2.13.4` (2022). Always pin `@freshworks/crayons@v4` (`4.2.0`) via jsDelivr or npm, or use `@freshworks/dew-styles` / `@freshworks/dew-components` (Sept 2026) to follow Freshdesk light/dark themes. |

## Validation, unit tests, coverage gates, and packaging

1. **`fdk validate [--fix]`:** checks manifest schema, code lint rules (cyclomatic complexity warns at 7), and flags un-secured iparams whose names look like secrets (`key`, `auth`, `token`, `secret`).
2. **`fdk unit-test`:** replaced deprecated `fdk test` (deprecated July 9, 2026, FDK 10.1.7). Configure `"scripts": { "fdk-unit-test": "vitest run --coverage" }` in `manifest.json` so `coverage/unit/coverage-final.json` is written.
3. **`fdk pack`:** produces `dist/<app_dir>.zip` (max **5 MB** packed, **2 MB** per individual file). Since FDK `10.1.9` (Aug 2026), `fdk pack` aborts unless **all four metrics** (statements, branches, functions, lines) meet:
   - **50%** local simulation coverage (from `fdk run`, exercisable automatically via Playwright driving `/web/test` against a local stub)
   - **80%** unit test coverage (from `fdk unit-test`, whenever unit tests are configured)
   - If you bundle a pre-tested shared library into `server/lib/`, exclude that pre-tested bundle from `fdk run` instrumentation (for example with `/* istanbul ignore next */`) so simulation coverage measures the app's own glue code cleanly.
   - `fdk pack --skip-coverage` (`-s`) bypasses both gates for quick local builds only; Marketplace submissions enforce coverage.

## Custom Apps vs Public Marketplace listing and review

| Track | Distribution and limits | Review and publishing |
|---|---|---|
| **Custom App** | Private to one selected product account (default up to 25 custom apps per account, extendable). | **No Marketplace review.** Available to install within ~30 minutes (often immediately in trial). Supports Test App Versions (`In Development` -> `Promote to Live`, up to 3 published versions kept). |
| **Public Marketplace App** | Listed publicly for all Freshworks customers on the Marketplace. | Mandatory two-track review: **code/security/coverage review** plus **content review** (strict naming rules of 2 to 3 words without banned keywords, 400x400 transparent PNG icon, screenshots, and demo video where required). |

## Handing an app to another account

- **Custom Apps:** Each uploaded Custom App is scoped strictly to the target product account chosen in the Developer Portal dropdown (an app uploaded to Freshcaller is invisible in Freshdesk and vice versa). Hand over the repository, build instructions, and packed ZIP (with zero secrets inside) so the recipient uploads it under their own Developer Portal account(s) and enters credentials into each account's iparams.
- **Public Marketplace Apps / Developer Account transfer:** There is no self-serve "transfer ownership" button in the Developer Portal (checked 2026-12-14). Migrating a Marketplace listing or developer account ownership requires contacting Freshworks developer support (Dev-Assist / `devplatforms@dev-assist.freshservice.com`). Moving product domains across organizations goes through Neo Admin Center account consolidation, with documented restrictions on some legacy and omnichannel setups.

## Trial expiry and voice trial traps

- **14-day trial expiry:** Standard self-serve developer trials expire in 14 days. Request a sponsored developer extension via Freshworks Dev-Assist before the trial lapses, and capture live UI screenshots and payload logs early.
- **Freshdesk Omni custom apps work on a free trial (live trial, 2026-12-01):** Self-serve Omni trials allow uploading and installing custom apps in both Freshdesk Omni and Freshcaller without a paid plan. However, a fresh Omni trial starts with no agent groups and a sample dashboard: create a group with Omniroute enabled and dismiss the sample dashboard to unlock the live **Agent Availability** status switcher (`/a/dashboard/agent_status`).
- **Freshcaller voice / phone number trial block (live trial, 2026-12-01):** Trial Freshcaller accounts start with `callingEnabled: false`, zero voice credits, and `restrictedTrial: true` / `customerDocumentVerified: false`, disabling every phone-number Buy button. Adding paid Voice credits requires a payment card and manually allocating a share to **Number credits** (the default split assigns zero to Number credits). Even after adding credits and unlocking `callingEnabled: true`, `POST /numbers` still fails with `HTTP 403` (`"To buy a new number, your account needs to be verified"`) with no self-serve verification form in the UI (requires contacting Freshcaller support). Until verified and a number is provisioned, the embedded softphone stays locked on the welcome screen, blocking live call and ACW testing.
