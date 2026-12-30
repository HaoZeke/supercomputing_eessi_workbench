---
title: "Planning and pipelining a stack with eb-stack, eb-pipeline, and workflow templates"
teaching: 25
exercises: 15
---

::: questions
- Why does one `eb --easystack` job fail on a large software release?
- How do `eb-stack`, `eb-pipeline`, and `easybuild-workflow-template` separate dependency solving, inode admission, and cluster execution?

:::

::: objectives
- Generate a sharded build plan held to an inode budget with `eb-stack stack shard` and `eb-stack stack admit`.
- Connect a declarative site file to `eb-pipeline` to produce machine-readable run results, JUnit reports through its companion `eb-junit`, and provenance attestations.
- Run a reproducible Snakemake + Pixi single-recipe dry run with `easybuild-workflow-template`.

:::

## What you need

- `eb-stack` 0.21.0, `eb-pipeline` 0.12.3, and `eb-keep-logs` 0.7.2 on `PATH`, installed as [Setup](../learners/setup.md) shows.
  The two `stack admit` runs need nothing else: no cluster, no EESSI, no build.
- For `stack shard`: a build list and a directory of [easyconfigs](../learners/reference.md#glossary).
  This episode shows a build list.
  The easyconfigs are a clone of EasyBuild's own, `git clone --depth 1 --branch easybuild-easyconfigs-v5.4.2 https://github.com/easybuilders/easybuild-easyconfigs`, whose `easybuild/easyconfigs` directory goes to `--easyconfigs`.
- For `eb-pipeline`: a site file.
  This episode shows one and the command that writes its starting point.
  `eb-pipeline check` and `plan` run on a login node; `run` needs Slurm.
- For Step 3: [Pixi](https://pixi.sh/) and a clone of the workflow template.
- No result of an earlier episode.

The files this episode shows come from three repositories:

```bash
git clone https://github.com/stackhands/eb-stack.git
git clone https://github.com/stackhands/eb-pipeline.git
git clone https://github.com/stackhands/easybuild-workflow-template.git
```

```text
tests/stack_shard_fixtures/
|-- accel-easyconfigs/
|-- accel-installed.txt
|-- accel-with-cpu-roots.list
|-- accel.list
|-- easyconfigs/
|-- fetched.list
|-- footprints.json
|-- force.list
|-- installed.txt
|-- modules/
|-- opaque.list
|-- unresolved.list
|-- wave1.list
`-- weights.tsv
```

```text
docs/orgmode/howto/write-a-site-file/
`-- site.toml
```

## Why monolithic `eb --easystack` runs hit operational walls

This episode is for people who build a full stack.
If you install under ten packages for users, `eb --robot` in one job is the right tool and [the eb-local episode](02-user-builds-with-eb-local.md) is all you need.
If your stack is built and published by the EESSI bot onto CernVM-FS, the bot already shards by pull request and publishes by transaction; what follows is for a site tree on a shared POSIX file system with a quota.

Compiling three packages interactively with `eb --robot` works smoothly.
Building 150 packages for an annual cluster software stack exposes three structural limits in stock EasyBuild:

1. **No upfront wave sharding:** Running one big `eb --easystack stack.yaml --robot` serializes independent branches or relies on fragile job-submission glue (`--job`) that lacks global concurrency control.
2. **Scratch inode blind spots:** Parallel builds of LLVM, GCC, Boost, PyTorch, or Qt unpack hundreds of thousands of small temporary files simultaneously.
   Stock EasyBuild never checks remaining scratch inode quota before admitting another build wave, causing late-stage `ENOSPC` / `EDQUOT` crashes that waste hours of CPU allocation.
3. **Ad-hoc CI and site scripts:** Teams end up maintaining thousands of lines of custom Jenkinsfiles and shell wrappers to map changed easyconfigs to partitions, collect JUnit pass/fail summaries, and check CVMFS publication status.

## Three focused layers in `stackhands`

| Need | Stock EasyBuild / EESSI-bot | `stackhands` component |
|---|---|---|
| Solve dependency graph, shard waves, admit jobs against scratch inodes | Flat `eb --easystack`; no inode admission control | [`eb-stack`](https://eb-stack.rgoswami.me/) solves the full graph, partitions independent shards (`stack shard --inode-quota`), and admits or refuses live jobs (`stack admit`, exit `0` or `78`) |
| Drive site builds from one config with JUnit & checks | Custom Jenkins / bash wrappers tied to GitHub webhooks | [`eb-pipeline`](https://stackhands.github.io/eb-pipeline/) reads one site file, invokes `eb-stack`, launches each phase through `srun`, verifies outputs, and records attestations; its companion `eb-junit` turns run results into JUnit XML |
| Run resumable single-recipe workflows in a locked coordinator env | Ad-hoc build scripts that overwrite prefixes | [`easybuild-workflow-template`](https://stackhands.github.io/easybuild-workflow-template/) uses Snakemake + Pixi for a content-addressed install, smoke test and optional closure export |

## Step 1: Solve, shard, and admit with `eb-stack`

`eb-stack` separates *planning* from *execution*.
You inspect the exact DAG, shard assignments (`prelude.list`, `shard-NN.list`, `plan.json`), and scratch inode footprint before spending a single compute core-hour:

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

`zen4.list` is a build list, a file you write: one easyconfig file name on a line, followed by the `eb` options for that line if it has any.
Blank lines and `#` comments are allowed.
The list `eb-stack` tests its sharding with has four lines:

```text
# Wave 1, zen2
OpenFOAM-13-GCCcore-15.2.0.eb --hooks=/sw/hooks/openfoam.py
ParaView-6.0.0-GCCcore-15.2.0.eb

PETSc-3.23.0-GCCcore-15.2.0.eb --include-easyblocks=/sw/easyblocks/petsc.py
Hypre-2.33.0-GCCcore-15.2.0.eb
```

Source: [`tests/stack_shard_fixtures/wave1.list`](https://github.com/stackhands/eb-stack/blob/main/tests/stack_shard_fixtures/wave1.list) in `eb-stack`.

For your site, replace the four names with your own and drop the two options, which name files of that fixture.

`stack shard` writes its results into `--out-dir`.
A run on a real list for this lesson starts from the recipes of [the eOn episode](07-from-scratch-eon.md), against the EESSI 2026.06 module tree for `zen2`, with `eb-stack` 0.19.0.
`EC` is a checkout of `easybuild-easyconfigs` 5.4.2 and `TEMPLATE` one of `easybuild-workflow-template`.
`stack order` writes the build order twice: `--out` takes one easyconfig path per line, and `--build-list-out` takes the same sequence as file names, the form a build list has:

```bash
M=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all
eb-stack stack order \
  --easyconfigs EC/easybuild/easyconfigs --easyconfigs TEMPLATE/examples/eon/easyconfigs \
  --root eOn==3.7.1 --installed "$M" \
  --out build-order.txt --build-list-out eon.list
head -n 2 build-order.txt
```

```output
multiple builds of binutils: 2.45-GCCcore-15.2.0, 2.45-system
multiple builds of flex: 2.6.4-GCCcore-15.2.0, 2.6.4-system
multiple builds of zlib: 1.3.1-system, 2.3.2-GCCcore-15.2.0
build-list=eon.list
installed=17
order=build-order.txt builds=14
EC/easybuild/easyconfigs/m/M4/M4-1.4.19.eb
EC/easybuild/easyconfigs/z/zlib/zlib-1.3.1.eb
```

The order has 14 builds: the five recipes of the eOn episode and nine build tools that `--installed` did not find in the module tree.
`stack shard` then reads `eon.list`:

```bash
eb-stack stack shard --build-list eon.list \
  --easyconfigs EC/easybuild/easyconfigs --easyconfigs TEMPLATE/examples/eon/easyconfigs \
  --installed-modules-dir "$M" \
  --shards 2 --out-dir shards
ls shards
cat shards/shard-01.list
```

```output
shards=1 prelude=0 lines=14
plan.json
prelude.list
shard-01.list
M4-1.4.19.eb
zlib-1.3.1.eb
Bison-3.8.2.eb
flex-2.6.4.eb
binutils-2.45.eb
help2man-1.49.3-GCCcore-15.2.0.eb
flex-2.6.4-GCCcore-15.2.0.eb
zlib-2.3.2-GCCcore-15.2.0.eb
binutils-2.45-GCCcore-15.2.0.eb
quill-11.1.0-foss-2026.1.eb
inih-62-GCCcore-15.2.0.eb
Highway-1.4.0-GCCcore-15.2.0.eb
CapnProto-1.4.0-GCCcore-15.2.0.eb
eOn-3.7.1-foss-2026.1.eb
```

Two shards were asked for and one was written: the other 13 recipes are all in the dependency graph of eOn, and the tool kept the 14 lines together.
`prelude.list` is empty, and `plan.json` has 379 lines and counts 456 installed modules.

A build list takes file names, not paths.
Given `build-order.txt` in place of `eon.list`, `stack shard` exits 1 and writes nothing:

```output
error: 14 problem(s) in the build list; nothing written
line 1: EC/easybuild/easyconfigs/m/M4/M4-1.4.19.eb: no such easyconfig on the robot path
```

`--build-list-out` needs `eb-stack` 0.19.0 or later; [Setup](../learners/setup.md) installs 0.21.0.
With an older release, `sed 's@.*/@@' build-order.txt > eon.list` makes the same list from the paths.

The `eb-stack` sharding how-to runs the fixture list, and that run was repeated for this lesson with `eb-stack` 0.17.1; the table describes the files it wrote:

| File | Contents |
|---|---|
| `prelude.list` | the modules that two or more shards need and that are no line of their own, in dependency order; build it first |
| `shard-NN.list` | the input lines of one shard, kept as written; a line that another line of the shard needs comes first |
| `plan.json` | each line's dependencies, the shard weights, the inode footprints with `max_concurrent_shards`, and a SHA-256 of the inputs |

In a checkout of `eb-stack` at `v0.17.1`:

```bash
eb-stack stack shard \
  --build-list tests/stack_shard_fixtures/wave1.list \
  --easyconfigs tests/stack_shard_fixtures/easyconfigs \
  --installed tests/stack_shard_fixtures/installed.txt \
  --installed-modules-dir tests/stack_shard_fixtures/modules/all \
  --shards 4 \
  --generated-at 2026-11-03T00:00:00Z \
  --out-dir shards
ls shards
cat shards/prelude.list shards/shard-01.list shards/shard-02.list shards/shard-03.list
```

```output
shards=3 prelude=3 lines=4
plan.json
prelude.list
shard-01.list
shard-02.list
shard-03.list
Szip-2.1.1-GCCcore-15.2.0.eb
HDF5-1.14.6-GCCcore-15.2.0.eb
MathLib-1.0-GCCcore-15.2.0.eb
Hypre-2.33.0-GCCcore-15.2.0.eb
PETSc-3.23.0-GCCcore-15.2.0.eb --include-easyblocks=/sw/easyblocks/petsc.py
ParaView-6.0.0-GCCcore-15.2.0.eb
OpenFOAM-13-GCCcore-15.2.0.eb --hooks=/sw/hooks/openfoam.py
```

Source of the command: [`docs/orgmode/howto/stack-shard.org`](https://github.com/stackhands/eb-stack/blob/main/docs/orgmode/howto/stack-shard.org) in `eb-stack`.

`--shards 4` is an upper bound: the four lines fall into three groups, so three shard files are written.
The first three names after the file list are `prelude.list`, then come the two lines of `shard-01.list` and the one line of each other shard.
PETSc needs Hypre, so Hypre comes first in its shard.
`plan.json` for this run is 206 lines of JSON.

`quota.json` in the second command is the file the next block writes with `echo`.
`reservations` is a directory that `stack admit` creates and fills, one file for each admitted job.

`stack admit` is small enough to try with no build at all.
Give it a quota and a footprint.
Here the account has 1,000,000 inodes of which 600,000 are used, and a heavy build asks for 351,000:

```bash
echo '{"inodes_soft":1000000,"inodes_used":600000}' > quota.json
eb-stack stack admit --quota-json quota.json --footprint 351000 --job 4411 --reservations res
echo "rc=$?"
```

```output
{"admitted":false,"available":400000,"footprint":351000,"headroom":-51000,"job":"4411","margin":100000,"refusal":"51000 inodes short: 400000 available, 0 reserved, footprint 351000, margin 100000","reservation":null,"reserved":0,"soft":1000000,"used":600000, ...}
rc=78
```

400,000 are free, the job needs 351,000, and the default margin keeps 100,000 back, so it is 51,000 short and is refused with exit 78.
Nothing was reserved.
A light build under the same quota goes through, and leaves a reservation file that the next call counts:

```bash
eb-stack stack admit --quota-json quota.json --footprint 20000 --job 4413 --reservations res
echo "rc=$?"; ls res
```

```output
{"admitted":true,"available":400000,"footprint":20000,"headroom":280000,"job":"4413","margin":100000,"refusal":null,"reservation":"res/4413.json", ...}
rc=0
4413.json
```

In a pipeline `--quota-cmd` replaces `--quota-json` with the site's own quota command, and `--lock` makes the observation and the reservation one step, so two jobs starting together cannot both take the last headroom.
When shards' combined footprints would exceed `--inode-quota` minus `--inode-margin`, `eb-stack stack shard` caps `max_concurrent_shards` in `plan.json`; `admit` is the check each job makes when it actually starts.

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

With these two numbers the test fails: the lines print nothing and the prolog ends with status 78.
What that leaves open is everything concurrent.
Twelve jobs that start in the same minute all read the same `used`, all pass, and together overrun the quota: the number each one needs to subtract is what the *others* are about to write, which no quota command reports.
That is what the reservation files and the lock are for.
The footprint itself (351,000 for which package?) has to come from somewhere too; `stack shard` writes it per shard from recorded builds.

A global cap on array concurrency (`--array=0-11%2`) avoids the overrun without any of this.
It also makes the ten light builds wait for the two heavy ones.

`stack shard` has no stock equivalent: EasyBuild has no command that splits a build list.
A person does it in three passes.

1. For each line of the list, ask EasyBuild what it would build, with EESSI-extend loaded: `eb LINE.eb --robot --missing-modules`.
2. Compare the answers.
   A module that two or more lines need is built first, in a job of its own; `stack shard` calls that set the prelude and writes it to `prelude.list`.
   Lines that need each other stay in one job, the needed one first.
3. Write one list file for each remaining job, and give each a footprint.

The third pass is where the hand version runs out.
No stock tool records how many inodes a build tree reaches.
Without measurements `stack shard` uses a table of its own: 350,000 for CP2K, 150,000 for LAMMPS, PyTorch, SeisSol, NVHPC and the Intel compilers, 60,000 for any other package, plus 1,000 for each line.
By hand the number comes from `find BUILDDIR | wc -l` while a build of each heavy package runs.

:::

## Step 2: Drive site builds declaratively with `eb-pipeline`

Instead of writing a fresh orchestrator per cluster, define your site's partitions, module trees, test map, and [ledger](../learners/reference.md#glossary) provenance settings once in a declarative site file, then let `eb-pipeline` coordinate `eb-stack`, `eb-staged-rebuild`, and `eb-keep-logs`:

``` bash
# Validate the site configuration and preview the execution plan
eb-pipeline check --site site.toml
eb-pipeline plan \
  --site site.toml \
  --list stack-2026a.yaml \
  --target zen4 \
  --build-type production \
  --out plan.json

# Run the planned phases, record structured results, and verify provenance
eb-pipeline run \
  --site site.toml \
  --list stack-2026a.yaml \
  --target zen4 \
  --build-type production \
  --result result.json
eb-pipeline verify \
  --site site.toml \
  --list stack-2026a.yaml \
  --target zen4 \
  --build-type production \
  --from result.json

# Publish a signed relocatable closure recorded in the site's eb-stack RFC 9162 ledger.
# Needs a [closure] table with enabled = true in the site file; without it this exits 78.
eb-pipeline closure publish --site site.toml --out /srv/closures/my-tool.tar.zst my-tool/1.2.3-foss-2026.1
eb-pipeline closure verify --site site.toml /srv/closures/my-tool.tar.zst
```

`verify` recomputes the input record from the same build list (`--list`, or `--recorded-list` to reuse the path stored in `result.json`) and checks its RFC 9162 [inclusion proof](../learners/reference.md#glossary).
It exits 2, as a usage error, unless the site file enables input attestation with an `[attest]` table (`enabled = true`, `log_dir`, `key`, `origin`, and at least one `trusted` verifier line); see the [attestation how-to](https://stackhands.github.io/eb-pipeline/howto/attest-build-inputs.html).

`site.toml` is the site file, which you write once for a cluster.
`eb-pipeline init --template small-cluster --out site.toml` writes a starting point, and the `eb-pipeline` site-file how-to fills it in for a made-up cluster with one partition, `cpu`, of Zen 4 nodes:

```toml
# Example University: the zen4 nodes of the cpu partition, with EasyBuild
# from a module and software under /opt/site.
schema_version = 1
kind = "site"

[site]
name = "example"
build_account = "alice"
default_group = "alice"
stack_generation = "2026.1"

[scheduler]
kind = "slurm"
launch = "srun"
job_name_template = "{project}-{build}-{phase}"

[phase_defaults]
plan = "-p cpu -N 1 --ntasks-per-node=1 -c 1 -t 15:00"
short = "-p cpu -N 1 --ntasks-per-node=1 -c 1 -t 15:00"
build = "-p cpu -N 1 --ntasks-per-node=1 -c 16 -t 1-00:00:00"
cpu = "-p cpu -N 1 --ntasks-per-node=1 -c 16 -t 1-00:00:00"
cache = "-p cpu -N 1 --ntasks-per-node=1 -c 1 -t 15:00"

[[targets]]
name = "zen4"
build_lists = ["zen4.list"]
default = true

[filesystems]
scratch = "/scratch/alice"
tmp = "/scratch/alice/tmp"
build_path = "/scratch/alice/build"
source_paths = ["/opt/site/sources"]
install_root = "/opt/site"
log_root = "/opt/site/logs"

[modules]
init = ["EasyBuild"]

[logs]
keep_failed = true

[logs.rotate]
compress_after_days = 30
delete_after_days = 365
```

Source: [`docs/orgmode/howto/write-a-site-file/site.toml`](https://github.com/stackhands/eb-pipeline/blob/main/docs/orgmode/howto/write-a-site-file/site.toml) in `eb-pipeline`.

For your site, change every value: the account and group under `[site]`, the `srun` options of each role under `[phase_defaults]`, the target name and its build lists, the six paths under `[filesystems]`, and `[modules].init` (use full versioned module names such as `EESSI/2026.06` and `EESSI-extend/2026.06-easybuild` when `LMOD_EXACT_MATCH=yes` is active).
The file has one target, `zen4`, which is the name the commands above pass as `--target`; `cpu` in this file is the partition its `srun` options name.
Replace `stack-2026a.yaml` with your build list or easystack.
The `[closure]` and `[attest]` tables that the comments above mention are not in this file; [the site file reference](https://stackhands.github.io/eb-pipeline/reference/site-file.html) lists their keys.

`plan.json` and `result.json` are written by `plan --out` and `run --result`.
The questions "What would a run start?" and "What happened in the last run?" under "More commands for this problem" write both on a small build list and read them with `jq`.
From the `eb-pipeline` reference page on the two files:

| File | Keys |
|---|---|
| `plan.json` | `kind` (`plan`), `site`, `target`, `build_type`, `list`, `lines` (a count), `log_dir`, `run_id`, and `phases`: every phase in order, each with `name`, `status` and the `commands` a run would start, each command with its full `argv` |
| `result.json` | `kind` (`result`), `exit_code`, `started_at`, `ended_at`, `duration_seconds`, `counts` (lines by status), `phases`, and `lines`: every line the run reached, each with `easyconfig`, `phase`, `exit_code`, `log` and `duration_seconds` |

Both are JSON with sorted keys and `schema_version` 1.

`eb-pipeline` records structured run results (`plan.json`, `result.json`, and `summary.json`/`summary.html` per run), and the bundled `eb-junit --result result.json --out junit.xml` converts them to JUnit XML, so CI dashboards and site operators see exact pass/fail counts, elapsed timings, and failing easyconfig names immediately. When `[closure] enabled = true` and the section sets `ledger_log`, `ledger_key` and `ledger_head`, `closure publish` wraps `eb-local closure export`, appends an `action = "closure"` record to that `eb-stack` ledger, and writes a detached `<out>.ledger-proof.json` packet via `eb-stack ledger prove` (see [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.md)).

::: spoiler

### By hand

`eb-pipeline` has no stock equivalent.
The stock answer is the script each site writes and maintains.
`eb-pipeline run --dry-run` prints each command of the plan and starts nothing, and that printout is the hand version of a run.
A run goes through nine phases in a fixed order: `preflight`, `licences`, `shard`, `sources`, `admission`, `build`, `checks`, `caches` and `logs`.
The phases a person can type:

| Phase or step | What a person types |
|---|---|
| `shard` | `eb-stack stack shard`, or the three passes under Step 1 |
| `sources` | `eb LINE.eb --robot --stop=fetch` for each line, on a node with network access |
| `admission` | the subtraction under Step 1, before each job starts |
| `build` | one `eb LINE.eb --robot` for each line of a unit, in list order, inside a job; after a failed line, copy its logs as in [the log episode](05-safe-rebuilds-logs-and-provenance.md) and start the next |
| `checks` | the site's own test command, once, after a build with no failure |
| `closure publish` | `eb-local closure export --sign KEY`, then `eb-stack ledger append` for the record and `eb-stack ledger prove` for the proof packet |
| `closure verify` | `eb-local closure verify` with `--allowed-signers` and `--ledger-pubkey` |

Three steps have nothing a person can type in their place.
`check` validates the site file, which by hand is reading it.
`verify` recomputes a record of the inputs and checks its inclusion proof with `rfc9162-sidecar verify-proof`; without the attestation log there is nothing to check against.
`eb-junit` writes XML from `result.json`, and a hand run has no `result.json`.

What the hand version loses first is the single answer at the end.
`run` exits 1 when a line or a phase failed, else 78 when something was refused, else 75 when a step is pending, else 0, and `result.json` records the status and the log of every line.
A hand run of 150 lines ends with 150 Slurm job states to read.

:::

## Step 3: Reproducible single-recipe workflows with `easybuild-workflow-template`

The template wraps one EasyBuild recipe with a content-addressed installation, a fresh-shell smoke test, and optional [closure](../learners/reference.md#glossary) export.
Its Snakemake DAG is the workflow, not EasyBuild's dependency graph.
The locked Pixi environment supplies the coordinator; the Slurm profile itself does not submit jobs.

From a checkout of the template:

``` bash
pixi install --locked
pixi run tools
cp config.yaml config.local.yaml
# Edit config.local.yaml: set target and install_root, and keep eb_local_version
# at the release that tools.yaml pins.
pixi run build --dry-run
sbatch --partition=YOUR_PARTITION --cpus-per-task=2 --time=00:10:00 --wrap "pixi run build all export_closure"
```

Replace `YOUR_PARTITION` with the matching site partition and adjust time and resource requests for the selected recipe.
The workflow refuses an `eb-local` whose `--version` is not `eb_local_version`, builds for `target`, and retains install and verification logs and a verified marker under `.work/<identity>/`.

`pixi run tools` and `pixi run build` are tasks in the template's `pixi.toml`, and each runs one `snakemake` line:

```toml
[tasks]
# The pinned stackhands tools of tools.yaml; run where the network is.
tools = "snakemake --snakefile tools.smk --cores 1"
# Inside a Slurm allocation (sbatch --wrap "pixi run build ..."), or on a
# workstation: every rule runs here, on the cores this process may use.
build = "snakemake --configfile config.local.yaml --profile profiles/slurm"
# The coordinator: Snakemake submits each build and check as its own job.
submit = "snakemake --configfile config.local.yaml --profile profiles/submit"
# The example tarball and the eOn recipes, which this repository keeps.
maintain = "snakemake --snakefile maintain.smk --cores 1"
```

Source: [`pixi.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/pixi.toml) in `easybuild-workflow-template`, lines 11-20.

`pixi run build --dry-run` is therefore `snakemake --configfile config.local.yaml --profile profiles/slurm --dry-run`, and the words `all export_closure` in the last line are the two rules Snakemake is asked for.
`--wrap` makes that line the batch script, so the build and the check run inside the one allocation.
`config.yaml` has no `modules` key: `eb-local` loads EESSI for `target`.
[Setup](../learners/setup.md) shows `config.yaml`, `tools.yaml` and the Slurm profile in full.

::: callout
## Hardened local boundaries in `eb-stack`, `eb-pipeline`, and the workflow template

Three operational boundaries in this pipeline avoid shell glue and external archive CLIs altogether:

- **`easybuild-workflow-template` (`Snakefile` and `maintain.smk`)**: every rule runs via direct Python `subprocess.run` with explicit argument vectors (no Snakemake `shell:` blocks), and `maintain.smk` builds deterministic, umask-independent source tarballs in-process with Python's `tarfile`, `gzip`, and `hashlib` so checksums match bit-for-bit across `umask 0022` and `0077`.
- **`eb-pipeline` (`watch`, `audit`, and `eb-cvmfs`)**: target module environments are probed by running `env -0` directly and reading stdout into memory over a pipe (with `O_NOFOLLOW` on stderr logs), keeping environment secrets and webhook URLs off disk; ABI drift probes split stdout and stderr directly instead of nesting `sh -c`; `eb-cvmfs` waits on child process groups via Linux `pidfd_open(2)` + `poll(2)` instead of polling sleep loops.
- **`eb-stack` (`patch_apply`, `fs_probe`, and `target`)**: `.tar` and `.tar.gz`/`.tgz` source archives unpack in-process via Rust's `tar` and `flate2` crates, validating every member path, symlink target (including dangling relative symlinks), hardlink target, and ancestor directory component before writing any file (blocking Tar-Slip symlink-write traversal). On local direct host targets, `EASYBUILD_TMPDIR` preflight and CPU fingerprinting call `statfs(2)`, `statvfs(2)`, `access(2)`, `uname(2)`, and `/proc/cpuinfo` directly (rejecting write-protected, `noexec`, and GVFS desktop FUSE mounts, and exposing CernVM-FS `getxattr(2)` telemetry and `ioctl(FICLONE)` reflink helpers) and prepend `MODULEPATH`/`EESSI_EXTRA_MODULEPATH` in Rust without spawning `sh`, `df`, or `awk` (keeping remote shell probes for SSH, Slurm, and container transport and nowhere elses).

:::

:::: challenge
## Prevent a mid-wave scratch inode crash

Your site has a 1,000,000-inode scratch quota per build account.
Submitting 12 parallel GCC/LLVM/Python builds via a naive Slurm array exhausts inodes after 40 minutes and fails 9 of the 12 builds.
Which `stackhands` mechanism stops this before the wave launches, and why does lowering the Slurm array concurrency globally to 2 remain a worse fix?

::: solution
## Solution

`eb-stack stack shard --inode-quota` computes per-shard inode footprints and `max_concurrent_shards`, and `eb-stack stack admit` checks live quota plus active reservations before admitting each job (exiting `78` when headroom is insufficient).
That paces heavy unpackers (LLVM, GCC, Boost) below the filesystem quota while still allowing lightweight pure-Python or small C libraries to run at full shard concurrency.
Hard-capping the Slurm array to 2 wastes wall time across all lightweight packages in the stack.

:::

::::

:::: challenge
## Do the admission arithmetic

An account has a quota of 1,000,000 inodes and 700,000 are in use.
The reservations directory is empty, and the margin is the default 100,000.
Does `eb-stack stack admit --reservations res` admit a job with a footprint of 351,000?
One with 20,000?
What is the largest footprint it admits, and what does each call exit with?

::: solution
## Solution

1,000,000 minus 700,000 leaves 300,000 available.
A job is admitted when the available inodes cover its footprint plus the margin.

- Footprint 351,000: 300,000 - 351,000 - 100,000 = -151,000.
  Refused, 151,000 inodes short, exit 78.
  Nothing is reserved.
- Footprint 20,000: 300,000 - 20,000 - 100,000 = 180,000 of headroom.
  Admitted, exit 0, and a reservation file for the job is written.
- The largest footprint that fits is 300,000 - 100,000 = 200,000.

After the second call the reservation counts against the next job, so the largest footprint that fits drops to 180,000 while that reservation lasts.

:::

::::

## More commands for this problem

The steps above need a build list of your site and a cluster.
The ten commands here answer smaller questions that arrive in a ticket.
Each runs in about a second on a login node, against a directory you make by hand.
They were run with `eb-stack` 0.14.0 and `eb-keep-logs` 0.5.0, and every output block is what the command printed.

Save this script as `setup-stack-demo.sh` in your home directory and run it once with `bash setup-stack-demo.sh`:

```bash
#!/bin/bash
# setup-stack-demo.sh: five cut-down recipes, a list of installed modules,
# an easystack and a saved dry-run report, under ~/stack-demo.
set -euo pipefail
mkdir -p ~/stack-demo/easyconfigs
cd ~/stack-demo

recipe() {    # recipe NAME VERSION [LINE...]: each LINE names dependencies
    local name=$1 version=$2
    shift 2
    {
        printf "easyblock = 'ConfigureMake'\n\n"
        printf "name = '%s'\nversion = '%s'\n\n" "$name" "$version"
        printf "homepage = 'https://example.org/%s'\n" "$name"
        printf 'description = "A cut-down recipe: the lines that carry the dependency graph."\n\n'
        printf "toolchain = {'name': 'GCCcore', 'version': '15.2.0'}\n\n"
        [ $# -eq 0 ] || printf '%s\n' "$@" ""
        printf "moduleclass = 'lib'\n"
    } > "easyconfigs/$name-$version-GCCcore-15.2.0.eb"
}
recipe zlib 1.3.1
recipe CMake 4.1.2 "builddependencies = [('zlib', '1.3.1')]"
recipe libpng 1.6.50 "builddependencies = [('CMake', '4.1.2')]" "dependencies = [('zlib', '1.3.1')]"
recipe Graphviz 14.0.2 "dependencies = [('libpng', '1.6.50')]"

cat > easyconfigs/GCCcore-15.2.0.eb <<'EOF'
easyblock = 'Bundle'

name = 'GCCcore'
version = '15.2.0'

homepage = 'https://example.org/GCCcore'
description = "A cut-down recipe: the toolchain the other four name."

toolchain = SYSTEM

moduleclass = 'compiler'
EOF

cat > installed.txt <<'EOF'
GCCcore/15.2.0
zlib/1.3.1-GCCcore-15.2.0
CMake/4.1.2-GCCcore-15.2.0
libpng/1.6.50-GCCcore-15.2.0
Graphviz/14.0.2-GCCcore-15.2.0
EOF

cat > eessi-2026.06-eb-5.4.1-2026.1.yml <<'EOF'
easyconfigs:
  - orjson-3.11.8-GCCcore-15.2.0.eb
  - GDRCopy-2.5.2-GCCcore-15.2.0.eb
  - pv-1.7.24-GCCcore-12.3.0.eb
EOF

cat > dry.txt <<'EOF'
Dry run: printing build status of easyconfigs and dependencies
CFGS=/home/alice/stack-demo/easyconfigs
 * [x] $CFGS/GCCcore-15.2.0.eb (module: GCCcore/15.2.0)
 * [x] $CFGS/zlib-1.3.1-GCCcore-15.2.0.eb (module: zlib/1.3.1-GCCcore-15.2.0)
 * [ ] $CFGS/CMake-4.1.2-GCCcore-15.2.0.eb (module: CMake/4.1.2-GCCcore-15.2.0)
 * [ ] $CFGS/libpng-1.6.50-GCCcore-15.2.0.eb (module: libpng/1.6.50-GCCcore-15.2.0)
 * [ ] $CFGS/Graphviz-14.0.2-GCCcore-15.2.0.eb (module: Graphviz/14.0.2-GCCcore-15.2.0)
EOF
```

The script prints nothing.
It writes five recipes, and this is one of them:

```bash
cd ~/stack-demo
cat easyconfigs/libpng-1.6.50-GCCcore-15.2.0.eb
```

```output
easyblock = 'ConfigureMake'

name = 'libpng'
version = '1.6.50'

homepage = 'https://example.org/libpng'
description = "A cut-down recipe: the lines that carry the dependency graph."

toolchain = {'name': 'GCCcore', 'version': '15.2.0'}

builddependencies = [('CMake', '4.1.2')]
dependencies = [('zlib', '1.3.1')]

moduleclass = 'lib'
```

The recipes name no sources and would not build.
`eb-stack` reads the name, the version, the toolchain and the dependency lines, and those have the form of a real recipe.
Run the commands of this section from `~/stack-demo`.

### What would this build, and in which order?

`stack solve` chooses one build for each name that a root needs, and writes the choice as a lock file and as a build list.

```bash
eb-stack stack solve --easyconfigs easyconfigs --toolchain GCCcore/15.2.0 --root Graphviz --lock-out stack.lock.json --build-list-out build.list
cat build.list
```

```output
lock=stack.lock.json packages=4
easyconfigs/zlib-1.3.1-GCCcore-15.2.0.eb
easyconfigs/CMake-4.1.2-GCCcore-15.2.0.eb
easyconfigs/libpng-1.6.50-GCCcore-15.2.0.eb
easyconfigs/Graphviz-14.0.2-GCCcore-15.2.0.eb
```

The lock holds four packages, and the list is in build order: zlib is first, because CMake needs it to build and libpng needs it to run.

::: spoiler

### By hand

With EasyBuild 5.4.2, loaded after the stack (`module load EESSI/2026.06`, or `module load 2026` on Snellius, then `module load EESSI-extend/2026.06-easybuild`).
EasyBuild resolves the same graph when you give it the root and the directory:

```bash
eb Graphviz-14.0.2-GCCcore-15.2.0.eb --robot=easyconfigs --dry-run
```

```output
...
Dry run: printing build status of easyconfigs and dependencies
 * [x] 
/home/alice/stack-demo/easyconfigs/G
CCcore-15.2.0.eb (module: GCCcore/15.2.0)
 * [ ] 
/home/alice/stack-demo/easyconfigs/C
Make-4.1.2-GCCcore-15.2.0.eb (module: CMake/4.1.2-GCCcore-15.2.0)
 * [ ] 
/home/alice/stack-demo/easyconfigs/l
ibpng-1.6.50-GCCcore-15.2.0.eb (module: libpng/1.6.50-GCCcore-15.2.0)
 * [ ] 
/home/alice/stack-demo/easyconfigs/G
raphviz-14.0.2-GCCcore-15.2.0.eb (module: Graphviz/14.0.2-GCCcore-15.2.0)
...
```

The job had no terminal, and EasyBuild broke each path over three lines.
The list has no zlib: EESSI-extend sets EasyBuild's `filter-deps`, and zlib is one of the names in it.
It prints the order with a mark for what is installed.
It writes no lock, so a second run after a new recipe arrives may choose another version.

:::

### What is in this stack, as a file `eb` reads?

`stack easystack` writes the lock as the YAML that `eb --easystack` takes.

```bash
eb-stack stack easystack --lock stack.lock.json --out stack.yml
cat stack.yml
```

```output
easystack=stack.yml entries=4 of=4
easyconfigs:
- CMake-4.1.2-GCCcore-15.2.0.eb
- Graphviz-14.0.2-GCCcore-15.2.0.eb
- libpng-1.6.50-GCCcore-15.2.0.eb
- zlib-1.3.1-GCCcore-15.2.0.eb
```

The four entries are sorted by name, not by build order; `eb --easystack stack.yml --robot` orders them itself.

::: spoiler

### By hand

The lock is JSON, so `jq` gets you the file names, and you add the YAML around them:

```bash
echo 'easyconfigs:' > stack.yml
jq -r '.packages[].easyconfig_path' stack.lock.json | sed 's|.*/|- |' | sort >> stack.yml
```

The two lines print nothing.

:::

### Does every entry belong to this EESSI version?

Someone asks you to add three recipes to the 2026.06 software layer.
The setup script wrote them as `eessi-2026.06-eb-5.4.1-2026.1.yml`; the file name carries the EESSI version, the EasyBuild version and the toolchain generation, as the software layer names its easystacks.
`stack generation` compares the toolchain of each entry with the generations that EESSI version carries.

```bash
eb-stack stack generation --easystack eessi-2026.06-eb-5.4.1-2026.1.yml
```

```output
pv-1.7.24-GCCcore-12.3.0.eb in eessi-2026.06-eb-5.4.1-2026.1.yml is outside EESSI 2026.06: GCCcore-12.3.0 is generation 2023a, which EESSI 2023.06 carries; 2026.06 carries 2026.1
outside=1 mixed=0 versions=0 filename=0
error: pv-1.7.24-GCCcore-12.3.0.eb in eessi-2026.06-eb-5.4.1-2026.1.yml is outside EESSI 2026.06: GCCcore-12.3.0 is generation 2023a, which EESSI 2023.06 carries; 2026.06 carries 2026.1
```

The `pv` recipe is built with GCCcore 12.3.0, which is generation 2023a, and EESSI 2026.06 carries 2026.1 alone.
The exit status is 1, and the last line is the same finding on standard error.

::: spoiler

### By hand

Count the toolchains in the file:

```bash
grep -o -E '(GCCcore|GCC|foss|gfbf|gompi)-[0-9][0-9a-z.]*' eessi-2026.06-eb-5.4.1-2026.1.yml | sort | uniq -c
```

```output
      1 GCCcore-12.3.0.eb
      2 GCCcore-15.2.0.eb
```

Then look up each compiler version in the table of [common toolchains](https://docs.easybuild.io/common-toolchains/) to learn its generation, and in the EESSI documentation to learn which generations a version carries.
The two tables are what the tool has built in.

:::

### Has an entry failed before on some CPU?

`stack known-failures` looks each entry up in a table of failures that the EESSI build bot has already met.

```bash
eb-stack stack known-failures --arch aarch64/a64fx --easystack eessi-2026.06-eb-5.4.1-2026.1.yml
```

```output
orjson-3.11.8-GCCcore-15.2.0.eb on aarch64/a64fx: known test failure: test_datetime_zoneinfo_utc fails: the a64fx build container gives ZoneInfo('UTC') a +01:00 offset
  remedy: append -k "not test_datetime_zoneinfo_utc" to the orjson pytest runtest on a64fx
  in EESSI: the pre_single_extension_orjson hook applies it
  seen in: software-layer #1871, #1829; software-layer-scripts #330
known=1 remedied=0
```

One test of orjson fails on A64FX, and the output gives the text to add to the recipe and the EESSI hook that already adds it.
The exit status is 0: this is a warning for the pull request, not a refusal.

::: spoiler

### By hand

Search the pull requests of the software layer for the package and the CPU, and read the bot's logs in each hit:

```bash
gh search prs --repo EESSI/software-layer "orjson a64fx"
```

:::

### Can this CPU family build every entry?

`stack arch` refuses a plan that names software an architecture cannot build.

```bash
eb-stack stack arch --arch riscv64 --easystack eessi-2026.06-eb-5.4.1-2026.1.yml
```

```output
GDRCopy-2.5.2-GCCcore-15.2.0.eb is unsupported on riscv64: needs CUDA; gdrconfig.h errors with architecture is not supported (software-layer #1775, #1822)
parse_failed=0 unsupported=1 flagged=0
error: GDRCopy-2.5.2-GCCcore-15.2.0.eb is unsupported on riscv64: needs CUDA; gdrconfig.h errors with architecture is not supported (software-layer #1775, #1822)
```

GDRCopy needs CUDA, which has no RISC-V build, so the exit status is 1.
With `--arch x86_64` the same file gives `unsupported=0`.

::: spoiler

### By hand

With EasyBuild 5.4.2.
Read the dependencies of each recipe for software that exists for some CPUs alone, and search for the bot's earlier failures as for the question before:

```bash
eb --search GDRCopy-2.5.2
grep -n -i -E 'cuda|x86|aarch64' PATH_FROM_THE_SEARCH
```

```output
...
 * /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/software/EasyBuild/5.4.2/easybuild/easyconfigs/g/GDRCopy/GDRCopy-2.5.2-GCCcore-15.2.0.eb
```

The search found one recipe.
With its path in place of `PATH_FROM_THE_SEARCH`, the `grep` printed nothing and exited 1: the recipe has none of the three words, so the reason is not in the file.

:::

### What does a dry run still have to build?

`eb --dry-run` marks each module of a plan as installed (`[x]`) or not (`[ ]`).
The setup script wrote `dry.txt` in the form of such a report, for the five recipes with two of them installed.
On a system with EasyBuild you make the file with `eb Graphviz-14.0.2-GCCcore-15.2.0.eb --robot=easyconfigs --dry-run > dry.txt`.
`eb-keep-logs pending` reads the report and prints what is left:

```bash
eb-keep-logs pending dry.txt
```

```output
build CMake/4.1.2-GCCcore-15.2.0
build libpng/1.6.50-GCCcore-15.2.0
build Graphviz/14.0.2-GCCcore-15.2.0
```

Three modules are left to build, in the order of the report.
`--json` gives the same list for a script.

::: spoiler

### By hand

```bash
grep -F '[ ]' dry.txt
```

```output
 * [ ] $CFGS/CMake-4.1.2-GCCcore-15.2.0.eb (module: CMake/4.1.2-GCCcore-15.2.0)
 * [ ] $CFGS/libpng-1.6.50-GCCcore-15.2.0.eb (module: libpng/1.6.50-GCCcore-15.2.0)
 * [ ] $CFGS/Graphviz-14.0.2-GCCcore-15.2.0.eb (module: Graphviz/14.0.2-GCCcore-15.2.0)
```

This is enough for a plain dry run.
`eb-keep-logs pending` also reads the `[F]` and `[R]` marks, the output of `eb --missing-modules` and the `--terse` form of both.

:::

### What is in this stack, as a bill of materials?

`stack sbom` writes the lock of `stack solve` as a CycloneDX document, the format that vulnerability scanners read.

```bash
eb-stack stack sbom --lock stack.lock.json --out stack.cdx.json
jq -r '.components[] | [.name, .version, .purl] | @tsv' stack.cdx.json
```

```output
sbom=stack.cdx.json components=4 recipes_read=4 recipes_unreadable=0 with_artifact_facts=0
CMake	4.1.2	pkg:generic/CMake@4.1.2?toolchain=GCCcore-15.2.0
Graphviz	14.0.2	pkg:generic/Graphviz@14.0.2?toolchain=GCCcore-15.2.0
libpng	1.6.50	pkg:generic/libpng@1.6.50?toolchain=GCCcore-15.2.0
zlib	1.3.1	pkg:generic/zlib@1.3.1?toolchain=GCCcore-15.2.0
```

The document has one component for each package of the lock, each with a package URL that carries the toolchain.
In the file each component has the property `eb_stack:lifecycle` with the value `pre-install-plan`: the document describes a plan, not an installed tree.

::: spoiler

### By hand

The names and versions are in the lock, and the rest of a CycloneDX document is yours to write:

```bash
jq -r '.packages[] | [.name, .version, .toolchain.name + "-" + .toolchain.version] | @tsv' stack.lock.json
```

```output
CMake	4.1.2	GCCcore-15.2.0
Graphviz	14.0.2	GCCcore-15.2.0
libpng	1.6.50	GCCcore-15.2.0
zlib	1.3.1	GCCcore-15.2.0
```

Four lines, one for each package of the lock, with the toolchain as the third field.

:::

### Does a build list name software the base stack already has?

A site layer on top of EESSI should not build what EESSI provides.
Write the build list of the site and the modules of the base, one line each:

```bash
printf '%s\n' zlib-1.3.1-GCCcore-15.2.0.eb Graphviz-14.0.2-GCCcore-15.2.0.eb > site.list
printf '%s\n' GCCcore/15.2.0 zlib/1.3.1-GCCcore-15.2.0 libpng/1.6.40-GCCcore-15.2.0 > base.txt
```

The two lines print nothing.
On a real system `base.txt` is the output of `module -t avail` with the base stack alone on `MODULEPATH`.

```bash
eb-stack stack provided --build-list site.list --installed base.txt
```

```output
provided zlib-1.3.1-GCCcore-15.2.0.eb name=zlib list=site.list line=1
hits=1 unparsed=0 allowed=0 provided=3 toolchain=0 hooks=0 family=0 licensed=0
error: 1 build-list line names software the baseline already provides
```

Line 1 of the list builds zlib, which the base has, so the exit status is 1; Graphviz passes.
The comparison is by name, so another version of zlib would be reported too.

::: spoiler

### By hand

Cut both files down to names and intersect them:

```bash
comm -12 <(sed 's/-[0-9].*//' site.list | sort -u) <(cut -d/ -f1 base.txt | sort -u)
```

```output
zlib
```

zlib is the one name in both files.
The `sed` pattern takes the name to end at the first dash before a digit, which is wrong for a name such as `libxml2-python`.

:::

### Does a site recipe shadow a module of the base stack?

`stack shadow` asks the same of a directory of recipes, and says whether the version is the same.

```bash
eb-stack stack shadow --easyconfigs easyconfigs --base base.txt
```

```output
same GCCcore-15.2.0.eb name=GCCcore version=15.2.0 base=15.2.0
same zlib-1.3.1-GCCcore-15.2.0.eb name=zlib version=1.3.1 base=1.3.1-GCCcore-15.2.0
different libpng-1.6.50-GCCcore-15.2.0.eb name=libpng version=1.6.50 base=1.6.40-GCCcore-15.2.0
same=2 different=1 unversioned=0 recipes=5 base=3
error: 3 site-layer recipes shadow a module the EESSI base stack provides
```

Three of the five recipes have a name the base provides: GCCcore and zlib at the same version, libpng at another.
A `same` line is a module that hides the base one for every person who loads the site layer; the exit status is 1.

::: spoiler

### By hand

For each recipe, look for a module of that name in the base:

```bash
for f in easyconfigs/*.eb; do
    n=$(sed -n "s/^name = '\(.*\)'/\1/p" "$f")
    grep "^$n/" base.txt | sed "s|^|$f: |"
done
```

```output
easyconfigs/GCCcore-15.2.0.eb: GCCcore/15.2.0
easyconfigs/libpng-1.6.50-GCCcore-15.2.0.eb: libpng/1.6.40-GCCcore-15.2.0
easyconfigs/zlib-1.3.1-GCCcore-15.2.0.eb: zlib/1.3.1-GCCcore-15.2.0
```

Three recipes have a module of their name in the base.
Whether a hit is the same version is then for you to compare.

:::

### Are the patches and sources of every entry on disk?

`stack files` lists the patch files and the sources with no download URL that the recipes of an easystack name, and looks for each where EasyBuild would.

```bash
eb-stack stack files --easystack stack.yml --easyconfigs easyconfigs
```

```output
missing=0 no_url=0 unchecked=0 easyconfigs=4 files=0
```

The four recipes of `stack.yml` name no patch and no source, so there are no files to find and nothing is missing.
A recipe whose patch is absent gets a line of its own, `missing=` counts it and the exit status is 1.

::: spoiler

### By hand

List the patches each recipe names and look for each file beside its recipe:

```bash
grep -H -A5 '^patches' easyconfigs/*.eb
```

It prints nothing and `grep` exits 1: none of the five recipes has a `patches` line.
EasyBuild also searches the letter directory of the robot path and the source path, and patches of extensions and components sit deeper in the file.

:::

### Does every toolchain of this list have a build environment?

A program you compile by hand links correctly through the `buildenv` module of its toolchain, the module [User builds with `eb-local`](02-user-builds-with-eb-local.md) loads for you.
`stack buildenv` reads a build list and says which of its toolchains have that module.
The list is `eon.list` from Step 1, and the installed modules are a listing of the EESSI tree:

```bash
M=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all
( cd "$M" && ls */*.lua ) > modules.txt
eb-stack stack buildenv --build-list eon.list --installed modules.txt; echo "status $?"
```

```output
GCCcore-15.2.0     7 lines  missing    add buildenv-default-GCCcore-15.2.0.eb
foss-2026.1        2 lines  installed  buildenv/default-foss-2026.1
1 of 2 toolchains have no buildenv module
status 0
```

`modules.txt` has 456 lines.
Seven of the fourteen lines build with `GCCcore-15.2.0`, and EESSI 2026.06 has no `buildenv` module for it; the two `foss-2026.1` lines have theirs.
The five lines with no toolchain in their name, such as `M4-1.4.19.eb`, are not counted.
The third column is the fix: the easyconfig to add to the list.

Status 0 makes this a report.
`--strict` turns it into a check for a pipeline, and `--json` names the first line that needs each toolchain:

```bash
eb-stack stack buildenv --build-list eon.list --installed modules.txt --strict --json; echo "status $?"
```

```output
{
  "toolchains": [
    {
      "toolchain": "GCCcore-15.2.0",
      "lines": 7,
      "first": "eon.list:6",
      "module": "buildenv/default-GCCcore-15.2.0",
      "easyconfig": "buildenv-default-GCCcore-15.2.0.eb",
      "source": "missing"
    },
    {
      "toolchain": "foss-2026.1",
      "lines": 2,
      "first": "eon.list:10",
      "module": "buildenv/default-foss-2026.1",
      "easyconfig": "buildenv-default-foss-2026.1.eb",
      "source": "installed"
    }
  ],
  "missing": 1
}
error: 1 of 2 toolchains have no buildenv module
status 1
```

::: spoiler

### By hand

Count the toolchain suffixes of the list, then look at what the tree has:

```bash
sed -n 's/.*-\(GCCcore-[0-9.]*\|foss-[0-9.]*\)\.eb$/\1/p' eon.list | sort | uniq -c
ls "$M/buildenv/"
```

```output
      2 foss-2026.1
      7 GCCcore-15.2.0
default-foss-2026.1.lua
```

The two answers agree here, and the comparison is yours to make by eye.
The `sed` pattern knows two toolchain names: a list with `gompi`, `gfbf` or `intel` lines needs each added, and a version suffix after the toolchain breaks the match.

:::

### How many compile jobs does a package get on this node?

The EESSI build hooks lower the parallelism of packages whose compiles are known to run out of memory.
`stack oom --node` prints the number each one gets on a node of a stated size, written `CORES:MEMORY_MIB:TARGET`, and `--hooks` reads the rules from the hook file the build itself uses:

```bash
H=/cvmfs/software.eessi.io/versions/2026.06/init/easybuild/eb_hooks.py
eb-stack stack oom --hooks "$H" --max-parallel 32 --node 32:61440:x86_64/amd/zen2
```

```output
hooks: 20 PARALLELISM_LIMITS rows from /cvmfs/software.eessi.io/versions/2026.06/init/easybuild/eb_hooks.py
warning: /cvmfs/software.eessi.io/versions/2026.06/init/easybuild/eb_hooks.py:443: msg+ "to avoid out-of-memory failures during building/testing" in post_ready_hook adds to msg and drops the result, so msg does not change; msg += appends
parallelism under the current eb_hooks.py limit and under limit_by_memory
node 32 cores, 61440 MiB, x86_64/amd/zen2
  Highway: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  LLVM: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  MBX: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  PETSc: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  QEMU: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  Qt5: current 32 (no hook limit); memory unmeasured
  Qt6: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  QuantumESPRESSO: current 32 (no hook limit); memory unmeasured
  ROCm-LLVM: current 12 (set_maximum on *, min(32, 12)); memory unmeasured
  TensorFlow: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  hipBLASLt: current 8 (set_maximum on *, min(32, 8)); memory unmeasured
  jax: current 16 (divide_by_factor on *, max(1, 32 // 2)); memory unmeasured
  libxc: current 4 (set_maximum on *, min(32, 4)); memory unmeasured
  rocBLAS: current 8 (set_maximum on *, min(32, 8)); memory unmeasured
job memory: libxc 7.0 unmeasured, no mib_per_job
```

```output
status 0
```

Each line names the rule and its arithmetic.
Highway compiles with 16 jobs on 32 cores because its rule halves the cores, so the Highway build of episode 7 gains little from a larger request: it took 8 minutes 21 seconds with 32 cores and 5 minutes 58 seconds with 64. libxc never gets more than 4.
The build's own log has the same decision, here from a 16-core run of that build:

```bash
grep -A1 'limiting parallelism' .work/*/install.log
```

```output
== limiting parallelism to 8 (was 16, derived parallelism 16) for Highway on
x86_64/amd/zen2
```

The log wraps the message, so the CPU target is on the second line.
Its closing words, `to avoid out-of-memory failures during building/testing`, are missing because of the hook line the warning below reports.
`memory unmeasured` says the table of this release holds no megabytes-per-job figure for the package, so the number is the hook's rule and not a measurement.
`--max-parallel 32` matches `threads=32` of the workflow; EasyBuild's own default is 16.
Without `--hooks` the command reads a table bundled with the release, which is older than this hook file and has no Highway row.

The command also reads the hook's code, and on standard error it reports a line of this file that does nothing:

```output
hooks: 20 PARALLELISM_LIMITS rows from /cvmfs/software.eessi.io/versions/2026.06/init/easybuild/eb_hooks.py
warning: /cvmfs/software.eessi.io/versions/2026.06/init/easybuild/eb_hooks.py:443: msg+ "to avoid out-of-memory failures during building/testing" in post_ready_hook adds to msg and drops the result, so msg does not change; msg += appends
```

`--easystack FILE` checks the entries of a plan against the nodes the build bot uses, in place of one stated node.

::: spoiler

### By hand

The rules are the `PARALLELISM_LIMITS` dictionary of that file.
Find the package, read its rule for the CPU target or for `*`, and work the arithmetic for the node's cores:

```bash
grep -n -A6 "'Highway': {" "$H"
```

```output
2954:    'Highway': {
2955-        # compiling the Highway tests runs out of memory on aarch64/generic,
2956-        # see https://github.com/EESSI/software-layer/pull/1692;
2957-        # keep the A64FX default, since a '*' entry here would override it
2958-        '*': (divide_by_factor, 2),
2959-        CPU_TARGET_A64FX: (divide_by_factor, 4),
2960-    },
```

:::

### File a new build list under last year's headings

A site's build list is grouped under headings, `#### Title ####`, and the list `stack order` writes has none.
`stack sections` files each entry of a new list under the heading that held the same package in a previous list.
A previous list, written here for the example, with older versions of three of the packages and of eOn:

```bash
cat > previous.list <<'EOF'
#### Libraries ####
CapnProto-1.2.0-GCCcore-14.3.0.eb
Highway-1.3.0-GCCcore-14.3.0.eb
inih-61-GCCcore-14.3.0.eb

#### Chemistry ####
eOn-3.1.0-foss-2025b.eb
EOF
eb-stack stack sections --from previous.list --out grouped.list eon.list
cat grouped.list
```

```output
list=grouped.list sections=3 of=3
#### Libraries ####
inih-62-GCCcore-15.2.0.eb
Highway-1.4.0-GCCcore-15.2.0.eb
CapnProto-1.4.0-GCCcore-15.2.0.eb

#### Chemistry ####
eOn-3.7.1-foss-2026.1.eb

#### New in this generation ####
M4-1.4.19.eb
zlib-1.3.1.eb
Bison-3.8.2.eb
flex-2.6.4.eb
binutils-2.45.eb
help2man-1.49.3-GCCcore-15.2.0.eb
flex-2.6.4-GCCcore-15.2.0.eb
zlib-2.3.2-GCCcore-15.2.0.eb
binutils-2.45-GCCcore-15.2.0.eb
quill-11.1.0-foss-2026.1.eb
```

Packages are matched by name, so `inih-62` goes where `inih-61` was.
The ten entries no heading of the previous list names go under `New in this generation`, which `--unfiled` renames, and the build order inside each group is kept.

::: spoiler

### By hand

For each line of the new list, find the package name in the previous list and copy the line under that heading:

```bash
grep -n -B5 '^inih-' previous.list
```

That is one search per entry, 14 for this list.

:::

### What does the older stack have that the new one lacks?

Moving users from one stack to the next starts with the list of what is missing.
`stack gap` compares module trees and says, for each package of the older one, whether the new stack has it and which recipe would add it.
Here the older tree is EESSI 2025.06 and the new one EESSI 2026.06, with the easyconfigs of EasyBuild 5.4.2:

```bash
O=/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen2/modules/all
N=/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all
( cd "$O" && ls */*.lua ) | sed 's/\.lua$//' > older.txt
( cd "$N" && ls */*.lua ) | sed 's/\.lua$//' > installed.txt
eb-stack stack gap --older older.txt --installed installed.txt \
  --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
  --generation 2026.1 --out-dir gap
```

```output
site=855 in-stack=374 filtered=0 open-layer=0 recipe=154 open-easyconfigs=0 no-recipe=327 excluded=0 out=gap
```

```output
status 0
```

The run took 25 seconds.
Of 855 package names in the older stack, the new one has 374, a recipe on the 2026.1 toolchains exists for 154, and 327 have none yet.
`gap/gap.tsv` has one line for each name:

```bash
grep -E '^(GROMACS|LAMMPS|OpenFOAM)\b' gap/gap.tsv
```

```output
GROMACS	no-recipe	-	GROMACS-2026.2-foss-2025b.eb	-
LAMMPS	no-recipe	-	LAMMPS-22Jul2025_update4-foss-2025b-kokkos.eb	-
OpenFOAM	recipe	OpenFOAM-14-foss-2026.1.eb	-	-
```

OpenFOAM can be built today from the recipe named.
GROMACS and LAMMPS have no recipe on the 2026.1 toolchains in this release, and the fourth column names the newest recipe elsewhere, the file a version bump starts from.
The directory holds the next steps as files: `roots.txt` is the 154 ready recipes in the form `stack batch --roots-file` reads, and `bump-sources.txt` the recipes to bump.
`--site` takes a site's own tree or a `module -t avail` listing the same way, and `version-change.tsv` says for each old version whether a version of the package moved to the new stack.

::: spoiler

### By hand

For one package, ask the new tree and then the recipes:

```bash
ls "$N" | grep -i -x gromacs
ls easybuild-easyconfigs/easybuild/easyconfigs/g/GROMACS/ | grep -E '2026\.1|15\.2\.0'
```

Both print nothing: the new stack has no GROMACS and no recipe for its toolchains exists.
The older stack has 855 names.

:::

### How many files does each build tree reach?

`stack shard` and `stack admit` need a footprint for each package: the largest number of files its build tree held.
`stack footprints` writes that table as `footprints.json` from three sources: build records, a table you measured, and a short bundled table of heavy codes.
A record or a measured line beats the bundled table, and where both name a package the larger number counts.

The measured table here comes from the eOn build of episode 7 on 32 cores, with a loop that counted the files of each build tree every few seconds:

```bash
printf 'inih\t83\nquill\t3\nHighway\t2681\nCapnProto\t881\neOn\t9953\n' > measured.tsv
eb-stack stack footprints --table measured.tsv --out footprints.json
```

```output
packages=12 ledger=0 table=5 class=7 records=0
```

```output
status 0
```

Twelve packages have a number: five from the measured table and seven from the bundled one.
The file says where each number came from:

```bash
jq -c '.default, .footprints.eOn, .sources.eOn, .footprints.CP2K, .sources.CP2K' footprints.json
```

```output
60000
9953
{"from":"table"}
350000
{"from":"class"}
```

A package the file does not name counts as 60,000.
For eOn that default is six times the measured 9,953, so a plan made without the table admits one eOn build where six fit.
Pass the file to the planner with `stack shard --inode-footprints footprints.json` and to the admission check with `stack admit --footprint`.
`--ledger` reads build records in JSON Lines, and a record with `build.inodes_peak` counts for its package the same way a measured line does.

::: spoiler

### By hand

Count the files of a build tree while the build runs, and keep the largest count:

```bash
while sleep 5; do find "$BUILDDIR/eOn" -xdev | wc -l; done | sort -n | tail -n 1
```

Stop the loop when the build ends; the last line printed is the peak.
One loop is needed for each package of the list, on the node that builds it, and the numbers then go into the admission arithmetic by hand.

:::

### Which builds does a free node start, and on how many cores?

The shard files fix the split before the first build runs.
A shard that ends early leaves its node idle, and a shard with one long build keeps the others waiting.
From `eb-stack` 0.20.0, `stack shard` also writes `schedule.json`: the same plan as a graph of tasks, each naming the tasks it waits for.
Repeat the shard command of Step 1 with that release and list the tasks:

```bash
ls shards
jq -r '.tasks[] | [.id, .weight, (.needs | join(" "))] | @tsv' shards/schedule.json
```

```output
plan.json
prelude.list
schedule.json
shard-01.list
shard-02.list
shard-03.list
M:Szip/2.1.1-GCCcore-15.2.0	1	
M:HDF5/1.14.6-GCCcore-15.2.0	1	M:Szip/2.1.1-GCCcore-15.2.0
M:MathLib/1.0-GCCcore-15.2.0	1	
L2	1	M:HDF5/1.14.6-GCCcore-15.2.0 M:MathLib/1.0-GCCcore-15.2.0 M:Szip/2.1.1-GCCcore-15.2.0
L3	2	M:HDF5/1.14.6-GCCcore-15.2.0 M:Szip/2.1.1-GCCcore-15.2.0
L5	2	L6 M:MathLib/1.0-GCCcore-15.2.0
L6	1	M:MathLib/1.0-GCCcore-15.2.0
```

An `M:` task is a module that two or more lines need, and an `L` task is a line of the build list by its number.
The second column is the weight and the third the tasks that have to be done first.
`stack schedule` compares the fixed shards with workers that take a task from the graph each time they come free:

```bash
eb-stack stack schedule --plan-dir shards --workers 2
eb-stack stack schedule --plan-dir shards --workers 4
```

```output
tasks=7 modules=3 workers=2 static=6 pulled=5 bound=5 milp_choices=0 solver=microlp
tasks=7 modules=3 workers=4 static=6 pulled=4 bound=4 milp_choices=0 solver=microlp
```

`static` is the time of the fixed plan in the plan's weight unit.
`pulled` is the time when the workers pull, and `bound` the time no schedule on that many workers beats.
The fixed plan takes 6 on two workers and still 6 on four, because the prelude runs before any shard starts.
Pulled tasks take 5 and 4, which is the bound both times.

A node has more than one core, so the question for a node is which tasks to start and how many cores each gets.
`stack fill` answers a node that states what it has:

```bash
eb-stack stack fill --plan-dir shards --worker node1 \
  --cores 16 --mem-mb 64000 --lease 600 --now 2026-11-03T00:00:00Z
```

```output
M:Szip/2.1.1-GCCcore-15.2.0	8	10240	Szip-2.1.1-GCCcore-15.2.0.eb
M:MathLib/1.0-GCCcore-15.2.0	8	10240	MathLib-1.0-GCCcore-15.2.0.eb
status=start start=2 done=0 failed=0 running=2 tasks=7
```

```output
status 0
```

Each line on standard output is one build to start: the task, its cores, its memory in MiB, and the `eb` arguments.
Two tasks were ready, so each got 8 of the 16 cores.
The last line goes to standard error.
The node starts each build with `EASYBUILD_PARALLEL` set to the task's cores and asks again when one ends.
A request while both still build gets nothing new:

```bash
eb-stack stack fill --plan-dir shards --worker node1 \
  --cores 16 --mem-mb 64000 --lease 600 --now 2026-11-03T00:01:00Z
echo "status $?"
```

```output
status=wait start=0 done=0 failed=0 running=2 tasks=7
status 75
```

Status 75 says to ask again later, 76 that every task built, and 77 that the tasks left cannot start.
When both builds end, the node reports them with their seconds and gets the tasks that waited for them:

```bash
eb-stack stack fill --plan-dir shards --worker node1 \
  --cores 16 --mem-mb 64000 --lease 600 --now 2026-11-03T00:02:00Z \
  --done 'M:Szip/2.1.1-GCCcore-15.2.0=95' --done 'M:MathLib/1.0-GCCcore-15.2.0=110'
```

```output
M:HDF5/1.14.6-GCCcore-15.2.0	8	10240	HDF5-1.14.6-GCCcore-15.2.0.eb
L6	8	10240	Hypre-2.33.0-GCCcore-15.2.0.eb
status=start start=2 done=2 failed=0 running=2 tasks=7
```

HDF5 waited for Szip and Hypre for MathLib.
`--now` fixes the clock so that the output repeats; a node leaves it out.
The state is `shards/schedule-state.json`, changed under a lock, so the nodes of a campaign share one plan directory:

```bash
jq -c '.running.L6' shards/schedule-state.json
```

```output
{"worker":"node1","since":"2026-11-03T00:02:00Z","cores":8,"mem_mb":10240,"lease_until":"2026-11-03T00:12:00Z"}
```

`--lease 600` gives each task ten minutes from the node's last request.
A node that is killed stops asking, its lease ends, and the next request from any node gets its tasks.

The core counts come from a scaling profile.
A profile states the share of a build that more cores shorten, and the memory a build needs for each core.
Without `--profiles` every package uses one default, which is a placeholder and not a measurement.
Time a package at two or three core counts, and read its peak memory from the scheduler's accounting.
Write the numbers to a file for `--profiles`; the `eb-stack` how-to on scheduling has the format.

Two programs ask `stack fill` for you, and both do so by default.
From release 0.15.0, `eb-pipeline run` builds a shard plan that has `schedule.json` in one allocation, and each line keeps its own result.
`eb-pipeline run --static` builds the shards one after another, as earlier releases did.
From release 0.5.0, the rule `stack` of `easybuild-workflow-template` builds the entries a stack still lacks this way.
Its smoke checks then run one at a time, from release 0.5.1.
`--config stack_scheduler=rules` gives one job per entry there.
In one measured run on 8 cores, six small packages took 106 s pulled.
The same list took 243 s with `--static`, which built one package at a time.

::: spoiler

### By hand

Read the dependencies of each line from `plan.json`, and keep a list of what has built.
For each free node, pick the lines whose dependencies have all built, divide the cores between them, and start each with its share:

```bash
EASYBUILD_PARALLEL=8 EASYBUILD_BUILDPATH="$TMPDIR/szip" eb Szip-2.1.1-GCCcore-15.2.0.eb &
EASYBUILD_PARALLEL=8 EASYBUILD_BUILDPATH="$TMPDIR/mathlib" eb MathLib-1.0-GCCcore-15.2.0.eb &
wait -n
```

`EASYBUILD_PARALLEL` is the `--parallel` option of `eb`: the number of compile jobs.
`EASYBUILD_BUILDPATH` gives each build a tree of its own, so two builds on one node do not share a directory.
After each `wait -n`, update the list, pick again, and check that the memory of the builds together stays within the node.
With two nodes the list has to sit in a shared file behind a lock, or both nodes start the same build.

:::

### Plan pull requests to a software layer: GROMACS and LAMMPS

Three recipes are wanted in EESSI 2025.06: GROMACS 2026.2 with CUDA, GROMACS 2025.3, and a LAMMPS build.
`stack batch` works out what each one would build beyond the modules the stack has, groups roots whose builds do not overlap, and writes each group as a pull request.
Its inputs are a release of the easyconfigs, unpacked at `easybuild-easyconfigs`, and a list of the modules installed for the architecture the pull request is for, here `aarch64/generic`:

```bash
M=/cvmfs/software.eessi.io/versions/2025.06/software/linux/aarch64/generic/modules/all
( cd "$M" && ls */*.lua ) | sed 's/\.lua$//' > installed.txt
wc -l < installed.txt
```

```output
1690
```

```bash
eb-stack stack batch \
  --root GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb \
  --root GROMACS-2025.3-foss-2025b.eb \
  --root LAMMPS-22Jul2025_update4-foss-2025b-kokkos.eb \
  --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
  --installed installed.txt \
  --eessi-version 2025.06 --easybuild-version 5.4.2 --generation 2025b \
  --out-dir plan
```

```output
error: GDRCopy-2.5-GCCcore-14.3.0.eb is unsupported on riscv64: needs CUDA; gdrconfig.h errors with architecture is not supported (software-layer #1775, #1822) (required by GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb)
```

```output
status 1
```

The plan is refused before anything is written: the CUDA build of GROMACS pulls in GDRCopy, which the table of the release lists as unsupported on RISC-V, with the pull requests where that was found.
With no `--arch` the command judges the plan against every architecture in that table.
Naming the architecture the pull request is for gets a plan, here in 128 seconds on a workstation:

```bash
eb-stack stack batch \
  --root GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb \
  --root GROMACS-2025.3-foss-2025b.eb \
  --root LAMMPS-22Jul2025_update4-foss-2025b-kokkos.eb \
  --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
  --installed installed.txt \
  --eessi-version 2025.06 --easybuild-version 5.4.2 --generation 2025b \
  --arch aarch64/generic --out-dir plan
```

```output
batches=1 roots=2 waits=0 unresolved=0 deployed=1 digest=352cf9987ad6f9baca7aa379174ee7838623b48d864d6f187f5f33f4eac3abe5 out=plan
```

```output
status 0
```

`deployed=1` is the LAMMPS recipe: `installed.txt` has `LAMMPS/22Jul2025_update4-foss-2025b-kokkos`, so no pull request is planned for it.
The two GROMACS roots go into one batch of 13 new modules:

```bash
find plan -type f | sort
```

```output
plan/batch-01-gromacs/batch.json
plan/batch-01-gromacs/lock.json
plan/batch-01-gromacs/pr-body.md
plan/batch-01-gromacs/reproduce.sh
plan/batch-01-gromacs/sbom.cdx.json
plan/batch-01-gromacs/software-layer/easystacks/software.eessi.io/2025.06/accel/nvidia/eessi-2025.06-eb-5.4.2-2025b.yml
plan/batch-01-gromacs/software-layer/easystacks/software.eessi.io/2025.06/eessi-2025.06-eb-5.4.2-2025b.yml
plan/plan.json
plan/plan.md
```

The directory `software-layer` holds the easystack files to copy into a checkout of the layer, one for the CPU tree and one for the accelerator tree.
`pr-body.md` is the text of the pull request.
It lists the 13 modules, and it ends with two blocks a reviewer would otherwise find after a failed build, the known failures for each architecture and the second versions in one generation:

```output
GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb on aarch64/generic: known sanity check failure: CUDA is only a build dependency after the hook, EasyBuild 5.4 does not load it for the sanity check, and the easyblock then expects bin/gmx_d
  caused by: the EESSI inject_gpu_property hook
  remedy: pin include-easyblocks-from-commit f6f23d4, whose GROMACS easyblock checks 'CUDA' in the dependency names instead of the loaded module
  seen in: software-layer #1658; easybuild-easyblocks #4234
```

```output
GROMACS has 3 versions in generation 2025b: 2025.3 (added: GROMACS-2025.3-foss-2025b.eb), 2025.4 (already in the stack), 2026.2 (added: GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb); pass --allow-versions GROMACS@2025b to accept
```

The first block is a failure already seen for this recipe, with its cause and the pin that avoids it.
The second says EESSI 2025.06 has GROMACS 2025.4 in this generation, so the plan would bring it to three versions; `--allow-versions GROMACS@2025b` records that this is intended.
`reproduce.sh` reruns the plan and names the digest the same inputs give.

::: spoiler

### By hand

Without the command the same plan takes a dry run per recipe inside EESSI with EESSI-extend loaded, and a comparison of the lists by eye:

```bash
eb GROMACS-2026.2-foss-2025b-CUDA-12.9.1.eb --robot --dry-run | grep -F '[ ]'
eb GROMACS-2025.3-foss-2025b.eb --robot --dry-run | grep -F '[ ]'
```

Each prints the modules that recipe would build, marked `[ ]`.
The shared ones decide which recipes go into one pull request, and nothing in the output says which of them fail on which architecture.

:::

### Is this CUDA version allowed on every accelerator target?

`stack cuda-cc` checks the CUDA entries of an easystack against the accelerator targets of the stack.
Run on a file from the EESSI software layer as it stands:

```bash
eb-stack stack cuda-cc \
  --easystack software-layer/easystacks/software.eessi.io/2025.06/accel/nvidia/eessi-2025.06-eb-5.3.1-2025a.yml \
  --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs
```

```output
ollama-0.24.0-GCCcore-14.2.0-CUDA-12.8.0.eb: CUDA 12.8 is below grace-cc90 minimum CUDA 13.1 (software-layer #1461)
checked=1 findings=1 targets=2
error: ollama-0.24.0-GCCcore-14.2.0-CUDA-12.8.0.eb: CUDA 12.8 is below grace-cc90 minimum CUDA 13.1 (software-layer #1461)
```

```output
status 1
```

One entry was checked against two targets, and CUDA 12.8 is older than the `grace-cc90` target accepts.
`--target zen4-cc90` restricts the check to the targets a pull request builds for.

### Which `from-commit` pins can go now that a release has them?

An easystack pins a recipe to a commit of easybuild-easyconfigs while the recipe is not in a release.
After the next release most pins are no longer needed.
`stack from-commit` reads the pins of an easystack and asks a clone of the repository which of them a release holds.
A clone without file contents is enough and took 7 seconds.
The clones go into a directory of their own, since the sections above already have an `easybuild-easyconfigs` without history:

```bash
mkdir pins && cd pins
set -o pipefail
git clone -q --filter=blob:none --no-checkout https://github.com/easybuilders/easybuild-easyconfigs
git clone -q --depth 1 https://github.com/EESSI/software-layer
E=software-layer/easystacks/software.eessi.io/2026.06
eb-stack stack from-commit --easystack $E/eessi-2026.06-eb-5.4.0-2026.1.yml \
  --easyconfigs-repo easybuild-easyconfigs --easybuild-version 5.4.2 | cut -d" " -f1-6
```

```output
error: 21 from-commit pin(s) already in the EasyBuild release
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=66cb2c304ddb84721de82f09c02f44617354c01e
status=released blob=differs version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=a32dceb327d1c95eb46c28994af11350e2c63d3c
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=9ca4fd80740b7a78b5c62a173c698e613293bbad
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=193950dc3ce8cb19c6b5e92343c83b14ca3ee533
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=2d70a06fa10c8b32bc543f821e588474df13cbde
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=c1df27b7f1020f7202b77d5218f7a275f754f6f4
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=ae172e8600b45ee02caface50f959a14bcf493c9
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=022d4fc272c1475a8e2a8a2324eca1717aefd51b
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=0ed42e32053ef5a4cd796909ee6173f39def94b1
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=908a148ac0e03bce6b4dbe60b6cefaf47b90169a
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=dfbcdaa3bc04aa07cb441e9bab828d1182e904cf
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=a30926a015a42f19cf7d1d6cfe1373ef7bff2f80
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=01d6674a4eda858d5a2fdc3e52535bd772901d27
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=01d6674a4eda858d5a2fdc3e52535bd772901d27
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=01d6674a4eda858d5a2fdc3e52535bd772901d27
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=01d6674a4eda858d5a2fdc3e52535bd772901d27
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=dd826fa1f62808fa7be3fadaabb6967eba595451
status=released blob=differs version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=a41d3d5086bdbfc5bfa4108f6b7dc6537316e7c6
status=released blob=differs version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=dd950757008c9245a2b4e301998779afc6dadd92
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=caaf7b679d2d078b9c0b07eb42c222496769c277
status=released blob=same version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=5b5a953a03d1ffeb1f7a2df5d40c31b1321339e6
status=newer version=5.4.2 tag=easybuild-easyconfigs-v5.4.2 kind=from-commit commit=0fafdbc546d6d030424a9f265284921269166643 file=dlb-3.8.0-gompi-2026.1.eb
pins=22 released=21 newer=1 unknown=0
```

```output
status 1
```

The file was written for EasyBuild 5.4.0, and `--easybuild-version 5.4.2` asks about a later release. 21 of its 22 pins are in 5.4.2, and the status of 1 makes that a failing check in a pipeline.
`set -o pipefail` keeps that status through the `cut`; without it the shell reports the status of `cut`, which is 0.
`blob=same` says the recipe in the release is the file the pin fetched.
`blob=differs` on three lines says the release holds a later edit of that recipe, so dropping the pin changes what gets built and is worth a look first.
The `cut` trims each line to six fields for this page; without it every line ends with the recipe file and the easystack it came from.
Without `--easybuild-version` the release is the one in the file name, and all 22 pins read `newer`.

::: spoiler

### By hand

One pin at a time, `git merge-base --is-ancestor` answers whether a release tag contains the commit.
For the one pin of the 5.4.1 file of that directory:

```bash
git -C easybuild-easyconfigs merge-base --is-ancestor a25f8578df309795c8c9734e0a435686001248a0 easybuild-easyconfigs-v5.4.2
echo "status $?"
```

```output
status 1
```

Status 1 says the tag does not contain it, the `newer` of the command.
That is 22 such calls for the file above, and none of them says whether the recipe changed after the pin.

:::

### What did the build bot's FAILURE mean?

A pull request to the EESSI software layer collects one comment per build job, and a red `FAILURE` in it has several meanings.
`stack bot-classify` reads saved comments and says which one each is.
Two comments of December 2026, saved as text:

```bash
curl -s https://api.github.com/repos/EESSI/software-layer/issues/comments/7734082207 | jq -r .body > comment-7734082207.md
curl -s https://api.github.com/repos/EESSI/software-layer/issues/comments/7844823416 | jq -r .body > comment-7844823416.md
eb-stack stack bot-classify comment-7734082207.md comment-7844823416.md
```

```output
error-only x86_64/amd/zen5 job 35740853 (eessi-bot-rug): comment-7734082207.md
  why: `ERROR: ` matched, but No missing installations and the tarball was created
  evidence: found `No missing installations`
  evidence: eessi-2025.06-software-linux-x86_64-amd-zen5-accel-nvidia-cc120-17973377440.tar.zst: entries: 228
  evidence: test result: found message matching ERROR:
  evidence: test result: EESSI test suite was not run, test step itself failed to execute.
unclassified aarch64/nvidia/grace job 16024801 (eessi-bot-jsc): comment-7844823416.md
  why: the build checks passed, but the bot reported a failure they do not explain
  evidence: found `No missing installations`
  evidence: eessi-2026.06-software-linux-aarch64-nvidia-grace-17976076430.tar.gz: entries: 1090
  evidence: test result: Failed for unknown reason
real-failure=0 error-only=1 empty-tarball=0 infra=0 success=0 unclassified=1 jobs=2
```

```output
status 0
```

The first job built everything and wrote its tarball of 228 entries; the `FAILURE` is the test step that did not start, which `error-only` separates from a build that failed.
The second passed the build checks and the bot gave no reason, so the command says `unclassified` and does not guess.
The last line counts the classes over every job read; `--json` gives the same as JSON, and job output files such as `slurm-35740853.out` can be passed beside the comments.

::: spoiler

### By hand

Open each comment on the pull request, expand the `FAILURE` triangle of the `test result` row and the `SUCCESS` triangle of the `finished` row, and read whether the tarball was made and whether `No missing installations` is there.

:::

### Rehearse a site file on one machine

Step 2 needs a cluster and a real build list.
The next eight commands of `eb-pipeline`, and `eb-junit`, answer on one machine in under a second, with a six-line stand-in for `eb` that builds nothing.
They were run with `eb-pipeline` 0.8.1, and every output block is what the command printed.

Save this script as `setup-pipeline-demo.sh` in your home directory and run it once with `bash setup-pipeline-demo.sh`:

```bash
#!/bin/bash
# setup-pipeline-demo.sh: a stand-in for eb, a site file of one machine and
# a build list, under ~/eb-tutorial. The stand-in and the site file are those
# of the eb-pipeline tutorial "Run your first build list".
set -euo pipefail
WORK=$HOME/eb-tutorial
mkdir -p "$WORK/bin"
cd "$WORK"

cat > bin/eb <<'EOF'
#!/bin/sh
echo "eb $*"
env | grep '^EASYBUILD_' | sort
case "$1" in
  Broken-*) echo "ERROR: cannot build $1"; exit 1 ;;
esac
EOF
chmod +x bin/eb

cat > site.toml <<EOF
schema_version = 1
kind = "site"

[site]
name = "example"

[scheduler]
kind = "local"

[[targets]]
name = "cpu"

[filesystems]
scratch = "$WORK/scratch"
tmp = "$WORK/scratch/tmp"
build_path = "$WORK/scratch/build"
install_root = "$WORK/software"
log_root = "$WORK/logs"

[modules]
init = []
EOF

cat > build.list <<'EOF'
Example-1.0-GCCcore-15.2.0.eb
Broken-1.0-GCCcore-15.2.0.eb
zlib-1.3.1-GCCcore-15.2.0.eb --rebuild
EOF
```

The script prints nothing.
The stand-in prints its arguments and the `EASYBUILD_` variables it was given, and fails for a recipe whose name starts with `Broken-`.
Put it first on your `PATH`, so that `eb-pipeline` starts it and not an EasyBuild you may have:

```bash
cd ~/eb-tutorial
export PATH="$HOME/eb-tutorial/bin:$PATH"
command -v eb
```

```output
/home/alice/eb-tutorial/bin/eb
```

Every command from here runs in `~/eb-tutorial`.

### Which templates can a site file start from?

Step 2 names `init --template small-cluster`; `init --list` prints the names to choose from.

```bash
eb-pipeline init --list
```

```output
workstation      One machine, no scheduler: every phase runs on this host; no EESSI, quota or licences
small-cluster    Slurm, one CPU target; no EESSI, inode quota or licences
eessi-site       Slurm, CPU and GPU targets on an EESSI site layer, with quota, caches and licences
```

Three templates, from one machine to a site on EESSI; `eb-pipeline init --template NAME --out site.toml` writes one.

::: spoiler

### By hand

The templates are files in the `eb-pipeline` repository, and [its template reference](https://stackhands.github.io/eb-pipeline/reference/templates.html) prints each in full.

:::

### Is the site file valid, and which targets does it name?

`check` reads the site file against every rule of the format, and `targets` prints the names that `--target` accepts.

```bash
eb-pipeline check --site site.toml
```

```output
INFO [check] example: site file is valid
```

```bash
eb-pipeline targets --site site.toml
```

```output
cpu
```

`example` is the `name` under `[site]`, and `cpu` is the one `[[targets]]` table.
With `--format json`, `targets` prints a JSON array, which a CI matrix reads.

::: spoiler

### By hand

```bash
grep -A1 '^\[\[targets\]\]' site.toml
```

```output
[[targets]]
name = "cpu"
```

That finds the names.
Nothing typed by hand checks the other rules; a wrong key shows up when a run reaches it.

:::

### What does a target resolve to?

To find an input after a download link breaks, look for `EASYBUILD_SOURCEPATH` in the resolved environment.
An unset value leaves EasyBuild to choose its own paths. The example below leaves it unset.
Check the same target and build type as the failed run.
The [recovery exercise](05-safe-rebuilds-logs-and-provenance.md#the-download-link-has-gone) shows how to check a saved copy.

A site file leaves most keys out.
`explain` prints one target with every default filled in: its paths, the launch line of each phase role and the environment its commands get.

```bash
eb-pipeline explain --site site.toml --target cpu
```

```output
[scheduler]
common_args = []
job_name_template = "{project}-{build}-{phase}"
kind = "local"
launch = "srun"

[site]
name = "example"
project = "example"

[[targets]]
build_lists = []
default = false
modules_root = "/home/alice/eb-tutorial/software/modules"
name = "cpu"
site_prefix = "/home/alice/eb-tutorial/software"
software_root = "/home/alice/eb-tutorial/software/software"

[targets.env]
EASYBUILD_BUILDPATH = "/home/alice/eb-tutorial/scratch/build"
EASYBUILD_INSTALLPATH = "/home/alice/eb-tutorial/software"
EASYBUILD_TMPDIR = "/home/alice/eb-tutorial/scratch/tmp"
EB_PIPELINE_BUILD_TYPE = "default"
EB_PIPELINE_LOG_DIR = "/home/alice/eb-tutorial/logs/<log-stamp>/cpu"
EB_PIPELINE_LOG_STAMP = "<log-stamp>"
EB_PIPELINE_RUN_ID = "<run-id>"
EB_PIPELINE_SITE = "/home/alice/eb-tutorial/site.toml"
EB_PIPELINE_SITE_NAME = "example"
EB_PIPELINE_TARGET = "cpu"

[targets.phases.build]
launch = []

[targets.phases.cache]
launch = []

[targets.phases.cpu]
launch = []

[targets.phases.plan]
launch = []

[targets.phases.short]
launch = []
```

The three `EASYBUILD_` lines come from the paths under `[filesystems]`, and every `launch` is empty because a `local` scheduler starts each phase as a plain process.
`<log-stamp>` and `<run-id>` stand where a run puts its own.

::: spoiler

### By hand

The hand version is reading `site.toml` beside [the site file reference](https://stackhands.github.io/eb-pipeline/reference/site-file.html), which gives the default of each absent key.

:::

### What would a run start?

`plan` writes every phase and every command as JSON and starts nothing.
`run --dry-run` prints the same plan as one line per command.

```bash
eb-pipeline plan --site site.toml --list build.list --target cpu --build-type production --out plan.json
jq -r '.phases[] | [.name, (.commands | length)] | @tsv' plan.json
```

```output
preflight	0
licences	0
shard	0
sources	0
admission	0
build	3
checks	0
caches	0
logs	0
```

```bash
eb-pipeline run --site site.toml --list build.list --target cpu --build-type production --dry-run
```

```output
# [licences] not configured
# [shard] not configured
# [sources] not configured
# [admission] not configured
[build] eb Example-1.0-GCCcore-15.2.0.eb
[build] eb Broken-1.0-GCCcore-15.2.0.eb
[build] eb zlib-1.3.1-GCCcore-15.2.0.eb --rebuild
# [checks] not configured
# [caches] not configured
# [logs] not configured
INFO [run] cpu: dry run: nothing executed
```

Nine phases in a fixed order, and this site file configures one of them: `build`, with one `eb` for each line of the list and the line's own options after it.

::: spoiler

### By hand

On the plan file:

```bash
jq -r '.phases[] | select((.commands | length) > 0) | .name as $p | .commands[] | [$p, (.argv | join(" "))] | @tsv' plan.json
```

```output
build	eb Example-1.0-GCCcore-15.2.0.eb
build	eb Broken-1.0-GCCcore-15.2.0.eb
build	eb zlib-1.3.1-GCCcore-15.2.0.eb --rebuild
```

Without `eb-pipeline` there is no plan file, and the hand version is reading the script that a site wrote to drive its builds.

:::

### What happened in the last run?

`run` without `--dry-run` starts the commands.
Here that is the stand-in three times, so it takes a tenth of a second; `--result` keeps a result file.

```bash
eb-pipeline run --site site.toml --list build.list --target cpu --build-type production --result result.json
echo "exit status $?"
```

```output
INFO [licences] cpu: not configured
INFO [shard] cpu: not configured
INFO [sources] cpu: not configured
INFO [admission] cpu: not configured
INFO [checks] cpu: not configured
INFO [caches] cpu: not configured
INFO [logs] cpu: not configured
INFO [build] cpu: Example-1.0-GCCcore-15.2.0: start
INFO [build] cpu: Example-1.0-GCCcore-15.2.0: ok
INFO [build] cpu: Broken-1.0-GCCcore-15.2.0: start
ERROR [build] cpu: Broken-1.0-GCCcore-15.2.0: failed (exit 1)
INFO [build] cpu: zlib-1.3.1-GCCcore-15.2.0: start
INFO [build] cpu: zlib-1.3.1-GCCcore-15.2.0: ok
INFO [summary] cpu: summary.json and summary.html written in /home/alice/eb-tutorial/logs/20261212_025430
exit status 1
```

The line that failed did not stop the run: `zlib` was built after it, and the exit status is 1 because a line failed.

`status` answers the question a day later, from the `summary.json` that each run leaves in its directory under the log root:

```bash
eb-pipeline status --site site.toml
```

```output
20261212_025430  failed (exit 1)  /home/alice/eb-tutorial/logs/20261212_025430/summary.html
  cpu  run  failed  exit 1          0.1 s  1 failed, 2 success; build failed
```

One run, named by the UTC time it started, with one line for each target: the command, its outcome, the time it took and the count of lines by status.
`--problems-only` keeps the failed runs, and `--last N` changes how many it prints from the default of 10.

::: spoiler

### By hand

On the files that the run wrote:

```bash
jq -r '.lines[] | [.status, .exit_code, .easyconfig] | @tsv' result.json
cat logs/*/cpu/Broken-1.0-GCCcore-15.2.0.stdout.log
```

```output
success	0	Example-1.0-GCCcore-15.2.0.eb
failed	1	Broken-1.0-GCCcore-15.2.0.eb
success	0	zlib-1.3.1-GCCcore-15.2.0.eb
eb Broken-1.0-GCCcore-15.2.0.eb
EASYBUILD_BUILDPATH=/home/alice/eb-tutorial/scratch/build
EASYBUILD_INSTALLPATH=/home/alice/eb-tutorial/software
EASYBUILD_TMPDIR=/home/alice/eb-tutorial/scratch/tmp
ERROR: cannot build Broken-1.0-GCCcore-15.2.0.eb
```

The first three lines are the result file, and the rest is the log of the failed line: what the stand-in printed before it failed.
Without `eb-pipeline` there is no result file, and the hand version is `sacct` for each job and then each job's log.

:::

### What does the monitoring system get from a run?

`metrics` turns one result file into Prometheus text for the node exporter's textfile collector.
The pipe drops the `# HELP` and `# TYPE` comment lines, the blank lines and the nine per-phase gauges.

```bash
eb-pipeline metrics --result result.json | grep -v '^#' | grep -v '^$' | grep -v phase
```

```output
eb_pipeline_info{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 1
eb_pipeline_exit_code{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 1
eb_pipeline_last_run_timestamp_seconds{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 1797044070.9124696
eb_pipeline_last_run_result{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 0
eb_pipeline_last_run_duration_seconds{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 0.061
eb_pipeline_items_built{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 2
eb_pipeline_items_failed{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false"} 1
eb_pipeline_lines{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false",status="failed"} 1
eb_pipeline_lines{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false",status="pending"} 0
eb_pipeline_lines{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false",status="refused"} 0
eb_pipeline_lines{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false",status="skipped"} 0
eb_pipeline_lines{site="example",target="cpu",build_type="production",run_id="20261212_025430",sharded="false",status="success"} 2
```

`eb_pipeline_last_run_result` is 0 because the run failed, and `eb_pipeline_items_failed` counts the one line that an alert would fire on.
`metrics` itself exits 0 here: it reports that the file was read, not how the run went.

::: spoiler

### By hand

```bash
jq -c '{exit_code, counts, duration_seconds}' result.json
```

```output
{"exit_code":1,"counts":{"failed":1,"success":2},"duration_seconds":0.061}
```

Those are the numbers; the hand version then writes the metric names and labels around them.

:::

### How does a CI system show the run?

`eb-junit` reads result files and writes a JUnit XML report, one suite per file and one case per line of the list.

```bash
eb-junit --result result.json
```

```output
<?xml version="1.0" encoding="UTF-8"?>
<testsuites name="eb-pipeline" tests="3" failures="1" errors="0" skipped="0" time="0.061">
  <testsuite name="example/cpu" tests="3" failures="1" errors="0" skipped="0" time="0.061" timestamp="2026-12-12T02:54:30.851643883+00:00" hostname="cpu">
    <properties>
      <property name="schema_version" value="1"/>
      <property name="site" value="example"/>
      <property name="target" value="cpu"/>
      <property name="build_type" value="production"/>
      <property name="run_id" value="20261212_025430"/>
      <property name="list" value="build.list"/>
      <property name="log_dir" value="/home/alice/eb-tutorial/logs/20261212_025430/cpu"/>
      <property name="sharded" value="false"/>
      <property name="exit_code" value="1"/>
    </properties>
    <testcase name="cpu/Example-1.0-GCCcore-15.2.0.eb" classname="example/cpu" file="Example-1.0-GCCcore-15.2.0.eb" time="0.020"/>
    <testcase name="cpu/Broken-1.0-GCCcore-15.2.0.eb" classname="example/cpu" file="Broken-1.0-GCCcore-15.2.0.eb" time="0.020">
      <failure type="failed" message="failed">
        easyconfig: Broken-1.0-GCCcore-15.2.0.eb
        status: failed
        phase: build
        unit: all
        exit_code: 1
        log: /home/alice/eb-tutorial/logs/20261212_025430/cpu/Broken-1.0-GCCcore-15.2.0.stdout.log
      </failure>
    </testcase>
    <testcase name="cpu/zlib-1.3.1-GCCcore-15.2.0.eb" classname="example/cpu" file="zlib-1.3.1-GCCcore-15.2.0.eb" time="0.020"/>
  </testsuite>
</testsuites>
```

Three cases and one `<failure>`, which carries the path of the log to open.
With `--out report.xml --fail-on-failure` the report goes to a file and the exit status is 1 when it holds a failure, which is how a CI job turns red:

```bash
eb-junit --result result.json --out report.xml --fail-on-failure
echo "exit status $?"
```

```output
exit status 1
```

::: spoiler

### By hand

A hand run has no `result.json`, so there is nothing to convert; the CI job shows the exit status of the script and its console log.

:::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html)
- [`eb-pipeline` command reference](https://stackhands.github.io/eb-pipeline/reference/cli.html)
- [`eb-junit` reference](https://stackhands.github.io/eb-pipeline/reference/junit.html)
- [`easybuild-workflow-template` reference](https://stackhands.github.io/easybuild-workflow-template/reference/index.html)

::: keypoints
- Separate dependency solving and inode budgeting (`eb-stack stack shard` + `stack admit`) from cluster execution (`eb-pipeline` or Snakemake).
- One site file (`eb-pipeline check`, `plan`, `run`, `verify`) replaces per-cluster shell and Jenkins scripts.
  It gives a plan you can rerun and results that `eb-junit` turns into JUnit.
- Locked Pixi + Snakemake workflows (`easybuild-workflow-template`) make a single-recipe install and smoke test resumable, with optional closure export.

:::
