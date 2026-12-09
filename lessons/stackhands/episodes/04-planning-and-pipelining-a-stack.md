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
- Generate a sharded, inode-gated build plan with `eb-stack stack shard` and `eb-stack stack admit`.
- Connect a declarative site file to `eb-pipeline` to produce machine-readable JUnit reports and provenance attestations.
- Run a reproducible Snakemake + Pixi single-recipe dry run with `easybuild-workflow-template`.
:::

## Why monolithic `eb --easystack` runs hit operational walls

Compiling three packages interactively with `eb --robot` works smoothly. Building 150 packages for an annual cluster software stack exposes three structural limits in stock EasyBuild:

1. **No upfront wave sharding:** Running one big `eb --easystack stack.yaml --robot` serializes independent branches or relies on fragile job-submission glue (`--job`) that lacks global concurrency control.
2. **Scratch inode blind spots:** Parallel builds of LLVM, GCC, Boost, PyTorch, or Qt unpack hundreds of thousands of small temporary files simultaneously. Stock EasyBuild never checks remaining scratch inode quota before admitting another build wave, causing late-stage `ENOSPC` / `EDQUOT` crashes that waste hours of CPU allocation.
3. **Ad-hoc CI and site scripts:** Teams end up maintaining thousands of lines of custom Jenkinsfiles and shell wrappers to map changed easyconfigs to partitions, collect JUnit pass/fail summaries, and check CVMFS publication status.

## Three focused layers in `stackhands`

| Need | Stock EasyBuild / EESSI-bot | `stackhands` component |
| --- | --- | --- |
| Solve dependency graph, shard waves, gate scratch inodes | Flat `eb --easystack`; no inode admission control | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full graph, partitions independent shards (`stack shard --inode-quota`), and gates live jobs (`stack admit`, exit `0` or `78`) |
| Drive site builds from one config with JUnit & checks | Custom Jenkins / bash wrappers tied to GitHub webhooks | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one site file, invokes `eb-stack`, launches each phase through `srun`, verifies outputs, and records attestations; its companion `eb-junit` turns run results into JUnit XML |
| Run resumable single-recipe workflows in a locked coordinator env | Ad-hoc build scripts that overwrite prefixes | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses Snakemake + Pixi for a content-addressed install, smoke test and optional closure export |

## Step 1: Solve, shard, and admit with `eb-stack`

`eb-stack` separates *planning* from *execution*. You inspect the exact DAG, shard assignments (`prelude.list`, `shard-NN.list`, `plan.json`), and scratch inode footprint before spending a single compute core-hour:

``` bash
# Shard a build list against EESSI + site modules under a scratch inode quota
eb-stack stack shard \
  --build-list zen4.list \
  --easyconfigs /path/to/easyconfigs \
  --installed-modules-dir /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen4/modules/all \
  --shards 8 \
  --inode-quota 500000 \
  --inode-margin 100000 \
  --out-dir shards

# Gate an individual build job against live scratch quota and active reservations (exits 0 or 78)
eb-stack stack admit \
  --quota-json quota.json \
  --footprint 351000 \
  --job 4411 \
  --reservations reservations \
  --live-jobs 4401,4402
```

When shards' combined unpack footprints would exceed `--inode-quota` minus `--inode-margin`, `eb-stack stack shard` caps `max_concurrent_shards` in `plan.json` and `eb-stack stack admit` holds back new jobs (exiting `78`) until running builds finish and free scratch inodes, preventing quota blowouts without lowering parallelism on lightweight packages.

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

# Publish a signed relocatable closure recorded in the site's eb-stack RFC 9162 ledger
eb-pipeline closure publish --site site.toml --out /srv/closures/my-tool.tar.zst my-tool/1.2.3-foss-2024a
eb-pipeline closure verify --site site.toml /srv/closures/my-tool.tar.zst
```

`verify` recomputes the input record from the same build list (`--list`, or `--recorded-list` to reuse the path stored in `result.json`) and checks its RFC 9162 inclusion proof. It is refused unless the site file enables input attestation with an `[attest]` table (`enabled = true`, `log_dir`, `key`, `origin`, and at least one `trusted` verifier line); see the [attestation how-to](https://stackhands.github.io/eb-pipeline/howto/attest-build-inputs.html).

`eb-pipeline` records structured run results (`plan.json`, `result.json`, and `summary.json`/`summary.html` per run), and the bundled `eb-junit --result result.json --out junit.xml` converts them to JUnit XML, so CI dashboards and site operators see exact pass/fail counts, elapsed timings, and failing easyconfig names immediately. When `[closure] enabled = true` and the section sets `ledger_log`, `ledger_key` and `ledger_head`, `closure publish` wraps `eb-local closure export`, appends an `action = "closure"` record to that `eb-stack` ledger, and writes a detached `<out>.ledger-proof.json` packet via `eb-stack ledger prove` (see [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html)).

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

`eb-stack stack shard --inode-quota` computes per-shard inode footprints and `max_concurrent_shards`, and `eb-stack stack admit` checks live quota plus active reservations before admitting each job (exiting `78` when headroom is insufficient). That paces heavy unpackers (LLVM, GCC, Boost) below the filesystem quota while still allowing lightweight pure-Python or small C libraries to run at full shard concurrency. Hard-capping the entire Slurm array to 2 wastes wall time across all lightweight packages in the stack.
:::
::::

::: keypoints
- Separate dependency solving and inode budgeting (`eb-stack stack shard` + `stack admit`) from cluster execution (`eb-pipeline` or Snakemake).
- Declarative site files (`eb-pipeline check`, `plan`, `run`, `verify`) replace brittle cluster-specific shell and Jenkins glue with repeatable plans and JUnit summaries.
- Locked Pixi + Snakemake workflows (`easybuild-workflow-template`) make a single-recipe install and smoke test resumable, with optional closure export.
:::
