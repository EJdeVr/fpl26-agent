# API Reference Database

This directory is a compact, capability-driven reference database for future work on the FPL 2026 backend optimizer.

## Layout
- [`API_INDEX.md`](./API_INDEX.md): human-readable capability index.
- [`API_INDEX.json`](./API_INDEX.json): machine-friendly version of the same index.
- [`CONTRACTS.md`](./CONTRACTS.md): shared input/output/type/side-effect conventions for method cards.
- [`vivado/`](./vivado/): Vivado Tcl, implementation, timing, legality, and signoff notes.
- [`rapidwright/`](./rapidwright/): RapidWright analysis and ECO-edit notes.

## Source policy
- Prefer official AMD/Xilinx Vivado command references, implementation guides, timing-analysis guides, constraints guides, and properties references.
- Prefer official RapidWright docs, Javadocs, source paths, and tutorials.
- Non-official material is only used when explicitly marked `non-authoritative`.
- If a command, option, property, or behavior could not be confirmed strongly enough, it is marked `unverified`.

## Intended usage
- Use `rg` on this tree before reaching for the web.
- Open only the topical page or method card relevant to the current task.
- Prefer method-card `Contract` sections before writing code; they define expected input types, outputs, side effects, and parse stability.
- Treat this tree as a starting point, not as a replacement for final version checks against installed Vivado or RapidWright docs.
