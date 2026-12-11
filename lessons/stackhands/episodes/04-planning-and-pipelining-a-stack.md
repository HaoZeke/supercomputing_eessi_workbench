---
title: "Planning and pipelining a stack with eb-stack, eb-pipeline, and workflow templates"
teaching: 25
exercises: 15
---

::: questions
- Why do monolithic `eb --easystack` loops fail on large HPC software releases?
- How do `eb-stack`, `eb-pipeline`, and `easybuild-workflow-template` separate dependency solving, inode admission, and cluster execution?
:::

::: objectives
- Generate a sharded build plan held to an inode budget with `eb-stack stack shard` and `eb-stack stack admit`.
- Connect a declarative site file to `eb-pipeline` to produce machine-readable run results, JUnit reports through its companion `eb-junit`, and provenance attestations.
- Run a reproducible Snakemake + Pixi single-recipe dry run with `easybuild-workflow-template`.
:::

## Why monolithic `eb --easystack` runs hit operational walls

This episode is for people who build a full stack. If you install a handful of packages for users, `eb --robot` in one job is the right tool and [the eb-local episode](02-user-builds-with-eb-local.md) is all you need. If your stack is built and published by the EESSI bot onto CernVM-FS, the bot already shards by pull request and publishes by transaction; what follows is for a site tree on a shared POSIX file system with a quota.

Compiling three packages interactively with `eb --robot` works smoothly. Building 150 packages for an annual cluster software stack exposes three structural limits in stock EasyBuild:

1. **No upfront wave sharding:** Running one big `eb --easystack stack.yaml --robot` serializes independent branches or relies on fragile job-submission glue (`--job`) that lacks global concurrency control.
2. **Scratch inode blind spots:** Parallel builds of LLVM, GCC, Boost, PyTorch, or Qt unpack hundreds of thousands of small temporary files simultaneously. Stock EasyBuild never checks remaining scratch inode quota before admitting another build wave, causing late-stage `ENOSPC` / `EDQUOT` crashes that waste hours of CPU allocation.
3. **Ad-hoc CI and site scripts:** Teams end up maintaining thousands of lines of custom Jenkinsfiles and shell wrappers to map changed easyconfigs to partitions, collect JUnit pass/fail summaries, and check CVMFS publication status.

## Three focused layers in `stackhands`

| Need | Stock EasyBuild / EESSI-bot | `stackhands` component |
|---|---|---|
| Solve dependency graph, shard waves, admit jobs against scratch inodes | Flat `eb --easystack`; no inode admission control | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full graph, partitions independent shards (`stack shard --inode-quota`), and admits or refuses live jobs (`stack admit`, exit `0` or `78`) |
| Drive site builds from one config with JUnit & checks | Custom Jenkins / bash wrappers tied to GitHub webhooks | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one site file, invokes `eb-stack`, launches each phase through `srun`, verifies outputs, and records attestations; its companion `eb-junit` turns run results into JUnit XML |
| Run resumable single-recipe workflows in a locked coordinator env | Ad-hoc build scripts that overwrite prefixes | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses Snakemake + Pixi for a content-addressed install, smoke test and optional closure export |

## Step 1: Solve, shard, and admit with `eb-stack`

`eb-stack` separates *planning* from *execution*. You inspect the exact DAG, shard assignments (`prelude.list`, `shard-NN.list`, `plan.json`), and scratch inode footprint before spending a single compute core-hour:

``` bash
# Shard a build list against EESSI + site modules under a scratch inode quota
eb-stack stack shard \
  --build-list zen4.list \
  --easyconfigs /path/to/easyconfigs \
  --installed-modules-dir /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all \
  --shards 8 \
  --inode-quota 500000 \
  --inode-margin 100000 \
  --out-dir shards

# Gate an individual build job against live scratch quota and active reservations (0 admits, 78 refuses, 1 or 2 is an input or usage error)
eb-stack stack admit \
  --quota-json quota.json \
  --footprint 351000 \
  --job 4411 \
  --reservations reservations \
  --live-jobs 4401,4402
```

