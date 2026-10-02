# SITREP Landscape — Research Foundation

A SITREP (Situation Report) is a structured update on the state of an ongoing event, operation, or incident. The format originated in military command and has spread to humanitarian, emergency-management, public-health, corporate-security, and IT-incident-response domains. While the surface forms differ, the underlying information model is remarkably consistent across communities of practice. This document maps that landscape so the repository can be designed as a single, extensible foundation rather than a patchwork of unrelated templates.

## 1. Why SITREPs exist

Every SITREP answers four questions for a decision-maker who is not on the ground:

1. What is the current situation?
2. What has changed since the last report?
3. What are we doing about it?
4. What do we need, and what happens next?

Everything else — section headings, severity scales, distribution lists — is scaffolding around those four questions. A repository that keeps that core in mind can serve domains as different as a wildfire incident command and a SaaS outage.

## 2. The major standards and their structure

### 2.1 US Military — Commander's SITREP (FM 101-5-2, CJCSM 3150.05F)

The US Joint Chiefs of Staff Manual 3150.05F (current as of 2022, superseding 3150.05E) is the doctrinal source for joint-force situation reporting. It defines a paragraph-numbered structure covering own situation and disposition of forces, enemy situation, operations, logistics, personnel, communications, intelligence, and commander's evaluation. Subordinate field manuals (FM 100-15, FM 71-2, FM 71-3) shape the unit-level Commander's SITREP under the identifier C035 in the Army's report catalog.

Key structural traits:
- Strict paragraph numbering so receivers can scan to the section they need
- Distinction between routine, FLASH, and QUICK SITREPs based on urgency
- Locations expressed in MGRS by default
- Companion reports such as SALUTE (size, activity, location, unit, time, equipment) for enemy observations and OPREP-3 for significant events

### 2.2 UN Military Observers — Daily SITREP

The UN MILOBS daily SITREP layers an observer-mission flavor on top of the military structure: places visited and patrolled, security situation in the area of responsibility, civilian situation, team-site situation, and a coordinated annex of related reports (patrol report, weekly assessment, SINREP for special incidents, cease-fire violation report). The UN format is notable for explicit time-of-departure and time-of-arrival tracking on patrols, which the corporate world rarely needs but which translates cleanly to "field activity log" in other domains.

### 2.3 NIMS / FEMA — ICS-209 Incident Status Summary

In US civilian emergency management, the equivalent of the SITREP is the ICS-209 Incident Status Summary, part of the National Incident Management System (NIMS) Incident Command System forms booklet (FEMA 502-2). ICS-209 is built around a "snapshot in time" philosophy: it is filed as Initial, Update, or Final, and its required blocks include incident name and number, incident commanders (including unified command), start date/time, time zone, incident kind (tornado, wildfire, civil unrest, etc.), location, significant events for the reporting period, and a resource commitment summary. NIMS explicitly encourages jurisdictions to extend the form with appendices rather than fork it, preserving the essential information elements across agencies.

Related ICS forms commonly travel with the 209:
- ICS-201 Incident Briefing (initial action / transfer of command)
- ICS-214 Activity Log
- ICS-213 General Message
- ICS-215 Operational Planning Worksheet

### 2.4 OASIS EDXL-SitRep — The interoperability standard

The Emergency Data Exchange Language Situation Reporting specification (EDXL-SitRep v1.0, OASIS) is the XML wire-format standard that lets different emergency-response systems exchange situation reports across jurisdictions and disciplines. It separates routing metadata (handled by EDXL-DE, the Distribution Element) from the situation payload itself, and it enumerates distinct report types so that, for example, a hospital availability message and a casualty count message are carried as different but related payloads. Any repository that wants machine-readable interchange should align its schema with EDXL-SitRep field names where practical.

### 2.5 Humanitarian — UN OCHA and CARE International

For humanitarian disasters, the UN Office for the Coordination of Humanitarian Affairs publishes situation reports that emphasize affected population, national response, international response, and gaps. CARE International's emergency toolkit prescribes a similar format with explicit guidance on cadence: daily during the early hours of a fast-moving emergency, twice weekly as response stabilizes (typically Monday and Thursday), weekly thereafter, and monthly for protracted emergencies. CARE also requires Country Director approval before distribution and translation to English for global circulation — a useful reminder that approval workflow and cadence are part of the SITREP process, not just the document.

### 2.6 IT Incident Response — The "Slack-style" SITREP

In SRE and security-incident practice, SITREPs have been adopted from the military model but reduced to a chat-friendly form. A widely-cited variant (popularized by talks from incident commanders at Slack, Google, and elsewhere) keeps these fields:

- Summary (one line)
- Severity (Sev1–Sev4)
- Status (Investigating / Identified / Mitigated / Resolved)
- Incident Commander
- Responders
- Actions (current, with what has been ruled out)
- Customer impact
- Next SITREP time

