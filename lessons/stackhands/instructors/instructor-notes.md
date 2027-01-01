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
| Fix a base module locally, then give it back | 40 | 20 |
| A user request: LAMMPS with an extra package | 50 | 20 |

Episodes 1 to 6 take 130 minutes of teaching and 90 minutes of exercises: 220 minutes, which fits one 4-hour Part IV session with a 20-minute break.
Episodes 7 to 10 take 125 minutes of teaching and 75 minutes of exercises: 200 minutes, a second session of the same length.
Episode 11 takes 40 minutes of teaching and 20 minutes of exercises: 60 minutes, a short third session or the last hour of the second.
Episode 12 takes 50 minutes of teaching and 20 minutes of exercises: 70 minutes.
Its Step 8 is 15 of those minutes and can be left for self-study.
It needs Episode 2 and a Slurm cluster with EESSI 2025.06 mounted (EESSI 2026.06 does not carry LAMMPS yet), so it also works as the worked example right after Episode 8 when both stacks are available.
All twelve come to 550 minutes, 9 hours and 10 minutes.

The course schedule gives Part IV 4 hours.
Episodes 1 to 6 fill it.
Teach Episodes 7 to 12 in a second session, or assign them as reading after the class.

## Who to route where

- **Researchers building and sharing custom packages** need Episodes 1, 2, 3, and 6 (`eb-local`, `eessi-arch-guard`, and `eb-local closure`).
- **Site operators and research software engineers who run shared trees** need Episodes 1 to 6, especially Episodes 4, 5, and 6 (`eb-stack`, `eb-pipeline`, `eb-staged-rebuild`, `eb-keep-logs`, `rfc9162`, and `eb-local closure`).
- **Advisors who answer install requests** need Episode 8 (and optionally Episode 12) after Episode 2.
  Episode 8 is one service-desk request from the first `module avail` to the reply, with a failed job in the middle; Episode 12 adds a plugin build on EESSI 2025.06.
- **People who package software that has no recipe** need Episode 7.
  It uses every tool from Episodes 2 to 6, so teach it after them.
- **Sites with several CPU types and one build machine** need Episode 9, after Episodes 2 and 3.
- **Sites that patch a library of the base stack before EESSI does** need Episode 11, after Episodes 2 and 5.
  It is for the people who own a shared tree; a researcher with one prefix needs its first three sections and no more.
- **People on a workstation with no cluster** need Episode 10 and nothing before it.
  It has no Slurm in it, and it can open a class whose audience comes from conda.
- Say in every episode when stock EasyBuild or EESSI alone is enough.
  Each `stackhands` tool is for one problem, and learners can skip the rest.

## Teaching recovery in Episode 5

Use [Which copy can you reuse?](../episodes/05-safe-rebuilds-logs-and-provenance.md#which-copy-can-you-reuse) in place of the production incident for a group that maintains several releases.
Allow five minutes within the exercise block. The Python example runs offline.
Ask for a prediction before running it. Both files have three bytes.
Ask one person to promote C and another to find the receipt for A.
Look for three separate answers. The digest identifies the bytes, the receipt identifies the run and a verified inclusion proof places an event under a signed head.
Ask what happens if two jobs miss the cache at once. Each downloads privately and checks the winner before reuse.

## Teaching retries in Episode 5

Use [Which attempt failed?](../episodes/05-safe-rebuilds-logs-and-provenance.md#which-attempt-failed) as a five-minute alternative within the exercise block.
Start with the last exit code. Ask what succeeded before revealing the command.
Cover the run column in the second table and ask which retained file belongs to the retry.
Uncover it and ask the group to count successful commands again.
A repeated completion has the same record ID. A retry has a fresh run ID.
Neither provides the cause of a failed command. Ask where the class would look for that.

## Teaching Episodes 7 to 12

- **Episode 7 (45 + 30 minutes).** The builds do not fit the session: the coordinator job asks for 5 hours.
  Submit it before the class, or teach from the recorded outputs and leave the build as homework.
  Spend the time on Step 5, where five runs fail for five different reasons, and ask the room for the cause before showing each fix.
  The two exercises need no build.
- **Episode 8 (30 + 20 minutes).** The successful build takes 1 hour 15 minutes on a 128-core node, so this one is taught from its outputs too.
  Step 4b is the centre: show the failed log, give the room two minutes with the `grep` output, and let them find the job shape before you name it.
  Steps 1 to 3 and 5 to 7 can be typed live against a prefix that already has the module.
- **Episode 9 (30 + 15 minutes).** `eb-local doctor --cpu-target` takes 0.13 seconds on a login node and needs no job, so run it live for two or three targets and compare each answer with the rule in the episode.
  `audit-isa` on one OpenBLAS tree takes about 16 seconds and also runs live.
  Do not promise a masked build: on many clusters the compute nodes have neither QEMU nor a kernel that can fault `CPUID`, and the episode says so.
- **Episode 10 (20 + 10 minutes).** Learners need a Linux machine with EESSI mounted and nothing else.
  The first `module load` took 4.7 seconds in the episode, most of it fetching files, so have learners run `eval "$(eb-local env)"` once before the session starts.
  The first exercise needs no cluster.
  The second is answered on paper, from the outputs in the episode.
- **Episode 11 (40 + 20 minutes).** The GSL rebuild took 251 s on 32 cores, so submit it before the session, or teach the by-hand half from its recorded outputs.
  `bash docs/examples/forward.sh` from the `eb-staged-rebuild` repository runs the `demo/1` cycle on a Linux machine with a C compiler, with no EESSI and no job; run it live and let the room read each line.
  Spend the time on the four levels of reach: put the six programs of the exercise "Which level?" on the board and ask for a level before you show the table.
  Before the class, check that the machine lets an unprivileged user create a user namespace; where it does not, `eb-local forward-exec` exits 125, and you teach the mount from the recorded fixture output.
  The episode shows recorded output for `forward --users`, `forward --list`, `takeover` with `--ledger-config`, `ledger verify --links` and `giveback --expect-lib-change`.
  The `readelf` comparison of the old and new GSL data symbols is recorded too: 214 symbols in each list and an empty `diff`.
  All three exercises are answered on paper, from the outputs in the episode.

- **Episode 12 (50 + 20 minutes).** Requires EESSI 2025.06 (`EESSI_VERSION=2025.06`, `EB_LOCAL_STACK_MODULE=EESSI/2025.06`, `EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild`), because EESSI 2026.06 does not carry LAMMPS yet.
  Step 8 (15 minutes) walks through by-hand closure promotion and relocation and can be assigned as self-study.

## Companion material

- EasyBuild internals book: <https://hpceb.rgoswami.me/>
- Org-mode Diataxis documentation for every component: <https://github.com/stackhands>
