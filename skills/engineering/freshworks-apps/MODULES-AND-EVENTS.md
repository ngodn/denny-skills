# Modules, events, and multi-product installs

Read alongside [SKILL.md](SKILL.md). Documentation facts were checked against `developers.freshworks.com` on 2026-12-14; live behaviour was observed on a Freshdesk Omni + Freshcaller trial on 2026-12-01.

## Platform 3.0 modules by product

Every manifest requires `modules.common` plus at least one product module (which can be an empty object `{}` if the app has no product-specific events). Configure product events under `modules.<product_module>.events`, never `modules.common.events`.

| Product | Documented Platform 3.0 module names | Common placeholders / notes |
|---|---|---|
| All products | `common` | Holds `full_page_app`, `onAppInstall`, `onAppUninstall`, `afterAppUpdate`, `onScheduledEvent`, `onExternalEvent`, `requests`, SMI `functions`. |
| Freshdesk / Freshdesk Omni | `support_ticket`, `support_agent`, `support_contact`, `support_company`, `support_email`, `support_portal` | Supports `full_page_app` and `cti_global_sidebar`. Omni uses `product_types.freshdesk: "UNIFIED_OMNI"` vs `"DEFAULT"`. |
| Freshservice | `service_ticket`, `service_asset`, `service_change`, `service_user`, `service_device` | Supports full-page apps, ticket sidebar/widget placeholders, and ITSM/ITAM events. |
| Freshchat | `chat_conversation`, `chat_user` | Supports `conversation_message_editor`, `conversation_user_info`, `onMessageCreate`, `onUserCreate`, `onUserUpdate`. |
| Freshcaller | `caller_agent` (`onAgentUpdate`), `call` (`onCallCreate`, `onCallUpdate`), `caller_conversation`, `caller_metrics`, `notification` | **No front-end placeholders** (`full_page_app` cannot render in standalone Freshcaller). Docs restrict `caller_agent` and `call` to standalone Freshcaller and Freshsales Suite, not Freshdesk Omni. |

## One package across multiple products

A single ZIP can declare modules for several products (for example `common` + `support_agent` + `caller_agent` + `call`) and be uploaded and installed into each product account separately.

Tell installs apart at runtime via `payload.currentHost`:

```js
const modules = (payload.currentHost && payload.currentHost.subscribed_modules) || [];
const isCallerInstall = modules.includes("caller_agent") || modules.includes("call");
const isSupportInstall = modules.includes("support_agent");
const isOmni =
  payload.currentHost &&
  payload.currentHost.product_types &&
  payload.currentHost.product_types.freshdesk === "UNIFIED_OMNI";
```

Design rules that follow from live trial observation (2026-12-01):

1. **Assign one writer per external side effect.** If one package installs in both Freshcaller and Freshdesk Omni, gate external writes (and the single recurring schedule) on the Freshcaller install (`isCallerInstall`) and keep the Freshdesk Omni install focused on UI + SMI, unless an external relay merges and deduplicates events from both installs.
2. **Never assume shared `$db` across installs.** Freshworks docs state cross-SKU KV reads fail in production. Each product install keeps its own tokens, caches, and locks.
3. **Keep one iparams schema across both installs**, or mark product-specific fields optional where only one product uses them (for example a Freshcaller API key needed on the Freshcaller install's reconcile schedule).

## Freshdesk Omni vs Freshcaller status events: live findings vs docs

Observed across 8 live status transitions in Freshdesk Omni (2026-12-01):

- Changing an agent's status in Freshdesk Omni fired **`support_agent.onAgentAvailabilityUpdate`** in the Freshdesk Omni install (~2.4 to 5.2 s latency) AND mirrored the change to the linked Freshcaller tenant, firing **`caller_agent.onAgentUpdate`** in the Freshcaller install ~1 s later (~3.7 to 6.5 s latency).
- Installing the multi-module package in Freshdesk Omni alone gave `subscribed_modules: ["support_agent"]` only; `onAgentUpdate` never arrived in Freshdesk Omni.
- **`onAgentAvailabilityUpdate` prerequisite (documented):** only fires on accounts with custom agent statuses enabled (on Freshdesk Omnichannel, contact Freshdesk support if not already enabled).

### Payload traps observed live (2026-12-01)

| Field / behaviour | Docs or naive assumption | Observed live in Freshdesk Omni + Freshcaller |
|---|---|---|
| `onAgentUpdate` `agent.status === 2` | Docs say "Busy or whenever the user is on a call". | Fired for **Unavailable (Busy)** statuses (such as `Meeting`) AND non-voice Available statuses (such as `Email`), both with `preference: 3`. Classify `status === 2` with `preference === 1` (or `2`) as on-call, and `status === 2` with `preference === 3` by status name. |
| `onAgentUpdate` `agent.status === 0` | Collapses Offline and custom statuses. | Confirmed: `Break`, `Lunch`, and `Unavailable` all emit `status: 0, preference: 0`. Separate them using `browser_status_name` / `common_status_name` and `logged_in`. |
| UI label `"Voice"` | Expected status name `"Voice"`. | Emits `"Phone"` in both `onAgentAvailabilityUpdate` (`associations.status.name`) and `onAgentUpdate` (`browser_status_name`). |
| `channel_availability` voice channel | v3.0 doc sample shows `channel: "freshcaller"`. | Live payloads emitted `channel: "phone"` (alongside `"freshdesk"`, `"Email queue"`, `"Messaging queue"`), and switching `Email -> Voice` left `Email queue` as `available: true`. Read `associations.status.name` rather than `channel_availability`. |
| Status IDs and Agent IDs | Expected shared IDs across linked Omni + Freshcaller. | Both IDs differ between Freshdesk and Freshcaller. Status **names** match across both products, and `email` is the shared agent join key. |
| Timestamps | Expected UTC everywhere. | `onAgentUpdate` `changes.model_changes.updated_at` uses the agent's local timezone offset; use `data.agent.last_status_change_at` (UTC ISO-8601) and `onAgentAvailabilityUpdate` `agent_availability.status_updated_at` (which updated cleanly when `updated_at` lagged). |
| `available_on` | Expected `1` when online in browser. | Stayed `0` even with `status: 1, preference: 1, logged_in: true` when no softphone session was active. |

**Not verified live:** Automatic call transitions (`Ongoing Call`, `After call work`, `call.onCallCreate`, `call.onCallUpdate`) were not testable in the trial because purchasing a phone number was blocked by Freshcaller account verification. Freshdesk Omni lists `Ongoing Call` and `After call work` as system-locked statuses in Admin, which suggests Omni models them as statuses, but live delivery of `onAgentAvailabilityUpdate` or `onCallCreate`/`onCallUpdate` during an Omni voice call remains unverified.

## Freshcaller REST API reconciliation note

When reconciling live status on a schedule, Freshcaller exposes `GET /api/v1/users?per_page=1000&page=1` and `GET /api/v1/user-statuses?per_page=100&page=1` (note the hyphen in `user-statuses`) with header `X-Api-Auth: <api_key>`. Cache `/api/v1/user-statuses` in `$db` and fail safe (do not renew active locks or DND) if the Freshcaller API is unreachable.
