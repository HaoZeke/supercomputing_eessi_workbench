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
- Run a reproducible Snakemake + Pixi multi-target dry run with `easybuild-workflow-template`.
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
| Drive site builds from one config with JUnit & checks | Custom Jenkins / bash wrappers tied to GitHub webhooks | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one site file, invokes `eb-stack`, submits Slurm jobs, verifies outputs, writes JUnit XML, and records attestations |
| Run resumable multi-target DAG builds in a locked env | Hand-written loops per CPU/GPU target | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses Snakemake + Pixi so each target (`x86_64/amd/zen2`, `zen4`, GPU) runs only missing nodes and optionally exports closures |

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
  --target cpu \
  --build-type production \
  --from result.json

# Publish a signed relocatable closure recorded in the site's eb-stack RFC 9162 ledger
eb-pipeline closure publish --site site.toml --out /srv/closures/my-tool.tar.zst my-tool/1.2.3-foss-2024a
eb-pipeline closure verify --site site.toml /srv/closures/my-tool.tar.zst
```

`eb-pipeline` records structured run summaries (`plan.json`, `result.json`, JUnit XML) so CI dashboards and site operators see exact pass/fail counts, elapsed timings, and failing easyconfig names immediately. When `[closure]` is configured, `closure publish` wraps `eb-local closure export`, appends an `action = "closure"` record to the site's `eb-stack` ledger, and writes a detached `<out>.ledger-proof.json` packet via `eb-stack ledger prove` (see [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html)).

## Step 3: Reproducible multi-target DAGs with `easybuild-workflow-template`

For teams that prefer Snakemake over a custom CI runner -- or need to reproduce a small multi-architecture software overlay from a Git repository -- `easybuild-workflow-template` binds Snakemake's DAG scheduler to a locked Pixi environment and a Slurm-ready profile:

``` bash
# Preview the exact EasyBuild DAG for AMD zen2 without touching the cluster queue
pixi run snakemake --profile profiles/slurm --config target=x86_64/amd/zen2 --dry-run

# Execute builds (and optionally export a relocatable closure) for AMD zen4
pixi run snakemake --profile profiles/slurm all export_closure --config target=x86_64/amd/zen4
```

Every completed target leaves a verifiable marker so interrupted runs resume cleanly at the first unbuilt dependency rather than re-checking finished recipes.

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
- Locked Pixi + Snakemake workflows (`easybuild-workflow-template`) make multi-target rebuilds resumable and self-contained.
:::
