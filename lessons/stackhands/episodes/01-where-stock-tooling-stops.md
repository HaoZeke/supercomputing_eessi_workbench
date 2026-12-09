---
title: "Where stock EasyBuild, EESSI, and Slurm stop"
teaching: 20
exercises: 15
---

::: questions
- Which operational failures appear at the boundary between EasyBuild, EESSI, and Slurm?
- When is stock EasyBuild or EESSI alone sufficient, and when do `stackhands` tools prevent real cluster outages?
:::

::: objectives
- Map nine recurring HPC software-stack failures to the tool boundary that creates them.
- Explain why single-purpose static binaries and crates beat monolithic shell glue.
- Decide whether a workflow needs stock tooling alone or one or more `stackhands` components.
:::

## Stock tooling solves the base layer

EESSI distributes curated scientific software builds over CVMFS (`/cvmfs/software.eessi.io`) so every machine with the mount sees the same directory tree. EasyBuild compiles individual `.eb` recipes into environment modules. Slurm schedules jobs across partitions.

Each tool does its own job well. Problems arise where those three tools meet under real multi-tenant production conditions: heterogeneous CPU and GPU partitions, shared POSIX filesystems with strict inode quotas, running jobs holding open shared libraries, and audits asking which exact recipe and inputs produced a deployed binary.

![Four-layer stackhands architecture over EasyBuild, EESSI, and Slurm.](fig/stackhands-arch.svg){alt='Four-layer stackhands architecture: planning and building (eb-stack, eb-pipeline, easybuild-workflow-template, eb-local), runtime guards and safe operations (eessi-arch-guard, eb-staged-rebuild, eb-keep-logs), systems foundation and provenance (zig-common, rfc9162), on top of EasyBuild, EESSI, Lmod, and Slurm.'}

## Nine gaps where stock tooling breaks down

| Operational problem | What stock EasyBuild / EESSI / Slurm does | What `stackhands` adds |
| --- | --- | --- |
| Heterogeneous login and compute CPUs (`zen2` login -> `zen4` or GPU compute) | Slurm exports login `EESSI_*` variables verbatim; tasks run wrong-architecture binaries or crash with `SIGILL`; Python guards add ~46 ms per task | [`eessi-arch-guard`](https://stackhands.github.io/eessi-arch-guard/) detects mismatches and reloads EESSI in 3.5 ms cold / 0.17 ms warm, failing fast with exit code 78 under `--strict` on incompatible targets |
| Rebuilding a live module while jobs run | `eb --rebuild` or `eb --force` deletes and rewrites the live prefix in place, breaking active jobs with `SIGBUS` or missing shared objects | [`eb-staged-rebuild`](https://stackhands.github.io/eb-staged-rebuild/) compiles into a parallel staged prefix and performs an atomic `renameat2(RENAME_EXCHANGE)` swap with instant rollback |
| Personal or project builds on top of EESSI | Manual `EESSI-extend` and `eb --prefix` drift across shells, leak environment variables, and collide on `MODULEPATH` | [`eb-local`](https://stackhands.github.io/eb-local/) creates deterministic per-architecture overlays layered cleanly over EESSI (2026.06 by default; `EB_LOCAL_STACK_MODULE` or `stack.module` selects the version) |
| Sharing or relocating user/project builds across accounts or clusters | Copying prefixes with `tar` or `rsync` breaks ELF `DT_RUNPATH` entries, risks `.dynstr` corruption, exposes half-copied modules, and skips licence/trust checks | [`eb-local closure`](https://stackhands.github.io/eb-local/reference/closure.html) promotes into setgid group trees (`GroupLock`), exports signed/delta archives, enforces `SSHSIG`/RFC 9162 trust gates, and falls back to `closure exec` userns mounts |
| Solving large easystacks under scratch quotas | `eb --easystack` submits flat builds without sharding or checking scratch inode headroom, causing quota exhaustion mid-wave | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full dependency DAG, shards independent waves, and gates builds under an explicit scratch inode budget |
| Orchestrating site builds and reports | Site operators maintain custom Jenkins/bash scripts with fragile retry, log, and JUnit parsing logic | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one declarative site file, drives `eb-stack` + Slurm, writes JUnit reports, and records attestations |
| Reproducible single-recipe workflows | Ad-hoc wrapper scripts overwrite prefixes and lack locked coordinator environments | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses a content-addressed prefix, a locked Pixi coordinator, and Snakemake install, smoke-test and optional closure-export rules |
| Preserving failed EasyBuild logs | Ephemeral `/tmp/eb-*` directories vanish when a Slurm allocation exits or node-local scratch is scrubbed | [`eb-keep-logs`](https://stackhands.github.io/eb-keep-logs/) captures EasyBuild logs and command stdout/stderr before exit and rotates pipeline log trees |
| Cryptographic provenance without a server | Flat logs can be edited silently; Git history multiplies inodes; Trillian/Rekor require a running database daemon | [`rfc9162`](https://stackhands.github.io/rfc9162/) writes C2SP `tlog-tiles` and Ed25519 signed checkpoints into one `PackStore` file with offline JSON proofs |

Behind the Zig binaries (`eessi-arch-guard`, `eb-staged-rebuild`, `eb-keep-logs`, `eb-local`), [`zig-common`](https://stackhands.github.io/zig-common/) provides checked atomic file I/O, direct Linux syscalls, and safe subprocess handling with zero runtime interpreter overhead.

## When stock EasyBuild or EESSI alone is enough

Do not adopt extra layers you do not need. Stock tooling alone fits well when:

- Every login node and compute node shares one CPU microarchitecture and no GPU partition mixes architectures.
- You only load unmodified modules from `/cvmfs/software.eessi.io` and never install local overlays.
- You compile a single easyconfig once into a personal directory while no other job reads from that prefix.
- No audit or site policy requires signed, offline-verifiable build provenance.

Once a cluster grows beyond those assumptions, each `stackhands` component can be adopted independently without rewriting the rest of your stack.

:::: challenge
## Match the incident to the boundary

A research group runs a 500-task Slurm array. The login node is AMD `zen2`, and the compute partition is AMD `zen4`. Half the tasks crash with `Illegal instruction` or fall back to suboptimal kernels after a colleague ran `module load EESSI/2025.06` before calling `sbatch`. Which boundary failed, and which single `stackhands` component fixes it?

::: solution
## Solution

The Slurm-to-EESSI boundary failed: `sbatch` exported the login node's `EESSI_*` variables into tasks executing on a different CPU target. Wrapping task launch (or the Slurm prolog/entry script) with `eessi-arch-guard` re-evaluates the compute node CPU target in sub-millisecond warm time and reloads EESSI cleanly before the application starts.
:::
::::

::: keypoints
- Stock EasyBuild, EESSI, and Slurm each solve one layer; failures cluster at the handoffs between them.
- `stackhands` provides nine independent, composable tools rather than one monolithic replacement.
- Adopt only the components matching real operational failures on your cluster.
:::
