---
title: "Project and personal builds with eb-local"
teaching: 20
exercises: 15
---

::: questions
- Why do ad-hoc `EESSI-extend` and `eb --prefix` installs drift across projects and shells?
- How does `eb-local` layer deterministic personal or project overlays cleanly on top of EESSI?
:::

::: objectives
- Compare raw `EESSI-extend` prefix management against `eb-local`'s per-version, per-target prefix layout.
- Build a local package overlay on top of EESSI 2025.06 without polluting `$HOME` or clobbering site modules.
- Inspect and load the resulting overlay in a batch script reproducibly.
:::

## Why manual local EasyBuild prefixes drift

When a required package or newer patch version is missing from EESSI 2025.06, researchers often run `module load EESSI-extend` and pass ad-hoc flags such as `eb --prefix=$HOME/my-eb --robot foo.eb`. Three failure modes appear quickly:

1. **Hidden architecture collisions:** Running `eb --prefix=$HOME/my-eb` from a `zen2` node and later from a `zen4` or `sapphirerapids` node mixes incompatible binaries under one path unless every invocation mirrors EESSI's full `<os>/<arch>/<vendor>/<uarch>` hierarchy.
2. **Stale module caches and environment leakage:** Interactive shell overrides (`EASYBUILD_*`, `MODULEPATH`, `PYTHONPATH`) change what gets linked without leaving any record of which base EESSI version and target produced the prefix.
3. **Opaque sharing:** Handing a colleague `$HOME/my-eb` fails permissions checks and gives no deterministic way to tell whether two project directories hold identical builds.

## Deterministic overlays with `eb-local`

