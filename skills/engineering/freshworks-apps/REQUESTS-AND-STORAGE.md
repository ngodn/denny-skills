# Request templates, OAuth, storage, iparams, and schedules

Read alongside [SKILL.md](SKILL.md). Limits and schema rules were verified on `developers.freshworks.com` on 2026-12-14.

## Request templates (`config/requests.json`)

- Platform 3.0+ removed `whitelisted-domains`. Every template lives in `config/requests.json` (max 100 templates) and must be declared in `manifest.json` under `modules.common.requests` (manifest options override `requests.json`).
- `schema.host` must be an FQDN with no protocol and no trailing slash (raw IP addresses are rejected; `HTTP` is allowed only in local dev, never production).
- Retry transient failures declaratively via `options.maxAttempts` (`1` to `5`, default `1`) and `options.retryDelay` (`1` to `1500` ms, default `1000`); retries trigger on network errors and HTTP `429`/`5xx`.

Allowed substitutions per `schema` field:

| Field | Allowed template substitutions |
|---|---|
| `host` | Non-secure `iparam`, `context`, `current_host.endpoint_urls.<product>` |
| `path` | Non-secure `iparam`, `context` |
| `query` | Non-secure `iparam`, `context` |
| `headers` (values only) | Non-secure `iparam`, **secure `iparam`**, `access_token` (OAuth), `context` |

Use `<%= iparam.name %>`, `<%= encode(iparam.name) %>` (Base64), `<%= context.var %>`, `<%= current_host.endpoint_urls.<product> %>`, or `<%= access_token %>`.

Frontend calls (`client.request.invokeTemplate`) go through the Freshworks proxy, so secure iparams and OAuth tokens are injected server-side without reaching the browser. Serverless code can also call outbound APIs through npm packages declared in `manifest.json` `"dependencies"`, though Request Templates are preferred for secure iparam injection, built-in retries, and fixed regional egress IPs.

### Fixed regional egress IPs (checked 2026-12-14)

For customer firewall or Conditional Access allowlists, Freshworks documents fixed egress IPs per region (verify current list on `developers.freshworks.com` before handing to a customer):

- US: `18.233.117.211`, `35.168.222.30`
- EUC (Germany): `18.197.138.225`, `52.57.69.21`
- EUN (Sweden): `13.63.205.168`, `13.50.203.236`
- AUS: `13.211.182.225`, `52.63.187.64`
- IND: `13.232.159.149`, `13.233.170.242`
- UAE / MEC: `3.29.180.34`, `51.112.23.180`

## OAuth vs app-only `client_credentials`

`config/oauth_config.json` only supports 3-legged Authorization Code flow (`authorize_url`, `token_url`, `client_id`, `client_secret`, `token_type: "account"` or `"agent"`, redirect URIs `http://localhost:10001/auth/callback` and `https://oauth.freshdev.io/auth/callback`). Platform 3.0 allows up to 3 OAuth resources; Platform 3.1 raises this to 5 and adds multi-account OAuth (up to 20 accounts per resource).

`grant_type=client_credentials` is not supported in `oauth_config.json`. For app-only OAuth (such as Microsoft Graph):

1. Store `tenant_id`, `client_id`, and `client_secret` (`secure: true`) in iparams.
2. Because secure iparams cannot be substituted into a Request Template body, read `payload.iparams.client_secret` inside serverless code and POST the form-encoded token request via `$request.invokeTemplate` (with `login_host` as a non-secure iparam defaulting to `login.microsoftonline.com`).
3. Cache the access token in `$db` with `ttl` shorter than `expires_in` (for example `expires_in - 300`).
4. Keep the browser off the bearer token: have the frontend call a serverless SMI function instead of passing a cached bearer token to the client.

## Key-value store (`$db`) vs Entity Storage

