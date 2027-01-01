---
title: "Guarding heterogeneous jobs with eessi-arch-guard"
teaching: 20
exercises: 15
---

::: questions
- What happens when Slurm exports login-node EESSI variables onto a compute node with a different CPU or GPU?
- When is `module purge` or `module reload` enough, and what does a per-task check cost at job-array scale?

:::

::: objectives
- Diagnose inherited `EESSI_SOFTWARE_SUBDIR` mismatches between login nodes and compute partitions.
- Measure what the check costs per task: `eessi-arch-guard`, `module reload`, and a Python prolog.
- Write the same check by hand, and say what the hand-written version leaves open.
- Configure `eessi-arch-guard` in batch scripts (`--shell --strict`), pre-submit checks (`--check-submit`), or the Slurm `TaskProlog` (fail-open: a failed reload is reported and the task still starts), and know that `--strict` alone fails fast with exit code 78.

:::

## What you need

- A Slurm cluster whose login nodes and compute nodes have different CPU types, with EESSI 2026.06 mounted.
  On a cluster with one CPU type the commands run and the guard finds nothing to reload.
- `eessi-arch-guard` 0.6.0 at a path that the compute nodes see, such as `~/.local/bin` on a shared home.
  [Setup](../learners/setup.md) has the download steps.
- `eb-stack` 0.21.0 on `PATH` for the `--check-submit` command.
  The other modes do not need it.
- A private directory for strict mode, made once: `mkdir -p -m 700 ~/.local/state/eessi-arch-guard`.
- The name of a partition whose CPU differs from the login node's, for `YOUR_ZEN4_PARTITION`.
- The script `step.sh`, which this episode shows.
  You write it yourself; it is eleven lines.
- No result of an earlier episode.

The guard's source, its tests and the timing script that this episode quotes are in one repository:

```bash
git clone https://github.com/stackhands/eessi-arch-guard.git
```

```text
.
|-- CHANGELOG.md
|-- COMPAT.md
|-- DESIGN.md
|-- README.md
|-- RELEASING.md
|-- build.zig
|-- build.zig.zon
|-- docs/
|-- pixi.lock
|-- pixi.toml
|-- pyproject.toml
|-- setup.py
|-- share/
|-- src/
|-- tests/
|-- tools/
`-- zig/
```

The listing leaves out licence and CI files.
A directory name ends in `/`.

## The silent heterogeneous cluster trap

Many national and university clusters operate heterogeneous hardware: older AMD `zen2` or Intel login nodes paired with newer `zen4`, `zen5`, or NVIDIA H100/RTX compute partitions.
By default, Slurm's `--export=ALL` copies the login shell's environment variables into every compute task.

If you ran `module load EESSI/2026.06` on a `zen2` login node, your environment carries:

``` text
EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen2
EESSI_EPREFIX=/cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64
MODULEPATH=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all:...
```

When that job runs on a `zen4` or GPU node, two bad outcomes happen:

- **Going older -> newer (`zen2` -> `zen4`):** The job runs `zen2` binaries on `zen4` silicon and gives up AVX-512 vectorization and GPU-enabled builds without a message.
- **From a newer to an older CPU (`zen4` to `zen2`, or `sapphirerapids` to `haswell`):** Processes crash with `SIGILL` (`Illegal instruction`) at the first instruction the compute CPU lacks.

## Try the stock fix first

EESSI's module can detect the CPU again.
In a batch script that starts from a clean environment, this is all you need:

```bash
module purge
module load EESSI/2026.06
```

`module purge` prints nothing, and the load prints at most one line that confirms the module.
`echo $EESSI_SOFTWARE_SUBDIR` afterwards shows the target it chose.
In a script that inherits a loaded environment, `module reload` re-runs the detection.
If every job script on your cluster starts with `module purge`, and nobody runs `srun` from a login shell with modules loaded, you do not need this episode's tool.
Say so to your users and stop here.

Two cases remain.
The first is an interactive `srun` from a login shell, where there is no script to put `module purge` in.
The second is a site that layers its own module on top of EESSI, where a reload may not re-detect.
Measure before you decide.
This is one `srun` step, started from a `zen2` login shell with the site's stack module loaded, running on a `zen4` node:

```bash
srun --partition=YOUR_ZEN4_PARTITION --ntasks=1 --time=00:05:00 bash step.sh
```

```output
== cpu: AMD EPYC 9654 96-Core Processor
== inherited EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen2
after module reload: x86_64/amd/zen2
eessi-arch-guard: reloaded modules for x86_64/amd/zen4 (loaded for x86_64/amd/zen2)
== after guard: EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen4
```

`step.sh` is a file you write.
The script behind the recorded output is not in a repository; this one makes the same five checks in the same order and prints lines of the same form:

```bash
#!/bin/bash
# step.sh: what one srun step inherits, what module reload does, what the guard does.
echo "== cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
echo "== inherited EESSI_SOFTWARE_SUBDIR=${EESSI_SOFTWARE_SUBDIR-}"
module reload > /dev/null 2>&1
echo "after module reload: ${EESSI_SOFTWARE_SUBDIR-}"
if delta="$(eessi-arch-guard --shell --strict)"; then
  eval "$delta"
else
  echo "eessi-arch-guard failed with status $?" >&2