[`eb-local`](https://stackhands.github.io/eb-local/) wraps EasyBuild on top of EESSI so personal and project installations follow one predictable directory contract. Each build target receives a deterministic prefix derived from the active EESSI version, CPU/GPU architecture path, and project root, keeping `software/` and `modules/all/` separated cleanly per microarchitecture.

| Aspect | Bare `EESSI-extend` + `eb --prefix` | `eb-local` |
| --- | --- | --- |
| Prefix layout across CPU targets | Manual path construction; `zen2` and `zen4` binaries frequently collide | Automatic per-target tree matching `$EESSI_SOFTWARE_SUBDIR` |
| Project vs personal isolation | Ad-hoc environment variables per shell | Default personal prefix (`$HOME/eessi`) or explicit `--project DIR` with reproducible activation |
| Module path integration | Manual `module use` snippets prone to typos | Prints the `module load` lines for EESSI and EESSI-extend (`eval "$(eb-local env)"`) that put the overlay on `MODULEPATH` |
| Inspection and cleanup | Manual `find` and `rm` over deep EasyBuild trees | Built-in `list`, `doctor`, `check`, `clean`, and `uninstall`/`restore` commands |

## Layered build workflow

Start from a clean EESSI 2025.06 shell, initialize an isolated project overlay, and build a missing recipe on top of EESSI dependencies rather than recompiling the toolchain from scratch:

``` bash
module purge
# eb-local defaults to EESSI 2026.06; pin the course version explicitly
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
source /cvmfs/software.eessi.io/versions/${EESSI_VERSION}/init/lmod/bash

# Inspect site/project configuration and preview the exact commands before writing anything
eb-local --project /project/mygroup/eb-overlay config --check
eb-local --project /project/mygroup/eb-overlay --explain my-tool-1.2.3-foss-2024a.eb --robot

# Build a custom or newer easyconfig layered over EESSI 2025.06, inside an allocation
# on the node type that will run it (eb-local refuses to build on a login node)
srun -c 8 -t 01:00:00 eb-local --project /project/mygroup/eb-overlay my-tool-1.2.3-foss-2024a.eb --robot

# Inspect installed modules per CPU microarchitecture
eb-local --project /project/mygroup/eb-overlay list
```

Because `eb-local` inherits EESSI's existing `foss/2024a`, MPI, BLAS, and Python modules via `--robot`, EasyBuild compiles only the leaf package and any missing intermediate dependencies into `/project/mygroup/eb-overlay`.

## Loading the overlay inside a Slurm script

Never hardcode a CPU subdirectory such as `x86_64/amd/zen2` inside a batch script. Let the runtime initialize EESSI for the compute node first, then activate the matching overlay path:

``` bash
#!/usr/bin/env bash
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=00:20:00

module purge
# eb-local defaults to EESSI 2026.06; pin the course version explicitly
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
source /cvmfs/software.eessi.io/versions/${EESSI_VERSION}/init/lmod/bash
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
module load my-tool/1.2.3-foss-2024a

my-tool --version
```

`eb-local` builds only inside a Slurm allocation, for the CPU of the node it runs on (or with `--workstation` on a machine without Slurm). If the job lands on a `zen4` node while you only built the overlay on `zen2`, `eb-local env` puts only the overlay's `zen4` module tree on `MODULEPATH`, so `module load my-tool/...` fails with a module-not-found error instead of loading `zen2` binaries; `eb-local list --missing` shows what this node's target lacks. When `eessi-arch-guard` is on `PATH`, `eb-local env` already runs `eessi-arch-guard --shell` before loading EESSI-extend (next episode).

## Sharing and relocating modules with `eb-local closure`

When a build succeeds in your personal prefix and your research group — or a collaborator on another cluster with the same EESSI generation and CPU target — needs the exact same module tree without recompiling, `eb-local closure` resolves the local dependency subgraph and relocates it safely:

``` bash
# 1. Inspect the exact module closure and relocation safety before packing
eb-local closure plan my-tool/1.2.3-foss-2024a --json

# 2. Promote straight into a shared setgid project prefix on the same cluster (group-locked)
eb-local closure promote my-tool/1.2.3-foss-2024a --project /project/mygroup/eb-overlay

# 3. Or export a deterministic, SSH-signed archive for another machine
eb-local closure export my-tool/1.2.3-foss-2024a \
  -o my-tool-closure.tar.zst \
  --sign ~/.ssh/id_ed25519 \
  --ledger-proof my-tool.ledger-proof.json   # from `eb-stack ledger prove ... --out`; optional
```

On the destination machine, verify the manifest, SHA-256 digests, OpenSSH `SSHSIG` signature, and optional `eb-stack` RFC 9162 ledger inclusion proof before importing:

``` bash
eb-local closure verify my-tool-closure.tar.zst \
  --sig my-tool-closure.tar.zst.sig \
  --allowed-signers ./allowed_signers \
  --ledger-proof my-tool-closure.tar.zst.ledger-proof.json \
  --ledger-pubkey ./ledger.pub.pem

# Import into a new prefix (requires --expect sha256:ID or a trusted signer/ledger proof)
eb-local closure import my-tool-closure.tar.zst \
  --dest /opt/team-eb \
  --sig my-tool-closure.tar.zst.sig \
  --allowed-signers ./allowed_signers

# Recheck imported modules and ELF binaries against recorded receipts
eb-local --project /opt/team-eb closure verify --installed
```

If an archive embeds binaries whose original prefix is shorter than `--dest`, run directly from the archive at its original prefix inside an unprivileged Linux user and mount namespace with `eb-local closure exec --sig my-tool-closure.tar.zst.sig --allowed-signers ./allowed_signers my-tool-closure.tar.zst -- my-tool --version` (options go before the archive: everything after it is the command) (or export with `--include-sources` and rebuild with `--mode rebuild`). See [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html) for the full hands-on workflow covering delta archives (`closure have`), trust gates, licence boundaries, and exit codes.

:::: challenge
## Separate a project build from personal experiments

Your lab shares `/project/chem-sim` across eight researchers who run jobs on both `zen2` and `zen4` partitions. One researcher ran `eb --prefix=/project/chem-sim/eb` on a `zen2` login node and added `module use /project/chem-sim/eb/modules/all` to everyone's `~/.bashrc`. Name two bugs this introduces and how `eb-local` eliminates both.

::: solution
## Solution

1. Hardcoding one `modules/all` directory serves `zen2` binaries (or missing AVX-512 optimizations, or the reverse `SIGILL` if built on `zen4` and executed on `zen2`) across both microarchitectures. `eb-local` partitions installs by `$EESSI_SOFTWARE_SUBDIR`.
2. Modifying `~/.bashrc` leaks modules into Slurm jobs before compute-node EESSI initialization. Calling `eval "$(eb-local --project /project/chem-sim/eb-overlay env)"` inside the batch script activates the exact overlay for the node executing the job.
:::
::::

::: keypoints
- `eb-local` replaces ad-hoc `eb --prefix` directories with deterministic per-architecture overlays layered over EESSI.
- Reusing EESSI dependencies with `--robot` avoids recompiling compilers and MPI stacks into personal quotas.
- Activate overlays dynamically inside job scripts instead of hardcoding microarchitecture paths in `~/.bashrc`.
- Promote or export signed, relocatable module closures with `eb-local closure` (`plan`, `promote`, `export`, `verify`, `import`, `exec`) instead of copying prefixes by hand.
:::
