---
title: "Instructor notes"
---

## Timing

| Episode | Teaching | Exercises |
| --- | --- | --- |
| Where stock EasyBuild, EESSI, and Slurm stop | 20 | 15 |
| Project and personal builds with eb-local | 20 | 15 |
| Guarding heterogeneous jobs with eessi-arch-guard | 20 | 15 |
| Planning and pipelining a stack with eb-stack, eb-pipeline, and workflow templates | 25 | 15 |
| Live rebuilds, durable logs, and cryptographic provenance | 25 | 15 |
| Sharing and relocating builds with eb-local closure | 20 | 15 |

Teaching is 130 minutes and exercises are 90 minutes (220 minutes total, fitting inside one 4-hour Part IV session with a 20-minute break).

## Who to route where

- **Researchers building and sharing custom packages** need Episodes 1, 2, 3, and 6 (`eb-local`, `eessi-arch-guard`, and `eb-local closure`).
- **Site operators and RSEs managing shared trees** need all six episodes, especially Episodes 4, 5, and 6 (`eb-stack`, `eb-pipeline`, `eb-staged-rebuild`, `eb-keep-logs`, `rfc9162`, and `eb-local closure`).
- Keep the balanced trade-off framing from Episode 1 front and center: emphasize when stock EasyBuild or EESSI alone is sufficient so learners treat `stackhands` as targeted engineering tools rather than mandatory bureaucracy.

## Companion material

- EasyBuild internals book: <https://hpceb.rgoswami.me/>
- Org-mode Diataxis documentation for every component: <https://github.com/stackhands>
