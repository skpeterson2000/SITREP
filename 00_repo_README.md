# SITREP Repository

A unified, extensible system for authoring, storing, and distributing Situation Reports (SITREPs) across military, emergency-management, humanitarian, and IT-incident-response contexts.

## What's in here

```
00_foundation/         Research and design documents — start here
01_schema/             Canonical schema (YAML reference + JSON Schema for validation)
02_templates_markdown/ Drop-in templates by domain
03_templates_word/     Word document templates for formal distribution
04_examples/           Worked examples showing populated SITREPs
05_automation/         Roadmap and (eventually) tooling for validation and rendering
```

When the repository is in active use, an `incidents/` folder is added at the root with one subfolder per incident.

## How to read this repo first

1. **`00_foundation/01_research_landscape.md`** — Why SITREPs exist, the major standards, and what they have in common. The conceptual foundation.
2. **`00_foundation/02_repo_design.md`** — How the repository is organized and why. The structural foundation.
3. **`01_schema/sitrep_schema.yaml`** — The canonical schema, fully commented. The data foundation.
4. **`02_templates_markdown/00_universal_sitrep.md`** — A ready-to-fill universal template.
5. **`04_examples/example_it_incident.md`** — A worked example so you can see what "good" looks like.

## How to author a SITREP today (manual workflow)

1. Create or open an incident folder: `incidents/YYYY-MM-DD_short-slug/`.
2. Copy the appropriate template from `02_templates_markdown/` into the incident folder, naming it `sitrep_001_initial.md` (or `_002_update.md`, `_003_final.md`, etc.).
3. Fill in the universal core fields, then any domain extension blocks you need.
4. Set the `Next SITREP` time. This single field does more than any other to keep stakeholders calm.
5. Have it approved per your domain's doctrine (Country Director, Incident Commander, comms lead, etc.).
6. Distribute.

## How to author a SITREP later (automated workflow)

The `05_automation/README.md` file describes the planned tooling. In short, authors will edit a YAML record once and run a single command to render Markdown, Word, PDF, chat-friendly, and machine-readable JSON outputs from it. The schema is designed so this is a build-out, not a rewrite.

## Design principles in one paragraph

A SITREP is structured data. Every domain's "standard format" is a render of the same underlying information model: who, when, what is happening, what changed, what we are doing, what we need, when the next update will come. This repository captures that information model once in `01_schema/`, gives authors templates that surface it cleanly in their domain's idiom, and treats every output format — Word, PDF, Markdown, chat post, XML — as a rendering of that single source.

## Status

Foundation complete. Authoring is fully usable manually. Automation is on the roadmap.