fi
echo "== after guard: EESSI_SOFTWARE_SUBDIR=${EESSI_SOFTWARE_SUBDIR-}"
```

Nothing in it names a site.
The section "More commands for this problem" runs this script on a machine with one CPU type and shows what it prints.
Change one thing if `eessi-arch-guard` is not on the `PATH` that the step inherits: write its full path on the `if` line.
Load your stack module in the login shell before the `srun`, so the step has something to inherit.

The step inherited the login node's `zen2` tree on a `zen4` CPU.
On this site `module reload` left it there: the site module pins what it loaded.
With a plain EESSI init, a reload does re-detect.
`eessi-arch-guard` compared the loaded target with the CPU it runs on and reloaded for `zen4`.
Either can work on a given site.
Test yours with a five-minute job before a user files a ticket.

## What the check costs per task

A check that runs before every task has to be cheap.
The same step timed both, on the `zen4` node, once the environment already matched:

| Check | Time per call | How measured |
|---|---|---|
| `eessi-arch-guard --shell`, target already right | 2.1 ms | 50 calls from bash, binary on a shared file system, process start included |
| `module reload` | 1127 ms | 5 calls, each in a subshell |
| `eessi-arch-guard` alone, no shell around it | 3.5 ms cold, 0.17 ms warm | 50 runs on a workstation; the tool's `tests/measure_noop.py` |
| An earlier Python prolog | 46 ms | quoted in the guard's [`docs/orgmode/explanation/vs-stock-eessi.org`](https://github.com/stackhands/eessi-arch-guard/blob/main/docs/orgmode/explanation/vs-stock-eessi.org); no script in the repository measures it |

At 192 tasks on a node, a per-task `module reload` costs about 216 s of CPU per step.
The guard costs 0.4 s.
For a single batch job the difference does not matter, and `module reload` at the top of the script is the right answer.
For a 10,000-task array or a `TaskProlog` that runs for every task of every user, it decides whether the check can be switched on at all.

[`eessi-arch-guard`](https://stackhands.github.io/eessi-arch-guard/) is one static binary built on [`zig-common`](https://stackhands.github.io/zig-common/).
It needs no interpreter and no module to be loaded first.

The third row of the table comes from `tests/measure_noop.py` in the guard's repository.
That script starts the guard 50 times with the CPU already matching, first without a job id and then with a warm cache, against a test stub of EESSI's detection script.
It also times a bare `python3 -I -c pass` as a baseline.
It does not time a Python prolog, so the fourth row cannot be reproduced from this file; the guard's documentation gives that figure without a method.
To run it, set `TOOL_BIN` to a guard binary you downloaded, or build one in a clone with `zig build -Drelease=true`, then run `python3 tests/measure_noop.py`:

::: spoiler

### tests/measure_noop.py

```python
#!/usr/bin/python3
"""Time a same-target eessi-arch-guard run. Prints the method and the numbers.

This is the cost of one TaskProlog process on this machine, with the test
stub for eessi_archdetect.sh and a nvidia-smi stub that fails (no GPU).
It is not a measurement from a production node.
"""

from __future__ import annotations

import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import harness  # noqa: E402

ZEN4 = "x86_64/amd/zen4"
WARMUP = 3
N = 50


def percentile_report(samples):
    ordered = sorted(samples)
    return {
        "n": len(ordered),
        "min_ms": ordered[0] * 1e3,
        "median_ms": statistics.median(ordered) * 1e3,
        "max_ms": ordered[-1] * 1e3,
    }


def time_command(argv, env, repeats):
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        proc = subprocess.run(argv, env=env, capture_output=True, check=False)
        samples.append(time.perf_counter() - start)
        if proc.returncode != 0:
            raise SystemExit(proc.stderr.decode())
    return samples


def main():
    site = harness.Site()
    try:
        site.add_cpu(ZEN4)
        site.add_module(ZEN4, "R/4.4.2")
        site.write_cpuinfo("zen4")
        env = harness.base_env(site, ZEN4, ["R/4.4.2"], gpu="none")
        argv = list(harness.GUARD_ARGV)
        time_command(argv, env, WARMUP)
        cold = time_command(argv, env, N)

        env["TMPDIR"] = site.root
        env["SLURM_JOB_ID"] = "1"
        env["SLURM_STEP_ID"] = "batch"
        time_command(argv, env, 1)
        warm = time_command(argv, env, N)

        baseline_argv = [sys.executable, "-I", "-c", "pass"]
        time_command(baseline_argv, {"PATH": "/usr/bin:/bin"}, WARMUP)
        baseline = time_command(baseline_argv, {"PATH": "/usr/bin:/bin"}, N)
    finally:
        site.close()

    uname = subprocess.run(["uname", "-srvm"], capture_output=True, encoding="utf-8", check=False)
    print("host:", uname.stdout.strip())
    print("python:", sys.version.split()[0], sys.executable)
    print("method: time.perf_counter around subprocess.run of the command below")
    print("command:", " ".join(argv))
    print("case: CPU already matches; accel unset; nvidia-smi stub exits non-zero")
    print("includes: Python startup, one cpupath, one accelpath, no module reload")
    print("cold (no SLURM_JOB_ID, archdetect every time):", percentile_report(cold))
    print("warm (cache hit after one prime, same job id):", percentile_report(warm))
    print("baseline python3 -I -c pass:", percentile_report(baseline))


if __name__ == "__main__":
    main()
