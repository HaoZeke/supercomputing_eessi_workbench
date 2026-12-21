---
title: "Where stock EasyBuild, EESSI, and Slurm stop"
teaching: 20
exercises: 15
---

::: questions
- Which operational failures appear at the boundary between EasyBuild, EESSI, and Slurm?
- When is stock EasyBuild or EESSI alone enough, and which failure does each `stackhands` tool stop?

:::

::: objectives
- Map ten recurring HPC software-stack failures to the tool boundary that creates them.
- Say what a single static binary costs to adopt and to drop, next to a site shell script.
- Decide whether a workflow needs stock tooling alone or one or more `stackhands` components.

:::

## What you need

- Nothing on disk and no tool installed.
  This episode is reading, and it depends on no other episode.
- To try a command from a later episode, a shell on a machine with EESSI 2026.06 mounted and the tools from [Setup](../learners/setup.md).
  The releases there are `eb-local` 3.17.2, `eb-stack` 0.17.1, `eb-staged-rebuild` 3.6.1, `eb-keep-logs` 0.7.1, `eb-pipeline` 0.12.1 and `eessi-arch-guard` 0.7.1.
- The words this lesson uses for EasyBuild and for its own tools are in the [glossary](../learners/reference.md#glossary).
  Each episode links a term at its first use.

## Stock tooling solves the base layer

EESSI distributes curated scientific software builds over CVMFS (`/cvmfs/software.eessi.io`) so every machine with the mount sees the same directory tree.
EasyBuild compiles individual `.eb` recipes ([easyconfigs](../learners/reference.md#glossary)) into environment modules.
Slurm schedules jobs across partitions.

Each tool does its own job well.
The failures come where the three meet on a shared cluster: mixed CPU and GPU partitions, shared file systems with inode quotas, running jobs with shared libraries open, and audits that ask which recipe and inputs made a binary.

![Four-layer stackhands architecture over EasyBuild, EESSI, and Slurm.](fig/stackhands-arch.svg){alt='Four-layer stackhands architecture: planning and building (eb-stack, eb-pipeline, easybuild-workflow-template, eb-local), runtime guards and safe operations (eessi-arch-guard, eb-staged-rebuild, eb-keep-logs), systems foundation and provenance (zig-common, rfc9162), on top of EasyBuild, EESSI, Lmod, and Slurm.'}

## Ten places stock tooling stops

| Operational problem | What stock EasyBuild / EESSI / Slurm does | What `stackhands` adds |
|---|---|---|
| Heterogeneous login and compute CPUs (`zen2` login -> `zen4` or GPU compute) | Slurm exports login `EESSI_*` variables verbatim; tasks run wrong-architecture binaries or crash with `SIGILL`. `module purge` at the top of a script fixes a batch job; nothing in a script fixes an interactive `srun` | [`eessi-arch-guard`](https://stackhands.github.io/eessi-arch-guard/) compares the loaded target with the node's CPU before each task and reloads on a mismatch: about 2 ms per task measured, against about 1 s for `module reload` |
| Rebuilding a live module while jobs run | `eb --rebuild` or `eb --force` deletes and rewrites the live prefix in place, breaking active jobs with `SIGBUS` or missing shared objects | [`eb-staged-rebuild`](https://stackhands.github.io/eb-staged-rebuild/) builds into a staged copy and swaps it in with one `renameat2(RENAME_EXCHANGE)` call; a rollback is one more call |
| Personal or project builds on top of EESSI | `EESSI-extend` installs correctly from a clean shell on the right node; it does not check either condition, and its build tree goes to `/tmp/$USER` | [`eb-local`](https://stackhands.github.io/eb-local/) builds into one prefix per CPU target on top of EESSI (2026.06 by default; `EB_LOCAL_STACK_MODULE` and `EB_LOCAL_STACK_EXTEND`, or `stack.module` and `stack.extend`, select another version) |
| Sharing or relocating user/project builds across accounts or clusters | Copying prefixes with `tar` or `rsync` breaks ELF `DT_RUNPATH` entries, risks `.dynstr` corruption, exposes half-copied modules, and skips licence/trust checks | [`eb-local closure`](https://stackhands.github.io/eb-local/reference/closure.html) promotes into setgid group trees (`GroupLock`), exports signed/delta archives, enforces `SSHSIG`/RFC 9162 trust checks, and falls back to `closure exec` userns mounts |
| Solving large easystacks under scratch quotas | `eb --easystack` submits flat builds without sharding or checking scratch inode headroom, so the quota runs out mid-wave | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full dependency DAG, shards independent waves, and keeps builds within a set scratch inode budget |
| Orchestrating site builds and reports | Site operators maintain custom Jenkins/bash scripts with fragile retry, log, and JUnit parsing logic | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one declarative site file, drives `eb-stack` + Slurm, writes run results that its companion `eb-junit` turns into JUnit reports, and records attestations |
| Reproducible single-recipe workflows | Ad-hoc wrapper scripts overwrite prefixes and lack locked coordinator environments | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses a content-addressed prefix, a locked Pixi coordinator, and Snakemake install, smoke-test and optional closure-export rules |
| Preserving failed EasyBuild logs | Ephemeral `/tmp/eb-*` directories vanish when a Slurm allocation exits or node-local scratch is scrubbed | [`eb-keep-logs`](https://stackhands.github.io/eb-keep-logs/) captures EasyBuild logs and command stdout/stderr before exit and rotates pipeline log trees |
| Cryptographic provenance without a server | Flat logs can be edited without a trace; Git history multiplies inodes; Trillian/Rekor require a running database daemon | [`rfc9162`](https://stackhands.github.io/rfc9162/) writes C2SP `tlog-tiles` and Ed25519 signed checkpoints into one `PackStore` file with offline JSON proofs |
| Building for a CPU type other than the build node's | `EESSI_SOFTWARE_SUBDIR_OVERRIDE` changes the install directory; the compiler, archspec and `configure` scripts still read the real CPU, so the tree can contain instructions its label does not allow | [`eb-local --cpu-target`](https://stackhands.github.io/eb-local/) presents the target CPU to the build by a `CPUID` mask or a virtual machine and refuses unless every detector agrees; `eb-local audit-isa` checks any installed tree for instructions its target lacks. A newer CPU can build for an older one; an older CPU cannot build for a newer one ([the cross-build episode](09-building-for-another-cpu.md)) |

The Zig binaries (`eessi-arch-guard`, `eb-staged-rebuild`, `eb-keep-logs`, `eb-local`) share [`zig-common`](https://stackhands.github.io/zig-common/): checked atomic file writes, direct Linux system calls and subprocess handling, with no interpreter at run time.

## When stock EasyBuild or EESSI alone is enough

Do not adopt a layer you do not need.
Each later episode opens with the stock way of doing its job, and for many readers that is where the episode should end.
Stock tooling alone fits when:

- Every job script starts with `module purge` and loads its own modules, and nobody runs `srun` from a shell with modules loaded.
- You load unmodified modules from `/cvmfs/software.eessi.io` and never install on top.
- You install one easyconfig, once, from a clean shell, for a cluster with one CPU type.
- The stack lives on CernVM-FS, where a transaction already swaps a rebuilt package in atomically.
  `eb-staged-rebuild` is for stacks on NFS, Lustre or GPFS.
- No audit or site policy asks for an offline-checkable record of what was built from what.

## Four questions to ask of any tool in this lesson

A tool that sits between you and software you already know has to earn its place.
These are the questions this lesson answers for each one, and you should hold it to them:

1. **Does upstream already do this?** Each episode starts from the stock commands.
   Where EESSI, EasyBuild or Slurm already solves the problem, the episode says so and says who needs nothing more.
2. **Can I see what it does?** Every step has a "By hand" block with the full manual equivalent, down to the environment variables.
   `eb-local --explain` prints the exact script a build runs; the guard prints plain `export` lines.
   Nothing is done that you could not type.
3. **Can I stop using it?** An `eb-local` install is an ordinary EESSI-extend tree.
   Unset the tool, export `EESSI_PROJECT_INSTALL`, load `EESSI-extend/2026.06-easybuild` (full name under `LMOD_EXACT_MATCH=yes`), and the modules load as before.
   The tools add no file format that other tools cannot read, except the signed archives and the [ledger](../learners/reference.md#glossary), which are documented open formats.
4. **What does it cost?** One static binary per tool.
   It needs no interpreter, daemon or root access.
   The numbers in the episodes were measured on a production cluster and are given with how they were measured.

::: callout
## Why static binaries instead of shell glue

Every orchestration layer that shells out to `bash -c`, `xargs`, `awk`, `tar`, or `unshare` inherits quoting hazards, PATH shadowing, TOCTOU symlink races, and secret leaks through temporary files.
Across the `stackhands` tools and `eb-stack`, operations that talk to the kernel or filesystem run directly in compiled Zig or Rust rather than embedded shell scripts:

- **Direct Linux syscalls & per-filesystem tuning**: user/mount namespaces (`unshare(2)`/`mount(2)` with `PR_SET_NO_NEW_PRIVS` and ambient capabilities cleared), `statfs(2)` + `/proc/self/mountinfo` filesystem profiling (`fsprofile` / `fs_probe`, distinguishing CernVM-FS, GVFS, GPFS/Spectrum Scale, Lustre, BeeGFS, CephFS, WekaFS, NFS, overlayfs, tmpfs, and Btrfs/XFS without subprocesses), live CernVM-FS virtual xattr telemetry (`fgetxattr(2)` on `user.revision`, `user.proxy`, `user.nioerr`, `user.nclg`) and Lustre LOV stripe reads (`lustre.lov`), `AT_STATX_DONT_SYNC` + `io_uring` `BatchStat` metadata walks, `ioctl(FICLONE)` reflinks before `copy_file_range(2)`, `pidfd_open(2)` + `poll(2)` process supervision, `openat2(2)`/`O_NOFOLLOW` anchored writes, and GNU `ld.so` `SHT_GNU_versym` + symbol-kind ABI checks.
- **Zero shell wrappers on the hot path**: `eb-local`'s RPATH compiler wrappers dispatch natively by `argv[0]` using a built-in GNU `buildargv` response-file parser instead of a Bash + `xargs` script; its forwarder symlink/plan guard runs natively in `__plan-check --guard`.
- **No `eval` in PID 1 and no secrets on disk**: KVM guest init runs `eb-local` itself as PID 1 without shell `eval`, and `eb-pipeline` captures probed module environments (`env -0`) in memory over a pipe so webhook URLs and tokens never touch disk.
- **Immutable pins**: Zig package dependencies stay pinned to immutable git URLs and content hashes rather than fragile relative filesystem paths.

Shell code remains at genuine shell boundaries and nowhere else: sourcing Lmod/EESSI's own init files, executing user-authored shell hooks, or probing remote SSH/Slurm/container targets.

:::

The summary is narrow.
These tools do not make EasyBuild or EESSI better at what they do.
They remove the steps around them that go wrong without a message and are tedious to get right: forty lines of job script for a working project install, a diff of two environments for a task prolog, a staged copy and an atomic rename for a rebuild on a shared file system.
If you already have those steps written, tested and maintained, you have your own version of these tools.
The question left is whether to keep maintaining it.

:::: challenge
## Match the incident to the boundary

A research group runs a 500-task Slurm array.
The login node is AMD `zen2`, and the compute partition is AMD `zen4`.
Half the tasks crash with `Illegal instruction` or fall back to suboptimal kernels after a colleague ran `module load EESSI/2026.06` (or `module load 2026` on Snellius) before calling `sbatch`.
Which boundary failed, and which single `stackhands` component fixes it?

::: solution
## Solution

The Slurm-to-EESSI boundary failed: `sbatch` exported the login node's `EESSI_*` variables into tasks executing on a different [CPU target](../learners/reference.md#glossary).
The cheapest fix is in the job script: `module purge` and a fresh `module load` at the top, so each task loads for the node it is on.
Where that cannot be enforced, for 500 users or for interactive `srun`, `eessi-arch-guard` as the task prolog makes the same check before every task for about 2 ms.

:::

::::

:::: challenge
## Which gaps are left?

A site serves its stack from CernVM-FS.
Every job script its users run starts with `module purge` and loads its own modules.
Which rows of the table are covered by those two facts, and which can still cost the site a ticket?

::: solution
## Solution

Two rows are covered.
The live-rebuild row does not apply: on CernVM-FS a transaction already swaps a rebuilt package in atomically, and `eb-staged-rebuild` is for stacks on NFS, Lustre or GPFS.
Batch jobs already cover the mixed-CPU row: each script loads modules on the node it runs on.
One part of that row is left: an interactive `srun` from a login shell with modules loaded has no script to put `module purge` in.

The other rows do not depend on either fact.
They apply as soon as somebody installs on top of the stack (project builds, sharing them, a build for another CPU type, a failed build's logs), builds many packages under a scratch quota (sharding, a site runner), or is asked for a record of what was built from what (provenance).

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`eessi-arch-guard` command reference](https://stackhands.github.io/eessi-arch-guard/reference/cli.html)
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html)
- [`eb-pipeline` command reference](https://stackhands.github.io/eb-pipeline/reference/cli.html)
- [`easybuild-workflow-template` reference](https://stackhands.github.io/easybuild-workflow-template/reference/index.html)
- [`eb-staged-rebuild` command reference](https://stackhands.github.io/eb-staged-rebuild/reference/cli.html)
- [`eb-keep-logs` command reference](https://stackhands.github.io/eb-keep-logs/reference/cli.html)
- [`rfc9162-sidecar` reference](https://stackhands.github.io/rfc9162/reference/sidecar.html)
- [`zig-common` reference](https://stackhands.github.io/zig-common/reference/index.html)

::: keypoints
- Stock EasyBuild, EESSI, and Slurm each do one layer.
  The failures happen where one hands over to the next.
- `stackhands` is nine separate tools.
  Use one without the others.
- Adopt the components that match real operational failures on your cluster and no others, and hold each to four questions: does upstream do it, can I see what it does, can I stop using it, what does it cost.

:::
