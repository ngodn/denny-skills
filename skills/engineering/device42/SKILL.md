---
name: device42
description: Working reference for Device42 discovery, authentication, DOQL querying, and the official Device42 for JSM Assets app. Use when the user sets up or troubleshoots a Device42 discovery job (WMI, SSH, SNMP), configures a Windows Discovery Service or WMI enabler script, designs a least-privilege discovery account, debugs discovery in an ICMP-blocked network, writes or debugs a DOQL query, works with Device42's cloud resource or agent data model, or configures or scopes the official Device42 for JSM Assets (Insight Connect) app.
---

# Device42

Reference for running Device42 discovery reliably and querying its data. The single fact that changes behaviour most: Windows and Linux/Unix discovery jobs do not ping before connecting, so in an ICMP-blocked environment they don't fail fast, they fail slow.

## Architecture

- **Main Appliance (MA)**: hosts the CMDB, orchestrates discovery, holds integrations, serves reports.
- **Remote Collector (RC)**: a lightweight satellite placed per network zone or cloud account, runs discovery jobs, reports to the MA over HTTPS 443. One RC per cloud account or tenancy keeps cloud API traffic off on-prem egress and respects tenancy boundaries.
- **Windows Discovery Service (WDS)**: a .NET service on a domain-joined Windows host that performs WMI-based discovery and reports to an RC. It must run as a domain account, never Local System, because Local System cannot authenticate remotely.

Sizing guidance changes between releases. Check Device42's published sizing guide rather than trusting a copy. As of writing it was roughly: small/medium estate (under 2,500 devices) MA at 4 vCPU / 16 GB / 150 GB SSD; medium/large (over 2,500 devices, or with ADM + Resource Utilisation + Storage enabled) MA at 16 vCPU / 64 GB / 150 GB SSD; one RC per 1,000 workloads at 2 vCPU / 4 GB / 50 GB; one WDS per 1,000 Windows targets at 2 vCPU / 8 GB / 50 GB.

### What "workload" means in sizing, and why it isn't the job count

Device42 never crisply defines "workload" in the sizing docs, but it means **one discovered and monitored compute instance**: a physical server, a VM, or a cloud instance (one OS instance). The sizing table gives it away by using "devices" for the MA tiers and "workloads" for the RC/WDS rows to mean the same thing, the count of target machines. Size an RC by the total count of unique machines that segment will end up discovering and monitoring, not by how many discovery jobs you schedule.

Jobs and workloads are different axes, and this is the common confusion:

- **Jobs** are the RC's concurrency/scheduling unit (`job-service.yaml`: `max_running_jobs` defaults to 10, `max_queued_jobs` to 1000). Running two jobs at once just uses two of the ten running slots. Two concurrent jobs is not "two workloads."
- **Workloads** are the target devices those jobs touch. One discovery job pointed at a vCenter or a subnet can pull in hundreds of machines, so one job is nowhere near one workload. Two jobs hitting the same device still count it once (dedup is by device in the CMDB, not by job).

What actually loads an RC is the ongoing per-device polling, not the discovery runs. In a real RC's `jobs.log`, the scheduled discovery job (e.g. `vServer`) ran a few dozen times in a day while the per-device `PeriodicRUJob` and `PeriodicSSJob` (Resource Utilisation and Storage Stats, polled on repeating intervals in batches of 32) each ran ~22,000 times. So the ~1,000 figure assumes RU/ADM/Storage monitoring is on. For one-shot discovery with no ongoing RU, a single RC handles far more than 1,000, because the recurring polling that dominates the load isn't running.

## Discovery pre-check behaviour by protocol

This is the highest-value fact here.

| Job type | ICMP/port pre-check | In an ICMP-blocked environment |
|---|---|---|
| Windows (WMI/WinRM) | None. Connects straight to the protocol port. | Unreachable host runs to full connection timeout instead of being skipped. |
| Linux/Unix (SSH) | None. Same as above. | Same as above. |
| SNMP network autodiscovery | Has an ICMP-or-TCP-port-check option, on by default. | Job silently finds nothing until the option is unchecked. |

Never point a Windows or Linux/Unix job at a speculative subnet sweep across a mixed-liveness range: it will crawl through full timeouts on every dead host. Build the job from a known target list instead. For SNMP autodiscovery in an ICMP-blocked environment, uncheck the pre-check option first, or the job returns nothing with no error explaining why.

### The Test-NetConnection red herring

