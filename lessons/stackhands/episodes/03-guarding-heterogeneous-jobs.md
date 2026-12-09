---
title: "Guarding heterogeneous jobs with eessi-arch-guard"
teaching: 20
exercises: 15
---

::: questions
- What happens when Slurm exports login-node EESSI variables onto a compute node with a different CPU or GPU?
- Why does a static Zig guard outperform shell or Python startup scripts at job-array scale?
:::

::: objectives
- Diagnose inherited `EESSI_SOFTWARE_SUBDIR` mismatches between login nodes and compute partitions.
- Measure the startup latency difference between `eessi-arch-guard` (3.5 ms cold / 0.17 ms warm) and Python (~46 ms).
- Configure `eessi-arch-guard` in batch scripts (`--shell --strict`), pre-submit checks (`--check-submit`), or the Slurm `TaskProlog` (fail-open: a failed reload is reported and the task still starts), and know that only `--strict` fails fast with exit code 78.
:::

## The silent heterogeneous cluster trap

Many national and university clusters operate heterogeneous hardware: older AMD `zen2` or Intel login nodes paired with newer `zen4`, `zen5`, or NVIDIA H100/RTX compute partitions. By default, Slurm's `--export=ALL` copies the login shell's environment variables into every compute task.

If you ran `module load EESSI/2025.06` on a `zen2` login node, your environment carries:

``` text
EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen2
EESSI_EPREFIX=/cvmfs/software.eessi.io/versions/2025.06/compat/linux/x86_64
MODULEPATH=/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen2/modules/all:...
```

When that job runs on a `zen4` or GPU node, two bad outcomes happen:

- **Going older -> newer (`zen2` -> `zen4`):** The job runs `zen2` binaries on `zen4` silicon, silently forfeiting AVX-512 vectorization and GPU-enabled builds.
- **Going newer -> older (`zen4` -> `zen2` or `sapphirerapids` -> `haswell`):** Processes crash immediately with `SIGILL` (`Illegal instruction`) when hitting instructions absent from the compute CPU.

## Why shell and Python guards hurt at array scale

Sites sometimes patch this with a Python check inside `TaskProlog` or every `srun` wrapper. Starting CPython to import `archspec`, inspect `/proc/cpuinfo`, and decide whether to reload EESSI takes ~46 ms per invocation. Across a 10,000-task array or tight MPI launch, paying 46 ms plus CVMFS metadata traffic on every matching task wastes minutes of wall time and creates thundering-herd load on shared filesystems.

