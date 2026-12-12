---
title: "From scratch: adding eOn and a variant to an EESSI stack"
teaching: 45
exercises: 30
---

::: questions
- What does it take to add a package that EESSI and EasyBuild do not ship, starting from the recipe another ecosystem already maintains?
- Which steps of that work are judgement, and which are bookkeeping that a tool can carry?
- How do the stackhands tools hand work to each other, from a conda-forge recipe to a verified, shareable build?
:::

::: objectives
- Port a conda-forge recipe to EasyBuild easyconfigs with `eb-stack package plan`, and read what it refuses to guess.
- Order the builds against what EESSI already provides with `eb-stack stack order`.
- Build the result in an owned, content-addressed prefix with the `easybuild-workflow-template` Snakemake workflow.
- Add a variant as a small layer on top of the first build.
- Say, for each step, what the manual equivalent is and what it costs.
:::

The earlier episodes introduced one tool at a time. This one follows a single package through all of them. The package is [eOn](https://eondocs.org/) 3.7.1, a code for long-timescale atomistic simulation. It is a fair test: a Meson build with a C++ client and a Python server, seven source archives, a Rust-built subproject, and three dependencies that EasyBuild 5.4.2 has no recipe for at the `foss/2026.1` toolchain. Nothing in the walkthrough is specific to one cluster. It needs EESSI 2026.06, a Slurm allocation with a node-local disk, and network access for source downloads.

Each step shows the stackhands command first. A collapsed block under it shows the same step done by hand, so you can check what the tool replaces and decide whether you want it.

## Step 0: a workspace with the tools in it

The [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) repository is the workspace. It carries a Snakemake workflow, a Pixi lockfile for Snakemake itself, and `tools.yaml`, which pins each stackhands tool by release and SHA-256.

```bash
git clone https://github.com/stackhands/easybuild-workflow-template.git eon-stack
cd eon-stack
pixi install --locked
pixi run tools
```

```output
eb-keep-logs 0.5.0 (x86_64-linux-musl, safe, zig 0.17.1, f11024d)
eb-local 3.14.0 (x86_64-linux-musl, safe, zig 0.17.1, 22b3175)
eb-stack 0.14.1
eb-staged-rebuild 3.3.1 (x86_64-linux-musl, safe, zig 0.17.1, be29f71)
eessi-arch-guard 0.5.1 (x86_64-linux-musl, safe, zig 0.17.1, 003e460)
tools: /home/you/eon-stack/.tools/bin
```

`pixi run tools` downloads each release `tools.yaml` names, refuses one whose SHA-256 differs from the pinned value, and prints what each installed binary reports as its version. It needs the network, so run it where you log in; jobs only read `.tools/bin`. Every rule of the workflow puts that directory first on `PATH`, so a different `eb-local` in your login environment does not change what a run uses.

::: spoiler

### By hand

Download each release binary from its GitHub release page, compare it with the published `SHA256SUMS`, and place it on `PATH`:

```bash
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.14.0/eb-local-3.14.0-x86_64-linux-musl
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.14.0/SHA256SUMS
sha256sum --check --ignore-missing SHA256SUMS
install -m 755 eb-local-3.14.0-x86_64-linux-musl ~/.local/bin/eb-local
```

Repeat for the other four tools. The cost is not the typing. It is that the versions now live in your shell history, and the next person who repeats the build has to guess them.

:::

## Step 1: port the recipe

conda-forge already maintains an eOn recipe. It records the sources with their checksums, the build options, and the dependencies. EasyBuild needs the same facts in a different shape. `eb-stack package plan` reads the conda-forge `recipe.yaml` and writes easyconfigs, but only from facts it can point to. Everything it cannot derive comes from a package-config file that you write and keep.

The example directory `examples/eon/` holds the three inputs:

| File | What it holds |
| --- | --- |
| `packages/common.toml` | Names that differ between ecosystems: `eigen` is `Eigen`, `libinih` is `inih`, `numpy` comes from `SciPy-bundle`. |
| `packages/eon-core.toml` | Decisions about this package: the easyblock, the Meson options, which dependencies to leave out, the sanity checks. |
| `stacks/foss-2026.1.toml` | Decisions about the stack: when two versions of a dependency exist, which one this toolchain generation uses. |

The package config is short. These are the parts that matter:

```toml
[build]
easyblock = "MesonNinja"
# conda-forge unpacks the main tarball without its top directory and places
# each subproject relative to that; EasyBuild keeps eOn-3.7.1/.
source_root = "%(name)s-%(version)s"
# The one feedstock patch only changes the MSVC build of rgpot.
patches = []

[dependencies]
# The conda-forge recipe always builds the metatomic and xtb backends; this
# product leaves them out.
exclude_from_solve = ["libtorch", "libmetatensor", "libmetatensor-torch", "libmetatomic-torch", "xtb", "patch"]

# conda-forge lets Meson download these wraps; with --wrap-mode=nodownload
# EasyBuild has to provide them.
[[dependencies.requirements]]
name = "Highway"

[[profiles]]
name = "default"
config_options = [
  "--wrap-mode=nodownload",
  "-Dwith_serve=true",
  "-Dwith_metatomic=false",
  "-Dwith_xtb=false",
]
```

Every line is a decision a person made and can defend. None of it is a checksum, a URL or a version number: those come from the conda-forge recipe.

`pixi run maintain eon_plan --config variant=core` fetches the conda-forge recipes at the commits `examples/eon/plan.yaml` pins and the EasyBuild easyconfig tree at the release EESSI-extend uses, then runs the plan:

```bash
eb-stack package plan \
    --source feedstocks/eon-feedstock/recipe/recipe.yaml --format conda-forge \
    --toolchain foss/2026.1 \
    --package-config examples/eon/packages/common.toml \
    --package-config examples/eon/packages/eon-core.toml \
    --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
    --stack-policy examples/eon/stacks/foss-2026.1.toml \
    --conda-source feedstocks \
    --out-dir bundles/eon-core
```

The first run stops:

```output
error: no package source for quill (>=11.1.0,<12): scanned easybuild-easyconfigs/easybuild/easyconfigs, feedstocks but found no compatible recipe. Pass another --easyconfigs, or --easybuild-source, pointing at an upstream easybuild-easyconfigs tree (the easybuild/easyconfigs directory from scripts/fetch-upstream-trees.sh); 1 quill recipe(s) in those trees do not satisfy the requirement
```

eOn asks for quill 11.1.x. EasyBuild has no quill recipe, and the conda-forge quill feedstock had moved on to 14.0.0. The tool names the requirement and where it looked, and does not pick a version. The fix is an input, not an edit to generated output: check out the quill feedstock at the commit that packaged 11.1.0 (`plan.yaml` pins it). The second run succeeds:

```output
closure_plan=bundles/eon-core/closure.plan.json
closure_sbom=bundles/eon-core/closure.sbom.cdx.json
build_order=bundles/eon-core/build-order.json
lock=bundles/eon-core/locks/default.lock.json
easyconfig=bundles/eon-core/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb
easyconfig=bundles/eon-core/easyconfigs/c/CapnProto/CapnProto-1.4.0-GCCcore-15.2.0.eb
easyconfig=bundles/eon-core/easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb
companion_patch=bundles/eon-core/easyconfigs/q/quill/fix.patch
```

One command wrote three easyconfigs. eOn and quill were ported from conda-forge. CapnProto was retargeted from an older EasyBuild recipe to `GCCcore-15.2.0`, because that is the closer source. The eOn easyconfig carries all seven sources with the checksums conda-forge recorded:

```python
easyblock = 'MesonNinja'

name = 'eOn'
version = '3.7.1'

toolchain = {'name': 'foss', 'version': '2026.1'}
toolchainopts = {'pic': True}

sources = [
    'https://github.com/TheochemUI/eOn/archive/refs/tags/v3.7.1.tar.gz',
    {
        'source_urls': ['https://github.com/OmniPotentRPC/rgpot/archive/'],
        'filename': '672aef430855036125c902ace024756d682e180a.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/rgpot && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/rgpot --strip-components=1',
    },
    # ... readcon-core, minimage, linkcell, readcon-db, rginstanton
]

builddependencies = [
    ('CMake', '4.2.1'),
    ('Meson', '1.10.2'),
    ('Ninja', '1.13.2'),
    ('Rust', '1.94.1'),
    ('cargo-c', '0.10.23'),
    ('pkgconf', '2.5.1'),
]
dependencies = [
    ('CapnProto', '1.4.0'),
    ('Eigen', '3.4.1'),
    ('Highway', '1.4.0'),
    ('PyYAML', '6.0.3'),
    ('Python', '3.14.2'),
    ('SciPy-bundle', '2026.05'),
    ('inih', '62'),
    ('nlohmann_json', '3.12.0'),
    ('quill', '11.1.0'),
]
```

The dependency versions are not typed anywhere in the package config. The plan resolved each name against the recipes that exist for `foss/2026.1` and recorded the result in `locks/default.lock.json`.

::: spoiler

### By hand

Open `recipe.yaml` beside an empty easyconfig and translate:

1. Copy each of the seven `source:` entries. For each, work out the `extract_cmd` that puts it where Meson expects the subproject, because conda-forge's `target_directory` has no EasyBuild counterpart.
2. Copy seven SHA-256 values in the same order.
3. For each of about forty conda-forge requirement lines, decide whether it applies on Linux, find the EasyBuild name (`libinih` is `inih`, `numpy` is in `SciPy-bundle`), and look up which version exists at `GCCcore-15.2.0`:

    ```bash
    eb --search '^Eigen-.*GCCcore-15.2.0'
    ```

4. Notice that conda-forge lets Meson download Highway, inih and nlohmann_json at build time, and that an offline EasyBuild build must list them as dependencies.
5. Discover that quill and CapnProto have no recipe at this toolchain, and write those two easyconfigs as well.

Every one of these steps is doable. The first working easyconfig for eOn on this toolchain took the author most of a day by this route, and nothing recorded why each line has the value it has. When eOn 3.8 appears, the day is spent again.

:::

## Step 2: check the recipes and order the builds

Before any compiler runs, two questions have cheap answers. Does every dependency in the new easyconfig resolve to a recipe? And which of them does EESSI already provide?

```bash
eb-stack recipe check \
    --recipe bundles/eon-core/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
    --easyconfigs bundles/eon-core/easyconfigs
```

```output
    "runtime:quill-11.1.0 (foss-2026.1)",
    "build:CMake-4.2.1 (GCCcore-15.2.0)",
    "build:Rust-1.94.1 (GCCcore-15.2.0)",
    "build:cargo-c-0.10.23 (GCCcore-15.2.0)",
  ]
}
recipe resolves
```

`eb-stack stack order` then walks the dependency graph from eOn, drops every module that the EESSI module tree already holds, and writes what is left in build order. Run it with EESSI-extend loaded, so it reads the same `EASYBUILD_FILTER_DEPS` list that EasyBuild will use:

```bash
module load EESSI/2026.06 EESSI-extend/2026.06-easybuild
eb-stack stack order \
    --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
    --easyconfigs examples/eon/easyconfigs \
    --root 'eOn==3.7.1' \
    --installed "$EESSI_SOFTWARE_PATH/modules/all" \
    --out build-order.txt --easystack-out eon.yml --hashes-out eon.hashes
```

```output
easystack=eon.yml
hashes=eon.hashes modules=5 incomplete=0
installed=14
order=build-order.txt builds=5
```

Fourteen of eOn's dependencies are already in EESSI 2026.06. Five builds remain:

```output
quill-11.1.0-foss-2026.1.eb
inih-62-GCCcore-15.2.0.eb
Highway-1.4.0-GCCcore-15.2.0.eb
CapnProto-1.4.0-GCCcore-15.2.0.eb
eOn-3.7.1-foss-2026.1.eb
```

Two of the five, inih and Highway, are stock EasyBuild recipes that EESSI has not built yet. `eon.hashes` holds one digest per build, computed over the recipe and the digests of everything it depends on:

```output
28bc4d148ffdcf19b3f21bd82babd73e72c9f64fa58ca2c35dd5a615edfe6421  quill-11.1.0-foss-2026.1
6e25af895e122befcfac41eef2c9c85695b5aa57ac23693a996ff8d92a6505c2  eOn-3.7.1-foss-2026.1
```

If a later edit changes the eOn digest and no other, only eOn needs a rebuild. If the quill digest changes, eOn's changes with it.

::: spoiler

### By hand

EasyBuild answers the same question from inside a loaded EESSI-extend environment:

```bash
module load EESSI/2026.06 EESSI-extend/2026.06-easybuild
eb eOn-3.7.1-foss-2026.1.eb --robot=examples/eon/easyconfigs --missing-modules
```

This prints the missing modules. It does not write an easystack, it does not give you a digest to compare between two runs, and it needs the EasyBuild environment loaded, so it cannot run in CI on a machine without EESSI.

:::

## Step 3: build in an owned prefix

The build itself goes through the template's Snakemake workflow. Site settings live in `config.local.yaml`, which Git ignores:

```yaml
target: x86_64/amd/zen2
install_root: "~/eessi-workflow-installs"
slurm:
  partition: YOUR_PARTITION
  runtime: 240
  constraint: YOUR_LOCAL_DISK_FEATURE
```

`target` is the value of `EESSI_SOFTWARE_SUBDIR` on the compute nodes you build for. `eb-local` loads EESSI for that target itself, builds natively on a node of that target and behind a CPU mask elsewhere, and checks the instructions of every installed binary against it, so the workflow loads no modules. The package settings live in a second file, `examples/eon/core.yaml`, layered on top:

```yaml
recipe: examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb
robot_paths:
  - examples/eon/easyconfigs
sources: []
threads: 16
module: eOn/3.7.1-foss-2026.1
smoke_command: [eonclient, --features]
```

`threads` is how many cores the build job asks for and EasyBuild uses. Ask for a whole node when the site allows it: eOn's compile and its test suite both scale with cores, and a whole node is often no harder to get than a slice. A third file, layered last, keeps a site's node size out of the package settings:

```yaml
# site-threads.yaml
threads: 128
```

`robot_paths` names the directory with the dependency recipes from Step 1. The workflow passes it to EasyBuild's robot, which builds what Step 2 listed and nothing else.

`eb-local` builds on a node-local disk and refuses shared or memory-backed storage. A site states once where Slurm mounts that disk:

```bash
eb-local site install slurm \
    --set node_local_root=/path/where/slurm/mounts/local/disks \
    --set shared_scratch=/path/of/shared/scratch --to site.toml
export EB_LOCAL_CONFIG=$PWD/site.toml
```

Then submit the coordinator. It is a one-core batch job that runs Snakemake; Snakemake submits the build as a second job on the partition named in `config.local.yaml`, waits for it, and submits the check as a third:

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=05:00:00 \
    --wrap "pixi run submit --configfile config.local.yaml examples/eon/core.yaml site-threads.yaml"
```

`pixi run submit` is Snakemake with the template's Slurm-executor profile. Targets go right after the task name, before `--configfile`, which takes every word after it as a config file.

Nothing long-lived runs on the login node, and nothing compiles there. Put the checkout on project or scratch storage, not in a home directory with a file-count quota: the workflow state, the Pixi environment and the install prefix all live under it.

::: callout

### Running without a scheduler

On a workstation or a single build host with EESSI mounted, set `workstation: true` in `config.local.yaml` and run the same workflow directly:

```bash
pixi run build --configfile config.local.yaml examples/eon/core.yaml
```

`pixi run build` runs every rule in the one process on the cores it may use. Inside an allocation you already hold, the same command is the whole job: `sbatch ... --wrap "pixi run build ..."`.

The prefix identity, the build and the check are the same. Only the scheduler is absent.

:::

::: spoiler

### By hand

Write a job script that loads EESSI-extend with an install prefix you create first, and let EasyBuild's robot build the chain:

```bash
#!/bin/bash
#SBATCH --job-name=eon-build
#SBATCH --partition=YOUR_PARTITION
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --time=03:00:00
#SBATCH --output=eon-build-%j.out
set -euo pipefail
module purge
export EESSI_USER_INSTALL=$HOME/eessi
mkdir -p "$EESSI_USER_INSTALL"
module load EESSI/2026.06 EESSI-extend/2026.06-easybuild
eb examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --robot=examples/eon/easyconfigs --parallel="$SLURM_CPUS_PER_TASK"
```

This builds eOn. What it leaves to you:

- `EESSI_USER_INSTALL` must exist before the module loads. With EESSI-extend 2026.06 a missing directory refuses to load; 2025.06 installs somewhere else without saying so.
- The build tree lands wherever EasyBuild's default points, usually shared storage, where a Meson build of this size is slow.
- A rebuild after any recipe edit overwrites the same prefix. If the new build is broken, the working one is gone.
- Nothing checks that the node Slurm picked has the CPU the stack was loaded for, or that `eonclient` on `PATH` afterwards is the one you built.

Each of these is one of the failure modes from Episodes 2 and 3. The template and `eb-local` close them without a line in your job script.

:::

## Step 4: add a variant

eOn can drive machine-learning potentials through the metatomic interface. That build needs libtorch and three libraries from the metatensor project, none of which EESSI 2026.06 or EasyBuild 5.4.2 provides at `foss/2026.1`. A site that wants both builds side by side adds a variant: the same package, a different set of decisions, a different module name.

In `eb-stack` a variant that changes dependencies is its own package config. `packages/eon-metatomic.toml` differs from `eon-core.toml` in four places:

```toml
[dependencies]
# The xtb backend stays out; the metatomic stack is what this variant adds.
exclude_from_solve = ["xtb", "patch"]

[[profiles]]
name = "default"
versionsuffix = ["-metatomic"]
config_options = [
  # ... as before, then:
  "-Dwith_metatomic=true",
  "-Dtorch_path=$EBROOTPYTORCH/lib/python%(pyshortver)s/site-packages/torch",
]

[profiles.features]
metatomic = true
```

Running the plan with this config stops twice. Each stop is the tool declining to guess.

```output
error: ambiguous package sources for PyTorch (>=0): 2 compatible candidates
```

EasyBuild 5.4.2 has PyTorch recipes for the 2025 toolchains, one that compiles PyTorch and one that installs the upstream wheel. Either could be moved to `foss/2026.1`. Which one a site wants is a policy question: a from-source PyTorch is a build of several hours with its own patch set, and the wheel is a five-minute install of upstream's binary. For this walkthrough the wheel is the right size. `eb-stack package bump` retargets the existing recipe:

```bash
eb-stack package bump \
    --source easybuild-easyconfigs/easybuild/easyconfigs/p/PyTorch/PyTorch-2.9.1-foss-2025a-whl.eb \
    --toolchain foss/2026.1 \
    --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
    --fetch-checksums --out-dir bundles/pytorch
```

```output
easyconfig=bundles/pytorch/easyconfigs/p/PyTorch/PyTorch-2.9.1-foss-2026.1-whl.eb
```

The bump moved Python to 3.14.2, SciPy-bundle to 2026.05 and networkx to 3.6.1. It left the wheel checksums keyed by the old file names (`cp313`), because the recipe stores them in a dictionary that the bump does not rewrite. That part is finished by hand: the wheel index publishes the SHA-256 of the `cp314` wheels, and the two keys and two values are replaced. The finished recipe is kept in `examples/eon/companions/`, apart from generated output, because a person edited it.

The second stop:

```output
error: no package source for metatomic-torch (>=0.1.15,<0.2): scanned easybuild-easyconfigs/easybuild/easyconfigs, companions, feedstocks but found no compatible recipe.
```

conda-forge calls the feedstock `libmetatomic-torch`, and EasyBuild's name is `metatomic-torch`. A package catalog states which recipe provides which name, and which decisions apply to it:

```toml
[[packages]]
name = "metatensor"
source = "feedstocks/libmetatensor-feedstock/recipe/meta.yaml"
format = "conda-forge"
toolchain = { name = "foss", version = "2026.1" }
package_config = ["packages/common.toml", "packages/metatensor.toml"]
```

`packages/metatensor.toml` holds the one fact conda-forge expresses in a way that does not carry over: metatensor's core is Rust, and conda-forge requests the Rust compiler through a macro.

```toml
[[dependencies.requirements]]
name = "Rust"
roles = ["build"]
```

With the catalog and the companion directory passed to the plan (`pixi run maintain eon_plan --config variant=metatomic` does both), it succeeds and writes four more easyconfigs:

```output
easyconfig=bundles/eon-metatomic/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1-metatomic.eb
easyconfig=bundles/eon-metatomic/easyconfigs/c/CapnProto/CapnProto-1.4.0-GCCcore-15.2.0.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatensor/metatensor-0.2.7-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatensor-torch/metatensor-torch-0.10.9-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatomic-torch/metatomic-torch-0.1.20-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb
```

The dependency chain between them was derived, not written:

```python
# metatomic-torch-0.1.20-foss-2026.1.eb
dependencies = [
    ('PyTorch', '2.9.1', '-whl'),
    ('metatensor', '0.2.7'),
    ('metatensor-torch', '0.10.9'),
]
```

On the workflow side the variant is one more small file, `examples/eon/metatomic.yaml`, which names the other recipe and module. The site settings do not change:

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=05:00:00 \
    --wrap "pixi run submit --configfile config.local.yaml examples/eon/metatomic.yaml site-threads.yaml"
```

The workflow hashes the recipe, every dependency recipe under `robot_paths`, the target and the tool version into the name of the install prefix. The two variants therefore land in two prefixes and never overwrite each other. Editing one line of one dependency recipe gives a third.

::: spoiler

### By hand

Copy `eOn-3.7.1-foss-2026.1.eb` to a second file, add `versionsuffix = '-metatomic'`, change the two Meson options, and add four dependencies. Then write the four dependency easyconfigs: find each release tarball and its checksum, work out that metatensor needs Rust at build time, decide how to provide libtorch, and order the three libraries correctly.

The copy is the lasting cost. From this point two eOn easyconfigs share fifty lines of sources and checksums by duplication, and the next version bump has to be applied to both without a tool that knows they are related.

:::

## Step 5: when a build fails

Builds of this size fail, and the first question is always which command failed and why. EasyBuild keeps a session log, but `eb-local` builds on the node-local disk of the job, and that disk is wiped when the job ends. The workflow's install rule runs the build under `eb-keep-logs`:

```bash
eb-keep-logs run --name eOn-3.7.1-foss-2026.1 --log-dir .work/<identity>/logs \
    --tmp-logdir <prefix>/.eb-local/logs -- eb-local --cpu-target x86_64/amd/zen2 eOn-3.7.1-foss-2026.1.eb ...
```

`run` writes the build's output to `eOn-3.7.1-foss-2026.1.stdout.log` while it passes it through. When the build fails, it copies the EasyBuild session log, the output of the failing command and, for Meson, the test log next to it before the job ends, and exits with the build's status. To read them:

```bash
eb-keep-logs why --root .work/<identity>/logs --latest --package eOn
```

The first build of this example failed exactly this way. CapnProto, Highway and inih built; quill did not:

```output
== sanity checking...
  >> (non-empty) directory 'bin' found: FAILED
  >> (non-empty) directory 'lib' or 'lib64' found: OK
== FAILED: Installation ended unsuccessfully: Sanity check failed: no
(non-empty) directory found at 'bin' in
$WORK/installs/a056632195b060792e03/versions/2026.06/software/linux/x86_64/amd/zen2/software/quill/11.1.0-foss-2026.1
== Summary:
   * [SUCCESS] CapnProto/1.4.0-GCCcore-15.2.0
   * [SUCCESS] Highway/1.4.0-GCCcore-15.2.0
   * [SUCCESS] inih/62-GCCcore-15.2.0
   * [FAILED]  quill/11.1.0-foss-2026.1
   * [SKIPPED] eOn/3.7.1-foss-2026.1
```

quill is a header-only library. The generated recipe set no `sanity_check_paths`, so EasyBuild's default check for a CMake build asked for `bin/`. The conda-forge recipe already says what to check: its test runs `test -f ${PREFIX}/include/quill/Frontend.h`. The fix is a decision written down once, in `examples/eon/packages/quill.toml`, and a catalog entry that applies it:

```toml
[build.easyconfig_parameters.sanity_check_paths]
files = ["include/quill/Frontend.h", "include/quill/Backend.h"]
dirs = ["include/quill"]
```

Run `pixi run maintain eon_plan --config variant=core` again and the regenerated recipe carries the check. Every recipe under `robot_paths` is part of the prefix identity, so the rerun builds into a new prefix, all five packages again. The failed prefix stays as it was, with its logs, until you remove it; nothing a user loads ever pointed at it.

The second run got past quill and stopped in eOn's own configure step:

```output
Run-time dependency rginstanton found: NO (tried pkgconfig)
ERROR: Subproject rginstanton is buildable: NO
../eOn-3.7.1/client/meson.build:436:28: ERROR: Automatic wrap-based subproject downloading is disabled
```

This one is a porting gap, and an instructive one. eOn pulls six libraries in as Meson subprojects, each described by a `.wrap` file that says where to fetch it and which patches and extra files to lay over it. A cluster build cannot download during configure, so the recipe lists the six archives as sources and unpacks each into `subprojects/<name>`. Meson then finds the directories and uses them as they are: it applies a wrap's patches only when it fetches the archive itself. The conda-forge recipe solves this in its build script, which runs a helper, `prepare_expanded_sources.py`, before Meson. The port carried the sources over and did not carry that script.

The fix is a patch on the eOn sources, made by running the same steps on an unpacked tree and taking the difference:

```bash
# lay the sources out as EasyBuild does, copy the tree, then on the copy:
cd eOn-3.7.1/subprojects
for w in rgpot readcon-core; do
    for p in $(sed -n 's/^diff_files *= *//p' $w.wrap | tr -d ' ' | tr ',' ' '); do
        patch --batch -p1 -d $w -i "$PWD/packagefiles/$p"
    done
done
for o in readcon-core minimage linkcell rginstanton; do cp -R packagefiles/$o/. $o/; done
sed -i 's/^directory = rginstanton-0.1.0$/directory = rginstanton/' rginstanton.wrap
# then: diff -ruN original copy > eOn-3.7.1_expand-subprojects.patch
```

The package config names it, with its checksum, and the plan copies it beside the generated recipe:

```toml
[[build.patches]]
filename = "eOn-3.7.1_expand-subprojects.patch"
sha256 = "889528ae22f000a3293b9114c9f1d40e562a416dd5d4b1df6f13b107fa0fe7aa"
source = "patches/eOn-3.7.1_expand-subprojects.patch"
```

A first attempt put the same steps into `preconfigopts` as one long shell line. `eb-stack package plan` refused it: a staged shell pipeline in a recipe is the kind of thing EasyBuild maintainers send back, and the check says to use a patch or an easyblock instead. From release 0.11.1, `eb-stack` also names the steps of a conda build script that the generated recipe leaves out, so the gap shows up in the plan rather than in a failed job.

The third run got further, into `rgpot`, which builds a small Rust library with Cargo during configure:

```output
rgpot| error: failed to get `linkcell` as a dependency of package `rgpot_fastnlist v0.1.0`
rgpot| Caused by:
rgpot| failed to download from `https://index.crates.io/config.json`
rgpot| Caused by:
rgpot| [77] Problem with the SSL CA cert (path? access rights?)
       (error adding trust anchors from file: /etc/ssl/certs/ca-certificates.crt)
```

The node can reach the network, so the failure is the certificate path. EESSI's own `cargo` and `curl` look for the certificate bundle where the EESSI compatibility layer keeps it, `/etc/ssl/certs/ca-certificates.crt`. Red Hat-family systems keep it at `/etc/pki/tls/certs/ca-bundle.crt`, so any build that downloads crates fails on them. `eb-local dev` already pointed `SSL_CERT_FILE` and `CARGO_HTTP_CAINFO` at the host's bundle; from release 3.8.1, builds do the same. With an older `eb-local`, export them in the job script:

```bash
export SSL_CERT_FILE=/etc/pki/tls/certs/ca-bundle.crt
export CARGO_HTTP_CAINFO=$SSL_CERT_FILE
```

The prefix did not change, so this run rebuilt only eOn: the four dependencies were already installed in it.

The fourth run compiled eOn and stopped in its test step, which the recipe sets to `meson test --suite eon`, the suite eOn's own CI runs:

```output
23/81 eon:test_relax_engine             FAIL              0.30s   exit status 42
64/81 eon:test_process_search_threading FAIL             26.47s   exit status 42
65/81 eon:test_solid_state_fire         TIMEOUT          30.20s   killed by signal 15 SIGTERM
...
76/81 eon:test_jobs                     FAIL            350.74s   exit status 42
80/81 build - eon:test_build_version    FAIL              0.19s   exit status 1
Ok:                69
Fail:              4
Timeout:           8
```

A test summary says which tests failed, not why. The why is in Meson's test log, `meson-logs/testlog.txt` in the build directory, and that directory is on the node-local disk. To read it, build eOn once more by itself with the test output printed, and copy the log out from inside the test command, before `eb-local` removes a finished build's workspace:

```bash
eb-local examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --robot=examples/eon/easyconfigs --sourcepath=sources \
    --try-amend=testopts="test -C %(builddir)s/easybuild_obj --suite eon --print-errorlogs; cp %(builddir)s/easybuild_obj/meson-logs/testlog.txt $PWD/testlog.txt" \
    --ignore-test-failure --stop=test
```

`--stop=test` ends the build after the test step, so nothing is installed, and `--ignore-test-failure` lets it get there. The log held three separate causes:

```output
RelaxEngineAbiTest.cpp:320: FAILED:
  REQUIRE( feat_pos - (git_pos + 5) == 40 )
with expansion:
  7 == 40

ProcessSearchThreadingTest.cpp:334: FAILED:
  REQUIRE( run.threads.size() == 1 )
with expansion:
  16 == 1

JobIntegrationTest.cpp:1167: FAILED:
  REQUIRE( forceCalls_ == 1640 )
with expansion:
  1662 (0x67e) == 1640 (0x668)
```

- Two tests assume a Git checkout. `test_build_version` runs `git rev-parse HEAD`, and `test_relax_engine` wants a 40-digit revision in the version string. A release tarball has no Git metadata, so eOn writes `unknown` (seven characters) there. These are tests of how eOn is developed, not of what it computes.
- The rest is threads. Meson runs as many tests at once as there are cores, and each eOn process starts one OpenMP thread per core on top. A client asked to run on one thread showed 16; an optimisation summed in another order and took 22 more force calls; the slow tests ran out of time.

The recipe now says all three things, each with its reason in the package config:

```toml
pretestopts = "OMP_NUM_THREADS=1 "
testopts = "test -C %(builddir)s/easybuild_obj --suite eon --no-suite build --num-processes %(parallel)s"

[[build.patches]]
filename = "eOn-3.7.1_tarball-version-test.patch"
```

The patch lets `test_relax_engine` accept `unknown` as the revision and changes nothing else. With one thread per test the same build passes 79 of 80 tests, and the one left is the test the patch fixes. Leaving a test out or patching it is a decision for the recipe, written where the next maintainer reads it, never a `--ignore-test-failure` left in a build that installs.

The fifth run passed the tests and failed the sanity check:

```output
== FAILED: Installation ended unsuccessfully: Sanity check failed: No '(RPATH)'
found in 'readelf -d' output for
.../software/eOn/3.7.1-foss-2026.1/lib/libreadcon_db.so
```

EESSI builds with RPATH: every library records where its dependencies live, so it loads the same ones whatever `LD_LIBRARY_PATH` says. EasyBuild arranges that by putting wrappers for `gcc`, `g++` and `gfortran` first on `PATH`, and checks the result after installing. `libreadcon_db.so` is a Rust library that eOn's Meson build hands to Cargo, and Cargo links with `rustc`'s default linker, `cc`, which has no wrapper. EasyBuild's own Cargo easyblock meets the same problem and passes `-C linker=gcc` to `rustc`. The Meson easyblock does not know a Cargo build is inside, so the recipe says it. From release 0.11.1, `eb-stack` adds this line when it ports a recipe that builds Rust under another easyblock, and `eb-stack recipe lint` warns with `EB_RUST_LINKER_RPATH` when a recipe lacks it:

```toml
prebuildopts = 'RUSTFLAGS="-C linker=gcc" '
```

This is the general shape of a mixed-language build in EasyBuild: each language's own build tool has to be pointed at the wrapped compilers, and the sanity check is what tells you one was missed.

The sixth run built and installed eOn, and then `eb-local` refused it:

```output
violation: avx512f x22931 in .../software/eOn/3.7.1-foss-2026.1/lib/libeonclib.so, first at 0x466e8a: vbroadcastsd zmm2,QWORD PTR [rip+0x6675dc]
violation: avx512f x2574 in .../software/eOn/3.7.1-foss-2026.1/lib/librgpot_pot.so, first at 0x98942: vbroadcastsd zmm0,QWORD PTR [rdi+0x50]
eb-local audit-isa: 97198 zmm instructions
eb-local audit-isa: 122561 instruction(s) beyond x86_64/amd/zen2 in 6 file(s)
eb-local: the ISA audit of .../software/eOn/3.7.1-foss-2026.1 for x86_64/amd/zen2 failed
```

After a `--cpu-target` build, `eb-local` disassembles what was installed and looks for instructions the target CPU does not have. A zen2 core has no AVX-512, and a program that reaches one of these instructions there dies with an illegal instruction. That is the failure the audit exists to catch: a build that picked up `-march=native` on a newer node, or a bundled library that ignored the compiler flags.

This is not that failure, and the way to tell is to ask which function each address lies in:

```bash
nm -C --defined-only -n lib/libeonclib.so | less    # the last symbol at or below 0x466e8a
```

```output
0000000000466e80 T eonc::pbc::N_AVX3::wrapMinimumImage(double*, unsigned long)
```

`N_AVX3` is one of the per-CPU copies that Highway's dynamic dispatch compiles of the same function; the library picks one after a CPU check when it starts. The other reported addresses lie in `rgpot::simd::exp_fixed_n.avx512f` (a GCC `target_clones` copy), `minimage::fixed::avx512::fixed_many`, `linkcell::pairs::avx512_scan` and the `simd512` kernels of a Rust matrix library, all chosen the same way. eOn carries AVX-512 code on purpose and runs it only where it exists.

The audit cannot know that from the instructions alone, so the recipe's owner says it, in a file with the reason:

```text
# examples/eon/dispatch-allow.txt
eOn avx512f,avx512dq,avx512bw,avx512vl,vpclmulqdq,fma4
```

and the variant layer names the file:

```yaml
# examples/eon/core.yaml
audit_allow: examples/eon/dispatch-allow.txt
```

The workflow passes it to `eb-local --audit-allow` (release 3.14.0 and later), which adds the entry to the list of packages `eb-local` already knows to dispatch at run time. The audit then prints these findings as `dispatch` and passes. It still fails on a feature the file does not list, and on the same instructions in any other package the build installs, which `--no-audit` would not. The file is part of the prefix identity, so adding it builds into a new prefix.

::: callout

### Downloads during a build

conda-forge's eOn build fetches Rust crates while it builds, and so does this recipe. A site that builds without network access lists the crates as sources instead, which is how EasyBuild's Cargo easyblocks work, at the cost of a recipe several hundred lines longer.

:::

::: spoiler

### By hand

Add `--tmp-logdir` to the `eb` command so the session log lands on shared storage, and copy the build directory out in the job script's error path before Slurm removes the node-local disk. EasyBuild keeps the session log but not the output of the command that failed; that is in the build directory, which is the part that disappears.

:::

## Step 6: check the build as a user would

The check rule asks `eb-local dev --json` for the environment the module sets when a user loads it, applies it, and runs `eonclient --features` in it. Two things must hold: the executable on `PATH` resolves inside the new prefix, not to some other `eonclient` already installed, and its output matches `expected_output` exactly. `eonclient --version` would be the obvious choice, but it prints the date eOn was compiled, so no fixed `expected_output` matches the next build. The feature list is fixed by the recipe, and it is what tells the core build from the metatomic one.

When the check passes, the rule writes what the command printed to `.work/<identity>/verified.txt`:

```bash
cat .work/<identity>/verified.txt
```

```output
Compile-time features:
  GPRD: disabled
  GP Surrogate: disabled
  CatLearn: disabled
  VASP: disabled
  Water: disabled
  AMS: disabled
  XTB: disabled
  LAMMPS: enabled
  ASE Potentials: disabled
  MPI: disabled
  Fortran: enabled
  CuH2: enabled
  ASE-ORCA: disabled
  ASE-NWChem: disabled
  Metatomic: disabled
  Serve Mode: enabled
  RGPOT direct in-process (NWChemPot/CPMDPot dlopen): enabled
  Embedded Python: disabled
  rgmin minimizers: disabled
  rgsaddle band and min-mode: disabled
  rgsaddle band exp metric and ODE12r: disabled
  rginstanton fixed-energy LI-NEB: enabled
  LI-NEB phase-resolved counts: enabled
  LI-NEB rate orbit output: enabled
  LI-NEB measured turning point: enabled
  LI-NEB image Hessians and rate counts: enabled
  LI-NEB GP-assisted search: disabled
```

Metatomic is disabled and the LI-NEB solver is enabled, as the core variant's recipe asks. `eonclient` colours this list even when it is not writing to a terminal, so the `expected_output` in `examples/eon/core.yaml` carries the colour escapes too.

A job that runs eOn on a node of another CPU type needs the stack for that CPU. `eessi-arch-guard` reloads EESSI for the node the job landed on when the inherited environment was loaded for a different one. `eb-local` consults it before every build, so a build job never compiles against the wrong stack. In your own job scripts, keep the exit status:

```bash
if guard=$(eessi-arch-guard --shell --strict); then
    eval "$guard"
else
    echo "eessi-arch-guard failed with status $?" >&2
    exit 1
fi
```

Never write `eval "$(eessi-arch-guard --shell --strict)"`: the command substitution discards the exit status, and the job runs on with the wrong stack.

::: spoiler

### By hand

```bash
module purge
module load EESSI/2026.06
export MODULEPATH=$PREFIX/modules/all:$MODULEPATH
module load eOn/3.7.1-foss-2026.1
command -v eonclient     # check it is under $PREFIX
eonclient --features
```

The step that is easy to forget is the `command -v` check. Without it, a broken install still passes when an older `eonclient` is on `PATH`.

:::

## Step 7: share it, with a record

A colleague on another cluster with the same EESSI version and CPU target can use this build without rebuilding it. `eb-local closure export` packs the new modules and their software trees into one archive and leaves out everything EESSI already provides. The workflow's `ledger` rule does the export, then appends a record of the archive to an append-only signed log, and writes an inclusion proof beside the archive:

```yaml
# config.local.yaml
ledger:
  log: /project/stack/ledger/2026.06.jsonl
  key: /project/stack/keys/ledger.pem
  public_key: /project/stack/keys/ledger.pub
  actor: your-team
```

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=01:00:00 \
    --wrap "pixi run submit ledger --configfile config.local.yaml examples/eon/core.yaml site-threads.yaml"
```

```output
appended record 0 id 7d34ae07829d6a50a626ce2149956fd3614fb9a95a8ae57ee59bc3964a9dda47; head size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71
tile log size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71 at /project/stack/ledger/2026.06.jsonl.tiles; 1 appended
checkpoint eb-stack-ledger/2026.06/2026 size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71 to /project/stack/ledger/2026.06.jsonl.tiles/checkpoint
wrote inclusion proof for record 0 id 7d34ae07829d6a50a626ce2149956fd3614fb9a95a8ae57ee59bc3964a9dda47 (head size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71) to .work/6347e37803ad279b4c82/closure.tar.zst.ledger-proof.json
OK: .work/6347e37803ad279b4c82/closure.tar.zst closure_id=91f135b27d95a5b5 modules=5 entries=848 expect=none sig=unsigned ledger=verified
```

The record is the ledger's first, so the tree has one leaf and its root is that record's hash. The last line is the rule checking its own work: it verifies the archive against the proof it just wrote before it reports success. `sig=unsigned` means the archive itself carries no signature; the ledger record and its proof are what a receiver checks.

The receiver checks the archive against the proof and the public key before importing it:

```bash
eb-local closure verify eon.tar.zst \
    --ledger-proof eon.tar.zst.ledger-proof.json --ledger-pubkey ledger.pub
eb-local closure import eon.tar.zst \
    --ledger-proof eon.tar.zst.ledger-proof.json --ledger-pubkey ledger.pub
```

::: spoiler

### By hand

```bash
tar -C "$PREFIX" -czf eon.tar.gz software/eOn software/quill software/CapnProto modules/all/eOn ...
sha256sum eon.tar.gz > eon.tar.gz.sha256
```

This copies the files and lists nothing that relates them. The receiver has to unpack into exactly the same path, because binaries, module files and Python bytecode embed it, and the checksum file says only that the archive arrived intact, not who made it or when. Episode 6 covers the relocation problem in detail.

:::

## Step 8: publish into a shared tree and replace it safely

So far the build lives in a prefix named by its inputs, which only the workflow knows about. Users load software from a project tree. The `publish` rule puts the verified build there:

```yaml
# config.local.yaml
publish:
  project: /project/team/eessi
```

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=04:00:00 \
    --wrap "pixi run submit publish --configfile config.local.yaml examples/eon/core.yaml site-threads.yaml"
```

The first time, the module is not in the project tree yet, and the rule copies the verified build there with `eb-local closure promote`. Nothing is rebuilt.

On a GPFS file system, use `eb-local` 3.9.0 or later. EasyBuild leaves each install directory read-only, and older releases stopped `promote` with `AccessDenied` while moving one into the project tree. They also forced every rewritten file to disk one at a time, which GPFS answers in about a second each.

The first attempt at this step stopped before copying anything:

```output
eb-local: closure: import: required external path .../build/eOn/3.7.1/foss-2026.1/easybuild_obj/subprojects/readcon-db (from eOn/3.7.1-foss-2026.1:lib/libeonclib.so) does not exist
```

Before it copies a build, `promote` reads the run path of every library and refuses one that names a directory outside the closure and outside EESSI. eOn's Meson build adds the build directory of its bundled `readcon-db` library to the installed run path as well as the build-time one. The installed library still loads, because `libreadcon_db.so` sits beside it and `$ORIGIN` finds it first, so neither the sanity check nor the smoke check noticed. But every installed library names a directory that was deleted with the build, and a copy on another system would search a path there that someone else may own. The fix is a third patch, `eOn-3.7.1_install-rpath.patch`, which keeps that directory in the build-time run path, where eOn's tests need it, and out of the installed one.

This is what a relocatable closure buys: a mistake that only shows when the build is moved is caught on the first move, before anyone else depends on it.

To see a library's run path yourself:

```bash
readelf -d $PREFIX/software/eOn/3.7.1-foss-2026.1/lib/libeonclib.so | grep -E 'RPATH|RUNPATH'
```

The rule keeps what `promote` reported in `.work/<identity>/published.json`:

```json
{
  "schema_version": 1,
  "kind": "closure-promote",
  "closure_id": "91f135b27d95a5b56a4f94867ad4c4fde97c97cba54d470828fa83b3629d84ef",
  "source_prefix": "/home/alice/eessi-workflow-installs/6347e37803ad279b4c82",
  "dest_prefix": "/project/team/eessi",
  "mode_used": "rewrite",
  "imported": ["CapnProto/1.4.0-GCCcore-15.2.0", "Highway/1.4.0-GCCcore-15.2.0", "inih/62-GCCcore-15.2.0", "quill/11.1.0-foss-2026.1", "eOn/3.7.1-foss-2026.1"],
  "skipped": [],
  "relocated_files": 73,
  "pycache_removed": 53,
  "dry_run": false
}
```

`"mode_used": "rewrite"` means the paths inside the build that named its prefix were rewritten to name the project tree. The closure id is the one the ledger step printed, there cut to its first 16 characters: what landed in the tree is what the ledger describes.

Later, the recipe changes: a patch, a newer dependency. The workflow builds and checks the new version in a new prefix as before. When it publishes, the module already exists in the project tree, and jobs may be running from it. Overwriting the directory in place would change files under those jobs. The rule instead runs `eb-staged-rebuild`, which builds into a stage beside the live directory, checks the stage, and exchanges the two directories in one `renameat2` call where the file system offers `RENAME_EXCHANGE`:

```output
eb-staged-rebuild: run 20261212-161823-866675 backend installpath generation /project/team/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/.eb-staged-rebuild/generations/20261212-161823-866675
   * [SUCCESS] eOn/3.7.1-foss-2026.1
eb-staged-rebuild: verify 20261212-161823-866675: pass (elf 0, references 0, modules 0, access 0); 11 ELF object(s); report /project/team/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/.eb-staged-rebuild/runs/20261212-161823-866675/verify.json
eb-staged-rebuild: swapped all/eOn/3.7.1-foss-2026.1.lua (rename-fallback)
eb-staged-rebuild: published module all/eOn/3.7.1-foss-2026.1.lua
eb-staged-rebuild: run 20261212-161823-866675 published 1 module(s)
```

The build ran in a hidden generation directory beside the live one. `verify` then checked the stage before anything users see changed: that every library in it finds what it needs, that nothing in it names the build directory, that the module file loads, and that publishing would not change who may use the installation. Only then were the directories swapped. `rename-fallback` says how: this run was on GPFS, which has no atomic exchange, as described below.

The first attempt at this replacement failed that last check, and nothing was swapped:

```output
eb-staged-rebuild: verify: access: eOn/3.7.1-foss-2026.1: the staged tree has mode 2555 and the live tree 2550; publishing would change what group and others may do
eb-staged-rebuild: verify failed; the live directory was not swapped. Fix the stage and resume 20261212-154208-666772, or resume it with --force to publish it anyway
```

The first publication had copied a build whose files only the owner and the group could read. The rebuild ran under the project install's default umask, 002, and produced a tree anyone on the system could read. Whether that matters depends on the site and the licence of what is installed; the point is that a replacement should not decide it by accident. From release 3.14.1, `eb-local closure publish` reads the mode of the published installation and gives the rebuild the `--umask` that reproduces it, 027 here, and says so. Where a site wants different access for a new build, an `--umask` among `eb_options`, or an `eb-staged-rebuild --prepare` program, states it on purpose.

The ledger gains a second record, and its tree a second leaf:

```output
appended record 1 id 84f9ca3822551d092132dc0cb99b4d72677a8b9ca89f81cbedc2704492e26ba9; head size 2 root 4495a0229d31c90c75228d15bf22dbc1dff7a1a819aafb8a8ae9f4f627ace814
OK: .work/0723bb5dc6448c633104/closure.tar.zst closure_id=230d51550d09b2f9 modules=5 entries=848 expect=none sig=unsigned ledger=verified
```

A job that started before the exchange keeps the files it has open, under the old directory's new hidden name. A job that starts after it loads the new build.

GPFS and NFS do not offer that exchange. There, `eb-staged-rebuild` renames the live directory aside, renames the stage into its place, and records each step in a journal. For the moment between the two renames, the path does not exist, and a job that starts in that moment fails to load the module. Check what the project tree's file system offers before you rely on it:

```bash
eb-staged-rebuild probe --path "$TREE/software"
```

Where nothing may ever see the path missing, `eb-staged-rebuild run --require-exchange` refuses to publish without the exchange. If the new build turns out to be wrong:

```bash
eb-staged-rebuild rollback --state-root "$TREE/.eb-staged-rebuild" --latest
```

::: spoiler

### By hand

```bash
export EESSI_PROJECT_INSTALL=/project/team/eessi
module load EESSI/2026.06 EESSI-extend/2026.06-easybuild
eb eOn-3.7.1-foss-2026.1.eb --robot=examples/eon/easyconfigs --rebuild
```

`--rebuild` removes the installed directory and builds into the same path. For the length of the build, which for eOn is tens of minutes, the module points at a directory that is empty or half written, and every job that loads it in that window fails. If the build fails, the old one is already gone.

:::

## Step 9: the same chain at site scale

Everything above is one package and its dependencies. A site keeps hundreds. `eb-pipeline` runs the same steps for a whole stack from one site file: it reads the build order `eb-stack` writes, builds each line through `eb-local` or `eb-staged-rebuild`, keeps failed logs with `eb-keep-logs`, and publishes closures with ledger proofs. Episodes 4 and 5 cover it. The package config, catalog and stack policy from this episode are its inputs unchanged: `eb-pipeline run --package-plan` takes the directory `eb-stack package plan` wrote.

## What you have now

| Step | Tool | Kept in the repository |
| --- | --- | --- |
| Port | `eb-stack package plan` | package config, stack policy, catalog, generated easyconfigs, lock |
| Order | `eb-stack stack order` | build order and input hashes |
| Build and check | workflow template, `eb-local` | site settings, variant files, prefix identity |
| Failure | `eb-keep-logs` | logs under `.work/` |
| Run | `eessi-arch-guard` | nothing: it runs in each job |
| Share | `eb-local closure`, `eb-stack ledger` | archive, signed log, proof |
| Publish | `eb-local closure promote`, `eb-staged-rebuild` | journal under the tree's state root |

Every line in the right-hand column is a file someone can read in a review. That is the difference from the manual route, which in each step produces the same software and leaves the reasons in somebody's shell history.

::: keypoints
- A foreign recipe is ported from facts it records; the decisions it cannot carry go in a package config that a person writes and keeps.
- `eb-stack` stops and names what is missing rather than choosing a version or a provider for you.
- A variant that changes dependencies is its own package config and its own small workflow file; its prefix never collides with the first build's.
- The workflow builds and checks as batch jobs, keeps failure logs, and writes nothing long-running on a login node.
- A closure with a ledger proof says who made an archive and when; a staged rebuild replaces a live installation without breaking running jobs.
:::