`stack admit` is small enough to try with no build at all. Give it a quota and a footprint. Here the account has 1,000,000 inodes of which 600,000 are used, and a heavy build asks for 351,000:

```bash
echo '{"inodes_soft":1000000,"inodes_used":600000}' > quota.json
eb-stack stack admit --quota-json quota.json --footprint 351000 --job 4411 --reservations res
echo "rc=$?"
```

```output
{"admitted":false,"available":400000,"footprint":351000,"headroom":-51000,"job":"4411","margin":100000,"refusal":"51000 inodes short: 400000 available, 0 reserved, footprint 351000, margin 100000","reservation":null,"reserved":0,"soft":1000000,"used":600000, ...}
rc=78
```

400,000 are free, the job needs 351,000, and the default margin keeps 100,000 back, so it is 51,000 short and is refused with exit 78. Nothing was reserved. A light build under the same quota goes through, and leaves a reservation file that the next call counts:

```bash
eb-stack stack admit --quota-json quota.json --footprint 20000 --job 4413 --reservations res
echo "rc=$?"; ls res
```

```output
{"admitted":true,"available":400000,"footprint":20000,"headroom":280000,"job":"4413","margin":100000,"refusal":null,"reservation":"res/4413.json", ...}
rc=0
4413.json
```

In a pipeline `--quota-cmd` replaces `--quota-json` with the site's own quota command, and `--lock` makes the observation and the reservation one step, so two jobs starting together cannot both take the last headroom. When shards' combined footprints would exceed `--inode-quota` minus `--inode-margin`, `eb-stack stack shard` caps `max_concurrent_shards` in `plan.json`; `admit` is the check each job makes when it actually starts.

::: spoiler

### By hand

The decision is one subtraction, and you can make it in a job prolog:

```bash
# inodes in use and the soft limit, parsed from your file system's quota
# command (lfs quota, mmlsquota, quota -s); the columns differ per system
used=600000
soft=1000000
[ $(( soft - used - 100000 )) -ge 351000 ] || exit 78
```

What that leaves open is everything concurrent. Twelve jobs that start in the same minute all read the same `used`, all pass, and together overrun the quota: the number each one needs to subtract is what the *others* are about to write, which no quota command reports. That is what the reservation files and the lock are for. The footprint itself (351,000 for which package?) has to come from somewhere too; `stack shard` writes it per shard from recorded builds.

A global cap on array concurrency (`--array=0-11%2`) avoids the overrun without any of this. It also makes the ten light builds wait for the two heavy ones.

`stack shard` has no stock equivalent: EasyBuild has no command that splits a build list. A person does it in three passes.

1. For each line of the list, ask EasyBuild what it would build, with EESSI-extend loaded: `eb LINE.eb --robot --missing-modules`.
2. Compare the answers. A module that two or more lines need is built first, in a job of its own; `stack shard` calls that set the prelude and writes it to `prelude.list`. Lines that need each other stay in one job, the needed one first.
3. Write one list file for each remaining job, and give each a footprint.

The third pass is where the hand version runs out. No stock tool records how many inodes a build tree reaches. Without measurements `stack shard` uses a table of its own: 350,000 for CP2K, 150,000 for LAMMPS, PyTorch, SeisSol, NVHPC and the Intel compilers, 60,000 for any other package, plus 1,000 for each line. By hand the number comes from `find BUILDDIR | wc -l` while a build of each heavy package runs.

:::

## Step 2: Drive site builds declaratively with `eb-pipeline`

Instead of writing a fresh orchestrator per cluster, define your site's partitions, module trees, test map, and ledger provenance settings once in a declarative site file, then let `eb-pipeline` coordinate `eb-stack`, `eb-staged-rebuild`, and `eb-keep-logs`:

``` bash
# Validate the site configuration and preview the execution plan
eb-pipeline check --site site.toml
eb-pipeline plan \
  --site site.toml \
  --list stack-2026a.yaml \
  --target cpu \
  --build-type production \
  --out plan.json

# Run the planned phases, record structured results, and verify provenance
eb-pipeline run \
  --site site.toml \
  --list stack-2026a.yaml \
  --target cpu \
  --build-type production \
  --result result.json
eb-pipeline verify \
  --site site.toml \
  --list stack-2026a.yaml \
  --target cpu \
  --build-type production \
  --from result.json

# Publish a signed relocatable closure recorded in the site's eb-stack RFC 9162 ledger.
# Needs a [closure] table with enabled = true in the site file; without it this exits 78.
eb-pipeline closure publish --site site.toml --out /srv/closures/my-tool.tar.zst my-tool/1.2.3-foss-2026.1
eb-pipeline closure verify --site site.toml /srv/closures/my-tool.tar.zst
```

<!-- vale rgoswami.ReviewRegister = NO -->

`verify` recomputes the input record from the same build list (`--list`, or `--recorded-list` to reuse the path stored in `result.json`) and checks its RFC 9162 inclusion proof. It exits 2, as a usage error, unless the site file enables input attestation with an `[attest]` table (`enabled = true`, `log_dir`, `key`, `origin`, and at least one `trusted` verifier line); see the [attestation how-to](https://stackhands.github.io/eb-pipeline/howto/attest-build-inputs.html).

<!-- vale rgoswami.ReviewRegister = YES -->

`eb-pipeline` records structured run results (`plan.json`, `result.json`, and `summary.json`/`summary.html` per run), and the bundled `eb-junit --result result.json --out junit.xml` converts them to JUnit XML, so CI dashboards and site operators see exact pass/fail counts, elapsed timings, and failing easyconfig names immediately. When `[closure] enabled = true` and the section sets `ledger_log`, `ledger_key` and `ledger_head`, `closure publish` wraps `eb-local closure export`, appends an `action = "closure"` record to that `eb-stack` ledger, and writes a detached `<out>.ledger-proof.json` packet via `eb-stack ledger prove` (see [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html)).

::: spoiler

### By hand

`eb-pipeline` has no stock equivalent. The stock answer is the script each site writes and maintains. `eb-pipeline run --dry-run` prints each command of the plan and starts nothing, and that printout is the hand version of a run. A run goes through nine phases in a fixed order: `preflight`, `licences`, `shard`, `sources`, `admission`, `build`, `checks`, `caches` and `logs`. The phases a person can type:

<!-- vale rgoswami.ReviewRegister = NO -->

| Phase or step | What a person types |
|---|---|
| `shard` | `eb-stack stack shard`, or the three passes under Step 1 |
| `sources` | `eb LINE.eb --robot --stop=fetch` for each line, on a node with network access |
| `admission` | the subtraction under Step 1, before each job starts |
| `build` | one `eb LINE.eb --robot` for each line of a unit, in list order, inside a job; after a failed line, copy its logs as in [the log episode](05-safe-rebuilds-logs-and-provenance.md) and start the next |
| `checks` | the site's own test command, once, after a build with no failure |
| `closure publish` | `eb-local closure export --sign KEY`, then `eb-stack ledger append` for the record and `eb-stack ledger prove` for the proof packet |
| `closure verify` | `eb-local closure verify` with `--allowed-signers` and `--ledger-pubkey` |

Three steps have nothing a person can type in their place. `check` validates the site file, which by hand is reading it. `verify` recomputes a record of the inputs and checks its inclusion proof with `rfc9162-sidecar verify-proof`; without the attestation log there is nothing to check against. `eb-junit` writes XML from `result.json`, and a hand run has no `result.json`.

<!-- vale rgoswami.ReviewRegister = YES -->

What the hand version loses first is the single answer at the end. `run` exits 1 when a line or a phase failed, else 78 when something was refused, else 75 when a step is pending, else 0, and `result.json` holds the status and the log of every line. A hand run of 150 lines ends with 150 Slurm job states to read.

:::

## Step 3: Reproducible single-recipe workflows with `easybuild-workflow-template`

The template wraps one EasyBuild recipe with a content-addressed installation, a fresh-shell smoke test, and optional closure export. Its Snakemake DAG is the workflow, not EasyBuild's dependency graph. The locked Pixi environment supplies the coordinator; the Slurm profile itself does not submit jobs.

From a checkout of the template:

``` bash
pixi install --locked
cp config.yaml config.local.yaml
# Edit config.local.yaml: set target, modules, install_root and eb_local_version
# to match the intended allocation and site environment.
pixi run snakemake --profile profiles/slurm --configfile config.local.yaml --dry-run
sbatch --partition=YOUR_PARTITION --cpus-per-task=2 --time=00:10:00 run.sbatch export_closure
```

Replace `YOUR_PARTITION` with the matching site partition and adjust time and resource requests for the selected recipe. The workflow verifies the actual EESSI target and eb-local version, and retains install and verification logs and a verified marker under `.work/<identity>/`.

:::: challenge
## Prevent a mid-wave scratch inode crash

Your site has a 1,000,000-inode scratch quota per build account. Submitting 12 parallel GCC/LLVM/Python builds via a naive Slurm array exhausts inodes after 40 minutes and fails 9 of the 12 builds. Which `stackhands` mechanism stops this before the wave launches, and why does lowering the Slurm array concurrency globally to 2 remain a worse fix?

::: solution
## Solution

`eb-stack stack shard --inode-quota` computes per-shard inode footprints and `max_concurrent_shards`, and `eb-stack stack admit` checks live quota plus active reservations before admitting each job (exiting `78` when headroom is insufficient). That paces heavy unpackers (LLVM, GCC, Boost) below the filesystem quota while still allowing lightweight pure-Python or small C libraries to run at full shard concurrency. Hard-capping the Slurm array to 2 wastes wall time across all lightweight packages in the stack.
:::
::::

:::: challenge
## Do the admission arithmetic

An account has a quota of 1,000,000 inodes and 700,000 are in use. The reservations directory is empty, and the margin is the default 100,000. Does `eb-stack stack admit --reservations res` admit a job with a footprint of 351,000? One with 20,000? What is the largest footprint it admits, and what does each call exit with?

::: solution
## Solution

1,000,000 minus 700,000 leaves 300,000 available. A job is admitted when the available inodes cover its footprint plus the margin.

- Footprint 351,000: 300,000 - 351,000 - 100,000 = -151,000. Refused, 151,000 inodes short, exit 78. Nothing is reserved.
- Footprint 20,000: 300,000 - 20,000 - 100,000 = 180,000 of headroom. Admitted, exit 0, and a reservation file for the job is written.
- The largest footprint that fits is 300,000 - 100,000 = 200,000.

After the second call the reservation counts against the next job, so the largest footprint that fits drops to 180,000 while that reservation stands.
:::
::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html)
- [`eb-pipeline` command reference](https://stackhands.github.io/eb-pipeline/reference/cli.html)
- [`eb-junit` reference](https://stackhands.github.io/eb-pipeline/reference/junit.html)
- [`easybuild-workflow-template` reference](https://stackhands.github.io/easybuild-workflow-template/reference/index.html)

::: keypoints
- Separate dependency solving and inode budgeting (`eb-stack stack shard` + `stack admit`) from cluster execution (`eb-pipeline` or Snakemake).
- Declarative site files (`eb-pipeline check`, `plan`, `run`, `verify`) replace brittle cluster-specific shell and Jenkins glue with repeatable plans and run results that `eb-junit` turns into JUnit.
- Locked Pixi + Snakemake workflows (`easybuild-workflow-template`) make a single-recipe install and smoke test resumable, with optional closure export.
:::