`Test-NetConnection` reports `PingSucceeded: False` against a perfectly reachable host whenever ICMP is policy-blocked. That line is meaningless in that environment. Read `TcpTestSucceeded` instead. Don't raise a network ticket off the ping line alone.

## Windows discovery: ports, privilege, and least privilege

See [WINDOWS-DISCOVERY.md](WINDOWS-DISCOVERY.md) for:

- WMI/DCOM and WinRM port requirements, and why keeping both sets in one firewall request avoids a second approval cycle
- why Application Dependency Mapping (ADM) requires local administrator and plain discovery does not
- the domain-joined vs workgroup auth setting, and why leaving it wrong is itself a finding
- the least-privilege pattern (a domain group, not an individual account)
- the WMI and Service Control Manager permission-grant technique that keeps an enabler script idempotent
- bulk deployment options, ranked, with the real tradeoff for each
- testing a Windows-targeting script without a Windows box

## SNMP

See [SNMP.md](SNMP.md) for the v1/v2c vs v3 exclusivity trap, the localized-key trap, the elapsed-time diagnostic technique, and building a job with multiple v3 credential sets through the API.

## DOQL and the API

See [DOQL-AND-API.md](DOQL-AND-API.md) for DOQL syntax and quirks, the cloud resource data model, the raw-IP access pattern, agent binary behaviour, and verifying a collector is actually gone.

## Agent vs agentless

Agentless (WMI/SSH/SNMP from an RC or WDS) is the default. The installable agent is a segment-level substitution, not a replacement: it dials out to the MA on 443 instead of being dialled into, which suits a segment where inbound discovery ports are unacceptable. It does not cover Resource Utilisation trending or database discovery. Decide this per segment, not once for the whole estate.

## The over-privileged discovery account finding

A security review flagging "network-wide WMI execution" or "full Hyper-V admin access" on a discovery account usually traces back to specific product features, not misconfigured WMI rights: the documented minimum WMI grant already excludes remote code execution. The two real drivers are ADM's local-admin requirement and a Hyper-V-visibility fallback some versions implement via full Hyper-V Administrators membership instead of a scoped read path.

A defensible remediation: hybrid deployment, an agent on the sensitive segments and Hyper-V hosts, agentless everywhere else re-scoped to the documented minimum with firewall rules limited to the collector's own address, tiered service accounts instead of one shared account, interactive logon denied on the account, and alerting on any interactive logon for that account as a canary.

## Official Device42 for JSM Assets app

The official **Device42 for Jira Service Management Assets** ("Device42 Insight Connect") Atlassian Connect app is configured strictly through the Jira UI (no public REST API for its import configs, mappings, or sync triggers) and rides on JSM Assets External Imports. Sandbox-verified behaviour and documented limits (checked 2026-12-14):

- **What it does:** accepts either a saved DOQL query name or raw DOQL SQL directly in its DOQL field; supports same-schema, same-import references (including multi-value / unlimited references via `Query DOQL` and `Internal filter`); auto-creates schema-scoped reference types during a valid sync without overwriting pre-created global `Reference` attributes.
- **Object type picker is limited to the import's own schema:** `Add object to sync` only lists object types in the import's target schema, even when another schema has `Allow others to select objects from this schema` enabled.
- **References require both object types in the same schema and the same import:** the field-mapping UI still lets you pick cross-schema reference attributes and loads their target attributes, so the misconfiguration only surfaces at sync time. Syncing fails at Processing step 3 of 7 with `UNKNOWN_REFERENCE: <ObjectType>` and creates zero objects whenever the target type lives in another schema or is not mapped in the same import (ordered before the referencing type).
- **One bad mapping row fails the whole import:** a deleted or recreated Assets attribute fails Processing step 3 of 7 for the entire import (`Misconfiguration error`, attribute ID not found); the app never recreates deleted attributes. Its UI also caches attribute dropdowns and IDs until a full page reload (an `Insight attribute` dropdown can render empty or hold stale IDs until reloaded).
- **Shared import size and time limits:** every object type in one import shares Atlassian's External Imports ceiling of **250 MB** per chunk and **250 MB** total across all chunks, plus a **24-hour** execution expiry window for all data sets.
- **One schedule per import:** all object types mapped in one import share a single UTC cron cadence. Because referenced types must sit in the same import, you cannot sync fast-changing types hourly and high-volume types weekly inside one linked import.
- **Delete quirk:** the app refuses to delete an Object Schema Import while any mapped object type inside it is enabled; disable every mapped type first, then delete the import.

Call the Skill tool with `"jsm-assets"` for the underlying JSM Assets External Import, schema-move, and Jira Automation cross-schema limits.
