# 🚨 SITREP — [Incident Name] — #[N]

> **IT incident response extension.** Designed to be pasted directly into a Slack/Teams channel for routine updates, or used as a standalone document for formal incidents. Aligned to NIST SP 800-61r3 lifecycle phases and standard SRE incident-command practice. Keep it short — one screen if possible.

---

**Summary:** [One line. What is broken, who is affected, and current state.]

**Severity:** [Sev1 / Sev2 / Sev3 / Sev4] — [one-phrase rationale]

**Status:** [ ] Investigating &nbsp; [ ] Identified &nbsp; [ ] Containing &nbsp; [ ] Mitigated &nbsp; [ ] Monitoring &nbsp; [ ] Resolved

**Incident Commander:** [@handle]

**Comms lead:** [@handle]

**Tech lead:** [@handle]

**Responders:** [@handle, @handle, @handle]

**Reporting period:** [HH:MM] – [HH:MM TZ]

**Issued at:** [HH:MM TZ]

**🕐 Next SITREP:** [HH:MM TZ] _(and on any status change)_

---

## Customer impact

- **Users affected:** [count, "all users", "subset: enterprise EU customers", etc.]
- **Services degraded:** [list]
- **Services down:** [list]
- **Geographic scope:** [global / region / specific tenants]
- **Status page:** [updated at HH:MM / not yet updated / N/A]

## What we know

[2–3 sentences on the current understanding. Stick to facts; speculation goes in "Working hypotheses" below.]

## What we have ruled out

> _Including this section is the single biggest reduction in "did you check…" interruptions. Keep it current._

- [Ruled out — and why]
- [Ruled out — and why]

## Working hypotheses

- [Leading hypothesis — supporting evidence]
- [Alternative hypothesis — supporting evidence]

## Actions in progress

| Owner | Action | ETA |
|---|---|---|
| [@handle] | [What] | [HH:MM] |
| [@handle] | [What] | [HH:MM] |

## Recently completed

| Owner | Action | Completed |
|---|---|---|
| [@handle] | [What] | [HH:MM] |

## Next steps

- [Action] — [@owner] — [ETA]

## Containment and security posture _(if security incident)_

- **Containment status:** [contained / partially contained / spreading]
- **Suspected attack vector:** [or "under investigation"]
- **Data compromise assessment:** [none observed / under assessment / confirmed — scope]
- **Evidence preservation:** [in progress / complete]
- **External actor coordination:** [law enforcement / CERT / vendor — if engaged]

## External communications

| Channel | Status | Last update |
|---|---|---|
| Status page | [updated / pending] | [HH:MM] |
| Customer email | [sent / drafted / not yet] | [HH:MM] |
| Social media | [posted / not yet] | [HH:MM] |
| Regulatory notification (GDPR / SEC / HIPAA / etc.) | [required: yes/no — status] | [HH:MM] |
| Major customer outreach | [in progress / complete] | [HH:MM] |

## Forward look

- **Outlook:** [deteriorating / stable / improving]
- **Time-to-mitigation estimate:** [best guess with confidence]
- **Open decisions for leadership:** [decision — by whom — by when]

## Asks of leadership / other teams

- [Concrete ask — from whom — by when]

---

## Timeline (running, append-only)

> Append every status change. Do not edit prior entries; supersede with a new line.

- [HH:MM] — Incident detected via [source]
- [HH:MM] — IC stood up; war room opened at [link]
- [HH:MM] — [Event]
- [HH:MM] — [Event]

---

## Distribution

- **Action:** [@on-call team, @engineering-leads]
- **Info:** [#incidents channel, exec on-call, customer success lead]
- **External (post-mitigation):** [postmortem distribution list]

---

## For the eventual postmortem

> Capture as you go — it is much easier than reconstructing later.

- **Detection-to-acknowledge time:** [duration]
- **Acknowledge-to-mitigation time:** [duration, when known]
- **Customer-impact duration:** [duration, when known]
- **Contributing factors noted in the moment:** [free-form]

---

*Aligned to NIST SP 800-61r3 (April 2025) lifecycle and standard incident-command practice (Brent Chapman / Slack-style SITREPs). Universal core fields preserved for cross-domain rollup.*