This form trades formality for cadence: a clear "next update at HH:MM" commitment manages stakeholder expectations and prevents the all-hands chat from being interrupted with status questions. NIST SP 800-61r3 (April 2025) provides the authoritative US guidance for the broader incident response lifecycle this fits into.

## 3. What every SITREP shares (the universal core)

Pulling these standards together, the irreducible core of a SITREP is:

| Field | Why it matters |
|-------|----------------|
| Identifier (incident/op name + number) | Lets consumers correlate reports across time and channels |
| Report type/version (Initial, Update, Final, Flash) | Tells the reader how to weight the report and whether to expect more |
| Reporting period (DTG from / to) | Anchors "what changed" claims |
| Reporting unit / author | Establishes accountability and trust |
| Distribution / classification | Drives handling and forwarding rules |
| Current situation summary | The "snapshot in time" |
| Significant events since last report | The "what changed" delta |
| Actions taken / in progress / planned | The "what we are doing" |
| Resource status | Personnel, equipment, supplies — committed and requested |
| Risks, gaps, requests for support | Surfaces what the reader can do for the responder |
| Next report time | Sets cadence expectations |

Every domain-specific format above can be expressed as this core plus a domain extension. That is the design hinge for the repository.

## 4. Cadence patterns

Cadence is as important as content. Across the standards reviewed, the typical patterns are:

- **Acute phase (first hours/day):** every 1–4 hours, or on every significant event
- **Active response (days 1–7):** daily, often morning
- **Sustained response (weeks):** twice weekly on fixed days
- **Stabilizing:** weekly
- **Protracted/recovery:** fortnightly to monthly
- **Exceptional events (any phase):** FLASH/Special Incident Report immediately, with follow-up SITREP

The repository should make the next-report-time field mandatory and trivial to update, because that single field does more than any other to keep stakeholders calm.

## 5. Severity and status taxonomies

Three taxonomies dominate, and they are not directly interchangeable:

- **Military:** ROUTINE / PRIORITY / IMMEDIATE / FLASH (precedence on the message itself)
- **Emergency management (NIMS Type):** Type 5 (small, local) → Type 1 (national-resource, multi-agency)
- **IT/Cyber:** Sev1 (critical, customer-facing outage) → Sev4 (low, no customer impact); status = Investigating / Identified / Monitoring / Resolved

The repository should let a SITREP carry whichever taxonomy fits its domain, not force translation. Cross-domain rollups (e.g., a hybrid civil-military operation) can carry both.

## 6. Format-versus-content separation

The strongest pattern across modern SITREP tooling — D4H, EDXL, NIST guidance — is the separation of content (a structured set of fields) from format (Markdown, Word, PDF, chat post, XML payload, dashboard tile). The same SITREP record can render to:

- A Word/PDF document for formal distribution and archive
- A Markdown file for a Git-backed repository or wiki
- A chat post for Slack/Teams
- A JSON or XML payload for machine consumption
- A dashboard view for at-a-glance scanning

This is the single most important insight for the repository design: store SITREPs as structured data (YAML or JSON), and treat every output format as a render of that data. That is how "smoother creation and handling" actually happens — authors fill in fields, not formats, and the same record produces every artifact downstream.

## 7. Lessons for this repository

1. **One canonical schema, many renders.** Define the universal core once; let domain extensions add fields without forking.
2. **Make cadence first-class.** Required fields for "reporting period" and "next report" prevent the most common SITREP failure mode.
3. **Treat versioning as a feature.** Initial / Update / Final flags plus a sequential report number per incident are the minimum.
4. **Distinguish events from reports.** A SITREP summarizes events; events themselves should be capturable separately and roll up automatically.
5. **Don't hide the approval workflow.** Country Director approval (humanitarian), Incident Commander sign-off (NIMS), and Comms-lead review (corporate) are real constraints — model them in the metadata.
6. **Plan for interoperability later.** Even if the first version is Markdown-only, name fields so that EDXL-SitRep alignment is a future mapping job, not a rewrite.

## 8. Sources surveyed

- US Joint Chiefs of Staff Manual CJCSM 3150.05F, Joint Reporting Structure Situation Monitoring Manual (2022)
- US Army FM 101-5-2, Report and Message Formats; FM 3-11.22 Appendix E
- UN MILOBS Daily SITREP reference annex
- FEMA NIMS ICS Forms Booklet (FEMA 502-2), particularly ICS-201, ICS-209, ICS-214
- OASIS EDXL-SitRep v1.0 specification
- CARE International Emergency Toolkit, Section 42 (Information Management — Situation Reports)
- NIST SP 800-61r3, Incident Response Recommendations and Considerations for Cybersecurity Risk Management (April 2025)
- D4H Situation Report product documentation
- Industry practitioner writing on incident-response SITREPs (Brent Chapman / Slack, PeteGoo blog, Red Canary, Palo Alto Networks)
