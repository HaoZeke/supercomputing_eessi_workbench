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
- Generate a sharded, inode-gated build plan with `eb-stack`.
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
| Solve dependency graph, shard waves, gate scratch inodes | Flat `eb --easystack`; no inode admission control | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full graph, partitions independent shards, and enforces explicit `--inode-budget` gates before admitting builds |
| Drive site builds from one config with JUnit & checks | Custom Jenkins / bash wrappers tied to GitHub webhooks | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one site file, invokes `eb-stack`, submits Slurm jobs, verifies outputs, writes JUnit XML, and calls `rfc9162-sidecar` |
| Run resumable multi-target DAG builds in a locked env | Hand-written loops per CPU/GPU target | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses Snakemake + Pixi so each target (`x86_64/amd/zen2`, `zen4`, GPU) runs only missing nodes |

## Step 1: Solve, shard, and admit with `eb-stack`

`eb-stack` separates *planning* from *execution*. You inspect the exact DAG, shard assignments, and estimated scratch inode pressure before spending a single compute core-hour:

``` bash
# Plan a build list from an easystack against an existing EESSI/site module tree
eb-stack plan \
  --easystack stack-2026a.yaml \
  --robot-paths /path/to/easyconfigs \
  --shards 8 \
  --inode-budget 500000 \
  --out plan.json

# Inspect wave structure and scratch admission limits before submitting
eb-stack summary plan.json
```

When a wave contains packages whose combined unpack footprint would exceed `--inode-budget`, `eb-stack` holds back admission until prior builds clean their build directories, preventing quota blowouts without lowering parallelism on lightweight packages.

## Step 2: Drive site builds declaratively with `eb-pipeline`

Instead of writing a fresh orchestrator per cluster, define your site's partitions, module trees, test map, and sidecar provenance settings once in a declarative site file, then let `eb-pipeline` coordinate `eb-stack` and Slurm:

``` bash
# Validate the site configuration and print the execution plan
eb-pipeline check --site site.toml

# Run the planned waves, emit JUnit test results, and verify provenance
eb-pipeline run --site site.toml --easystack stack-2026a.yaml
eb-pipeline verify --site site.toml

# Publish a signed relocatable closure recorded in the site's eb-stack RFC 9162 ledger
eb-pipeline closure publish --site site.toml --out /srv/closures/my-tool.tar.zst my-tool/1.2.3-foss-2024a
eb-pipeline closure verify --site site.toml /srv/closures/my-tool.tar.zst
```

`eb-pipeline` records structured run summaries (`plan.json`, `result.json`, JUnit XML) so CI dashboards and site operators see exact pass/fail counts, elapsed timings, and failing easyconfig names immediately. When `[closure]` is configured, `closure publish` wraps `eb-local closure export`, appends an `action = "closure"` record to the site's `eb-stack` ledger, and writes a detached `<out>.ledger-proof.json` packet via `eb-stack ledger prove` (see [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html)).

## Step 3: Reproducible multi-target DAGs with `easybuild-workflow-template`

For teams that prefer Snakemake over a custom CI runner -- or need to reproduce a small multi-architecture software overlay from a Git repository -- `easybuild-workflow-template` binds Snakemake's DAG scheduler to a locked Pixi environment:

``` bash
# Preview the exact EasyBuild DAG for AMD zen2 without touching the cluster queue
pixi run snakemake --cores 2 --config target=x86_64/amd/zen2 --dry-run

# Execute builds for a specific microarchitecture target
pixi run snakemake --cores 4 --config target=x86_64/amd/zen4
```

Every completed target leaves a verifiable marker so interrupted runs resume cleanly at the first unbuilt dependency rather than re-checking finished recipes.

:::: challenge
## Prevent a mid-wave scratch inode crash

Your site has a 1,000,000-inode scratch quota per build account. Submitting 12 parallel GCC/LLVM/Python builds via a naive Slurm array exhausts inodes after 40 minutes and fails 9 of the 12 builds. Which `stackhands` mechanism stops this before the wave launches, and why does lowering the Slurm array concurrency globally to 2 remain a worse fix?

::: solution
## Solution

`eb-stack` admits builds under an explicit `--inode-budget`, pacing heavy unpackers (LLVM, GCC, Boost) so their concurrent temporary files stay below the filesystem quota while still allowing lightweight pure-Python or small C libraries to run at full shard concurrency. Hard-capping the entire Slurm array to 2 wastes wall time across all lightweight packages in the stack.
:::
::::

::: keypoints
- Separate dependency solving and inode budgeting (`eb-stack`) from cluster execution (`eb-pipeline` or Snakemake).
- Declarative site files replace brittle cluster-specific shell and Jenkins glue with repeatable plans and JUnit summaries.
- Locked Pixi + Snakemake workflows (`easybuild-workflow-template`) make multi-target rebuilds resumable and self-contained.
:::
