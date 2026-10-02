# 🚨 SITREP — Authentication service degradation — #3

> Worked example. All names, times, and details are fictional and intended to demonstrate template use.

---

**Summary:** Login failures for ~12% of EU users since 14:08 UTC due to a misbehaving auth-service node; mitigation in progress, no data exposure.

**Severity:** Sev2 — partial customer-facing outage, core function degraded for a regional subset.

**Status:** [ ] Investigating &nbsp; [x] Identified &nbsp; [x] Containing &nbsp; [ ] Mitigated &nbsp; [ ] Monitoring &nbsp; [ ] Resolved

**Incident Commander:** @priya.s

**Comms lead:** @marcus.t

**Tech lead:** @kenji.w

**Responders:** @priya.s, @marcus.t, @kenji.w, @ana.r (DBA), @oluchi.n (SRE on-call)

**Reporting period:** 14:30 – 15:15 UTC

**Issued at:** 15:18 UTC

**🕐 Next SITREP:** 16:00 UTC _(and on any status change)_

---

## Customer impact

- **Users affected:** ~12% of EU traffic; concentrated in eu-west-2 (~8.4k unique users in last 60 min)
- **Services degraded:** sign-in, password reset
- **Services down:** none fully
- **Geographic scope:** eu-west-2 region, with minor spillover to eu-west-1 due to retry storms
- **Status page:** updated at 14:42 UTC (acknowledged degradation), refreshed at 15:10 UTC

## What we know

A single auth-service pod in eu-west-2 began returning 500s on token validation at 14:08 UTC. The pod is failing health checks intermittently, which prevents the orchestrator from cleanly evicting it. Affected requests retry against healthy pods, but retry latency is breaching SLO and producing user-visible failures.

## What we have ruled out

- **Database issue.** DB latency and error rate are flat across the period (verified by @ana.r against primary and replica).
- **Recent deploy.** Last production deploy was 36 hours ago; rollback would not address the symptom.
- **DDoS / abuse.** WAF and edge metrics show normal traffic shape.
- **Cert expiry.** All auth certs valid through next quarter.

## Working hypotheses

- **Leading: stuck connection pool on the affected pod.** Heap dump shows ~4k connections pinned to a single upstream; matches a known kernel-level conntrack issue we have seen before. Confidence: medium-high.
- **Alternative: corrupted in-memory cache.** Less likely given the pod-local nature of the failure.

## Actions in progress

| Owner | Action | ETA |
|---|---|---|
| @kenji.w | Force-evict the affected pod with explicit drain | 15:25 UTC |
| @oluchi.n | Tighten health-check timing so future cases evict faster | 15:45 UTC |
| @marcus.t | Draft customer-facing incident notice | 15:30 UTC |

## Recently completed

| Owner | Action | Completed |
|---|---|---|
| @ana.r | Confirmed DB is healthy and ruled out as cause | 14:55 UTC |
| @priya.s | Stood up war room and paged regional comms | 14:22 UTC |

## Next steps

- Verify error rate returns to baseline within 5 minutes of pod eviction — @kenji.w — by 15:35 UTC
- If error rate does not normalize, escalate to fail over the entire eu-west-2 auth fleet to eu-west-1 — @priya.s decides — by 15:45 UTC
- Begin draft of postmortem outline — @priya.s — by 17:00 UTC

## Containment and security posture

- **Containment status:** contained to one pod; blast radius understood
- **Suspected attack vector:** none — operational fault
- **Data compromise assessment:** none observed; no auth-service writes affected
- **Evidence preservation:** heap dump and pod logs captured to incident bucket
- **External actor coordination:** none required

## External communications

| Channel | Status | Last update |
|---|---|---|
| Status page | updated | 15:10 UTC |
| Customer email | drafted, awaiting comms-lead approval | 15:18 UTC |
| Social media | posted on @company-status | 14:48 UTC |
| Regulatory notification (GDPR) | not required — no personal-data exposure | n/a |
| Major customer outreach | TAMs notified for top 10 EU accounts | 14:55 UTC |

## Forward look

- **Outlook:** improving — root cause identified, mitigation in flight
- **Time-to-mitigation estimate:** 15:25 UTC for pod eviction; 16:00 UTC for sustained recovery confidence (medium-high)
- **Open decisions for leadership:** none currently — IC has authority to invoke regional failover if pod eviction is insufficient

## Asks of leadership / other teams

- Customer Success: prepare to handle inbound from any of the top 10 EU accounts that escalate — @kelly.j — by 16:00 UTC
- Platform team: review conntrack tuning recommendation in next change window — @platform-leads — by end of week

---

## Timeline (running, append-only)

- 14:08 UTC — First 500s observed in eu-west-2 auth-service; alert paged on-call
- 14:14 UTC — On-call acknowledged; began investigation
- 14:22 UTC — IC stood up; war room opened at #inc-2026-0142
- 14:30 UTC — SITREP #1 issued (Investigating)
- 14:42 UTC — Status page updated to "investigating elevated error rates in EU"
- 14:55 UTC — DB ruled out; suspicion narrows to single pod
- 15:00 UTC — SITREP #2 issued (Identified)
- 15:10 UTC — Status page updated with regional scope
- 15:18 UTC — SITREP #3 issued (this report)

---

## Distribution

- **Action:** @on-call-platform, @on-call-sre, @engineering-leadership
- **Info:** #incidents, #exec-oncall, @customer-success-lead-eu
- **External (post-mitigation):** standard postmortem distribution

---

## For the eventual postmortem

- **Detection-to-acknowledge time:** 6 minutes (14:08 → 14:14)
- **Acknowledge-to-mitigation time:** TBD
- **Customer-impact duration:** TBD
- **Contributing factors noted in the moment:**
  - Health-check timing too lenient — orchestrator did not evict promptly
  - Conntrack issue is recurring — needs platform-level remediation
  - Retry storm from clients amplified blast radius into adjacent region

---

*Aligned to NIST SP 800-61r3 lifecycle and standard incident-command practice. Universal core fields preserved for cross-domain rollup.*