| Store | Limits (checked 2026-12-14) | TTL | Best fit |
|---|---|---|---|
| Key-value store (`$db` / `client.db`) | 60-char key; **40 KB** combined key+value; **50 ops/min** combined (extendable); values must be non-empty JSON objects (`""`, `NaN`, `Infinity` coerce to `null`). | Yes (`{ ttl: seconds }`) | Caches, tokens, locks (`{ setIf: "not_exist" }`), chunked lists of hundreds of records. |
| Entity Storage (`config/entities.json`) | Max 5 entities, 20 fields/entity, 10,000 records/entity, 100 KB record; `text` 64 chars, `paragraph` 2048 chars (not filterable), `boolean` not filterable. | None | Queryable per-record app data updated one record at a time. |

**Doc discrepancy on Entity Storage rate limit (checked 2026-12-14):** The Rate Limits and Constraints page lists **250 req/min (not extendable)**, while the Entity Storage guide notes **50 triggers/min**. Regardless of which applies, Entity Storage has no TTL and requires one write per record, so refreshing hundreds of cached items blows both the rate limit and the 20 s serverless timeout.

### Scaling reads under the 50 req/min SMI and KV ceilings

With 25 active agents polling a full-page app every 30 s, naive polling hits 50 SMI req/min immediately and burns KV ops on every chunk read. Split static and dynamic data:

1. Serve slow-changing directory data in chunked KV keys (staying under ~30 KB per key and under 95 KB total for SMI's 100 KB cap) and cache it in browser `sessionStorage` for 15 minutes.
2. Poll only a compact dynamic payload via a separate SMI every 60 s while `document.visibilityState === "visible"`, backed by a **single** KV key (for example ~21 KB for ~320 users).
3. Guard cache refreshes with an atomic lock key (`$db.set("lock_key", { ts }, { setIf: "not_exist", ttl: 15 })`) so concurrent viewers colliding at expiry trigger one upstream fetch instead of a stampede.

In a 5-minute simulated test of this split (25 visible viewers, 321 users, with colliding expiry reads), load stayed at 25 SMI/min, 28 to 29 KV ops/min, and 1 upstream request/min.

## Scheduled events (`$schedule`)

- Declared under `modules.common.events.onScheduledEvent` with one handler function.
- Hard limits (non-extendable): **1 recurring** schedule and **1,000 one-time** schedules per install, **4 KB** JSON `data` payload, **20 s** timeout (40 s if Request Method timeout is extended).
- **Minimum interval:** The Platform 3.0 scheduled-events page shows a 5-minute recurring example without stating a hard numeric floor; legacy Freshworks docs and Freshworks Developer Community posts consistently report a **5-minute floor** for both recurring `frequency` and `schedule_at` lead time. Treat 5 minutes as the minimum and verify live if a tighter cadence is needed.
- Create schedules in `onAppInstall` and delete them in `onAppUninstall`. If your integration sets expiring external state (like presence/DND), set the external expiry longer than two schedule intervals (for example 15 minutes for a 5-minute reconcile loop) so one missed tick does not drop state early, while a dead app still self-expires.

## Installation parameters (`iparams`) and setup events

- **`config/iparams.json`** supports 11 field types (`text`, `paragraph`, `dropdown`, `email`, `number`, `phone_number`, `date`, `url`, `radio`, `checkbox`, `multiselect`) plus `modules` scoping, `default_value`, `required`, `visible`, `secure`, and `regex`. `fdk validate` warns if names containing `key`, `auth`, `token`, or `secret` lack `secure: true`.
- **`config/iparams.html` + `config/assets/iparams.js`** is required for conditional sections, dynamic rows, or custom validation. Include `<script defer src="{{{appclient}}}"></script>`, implement `getConfigs(configs)`, `postConfigs()`, and `validate()`, and return every secret key inside `__meta: { secure: ["..."] }` from `postConfigs()`.
- **`onAppInstall`, `onAppUninstall`, `afterAppUpdate`** (under `modules.common.events`) are synchronous (20 s / 40 s): call `renderData()` to allow the transition, or `renderData({ message: "..." })` to block install/uninstall with a clear user-facing error (for example when credential validation or `$schedule.create` fails).
