# Repository Design

## 1. Design principles

This repository is built on four principles drawn directly from the research foundation:

1. **Content as data, format as render.** A SITREP is stored once as structured YAML. Every other artifact — Markdown, Word, PDF, chat post, JSON payload — is generated from that single source.
2. **Universal core plus domain extensions.** A small set of required fields applies to every SITREP. Domain-specific fields (military disposition of forces, ICS-209 resource commitment, IT customer-impact metrics) live in optional extension blocks.
3. **Cadence is first-class.** Reporting period and next-report time are required fields. The repository surfaces overdue SITREPs automatically.
4. **Approval and distribution are part of the document, not a separate process.** Author, approver, classification, and distribution list are stored alongside the content.

## 2. Folder structure

```
sitrep_repo/
├── 00_foundation/             Research, design, glossary, governance
│   ├── 01_research_landscape.md
│   └── 02_repo_design.md       (this document)
│
├── 01_schema/                  Canonical schema and validation
│   ├── sitrep_schema.yaml      Human-readable schema reference
│   └── sitrep_schema.json      JSON Schema for validation tooling
│
├── 02_templates_markdown/      Drop-in Markdown templates by domain
│   ├── 00_universal_sitrep.md
│   ├── 10_military_sitrep.md
│   ├── 20_emergency_mgmt_ics209.md
│   ├── 30_humanitarian_sitrep.md
│   └── 40_it_incident_sitrep.md
│
├── 03_templates_word/          Word (.docx) templates for formal distribution
│   └── universal_sitrep_template.docx
│
├── 04_examples/                Worked examples populated with sample data
│   └── example_it_incident.md
│
├── 05_automation/              Scripts and configs for SITREP creation/render
│   └── README.md               Roadmap for automation layer
│
└── incidents/                  (created on first use) One folder per incident
    └── 2026-05-XX_incident-name/
        ├── sitrep_001_initial.yaml
        ├── sitrep_002_update.yaml
        ├── sitrep_003_final.yaml
        └── rendered/           Generated Markdown/Word/PDF outputs
```

## 3. Authoring workflow

The intended day-to-day flow:

1. **Open or create an incident folder** under `incidents/` named `YYYY-MM-DD_short-slug/`.
2. **Copy the appropriate Markdown template** from `02_templates_markdown/` into the incident folder, OR start from a YAML record using the schema.
3. **Fill in the universal core fields first**, then any domain-specific extension blocks.
4. **Save the record** with a sequential filename (`sitrep_001_initial`, `sitrep_002_update`, …). The number plus tag prevents ambiguous ordering.
5. **Render to distribution formats** as needed (Word for formal distribution, Markdown for the wiki, chat post for the responder channel).
6. **Set the next-report time** before sending. This is the single most important field for stakeholder management.

For lower-formality use (e.g., an IT incident channel), the IT incident template is short enough to be pasted directly into Slack/Teams. The schema is the same; the rendering is just chat-friendly.

## 4. Naming conventions

- **Incident folder:** `YYYY-MM-DD_kebab-case-slug` — sortable and unambiguous.
- **SITREP file:** `sitrep_NNN_<type>.{yaml|md}` where type is one of `initial`, `update`, `final`, `flash`. Sequential NNN starting at 001.
- **Rendered artifacts:** mirror the source filename with the format extension (`sitrep_002_update.docx`, `sitrep_002_update.pdf`).
- **Classification markings (if used):** prefix the filename with the marking abbreviation (`U_`, `CUI_`, etc.) to surface handling requirements at a glance.

## 5. Version control posture

The repository is structured to live happily in Git:

- YAML-first storage gives clean diffs between SITREP versions.
- One file per SITREP (rather than appending to a single document) gives an immutable audit trail.
- Renders go in a `rendered/` subfolder so they can be regenerated and excluded via `.gitignore` if desired.
- Branching is unnecessary for routine SITREPs but useful for "draft pending approval" workflows: the approver merges the branch when the Country Director / Incident Commander signs off.

## 6. Extension model

Adding a new domain (say, public-health outbreak SITREPs aligned to WHO formats) is a three-step job:

1. Add a new extension block definition to `01_schema/sitrep_schema.yaml`.
2. Add a new Markdown template to `02_templates_markdown/` that surfaces those fields.
3. Reference both from the relevant section of this design document.

The universal core never changes when a domain is added. That is the whole point.

## 7. What this repository deliberately does not do (yet)

- **No automated rendering pipeline yet.** The schema and templates are designed for it; the scripts will live in `05_automation/`. The roadmap is captured there.
- **No web UI.** A future phase could add a form-driven creator that writes YAML; for now, authors edit YAML or Markdown directly.
- **No real-time collaboration features.** Git-style merges are sufficient for the first iteration.
- **No alerting or paging integration.** Out of scope; SITREPs feed those systems but should not depend on them.

These are deliberate omissions to keep the foundation small and verifiable. Each can be added later without disturbing the core.
