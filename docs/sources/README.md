# Source Documents

This directory contains background material and derived notes. It is useful context, not ground truth.

## Use Policy

- Prefer repo-native memory under `docs/codex/` for ordinary implementation context.
- Prefer `docs/api_refs/` before writing Vivado or RapidWright-facing code.
- Use these source files to resolve ambiguity or inspect provenance.
- Question claims here when they affect code, especially derived JSON or strategy documents.

## Important Caveats

- `1_xcvu3p_exact_placeable_site_database.json` is exact only for its stated contest site model. It explicitly is not exact for Vivado/RapidWright tile coordinates, wire/node/PIP connectivity, clock-network topology, or vendor BEL/pin naming.
- `1_Physical_layout.JSON` is a schema-style physical model, not an installed-tool device database.
- Strategy PDFs describe intended direction. They do not override `AGENTS.md`, `docs/codex/`, installed Vivado/RapidWright behavior, or official contest rules.
- RapidWright timing and RWRoute material may support ranking/localization, but Vivado remains the signoff authority for timing, routing, hold, pulse width, and final checkpoint validity.
