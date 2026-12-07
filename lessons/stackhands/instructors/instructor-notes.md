---
title: "Instructor notes"
---

## Timing

| Episode | Teaching | Exercises |
| --- | --- | --- |
| Where stock EasyBuild, EESSI, and Slurm stop | 20 | 15 |
| Project and personal builds with eb-local | 20 | 20 |
| Guarding heterogeneous jobs with eessi-arch-guard | 20 | 15 |
| Planning and pipelining a stack with eb-stack, eb-pipeline, and workflow templates | 25 | 20 |
| Live rebuilds, durable logs, and cryptographic provenance | 25 | 20 |

Teaching is 110 minutes and exercises are 90 minutes (200 minutes total, fitting comfortably inside one 4-hour Part IV session with a 20-minute break and Q&A).

## Who to route where

- **Researchers building one or two custom packages** need Episodes 1, 2, and 3 (`eb-local` and `eessi-arch-guard`).
- **Site operators and RSEs managing shared trees** need all five episodes, especially Episodes 4 and 5 (`eb-stack`, `eb-pipeline`, `eb-staged-rebuild`, `eb-keep-logs`, and `rfc9162`).
- Keep the balanced trade-off framing from Episode 1 front and center: emphasize when stock EasyBuild or EESSI alone is sufficient so learners treat `stackhands` as targeted engineering tools rather than mandatory bureaucracy.

## Companion material

- EasyBuild internals book: <https://hpceb.rgoswami.me/>
- Org-mode Diataxis documentation for every component: <https://github.com/stackhands>
