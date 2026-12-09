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

The [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) repository is the workspace. It carries a Snakemake workflow, a Pixi lockfile for Snakemake itself, and a script that installs the stackhands tools at pinned versions.

```bash
git clone https://github.com/stackhands/easybuild-workflow-template.git eon-stack
cd eon-stack
pixi install --locked
bash scripts/batteries.sh
```

```output
installed eb-local
installed eessi-arch-guard
installed eb-keep-logs
installed eb-staged-rebuild
installed eb-stack
installed eb-pipeline
tools: /home/you/eon-stack/.tools/bin
```

`scripts/batteries.sh` checks the SHA-256 of every download against a value committed in the script. The workflow puts `.tools/bin` first on `PATH` inside each job, so a different `eb-local` in your login environment does not change what a run uses.

::: spoiler

### By hand

Download each release binary from its GitHub release page, compare it with the published `SHA256SUMS`, and place it on `PATH`:

```bash
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.8.0/eb-local-3.8.0-x86_64-linux-musl
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.8.0/SHA256SUMS
sha256sum --check --ignore-missing SHA256SUMS
install -m 755 eb-local-3.8.0-x86_64-linux-musl ~/.local/bin/eb-local
```

Repeat for the other five tools. The cost is not the typing. It is that the versions now live in your shell history, and the next person who repeats the build has to guess them.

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

`examples/eon/plan.sh` fetches the conda-forge recipes at pinned commits and the EasyBuild easyconfig tree at the release EESSI-extend uses, then runs the plan:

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

eOn asks for quill 11.1.x. EasyBuild has no quill recipe, and the conda-forge quill feedstock had moved on to 14.0.0. The tool names the requirement and where it looked, and does not pick a version. The fix is an input, not an edit to generated output: check out the quill feedstock at the commit that packaged 11.1.0 (`plan.sh` pins it). The second run succeeds:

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
modules: [EESSI/2026.06]
target: x86_64/amd/zen2
install_root: "~/eessi-workflow-installs"
slurm:
  partition: YOUR_PARTITION
  runtime: 240
  constraint: YOUR_LOCAL_DISK_FEATURE
```

`target` is the value of `EESSI_SOFTWARE_SUBDIR` on the compute nodes you build for. The package settings live in a second file, `examples/eon/core.yaml`, layered on top:

```yaml
recipe: examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb
robot_paths:
  - examples/eon/easyconfigs
sources: []
threads: 16
module: eOn/3.7.1-foss-2026.1
smoke_command: [eonclient, --version]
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
WORKFLOW_CONFIG="config.local.yaml examples/eon/core.yaml" \
    sbatch --partition=YOUR_SERVICE_PARTITION --time=05:00:00 coordinator.sbatch
```

Nothing long-lived runs on the login node, and nothing compiles there. Put the checkout on project or scratch storage, not in a home directory with a file-count quota: the workflow state, the Pixi environment and the install prefix all live under it.

::: callout

### Running without a scheduler

On a workstation or a single build host with EESSI mounted, set `workstation: true` in `config.local.yaml` and run the same workflow directly:

```bash
pixi run snakemake --profile profiles/slurm \
    --configfile config.local.yaml examples/eon/core.yaml
```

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

With the catalog and the companion directory passed to the plan (`examples/eon/plan.sh metatomic` does both), it succeeds and writes four more easyconfigs:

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
WORKFLOW_CONFIG="config.local.yaml examples/eon/metatomic.yaml" \
    sbatch --partition=YOUR_SERVICE_PARTITION --time=05:00:00 coordinator.sbatch
```

The workflow hashes the recipe, every dependency recipe under `robot_paths`, the target and the tool version into the name of the install prefix. The two variants therefore land in two prefixes and never overwrite each other. Editing one line of one dependency recipe gives a third.

::: spoiler

### By hand

Copy `eOn-3.7.1-foss-2026.1.eb` to a second file, add `versionsuffix = '-metatomic'`, change the two Meson options, and add four dependencies. Then write the four dependency easyconfigs: find each release tarball and its checksum, work out that metatensor needs Rust at build time, decide how to provide libtorch, and order the three libraries correctly.

The copy is the lasting cost. From this point two eOn easyconfigs share fifty lines of sources and checksums by duplication, and the next version bump has to be applied to both without a tool that knows they are related.

:::