[`eessi-arch-guard`](https://stackhands.github.io/eessi-arch-guard/) solves the check in a static Zig binary (built on [`zig-common`](https://stackhands.github.io/zig-common/)):

| Metric | Stock Slurm + EESSI init | Python `archspec` guard | `eessi-arch-guard` |
| --- | --- | --- | --- |
| Cold invocation latency | Unchecked (0 ms, wrong target persists) | ~46 ms interpreter startup + imports | **3.5 ms** |
| Warm invocation latency | Unchecked | ~46 ms | **0.17 ms** (270x faster) |
| Runtime dependencies | Bash + Lmod | Python 3 + `archspec` | Zero (single static binary) |
| Behavior on mismatch | Silent wrong target or `SIGILL` | Custom script logic | Detects mismatch, re-initializes EESSI for the actual compute CPU/GPU, and applies hardware-keyed `[[env]]` rules |
| Behavior on impossible / corrupt target | Silent fallback or opaque shell error | Python traceback | Deterministic **`exit 78`** (`EX_CONFIG`) fail-fast with `--strict` |

## Running `eessi-arch-guard` in a job script or `TaskProlog`

Try `module reload` first for stock EESSI: it detects the compute node architecture again. Use strict guard mode if a missing module must stop the job. Before using strict mode, create a private workspace once with `mkdir -p -m 700 ~/.local/state/eessi-arch-guard` (or use an existing private `EESSI_ARCH_GUARD_WORKDIR` or `TMPDIR`).

Inspect the current shell against the host CPU, preflight loaded modules against a destination partition, or evaluate the reload commands directly in bash:

``` bash
# Dry run: inspect detected target vs inherited EESSI_SOFTWARE_SUBDIR without writing state
eessi-arch-guard --dry-run --json

# Preflight before sbatch: check loaded modules against a destination CPU target
eessi-arch-guard --check-submit --target x86_64/amd/zen4

# Reload EESSI cleanly in the current shell when hardware differs from the inherited target
if delta="$(eessi-arch-guard --shell --strict)"; then
  eval "$delta"
else
  echo "eessi-arch-guard failed with status $?" >&2
fi
```

Never write `eval "$(eessi-arch-guard --shell --strict)"`: `eval` returns the status of the evaluated text, so the guard's exit 78 is discarded and the workload continues, even under `set -e`.

Inside a Slurm batch script targeting heterogeneous nodes (when the site has not already wired `TaskProlog=/usr/local/sbin/eessi-arch-guard`), evaluate `--shell --strict` inside each step before loading compute modules:

``` bash
#!/usr/bin/env bash
#SBATCH --partition=gpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --time=00:30:00

srun bash -lc '
  if delta="$(eessi-arch-guard --shell --strict)"; then
    eval "$delta"
  else
    exit "$?"
  fi
  module load Python/3.13.5-GCCcore-14.3.0
  python3 run_simulation.py
'
```

When the inherited `EESSI_SOFTWARE_SUBDIR` already matches the compute node (the common case on homogeneous jobs), `eessi-arch-guard` confirms the match in ~0.17 ms warm and emits no reload work. When the login node and compute node differ (measured on real `zen2 -> zen4` transitions under Slurm 26.05.5), it cleanly purges stale state, re-sources EESSI for the compute node, and applies any site-configured hardware-keyed `[[env]]` rules.

## Fail-fast contract (`exit 78`)

With `--strict`, if `eessi-arch-guard` encounters a missing EESSI mount, an unsupported microarchitecture directory, or an inconsistent configuration, it prints a one-line diagnostic (to stderr with `--shell`, as a `print` line in prolog mode) and exits with code **78** (`EX_CONFIG`). As the site `TaskProlog`, Slurm passes no arguments, so the guard never runs strict there and always exits 0; use a site-owned wrapper or the batch-script pattern when a mismatch must stop the job. With the status check above, the job step propagates the guard failure, which Slurm records as `ExitCode=78:0` in `sacct`, separating environment configuration failures immediately from application bugs (`exit 1`) or out-of-memory kills (`OOM`).

:::: challenge
## Trace a `zen2` to `zen4` mismatch

You log into a `zen2` head node, run `module load EESSI/2025.06`, and submit a job to a `zen4` partition with `sbatch`. Without `eessi-arch-guard`, `echo $EESSI_SOFTWARE_SUBDIR` inside the job prints `x86_64/amd/zen2`. What does the strict, status-checked guard reload above (or `eessi-arch-guard` as Slurm `TaskProlog`) do differently on a `zen4` compute node vs when the job lands on a `zen2` compute node?

::: solution
## Solution

- On the `zen4` compute node, `eessi-arch-guard` detects that the live CPU target (`x86_64/amd/zen4`) disagrees with inherited `EESSI_SOFTWARE_SUBDIR` (`x86_64/amd/zen2`), reloads EESSI for `zen4`, and emits updated `export`/`unset` lines so the workload runs with AVX-512 builds.
- On a `zen2` compute node, the inherited target matches the hardware; `eessi-arch-guard` verifies the match in sub-millisecond warm time (~0.17 ms) and skips Lmod reload overhead altogether.
:::
::::

::: keypoints
- Slurm's default `--export=ALL` copies login-node `EESSI_*` variables onto compute nodes of different architectures.
- `eessi-arch-guard` eliminates silent architecture drift and `SIGILL` crashes in 3.5 ms cold / 0.17 ms warm with zero Python dependency via Slurm `TaskProlog`, a status-checked `--shell --strict` invocation, and `--check-submit`.
- Non-recoverable target mismatches under `--strict` exit cleanly with code 78 (`EX_CONFIG`) for unambiguous `sacct` triage.
:::
