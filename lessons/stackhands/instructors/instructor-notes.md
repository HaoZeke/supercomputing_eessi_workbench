---
title: "Instructor notes"
---

## Timing

| Episode | Teaching | Exercises |
|---|---|---|
| Where stock EasyBuild, EESSI, and Slurm stop | 20 | 15 |
| Project and personal builds with eb-local | 20 | 15 |
| Guarding heterogeneous jobs with eessi-arch-guard | 20 | 15 |
| Planning and pipelining a stack with eb-stack, eb-pipeline, and workflow templates | 25 | 15 |
| Live rebuilds, durable logs, and cryptographic provenance | 25 | 15 |
| Sharing and relocating builds with eb-local closure | 20 | 15 |
| From scratch: adding eOn and a variant to an EESSI stack | 45 | 30 |
| A user request: GROMACS with PLUMED | 30 | 20 |
| Building for a CPU you are not on | 30 | 15 |
| No cluster: the same stack on your own Linux machine | 20 | 10 |

Episodes 1 to 6 take 130 minutes of teaching and 90 minutes of exercises: 220 minutes, which fits one 4-hour Part IV session with a 20-minute break.
Episodes 7 to 10 take 125 minutes of teaching and 75 minutes of exercises: 200 minutes, a second session of the same length.
All ten come to 420 minutes, 7 hours.

The course schedule gives Part IV 4 hours.
Episodes 1 to 6 fill it.
Teach Episodes 7 to 10 in a second session, or assign them as reading after the class.

## Who to route where

- **Researchers building and sharing custom packages** need Episodes 1, 2, 3, and 6 (`eb-local`, `eessi-arch-guard`, and `eb-local closure`).
- **Site operators and RSEs managing shared trees** need Episodes 1 to 6, especially Episodes 4, 5, and 6 (`eb-stack`, `eb-pipeline`, `eb-staged-rebuild`, `eb-keep-logs`, `rfc9162`, and `eb-local closure`).
- **Advisors who answer install requests** need Episode 8 after Episode 2.
  It is one service-desk request from the first `module avail` to the reply, with a failed job in the middle.
- **People who package software that has no recipe** need Episode 7.
  It uses every tool from Episodes 2 to 6, so teach it after them.
- **Sites with several CPU types and one build machine** need Episode 9, after Episodes 2 and 3.
- **People on a workstation with no cluster** need Episode 10 and nothing before it.
  It has no Slurm in it, and it can open a class whose audience comes from conda.
- Keep the balanced trade-off framing from Episode 1 front and center: emphasize when stock EasyBuild or EESSI alone is enough so learners treat `stackhands` as targeted engineering tools rather than mandatory bureaucracy.

## Teaching Episodes 7 to 10

- **Episode 7 (45 + 30 minutes).** The builds do not fit the session: the coordinator job asks for 5 hours.
  Submit it before the class, or teach from the recorded outputs and leave the build as homework.
  Spend the time on Step 5, where five runs fail for five different reasons, and ask the room for the cause before showing each fix.
  The two exercises need no build.
- **Episode 8 (30 + 20 minutes).** The successful build takes 1 hour 15 minutes on a 128-core node, so this one is taught from its outputs too.
  Step 4b is the centre: show the failed log, give the room two minutes with the `grep` output, and let them find the job shape before you name it.
  Steps 1 to 3 and 5 to 7 can be typed live against a prefix that already holds the module.
- **Episode 9 (30 + 15 minutes).** `eb-local doctor --cpu-target` takes 0.13 seconds on a login node and needs no job, so run it live for two or three targets and compare each answer with the rule in the episode.
  `audit-isa` on one OpenBLAS tree takes about 16 seconds and also runs live.
  Do not promise a masked build: on many clusters the compute nodes have neither QEMU nor a kernel that can fault `CPUID`, and the episode says so.
- **Episode 10 (20 + 10 minutes).** Learners need a Linux machine with EESSI mounted and nothing else.
  The first `module load` took 4.7 seconds in the episode, most of it fetching files, so have learners run `eval "$(eb-local env)"` once before the session starts.
  The first exercise needs no cluster.
  The second is answered on paper, from the outputs in the episode.

## Companion material

- EasyBuild internals book: <https://hpceb.rgoswami.me/>
- Org-mode Diataxis documentation for every component: <https://github.com/stackhands>