```

Source: [`tests/measure_noop.py`](https://github.com/stackhands/eessi-arch-guard/blob/main/tests/measure_noop.py) in `eessi-arch-guard`.

:::

| | Stock Slurm + EESSI | `module reload` in the script | `eessi-arch-guard` |
|---|---|---|---|
| Batch script that purges and loads | Right tree already | Not needed | Not needed |
| Batch script that inherits modules | Wrong tree, no message | Right tree with plain EESSI; check on a site-layered stack | Right tree |
| Interactive `srun` from a loaded login shell | Wrong tree, no message | Nowhere to put it | Right tree, as a `TaskProlog` |
| Target that cannot be loaded | Opaque error or silent fallback | Lmod error text | Exit 78 with `--strict`, one line on stderr |

::: spoiler

### By hand

The check is a comparison of two strings and a conditional reload.
In a job script:

```bash
want=$(/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath | cut -d: -f1)
if [ "${EESSI_SOFTWARE_SUBDIR-}" != "$want" ]; then
    saved=$(module --terse list 2>&1 | grep -v -E '^(EESSI/|2026$)' || true)
    module purge
    unset EESSI_SOFTWARE_SUBDIR EESSI_SOFTWARE_SUBDIR_OVERRIDE EESSI_MODULEPATH \
          EESSI_ACCELERATOR_TARGET EESSI_ACCELERATOR_TARGET_OVERRIDE
    module load EESSI/2026.06    # or module load 2026 on Snellius
    for m in $saved; do module load "$m" || exit 78; done
fi
```

This works, and for one group's scripts it may be all you want.
The question about a cluster with one CPU type, under "More commands for this problem", runs it on a node whose environment was loaded for another target.
What it leaves to you:

- It never runs for an interactive `srun`, which has no script.
  Nothing but a `TaskProlog` covers that, and a prolog cannot `module load`: it has to print `export NAME=value` lines for Slurm to apply.
  Computing those lines means diffing the environment before and after the reload.
- `module load ... | tail` or any other pipe runs the load in a subshell and changes nothing in your shell, while still printing "loaded successfully".
  So does `module reload | tail`.
- It ignores the accelerator target, so a job moving from a CPU node to a GPU node keeps the module tree built for CPU nodes.
- A module that exists for `zen2` and not for `zen4` fails halfway through the loop, with part of the old environment already gone.
- It costs a full Lmod start per task.

The guard packages those five tested checks in a single copyable binary for any node.

:::

## Running `eessi-arch-guard` in a job script or `TaskProlog`

Try `module reload` first for stock EESSI: it detects the compute node architecture again.
Use strict guard mode if a missing module must stop the job.
Before using strict mode, create a private workspace once with `mkdir -p -m 700 ~/.local/state/eessi-arch-guard` (or use an existing private `EESSI_ARCH_GUARD_WORKDIR` or `TMPDIR`).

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

::: spoiler

### By hand

`--dry-run` prints `key: value` lines, or one line of JSON with `--json`, and changes nothing.
The decision in it compares two values, and both are one command away:

```bash
echo "loaded:   ${EESSI_SOFTWARE_SUBDIR-none}"
echo "detected: $(/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath | cut -d: -f1)"
/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh accelpath   # the GPU target, where the node has one
```

On a zen5 node without a GPU, with EESSI 2026.06 loaded, the three lines printed:

```output
loaded:   x86_64/amd/zen5
detected: x86_64/amd/zen5
```

The `accelpath` line printed nothing and returned status 3, its answer on a node where it finds no accelerator.

`--check-submit --target T` reads `LOADEDMODULES` and looks for each module in the module tree of target `T`.
With EESSI loaded, the same loop is:

```bash
target=x86_64/amd/zen4
tree=$EESSI_PREFIX/software/$EESSI_OS_TYPE/$target/modules/all
for m in ${LOADEDMODULES//:/ }; do
    case $m in EESSI/*|2026) continue ;; esac
    [ -e "$tree/$m.lua" ] || echo "loaded module absent from $target: $m"
done
```

With `SciPy-bundle/2026.05-gfbf-2026.1` loaded on a zen5 node the loop printed nothing: each of the 29 loaded modules has a zen4 build.
"More commands for this problem" runs it again with a module that zen4 lacks.

The guard makes the comparison through `eb-stack stack arch`, so it needs `eb-stack` on `PATH`.
It also counts modules installed with EESSI-extend, under `versions/$EESSI_VERSION/software/$EESSI_OS_TYPE/$target/modules/all` of `EESSI_USER_INSTALL` and `EESSI_PROJECT_INSTALL`.
It exits 0 when every loaded module is there, 1 when one is missing and 2 on bad input, so a wrapper can stop before `sbatch`.
The loop reads the EESSI tree alone and exits 0 either way.

The `TaskProlog` wiring is site work, done once as root:

```bash
install -m 755 eessi-arch-guard-VERSION-x86_64-linux-musl /usr/local/sbin/eessi-arch-guard   # same path on every compute node
# then one line in slurm.conf, and have slurmd on every node read the file again:
#   TaskProlog=/usr/local/sbin/eessi-arch-guard
```

The prolog needs root on every compute node.
Slurm starts a task prolog with no arguments.
The guard then runs with its defaults and is fail-open: after a failed reload it exits 0 and the task starts with the environment it was submitted with.
The hand version is a script of your own at that path.
Slurm applies each `export NAME=value` and `unset NAME` line the script prints and takes nothing else from it.
The script therefore has to run the reload in a subshell and print the difference between the two environments.

:::

Inside a Slurm batch script targeting heterogeneous nodes (when the site has not already wired `TaskProlog=/usr/local/sbin/eessi-arch-guard`), evaluate `--shell --strict` inside each step before loading compute modules:

``` bash
#!/usr/bin/env bash
#SBATCH --partition=gpu
#SBATCH --gpus=1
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
  module load Python/3.14.2-GCCcore-15.2.0
  python3 run_simulation.py
'
```

When the inherited `EESSI_SOFTWARE_SUBDIR` already matches the compute node, the guard prints nothing to evaluate and the step goes on.
When they differ, what it prints is ordinary shell: `export` and `unset` lines for the reloaded environment.
Replace `run_simulation.py` in the job script with your own program.
Change the partition, the module and that line; keep the `if` block as it is.

This is the start of the 35 lines from the measured step above (site paths shortened):

```output
eessi-arch-guard: reloaded modules for x86_64/amd/zen4 (loaded for x86_64/amd/zen2)
export EESSI_ARCHDETECT_OPTIONS=x86_64/amd/zen4:x86_64/amd/zen3:x86_64/amd/zen2:x86_64/generic
export EESSI_ARCH_GUARD_RELOADED='x86_64/amd/zen2->x86_64/amd/zen4'
export EESSI_MODULEPATH=/.../versions/2026.06/software/linux/x86_64/amd/zen4/modules/all
...
```

The first line goes to stderr, so it goes to the job log and the `eval` never sees it.
`EESSI_ARCH_GUARD_RELOADED` stays in the environment: `echo $EESSI_ARCH_GUARD_RELOADED` in a job tells you, or whoever sent the ticket, that a reload happened and from what to what.

## Fail-fast contract (`exit 78`)

With `--strict`, if `eessi-arch-guard` cannot make its decision (EESSI's CPU detection fails, EESSI has no software directory for the node's CPU, or the loaded environment is inconsistent), it prints a one-line diagnostic (to stderr with `--shell`, as a `print` line in prolog mode) and exits with code **78** (`EX_CONFIG`).
As the site `TaskProlog`, Slurm passes no arguments, so the guard never runs strict there and exits 0 unless a prolog it was configured to chain to fails; use a site-owned wrapper or the batch-script pattern when a mismatch must stop the job.
With the status check above, the job step propagates the guard failure, which Slurm records as `ExitCode=78:0` in `sacct`, separating environment configuration failures immediately from application bugs (`exit 1`) or out-of-memory kills (`OOM`).

:::: challenge
## Trace a `zen2` to `zen4` mismatch

You log into a `zen2` head node, run `module load EESSI/2026.06`, and submit a job to a `zen4` partition with `sbatch`.
Without `eessi-arch-guard`, `echo $EESSI_SOFTWARE_SUBDIR` inside the job prints `x86_64/amd/zen2`.
What does the strict, status-checked guard reload above (or `eessi-arch-guard` as Slurm `TaskProlog`) do differently on a `zen4` compute node vs when the job runs on a `zen2` compute node?

::: solution
## Solution

- On the `zen4` compute node, `eessi-arch-guard` detects that the live [CPU target](../learners/reference.md#glossary) (`x86_64/amd/zen4`) disagrees with inherited `EESSI_SOFTWARE_SUBDIR` (`x86_64/amd/zen2`), reloads EESSI for `zen4`, and emits updated `export`/`unset` lines so the workload runs with AVX-512 builds.
- On a `zen2` compute node, the inherited target matches the hardware; the guard confirms it in about 2 ms including process start, prints nothing to evaluate, and Lmod is never started.

:::

::::

:::: challenge
## Why `set -e` does not save you

A job script starts with `set -e` and then runs `eval "$(eessi-arch-guard --shell --strict)"`.
On the compute node the guard cannot load the target and exits 78.
Why does the job go on, and what is the form that stops it?

::: solution
## Solution

The command substitution keeps the guard's output and drops its status.
`eval` then returns the status of the text it evaluated.
With `--shell`, the guard's diagnostic goes to stderr, outside the text that `eval` gets.
Whatever that text contains, `eval` reports how running it went, and the guard's 78 is gone by then.
`set -e` sees 0 and the workload starts with the wrong stack.

The form from this episode tests the guard's own status:

```bash
if delta="$(eessi-arch-guard --shell --strict)"; then
  eval "$delta"
else
  exit "$?"
fi
```

An assignment returns the status of its command substitution, so the `if` sees the 78 and the step ends with it.
Slurm then records `ExitCode=78:0`.

:::

::::

## More commands for this problem

### Which CPU target does this node report?

A ticket says a program stops with `Illegal instruction` on one partition.
The first thing to learn is which EESSI CPU target that node detects, and which one the shell was loaded for.
`eessi-arch-guard --dry-run` prints both and changes nothing.
This was run with `eessi-arch-guard` 0.5.0 inside a batch job, right after EESSI was loaded on the node itself, and the output block is what the command printed:

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1; eessi-arch-guard --dry-run
```

```output
mode: prolog
strict: false
announce: true
config: none
chain: none
timeout: 60
syslog: none
syslog_all: false
syslog_pen: 32473
job: 1234567
step: -5
localid: 0
cache: /tmp/.eessi-arch-guard.1000.node1.1234567.-5.prolog.b04e2596517e110c (miss)
decision: noop
was: x86_64/amd/zen5
now: x86_64/amd/zen5
was_accel: none
now_accel: none
compare_accel: true
pin: none
eessi: none
modules: none
marker: none
detail: target already matches this node
message: none
exit: 0
```

`now` is the target of this node and `was` is the one the environment was loaded for.
They agree here, so the decision is `noop` and a real run would print nothing.
In a step that inherited its environment from a login node with another CPU, `was` differs from `now`, and a real run reloads the modules for `now`.
`job`, `step` and `cache` are there because the command ran in a job; the cache file is named and, in a dry run, not written.
`--json` gives the same keys on one line for a script.

::: spoiler

### By hand

In the same job:

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1; echo "$EESSI_SOFTWARE_SUBDIR"; "$EESSI_PREFIX/init/eessi_archdetect.sh" cpupath
```

```output
x86_64/amd/zen5
x86_64/amd/zen5
```

The first line is what the environment was loaded for and the second is what EESSI's own detection script says about this node.
The guard runs the same script.
It also reads the cgroup of the task, so a task is judged by the processors it may run on.

:::

The next six questions were run with `eessi-arch-guard` 0.5.1, and with `eb-stack` 0.14.1 for `--check-submit`.
They ran in batch jobs on one zen5 node with EESSI 2026.06, and every output block is what the commands printed.

### Which revision of EESSI does this node have?

A module that was published an hour ago is not on a node until its CernVM-FS client has fetched the new catalog.
`--check-revision` reads the revision from the output of `cvmfs_config stat`, which you save to a file first:

```bash
cvmfs_config stat software.eessi.io > cvmfs-stat.txt
eessi-arch-guard --check-revision --stat cvmfs-stat.txt
```

```output
revision 34648
```

With `--min` the command compares, and its exit status says whether the node has caught up:

```bash
eessi-arch-guard --check-revision --stat cvmfs-stat.txt --min 40000; echo "status $?"
```

```output
behind revision 34648 is older than 40000
status 1
```

The node had the revision of the first output, so a job that needs revision 40000 has to wait.
Status 0 means the node is at `--min` or newer, and status 2 that the file has no revision in it.
The command reads the file and does not refresh the client.

::: spoiler

### By hand

```bash
attr -g revision /cvmfs/software.eessi.io
cvmfs_config stat -v software.eessi.io | grep Revision
```

```output
Attribute "revision" had a 5 byte value for /cvmfs/software.eessi.io:
34648
File Catalog Revision: 34648 (expires in 1 minutes)
```

CernVM-FS gives the revision as the extended attribute `user.revision` of the mount point, which `attr -g revision` reads.
`cvmfs_config stat -v` prints it with the time until the client looks for a newer catalog.
The comparison with a minimum is `[ "$rev" -ge 40000 ]` in a script of your own.

:::

### Is EESSI a CernVM-FS mount here, and which modules come first?

A directory `/cvmfs/software.eessi.io` that somebody copied to a local disk passes `ls` and is not the client mount.
`--check-mount` reads the mount table for the repository, and `MODULEPATH` for the order of two module directories.
With no other option the two are the site directory and the EESSI directory that the `EESSI` module set:

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1
eessi-arch-guard --check-mount; echo "status $?"
```

```output
ok   /cvmfs/software.eessi.io is on a cvmfs mount (fuse, source cvmfs2)
ok   site modules /cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_64/amd/zen5/modules/all precede /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/modules/all
status 0
```

Both lines say `ok`: the repository is a `fuse` mount whose source is `cvmfs2`, and the site directory comes before EESSI's on `MODULEPATH`.
`--site` names another directory to look for.
Here it is the project tree of [the eb-local episode](02-user-builds-with-eb-local.md), which this shell has not loaded:

```bash
eessi-arch-guard --check-mount --site /project/mygroup/eb-overlay/versions/2026.06/software/linux/$EESSI_SOFTWARE_SUBDIR/modules/all --eessi "$EESSI_SOFTWARE_PATH/modules/all"; echo "status $?"
```

```output
ok   /cvmfs/software.eessi.io is on a cvmfs mount (fuse, source cvmfs2)
FAIL site modules /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen5/modules/all are not on MODULEPATH
status 1
```

Status 1 and a `FAIL` line: a `module load` in this shell does not find the project's modules.
After `eval "$(eb-local --project /project/mygroup/eb-overlay env)"` the same command printed two `ok` lines and status 0.
Status 2 means the command could not make the check, for example in a shell with no EESSI loaded and no `--site` and `--eessi`.

::: spoiler

### By hand

In the same shell:

```bash
findmnt -T /cvmfs/software.eessi.io -o TARGET,SOURCE,FSTYPE
echo "$MODULEPATH" | tr ':' '\n' | grep -n 'modules/all$'
```

```output
TARGET                   SOURCE    FSTYPE
/cvmfs/software.eessi.io systemd-1 autofs
/cvmfs/software.eessi.io cvmfs2    fuse
1:/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_64/amd/zen5/modules/all
2:/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/modules/all
```

The mount table has two entries for the path: the `autofs` entry that waits for the first access, and the `fuse` mount from `cvmfs2` that it starts.
The second command numbers the entries of `MODULEPATH`, and Lmod searches the lower number first.
The guard reads the same table from `/proc/self/mountinfo`.

:::

### Will the loaded modules exist where the job runs?

`--check-submit --target` runs on the login node, before `sbatch`.
It looks for each loaded module in the module tree of the target the job will get:

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1
module load SciPy-bundle/2026.05-gfbf-2026.1
eessi-arch-guard --check-submit --target x86_64/amd/zen4; echo "status $?"
```

```output
eessi-arch-guard: check-submit: 29 loaded module(s) available for x86_64/amd/zen4
status 0
```

One `module load` brought in 28 more modules, and zen4 has all 29.
The usual miss is a module that a project built on one node type.
The next lines write a one-line module `mytool/1.0` into the project tree for this node's target, load it, and ask again:

```bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
mods=$EESSI_PROJECT_INSTALL/versions/2026.06/software/linux/$EESSI_SOFTWARE_SUBDIR/modules/all
mkdir -p "$mods/mytool"
echo 'setenv("MYTOOL_VERSION", "1.0")' > "$mods/mytool/1.0.lua"
module load EESSI-extend/2026.06-easybuild 2>/dev/null
module load mytool/1.0
eessi-arch-guard --check-submit --target x86_64/amd/zen4; echo "status $?"
```

```output
eessi-arch-guard: check-submit: loaded module absent from x86_64/amd/zen4: mytool/1.0
status 1
```

Status 1, and the line names the module: the job would start on zen4 without `mytool`.
[Building for another CPU](09-building-for-another-cpu.md) is the way to give zen4 its own build before you submit.

::: spoiler

### By hand

In the same shell, the loop from the "By hand" section above.

```bash
target=x86_64/amd/zen4
tree=$EESSI_PREFIX/software/$EESSI_OS_TYPE/$target/modules/all
for m in ${LOADEDMODULES//:/ }; do
    case $m in EESSI/*|2026) continue ;; esac
    [ -e "$tree/$m.lua" ] || echo "loaded module absent from $target: $m"
done
```

```output
loaded module absent from x86_64/amd/zen4: mytool/1.0
```

The loop prints the same module here.
It reads the EESSI tree alone, so it would print that line for a project module that zen4 does have.
The guard reads the project tree and your own tree too.

:::

### What does a reload look like on a cluster with one CPU type?

On such a cluster the guard finds nothing to reload.
To see a reload anyway, load EESSI for an older target than the node's and then unset the variable that pinned it.
The shell is then in the state that a step inherits from a login node with an older CPU:

```bash
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen4
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1
unset EESSI_SOFTWARE_SUBDIR_OVERRIDE
echo "$EESSI_SOFTWARE_SUBDIR"
eessi-arch-guard | cut -c 1-100
```

```output
x86_64/amd/zen4
export EESSI_ARCHDETECT_OPTIONS=x86_64/amd/zen5:x86_64/amd/zen4:x86_64/amd/zen3:x86_64/amd/zen2:x86_
export EESSI_ARCH_GUARD_RELOADED=x86_64/amd/zen4->x86_64/amd/zen5
export EESSI_MODULEPATH=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/mod
export EESSI_SITE_MODULEPATH=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_64/
export EESSI_SITE_SOFTWARE_PATH=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_
export EESSI_SOFTWARE_PATH=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5
export EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen5
export LMOD_PACKAGE_PATH=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/.l
export LMOD_RC=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_64/amd/zen5/.lmod
export MODULEPATH=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_64/amd/zen5/mo
export _ModuleTable001_=X01vZHVsZVRhYmxlXyA9IHsKTVR2ZXJzaW9uID0gMywKY19yZWJ1aWxkVGltZSA9IDcyMDAsCmNf
export _ModuleTable002_=IildXSwKfSwKZm4gPSAiL2N2bWZzL3NvZnR3YXJlLmVlc3NpLmlvL2luaXQvbW9kdWxlcy9FRVNT
export _ModuleTable003_=elkwTDJkbGJtVnlhV01pS1E9PSIsCn0sClsiTDJOMmJXWnpMM052Wm5SM1lYSmxMbVZsYzNOcExt
export _ModuleTable004_=b2Z0d2FyZS9saW51eC94ODZfNjQvYW1kL3plbjUvbW9kdWxlcy9hbGwiCiwgIi9jdm1mcy9zb2Z0
export __LMOD_REF_COUNT_LMOD_RC=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x86_
export __LMOD_REF_COUNT_MODULEPATH=/cvmfs/software.eessi.io/host_injections/2026.06/software/linux/x
print eessi-arch-guard: reloaded modules for x86_64/amd/zen5 (loaded for x86_64/amd/zen4)
```

The first line is the target the shell was loaded for, on a zen5 node.
The other lines are what Slurm gets from the guard as a `TaskProlog`, which Slurm runs with no options as this command did.
There is an `export` line for each variable the reload changed, cut to 100 characters here, and a `print` line that Slurm writes to the task's output.

`step.sh` from the start of this episode, started from a shell in the same state:

```bash
srun --ntasks=1 --time=00:05:00 bash step.sh
```

```output
== cpu: AMD Ryzen 9 9950X 16-Core Processor
== inherited EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen4
after module reload: x86_64/amd/zen5
== after guard: EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen5
```

This shell loaded EESSI with EESSI's own init, so `module reload` detected zen5 again and the guard had nothing left to reload.
On the site of the first output in this episode, `module reload` left the old target in place.

::: spoiler

### By hand

From the same starting state: the reload block from the "By hand" section above, and one `echo`.

```bash
want=$(/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath | cut -d: -f1)
if [ "${EESSI_SOFTWARE_SUBDIR-}" != "$want" ]; then
    saved=$(module --terse list 2>&1 | grep -v -E '^(EESSI/|2026$)' || true)
    module purge
    unset EESSI_SOFTWARE_SUBDIR EESSI_SOFTWARE_SUBDIR_OVERRIDE EESSI_MODULEPATH \
          EESSI_ACCELERATOR_TARGET EESSI_ACCELERATOR_TARGET_OVERRIDE
    module load EESSI/2026.06    # or module load 2026 on Snellius
    for m in $saved; do module load "$m" || exit 78; done
fi
echo "$EESSI_SOFTWARE_SUBDIR"
```

```output
Module for EESSI/2026.06 loaded successfully
x86_64/amd/zen5
```

The first line is the message of `module load EESSI/2026.06`, and the second is the target after the block: zen5.

:::

### What does the guard add to a site prolog?

A site that already has a `TaskProlog` keeps it: `--chain` runs it first and passes on what it prints.
`--timeout` bounds the guard from its start, the chained prolog included, and `--syslog` names where decisions are logged.
From release 0.6.0 a `chain` program still running at the limit is stopped, and a `syslog` key in the configuration file wins over the environment.
Slurm passes no options to a prolog, so on a cluster the three are the keys `chain`, `timeout` and `syslog` of `/etc/eessi-arch-guard.conf`.
Here they are options, with a two-line prolog of your own:

```bash
printf '%s\n' '#!/bin/bash' 'echo "export SITE_SCRATCH=/scratch/$SLURM_JOB_ID"' > ~/site-prolog.sh
chmod +x ~/site-prolog.sh
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1
eessi-arch-guard --chain ~/site-prolog.sh --timeout 10; echo "status $?"
eessi-arch-guard --dry-run --syslog unix://$HOME/guard.sock | grep -E '^(syslog|decision)'
```

```output
export SITE_SCRATCH=/scratch/1234567
status 0
syslog: unix:///home/alice/guard.sock
syslog_all: false
syslog_pen: 32473
decision: noop
```

The first line is the site prolog's, passed on unchanged.
The guard added no line to it, since the shell was loaded for this node, and exited 0.
The last four lines are from the dry run: it shows the log target the guard would use and sends no event.

::: spoiler

### By hand

In the same shell:

```bash
~/site-prolog.sh
timeout 10 /cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath
```

```output
export SITE_SCRATCH=/scratch/1234567
x86_64/amd/zen5
```

A wrapper script that runs the site prolog and then the check does the chaining, and `timeout` bounds the detection.
A log line by hand is one `logger --rfc5424 --msgid EESSI_ARCH_RELOAD` command.
No output of it is recorded here.

:::

### What does a reload that cannot be made look like?

The guard reloads every loaded module or none of them.
A module that exists for the old target and not for the node's stops the reload.
These lines write `mytool/1.0` into your own tree for zen4 alone, load it in a shell loaded for zen4, and run the strict form on a zen5 node.
They need the private directory from "What you need":

```bash
mods=~/eessi/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all
mkdir -p "$mods/mytool"
echo 'setenv("MYTOOL_VERSION", "1.0")' > "$mods/mytool/1.0.lua"
unset EESSI_PROJECT_INSTALL
export EESSI_USER_INSTALL="$HOME/eessi"
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen4
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash >/dev/null 2>&1
module load EESSI-extend/2026.06-easybuild 2>/dev/null
module load mytool/1.0
unset EESSI_SOFTWARE_SUBDIR_OVERRIDE
eessi-arch-guard --shell --strict; echo "status $?"
```

```output
eessi-arch-guard: this node is x86_64/amd/zen5, the modules were loaded for x86_64/amd/zen4; not available for this target: mytool/1.0; environment left as it was
export EESSI_ARCH_GUARD_FAILED='x86_64/amd/zen4->x86_64/amd/zen5'
status 78
```

The first line went to stderr and names the module.
The `export` line is all that an `eval` would get, and the status is 78.
Without `--strict` the same message comes as a `print` line and the status is 0, so the task starts with the zen4 environment.

::: spoiler

### By hand

```bash
ls -d ~/eessi/versions/2026.06/software/linux/x86_64/amd/*/modules/all/mytool
```

```output
/home/alice/eessi/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all/mytool
```

One directory, under `zen4`: the module has no zen5 build.
The hand-written reload finds that out at `module load "$m" || exit 78`, after `module purge` has removed the old environment.

:::

### Which node types have this module, asked from a login node?

`module avail` on a login node reads the tree of the login node's CPU.
`eb-stack where` answers for every node type at once, from a small inventory that each build writes into one shared directory.
The run here used two trees of EESSI 2026.06 as the two node types.
Each tree of 456 modules took 31 seconds from a cold CernVM-FS cache on a workstation, and 3 seconds or less on a cluster node whose cache was warm.

A signing key comes first, made once and kept outside the shared directory:

```bash
mkdir -p keys inv
openssl genpkey -algorithm ed25519 -out keys/inventory.pem
openssl pkey -in keys/inventory.pem -pubout -out keys/inventory.pub
```

Each build, or a job on each node type, then writes the inventory of its own tree:

```bash
E=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd
for t in zen2 zen4; do
    eb-stack stack inventory --target x86_64-$t --shard full \
        --modules-dir $E/$t/modules/all --out-dir inv --key keys/inventory.pem
done
```

```output
wrote inv/shards/x86_64-zen2/full.json (target=x86_64-zen2 shard=full scope=arch modules=456 aliases=2 signed=true)
wrote inv/shards/x86_64-zen4/full.json (target=x86_64-zen4 shard=full scope=arch modules=456 aliases=2 signed=true)
```

Each file is 87558 bytes, mode `0644`, and holds one record for each modulefile with its SHA-256 digest:

```output
{"digest":"sha256:80f7df63362e958d3920a6a1a82a89ce5abc47467b82e1e1aa34fd86b9df1991","kind":"lua","module":"ANTLR","path":"ANTLR/2.7.7-GCCcore-15.2.0-Java-21.lua","version":"2.7.7-GCCcore-15.2.0-Java-21"}
```

From then on, any node that sees `inv` can ask:

```bash
eb-stack where --targets --inventory-dir inv --public-key keys/inventory.pub
eb-stack where HDF5 --inventory-dir inv --public-key keys/inventory.pub
eb-stack where Java/21 --inventory-dir inv --public-key keys/inventory.pub
eb-stack where eOn --inventory-dir inv --public-key keys/inventory.pub; echo "status $?"
```

```output
x86_64-zen2  scope=arch shards=1 modules=456 newest=2026-12-22T18:54:35Z
x86_64-zen4  scope=arch shards=1 modules=456 newest=2026-12-22T18:55:05Z
HDF5/2.1.1-gompi-2026.1
  present: x86_64-zen2, x86_64-zen4
Java/21.0.8 (via alias Java/21)
  present: x86_64-zen2, x86_64-zen4
no module matching 'eOn' found across 2 shard(s)
status 1
```

A module that one target has and another lacks gets a `missing:` line beside `present:`.
The same commands were run on a `zen2` cluster node after the eOn build of [From scratch: eOn](07-from-scratch-eon.md), with one more inventory for the project tree that build wrote:

```bash
P=$HOME/eessi-workflow-installs/5c9027df296f1b8aab0e/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all
eb-stack stack inventory --target x86_64-zen2 --shard project \
    --modules-dir "$P" --out-dir inv --key keys/inventory.pem
eb-stack where eOn --inventory-dir inv --public-key keys/inventory.pub; echo "status $?"
```

```output
wrote inv/shards/x86_64-zen2/project.json (target=x86_64-zen2 shard=project scope=arch modules=5 aliases=0 signed=true)
eOn/3.7.1-foss-2026.1
  present: x86_64-zen2
  missing: x86_64-zen4
status 0
```

The five modules are eOn and the four dependencies it built.
A second shard of one target adds to the first.
The `missing:` line says a job on a `zen4` node would not find eOn.
`--verbose` adds the modulefile path, its digest and the time of the inventory for each target, and `--tsv` and `--json` give the same rows to a script:

```bash
eb-stack where HDF5 --target x86_64-zen4 --tsv --inventory-dir inv --public-key keys/inventory.pub
```

```output
HDF5/2.1.1-gompi-2026.1	x86_64-zen4	arch	full	HDF5/2.1.1-gompi-2026.1.lua	sha256:23a239b5ec01fc96b04a7658cfc58926a2d973a68ef72ea97f3787d478ed2f32	2026-12-22T18:55:05Z
```

Before you trust a shared inventory, check every file against the public key:

```bash
eb-stack where --verify --require-signature --inventory-dir inv --public-key keys/inventory.pub
```

```output
ok: verified 2 shard(s) (2 signed, 912 module records)
```

`EB_STACK_INVENTORY_DIR` and `EB_STACK_INVENTORY_PUBKEY` stand in for the two options, so a site sets them once in a profile and the question becomes `eb-stack where HDF5`.

::: spoiler

### By hand

With every tree mounted on the node you are on, list the module directory of each target:

```bash
E=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd
for t in zen2 zen4; do
    ls "$E/$t/modules/all/HDF5/" 2>/dev/null | sed "s@^@$t: HDF5/@; s@\.lua\$@@"
done
```

```output
zen2: HDF5/2.1.1-gompi-2026.1
zen4: HDF5/2.1.1-gompi-2026.1
```

The loop works for EESSI, where each node sees every tree.
It does not work for a site or project tree that is mounted on its own node type alone: there the by-hand answer is one job on each partition that runs `module avail`, and a wait in each queue.
The loop also knows nothing of `Java/21` as a name for `Java/21.0.8`, and nothing says who wrote the listing or when.

:::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eessi-arch-guard` command reference](https://stackhands.github.io/eessi-arch-guard/reference/cli.html)
- [`eessi-arch-guard --check-submit` inputs and statuses](https://stackhands.github.io/eessi-arch-guard/reference/check-submit.html)

::: keypoints
- Slurm's default `--export=ALL` copies login-node `EESSI_*` variables onto compute nodes of different architectures.
- A script that starts with `module purge` and loads EESSI itself needs no guard; test `module reload` on your own site before relying on it.
- `eessi-arch-guard` covers what a script cannot: interactive `srun` through a `TaskProlog`, accelerator targets, and a per-task cost of about 2 ms where `module reload` costs about 1 s.
- Under `--strict`, a mismatch the guard cannot fix exits with code 78 (`EX_CONFIG`), and `sacct` shows that code.

:::
