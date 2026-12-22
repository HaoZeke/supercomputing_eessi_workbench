---
title: "From scratch: adding eOn and a variant to an EESSI stack"
teaching: 45
exercises: 30
---

::: questions
- What does it take to add a package that EESSI and EasyBuild do not provide, starting from the recipe another ecosystem already maintains?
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

The earlier episodes introduced one tool at a time.
This one follows a single package through all of them.
The package is [eOn](https://eondocs.org/) 3.7.1, a code for long-timescale atomistic simulation.
It is a fair test: a Meson build with a C++ client and a Python server, seven source archives, a Rust-built subproject, and two dependencies, `quill` and `CapnProto`, that EasyBuild 5.4.2 has no recipe for at the `foss/2026.1` toolchain (the metatomic variant of Step 4 adds three more).
Nothing in the walkthrough is specific to one cluster.
It needs EESSI 2026.06, a Slurm allocation with a node-local disk, and network access for source downloads.

Each step shows the stackhands command first.
A collapsed block under it shows the same step done by hand, so you can check what the tool replaces and decide whether you want it.

## What you need

- A login on a Slurm cluster with EESSI 2026.06 mounted, nodes with a node-local disk, and network access from the node that builds.
  On a machine without Slurm the callout in Step 3 applies.
- `git` and [Pixi](https://pixi.sh/) on the login node.
- A directory on project or scratch storage for the checkout, with room for the install prefix.
- The partition names and the local-disk feature of your site, for `YOUR_PARTITION`, `YOUR_SERVICE_PARTITION` and `YOUR_LOCAL_DISK_FEATURE`.
- The stackhands tools.
  Step 0 installs the releases pinned in `tools.yaml` into the checkout (`eb-local` 3.17.2, `eb-stack` 0.17.1, `eb-staged-rebuild` 3.6.1, `eb-keep-logs` 0.7.1, and `eessi-arch-guard` 0.7.1; the recorded output in that step is from an earlier run).
- For Step 7, an Ed25519 key pair for the [ledger](../learners/reference.md#glossary); the two `openssl` lines in [the rebuild episode](05-safe-rebuilds-logs-and-provenance.md) make one.
  For Step 8, an existing setgid (`chmod g+s`) project directory your group can write.
- No result of an earlier episode.
  Every input file is in the repository that Step 0 clones, and this episode shows each one it names.

The example lives in one directory of that repository:

```text
examples/eon/
|-- companions/
|   `-- p/
|       `-- PyTorch/
|           `-- PyTorch-2.9.1-foss-2026.1-whl.eb
|-- core.yaml
|-- easyconfigs/
|   |-- c/
|   |   `-- CapnProto/
|   |       `-- CapnProto-1.4.0-GCCcore-15.2.0.eb
|   |-- e/
|   |   `-- eOn/
|   |       |-- eOn-3.7.1-foss-2026.1-metatomic.eb
|   |       |-- eOn-3.7.1-foss-2026.1.eb
|   |       |-- eOn-3.7.1_color-on-tty.patch
|   |       |-- eOn-3.7.1_expand-subprojects.patch
|   |       |-- eOn-3.7.1_install-rpath.patch
|   |       `-- eOn-3.7.1_tarball-version-test.patch
|   |-- m/
|   |   |-- metatensor-torch/
|   |   |   `-- metatensor-torch-0.10.9-foss-2026.1.eb
|   |   |-- metatensor/
|   |   |   `-- metatensor-0.2.7-foss-2026.1.eb
|   |   `-- metatomic-torch/
|   |       `-- metatomic-torch-0.1.20-foss-2026.1.eb
|   `-- q/
|       `-- quill/
|           |-- fix.patch
|           `-- quill-11.1.0-foss-2026.1.eb
|-- metatomic.yaml
|-- packages/
|   |-- common.toml
|   |-- eon-core.toml
|   |-- eon-metatomic.toml
|   |-- metatensor.toml
|   |-- patches/
|   |   |-- eOn-3.7.1_color-on-tty.patch
|   |   |-- eOn-3.7.1_expand-subprojects.patch
|   |   |-- eOn-3.7.1_install-rpath.patch
|   |   `-- eOn-3.7.1_tarball-version-test.patch
|   |-- quill.toml
|   `-- torch-library.toml
|-- plan.yaml
|-- plans/
|   |-- core/
|   |   |-- build-order.json
|   |   |-- closure.sbom.cdx.json
|   |   `-- default.lock.json
|   `-- metatomic/
|       |-- build-order.json
|       |-- closure.sbom.cdx.json
|       `-- default.lock.json
`-- stacks/
    `-- foss-2026.1.toml
```

`packages/`, `stacks/` and `plan.yaml` are written by a person.
`easyconfigs/` and `plans/` are written by `eb-stack` and committed, so you can read the results before you run anything.
`companions/` has one recipe that a person finished by hand.
`core.yaml` and `metatomic.yaml` are the workflow settings of the two builds.

## Step 0: a workspace with the tools in it

The [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) repository is the workspace.
It carries a Snakemake workflow, a Pixi lockfile for Snakemake itself, and a rule that installs the stackhands tools at pinned versions.

```bash
git clone https://github.com/stackhands/easybuild-workflow-template.git eon-stack
cd eon-stack
pixi install --locked
pixi run tools
```

`pixi run tools` is the task `tools = "snakemake --snakefile tools.smk --cores 1"` in the template's `pixi.toml`.
The rule `tools` in `tools.smk` downloads each release file that `tools.yaml` pins for this machine's architecture, compares its SHA-256 with the pinned value, and copies the programs into `.tools/bin`.
It needs the network, so run it on a login node.

```output
eb-keep-logs 0.5.0 (x86_64-linux-musl, safe, zig 0.17.1, f11024d)
eb-local 3.14.2 (x86_64-linux-musl, safe, zig 0.17.1, 71db63e)
eb-stack 0.14.1
eb-staged-rebuild 3.3.1 (x86_64-linux-musl, safe, zig 0.17.1, be29f71)
eessi-arch-guard 0.5.1 (x86_64-linux-musl, safe, zig 0.17.1, 003e460)
tools: /home/you/eon-stack/.tools/bin
```

`tools.yaml`, which [Setup](../learners/setup.md) shows in full, pins five tools: `eb-local` 3.17.2, `eessi-arch-guard` 0.7.1, `eb-keep-logs` 0.7.1, `eb-staged-rebuild` 3.6.1 and `eb-stack` 0.17.1 (the output above was recorded against an earlier `tools.yaml` pin).
`eb-pipeline` is not in that file, and no rule of the workflow runs it.
Step 9 is the one step that names it; to try it there, install its release file by hand as Setup describes.
The workflow puts `.tools/bin` first on `PATH` inside each job, so a different `eb-local` in your login environment does not change what a run uses.

::: spoiler

### By hand

Download each release binary from its GitHub release page, compare it with the published `SHA256SUMS`, and place it on `PATH`:

```bash
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.17.2/eb-local-3.17.2-x86_64-linux-musl
curl -sSfLO https://github.com/stackhands/eb-local/releases/download/v3.17.2/SHA256SUMS
sha256sum --check --ignore-missing SHA256SUMS
mkdir -p ~/.local/bin
install -m 755 eb-local-3.17.2-x86_64-linux-musl ~/.local/bin/eb-local
```

Repeat for the other tools; [Setup](../learners/setup.md) lists each file name and release.
The typing costs little.
The versions now live in your shell history, and the next person who repeats the build has to guess them.

:::

## Step 1: port the recipe

conda-forge already maintains an eOn recipe.
It records the sources with their checksums, the build options, and the dependencies.
EasyBuild needs the same facts in a different shape.
`eb-stack package plan` reads the conda-forge `recipe.yaml` and writes easyconfigs from facts it can point to and from nothing else.
Everything it cannot derive comes from a [package config](../learners/reference.md#glossary), a file that you write and keep.

The example directory `examples/eon/` contains the three inputs:

| File | Contents |
|---|---|
| `packages/common.toml` | Names that differ between ecosystems: `eigen` is `Eigen`, `libinih` is `inih`, `numpy` comes from `SciPy-bundle`. |
| `packages/eon-core.toml` | Decisions about this package: the [easyblock](../learners/reference.md#glossary), the Meson options, which dependencies to leave out, the [sanity checks](../learners/reference.md#glossary). |
| `stacks/foss-2026.1.toml` | The [stack file](../learners/reference.md#glossary). Decisions about the stack: when two versions of a dependency exist, which one this [toolchain](../learners/reference.md#glossary) [generation](../learners/reference.md#glossary) uses. |

`packages/common.toml` is shared by every package of the example.
The table of names is the part to read:

```toml
[dependencies.aliases]
python = "Python"
pip = { provider = "Python", constraint = "drop" }
setuptools = { provider = "Python", constraint = "drop" }
"py-pip" = { provider = "Python", constraint = "drop" }
"py-wheel" = { provider = "Python", constraint = "drop" }
"py-setuptools" = { provider = "Python", constraint = "drop" }
"py-build" = "build"
cmake = "CMake"
ninja = "Ninja"
meson = "Meson"
"pkg-config" = "pkgconf"
boost = "Boost"
hdf5 = "HDF5"
eigen = "Eigen"
highway = "Highway"
libinih = "inih"
gmake = "make"
capnproto = "CapnProto"
"py-pyyaml" = "PyYAML"
pyyaml = "PyYAML"
"py-numpy" = { provider = "SciPy-bundle", constraint = "drop" }
numpy = { provider = "SciPy-bundle", constraint = "drop" }
"py-scipy" = { provider = "SciPy-bundle", constraint = "drop" }
```

Source: [`examples/eon/packages/common.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/common.toml) in `easybuild-workflow-template`, lines 22-45.

Each line maps a conda-forge name, on the left, to the EasyBuild name that provides it.
`eigen = "Eigen"` and `libinih = "inih"` are renames.
`numpy = { provider = "SciPy-bundle", constraint = "drop" }` says that the `SciPy-bundle` module provides NumPy and that conda-forge's version range for NumPy does not carry over.

::: spoiler

### examples/eon/packages/common.toml

```toml
# Copied from eb-stack v0.11.0 examples/packages/common.toml.
schema_version = 1

# EasyBuild targets are Linux systems. This context resolves foreign platform
# selectors during manifest materialization; package layers can refine it.
[[profiles]]
name = "default"
platform = "linux"

# Cross-ecosystem names that cannot be derived by case and punctuation
# normalization. Sites can layer another package config after this file.
[dependencies]
exclude_from_solve = [
  "_openmp_mutex",
  "cargo-bundle-licenses",
  "libgcc-ng",
  "libstdcxx-ng",
  "sccache",
  "sysroot_linux-64",
]

[dependencies.aliases]
python = "Python"
pip = { provider = "Python", constraint = "drop" }
setuptools = { provider = "Python", constraint = "drop" }
"py-pip" = { provider = "Python", constraint = "drop" }
"py-wheel" = { provider = "Python", constraint = "drop" }
"py-setuptools" = { provider = "Python", constraint = "drop" }
"py-build" = "build"
cmake = "CMake"
ninja = "Ninja"
meson = "Meson"
"pkg-config" = "pkgconf"
boost = "Boost"
hdf5 = "HDF5"
eigen = "Eigen"
highway = "Highway"
libinih = "inih"
gmake = "make"
capnproto = "CapnProto"
"py-pyyaml" = "PyYAML"
pyyaml = "PyYAML"
"py-numpy" = { provider = "SciPy-bundle", constraint = "drop" }
numpy = { provider = "SciPy-bundle", constraint = "drop" }
"py-scipy" = { provider = "SciPy-bundle", constraint = "drop" }
"py-matplotlib" = "matplotlib"
libtorch = "PyTorch"
pytorch = "PyTorch"
libmetatensor = "metatensor"
"libmetatensor-torch" = "metatensor-torch"
"libmetatomic-torch" = "metatomic-torch"
"py-mpi4py" = "mpi4py"
"voro-plus-plus" = "Voro++"
voro = "Voro++"
libnetcdf = "netCDF"
libpnetcdf = "PnetCDF"
libcurl = "cURL"

[dependencies.virtuals]
mpi = "mpi"
libblas = "blas"
libcblas = "blas"
liblapack = "lapack"
liblapacke = "lapack"
```

Source: [`examples/eon/packages/common.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/common.toml) in `easybuild-workflow-template`.

:::

`stacks/foss-2026.1.toml` is sixteen lines:

```toml
schema_version = 1
name = "eon-foss-2026.1"

[toolchain]
name = "foss"
version = "2026.1"

# EESSI 2026.06 ships Eigen 3.4.1 and 5.0.0; the conda-forge recipe asks
# for 3.4.x, so prefer the 3.4 line.
[[pins]]
name = "Eigen"
version_requirement = "==3.4.1"
toolchain = { name = "GCCcore", version = "15.2.0" }
versionsuffix = ""
mode = "preferred"
source = "conda-forge eigen >=3.4,<3.5"
```

Source: [`examples/eon/stacks/foss-2026.1.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/stacks/foss-2026.1.toml) in `easybuild-workflow-template`.

`[toolchain]` names the toolchain every recipe is written for.
The one `[[pins]]` entry chooses Eigen 3.4.1 where two versions exist; `mode = "preferred"` lets the solver fall back to the other if 3.4.1 cannot be combined with the rest, and `source` records why the pin is there.

`packages/eon-core.toml` has 133 lines.
Three parts of it carry the decisions.
The build:

```toml
[build]
easyblock = "MesonNinja"
build_systems = ["Meson", "Ninja"]
moduleclass = "chem"
# conda-forge unpacks the main tarball without its top directory and places
# each subproject relative to that; EasyBuild keeps eOn-3.7.1/.
source_root = "%(name)s-%(version)s"
```

Source: [`examples/eon/packages/eon-core.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-core.toml) in `easybuild-workflow-template`, lines 11-17.

`easyblock` names the EasyBuild easyblock that runs Meson and Ninja.
`source_root` is the directory the sources unpack into, which differs between conda-forge and EasyBuild as the comment says.

The dependencies:

```toml
[dependencies]
# The conda-forge recipe always builds the metatomic and xtb backends; this
# product leaves them out. eon-metatomic.toml is the variant that keeps them.
exclude_from_solve = [
  "libtorch",
  "libmetatensor",
  "libmetatensor-torch",
  "libmetatomic-torch",
  "xtb",
  "patch",
]

# conda-forge lets Meson download these wraps; with --wrap-mode=nodownload
# EasyBuild has to provide them.
[[dependencies.requirements]]
name = "Highway"

[[dependencies.requirements]]
name = "inih"

[[dependencies.requirements]]
name = "nlohmann_json"

[[dependencies.requirements]]
name = "Rust"
roles = ["build"]

[[dependencies.requirements]]
name = "cargo-c"
roles = ["build"]
```

Source: [`examples/eon/packages/eon-core.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-core.toml) in `easybuild-workflow-template`, lines 45-74.

`exclude_from_solve` lists six conda-forge requirements this build leaves out.
Each `[[dependencies.requirements]]` entry adds one that the conda-forge recipe does not list: three libraries that Meson would otherwise download, and two build tools for the Rust subproject.

The options:

```toml
[[profiles]]
name = "default"
default = true
config_options = [
  "--wrap-mode=nodownload",
  "-Dpython.install_env=prefix",
  "-Dbuildtype=release",
  "-Dwith_tests=true",
  "-Dwith_serve=true",
  "-Dwith_rginstanton=true",
  "-Dwith_metatomic=false",
  "-Dwith_xtb=false",
]
```

Source: [`examples/eon/packages/eon-core.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-core.toml) in `easybuild-workflow-template`, lines 76-88.

`config_options` are the arguments Meson gets.
`--wrap-mode=nodownload` forbids downloads during configure, and the two `false` lines switch off the backends whose dependencies were excluded above.

::: spoiler

### examples/eon/packages/eon-core.toml

```toml
# eOn without the PyTorch/metatomic stack: rgpot, serve mode and the
# fixed-energy LI-NEB solver, built from the conda-forge eon recipe.
schema_version = 1

[package]
name = "eOn"
homepage = "https://eondocs.org/"
description = "eOn models the evolution of atomic-scale systems over long time scales."
license = "BSD-3-Clause"

[build]
easyblock = "MesonNinja"
build_systems = ["Meson", "Ninja"]
moduleclass = "chem"
# conda-forge unpacks the main tarball without its top directory and places
# each subproject relative to that; EasyBuild keeps eOn-3.7.1/.
source_root = "%(name)s-%(version)s"

[build.easyconfig_parameters]
# meson test --suite eon, the suite the eOn CI runs
runtest = "meson"
# One OpenMP/BLAS thread per test: the suite runs %(parallel)s tests at
# once, and with a thread per core each test_process_search_threading
# saw 16 threads where it expects 1, test_jobs took another reduction
# order (1662 force calls, not 1640) and test_client_timing timed out.
# Cargo links libreadcon_db.so with rustc's default cc, which is not
# EasyBuild's RPATH wrapper, and the sanity check finds no RPATH in it.
# The Cargo easyblock passes -C linker=gcc for the same reason.
prebuildopts = 'RUSTFLAGS="-C linker=gcc" '
pretestopts = "OMP_NUM_THREADS=1 "
# The build suite holds test_build_version, which runs git rev-parse
# HEAD and cannot pass in a release tarball.
testopts = "test -C %(builddir)s/easybuild_obj --suite eon --no-suite build --num-processes %(parallel)s"
sanity_check_commands = [
  "eonclient --help",
  "eonclient --version",
  "python -s -c 'import eon'",
]
modextrapaths = { PYTHONPATH = "lib/python%(pyshortver)s/site-packages" }

[build.easyconfig_parameters.sanity_check_paths]
files = ["bin/eonclient", "lib/python%(pyshortver)s/site-packages/eon/__init__.py"]
dirs = ["bin", "lib"]

[dependencies]
# The conda-forge recipe always builds the metatomic and xtb backends; this
# product leaves them out. eon-metatomic.toml is the variant that keeps them.
exclude_from_solve = [
  "libtorch",
  "libmetatensor",
  "libmetatensor-torch",
  "libmetatomic-torch",
  "xtb",
  "patch",
]

# conda-forge lets Meson download these wraps; with --wrap-mode=nodownload
# EasyBuild has to provide them.
[[dependencies.requirements]]
name = "Highway"

[[dependencies.requirements]]
name = "inih"

[[dependencies.requirements]]
name = "nlohmann_json"

[[dependencies.requirements]]
name = "Rust"
roles = ["build"]

[[dependencies.requirements]]
name = "cargo-c"
roles = ["build"]

[[profiles]]
name = "default"
default = true
config_options = [
  "--wrap-mode=nodownload",
  "-Dpython.install_env=prefix",
  "-Dbuildtype=release",
  "-Dwith_tests=true",
  "-Dwith_serve=true",
  "-Dwith_rginstanton=true",
  "-Dwith_metatomic=false",
  "-Dwith_xtb=false",
]
verification_commands = [
  { program = "bash", args = ["-lc", "module load {module} && eonclient --version"] },
]

[profiles.features]
metatomic = false
xtb = false
serve = true

[profiles.toolchain_options]
pic = true

# The conda-forge build script runs prepare_expanded_sources.py before Meson:
# a subproject unpacked into its directory gets neither its wrap's diff_files
# nor its patch_directory. This patch is the result of those steps on the
# 3.7.1 sources. It replaces the one feedstock patch, which only changes the
# MSVC build of rgpot.
[[build.patches]]
filename = "eOn-3.7.1_expand-subprojects.patch"
sha256 = "889528ae22f000a3293b9114c9f1d40e562a416dd5d4b1df6f13b107fa0fe7aa"
source = "patches/eOn-3.7.1_expand-subprojects.patch"

# A release tarball has no Git metadata, so the version id carries
# "unknown" for the revision; test_relax_engine asks for 40 hex digits.
[[build.patches]]
filename = "eOn-3.7.1_tarball-version-test.patch"
sha256 = "ae4bc24d83cf1a92ef433df6ec68f2fb942d8cce467629c3bd6c84b38f6f05fa"
source = "patches/eOn-3.7.1_tarball-version-test.patch"

# eOn adds the build directory of the bundled readcon-db to install_rpath
# as well as build_rpath, so the installed libraries name a directory
# that is gone after the build, and eb-local closure promote refuses
# them. libreadcon_db is installed beside them, where $ORIGIN finds it.
[[build.patches]]
filename = "eOn-3.7.1_install-rpath.patch"
sha256 = "2f34a7cf6d8b0b47483d81c77aed7e98ae8686b12461eaa856732f194ba4db55"
source = "patches/eOn-3.7.1_install-rpath.patch"

# eonclient wrote colour escapes even into pipes and files; the fix is
# on TheochemUI/eOn develop (8c6883c9b) and is carried here until the
# next release.
[[build.patches]]
filename = "eOn-3.7.1_color-on-tty.patch"
sha256 = "d51d6a2e1054a356ed2c31796d92fcdc10e88d1ccd1b2556c4427e6ca93f0212"
source = "patches/eOn-3.7.1_color-on-tty.patch"
```

Source: [`examples/eon/packages/eon-core.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-core.toml) in `easybuild-workflow-template`.

:::

Every line shown is a decision a person made and can defend.
None of it is a source URL, a source checksum or a version number: those come from the conda-forge recipe.
The four `sha256` values at the end of the full file belong to patches that this example adds itself; Step 5 says where each came from.

The rule `eon_plan` in `maintain.smk` fetches the conda-forge recipes at pinned commits and the EasyBuild [easyconfig](../learners/reference.md#glossary) tree at the release EESSI-extend uses, then runs the plan.
`pixi run maintain eon_plan --config variant=core` starts it.
The task `maintain` is `snakemake --snakefile maintain.smk --cores 1`, and the words after the task name go to Snakemake: the rule to run and its `variant` setting.
The pins are in `examples/eon/plan.yaml`:

```yaml
# The conda-forge recipes eb-stack turns into examples/eon/easyconfigs, at
# pinned commits, and the EasyBuild release that supplies the rest.
toolchain: foss/2026.1
easybuild:
  url: https://github.com/easybuilders/easybuild-easyconfigs
  ref: easybuild-easyconfigs-v5.4.2
feedstocks:
  eon-feedstock: {url: https://github.com/conda-forge/eon-feedstock, commit: 9ed0d474838116b26d5eb123c530e3f5b734ca77}
  capnproto-feedstock: {url: https://github.com/conda-forge/capnproto-feedstock, commit: 4f2960ba5a4bd3db6ac651a5057e3c11c22cb3ca}
  # quill 11.1.0: the eOn recipe asks for quill >=11.1.0,<12
  quill-feedstock: {url: https://github.com/conda-forge/quill-feedstock, commit: 878fb2870ab694115d83328edd2ce919044f4092}
  libmetatensor-feedstock: {url: https://github.com/conda-forge/libmetatensor-feedstock, commit: 79b73daf59aef8fa2bb0bec1b39b1f4ea14fe4dd}
  libmetatensor-torch-feedstock: {url: https://github.com/conda-forge/libmetatensor-torch-feedstock, commit: 4939847b2f20bedbadf992e568fb109af755e68d}
  libmetatomic-torch-feedstock: {url: https://github.com/conda-forge/libmetatomic-torch-feedstock, commit: 835d24f731335086ab603f3b6b79df62c410ac42}
# conda-forge names these feedstocks lib<name>; the catalog says which recipe
# provides each EasyBuild name and which package decisions apply to it.
catalog:
  - {name: quill, feedstock: quill-feedstock, recipe: meta.yaml, layer: quill}
  - {name: metatensor, feedstock: libmetatensor-feedstock, recipe: meta.yaml, layer: metatensor}
  - {name: metatensor-torch, feedstock: libmetatensor-torch-feedstock, recipe: meta.yaml, layer: torch-library}
  - {name: metatomic-torch, feedstock: libmetatomic-torch-feedstock, recipe: meta.yaml, layer: torch-library}
```

Source: [`examples/eon/plan.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/plan.yaml) in `easybuild-workflow-template`.

`feedstocks` gives each conda-forge recipe repository with the commit to use, and `easybuild` the release of EasyBuild's easyconfigs.
The rule clones both into `~/.cache/eon-plan` (or `EON_PLAN_CACHE`).
The command it runs for the core variant, with the paths written relative to that directory and without the catalog and companion-directory options that Step 4 uses:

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

eOn asks for quill 11.1.x.
EasyBuild has no quill recipe, and the conda-forge quill feedstock had moved on to 14.0.0.
The tool names the requirement and where it looked, and does not pick a version.
Fix the input and leave the generated output alone: check out the quill feedstock at the commit that packaged 11.1.0 (the `quill-feedstock` line of `plan.yaml` pins it).
The second run succeeds:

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

One command wrote three easyconfigs. eOn and quill were ported from conda-forge.
CapnProto was retargeted from an older EasyBuild recipe to `GCCcore-15.2.0`; that recipe was the closer source.

The `eon_plan` rule copies the generated easyconfigs to `examples/eon/easyconfigs/`, and the build order and the lock to `examples/eon/plans/core/`, and the repository commits them.
The files shown from here on are those committed copies.
They are the recipes after the fixes of Step 5, so they carry four patches and test settings that the first run did not have.

The eOn easyconfig carries all seven sources with the checksums conda-forge recorded.
Its head, with the first two sources:

```python
easyblock = 'MesonNinja'

name = 'eOn'
version = '3.7.1'

homepage = 'https://eondocs.org/'
description = "eOn models the evolution of atomic-scale systems over long time scales."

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
```

Source: [`examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb) in `easybuild-workflow-template`, lines 1-19.

Its dependencies:

```python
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

Source: [`examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb) in `easybuild-workflow-template`, lines 96-114.

::: spoiler

### examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb

```python
easyblock = 'MesonNinja'

name = 'eOn'
version = '3.7.1'

homepage = 'https://eondocs.org/'
description = "eOn models the evolution of atomic-scale systems over long time scales."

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
    {
        'source_urls': ['https://github.com/lode-org/readcon-core/archive/refs/tags/'],
        'filename': 'v0.20.0.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/readcon-core && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/readcon-core --strip-components=1',
    },
    {
        'source_urls': ['https://github.com/lode-org/minimage/archive/refs/tags/'],
        'filename': 'v0.1.4.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/minimage && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/minimage --strip-components=1',
    },
    {
        'source_urls': ['https://github.com/d-SEAMS/linkcell/archive/'],
        'filename': '2e26b83c0c9bbc07d09eb056011dd8e2cec6f4a5.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/linkcell && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/linkcell --strip-components=1',
    },
    {
        'source_urls': ['https://github.com/lode-org/readcon-db/archive/refs/tags/'],
        'filename': 'v0.1.6.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/readcon-db && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/readcon-db --strip-components=1',
    },
    {
        'source_urls': ['https://github.com/lode-org/rginstanton/archive/refs/tags/'],
        'filename': 'v0.1.0.tar.gz',
        'extract_cmd': 'mkdir -p %(builddir)s/%(name)s-%(version)s/subprojects/rginstanton && ' +
            'tar -xf %s -C %(builddir)s/%(name)s-%(version)s/subprojects/rginstanton --strip-components=1',
    },
]
checksums = [
    '69dc95c91631fb933c03cb1ff932d665ebb6a184592cc07770e18bbc0efd54b0',
    '12bf508c774cd4ac6a0560b3c07e22398602eb958bd973004ea6d5425356b580',
    '6380f41ad4835f6c4ae76c791236804e8d71195ddbfe768d657bb4bdd126df1c',
    '8cee6dc9c6a1fc0c37abed305623b82c32a9404a544446f18b00ff8b5efa8b9d',
    '571208a328bff920ff3f1f297357d0843f1aac9461bb58e238ddaa895dacdfba',
    '51e5eb59bfa31c80838bf2876afeef3e0151c9c178cb9c2dbed45e6f8c798697',
    '86870d0a8b28ec7fd3ec1228a1eb551cc5a9e744a6cec6d4d499ffa7701e1787',
    '889528ae22f000a3293b9114c9f1d40e562a416dd5d4b1df6f13b107fa0fe7aa',
    'ae4bc24d83cf1a92ef433df6ec68f2fb942d8cce467629c3bd6c84b38f6f05fa',
    '2f34a7cf6d8b0b47483d81c77aed7e98ae8686b12461eaa856732f194ba4db55',
    'd51d6a2e1054a356ed2c31796d92fcdc10e88d1ccd1b2556c4427e6ca93f0212',
]

patches = [
    'eOn-3.7.1_expand-subprojects.patch',
    'eOn-3.7.1_tarball-version-test.patch',
    'eOn-3.7.1_install-rpath.patch',
    'eOn-3.7.1_color-on-tty.patch',
]
configopts = '--wrap-mode=nodownload -Dpython.install_env=prefix -Dbuildtype=release -Dwith_tests=true '
configopts += '-Dwith_serve=true -Dwith_rginstanton=true -Dwith_metatomic=false -Dwith_xtb=false'
modextrapaths = {
    'PYTHONPATH': 'lib/python%(pyshortver)s/site-packages',
}
prebuildopts = 'RUSTFLAGS="-C linker=gcc" '
pretestopts = 'OMP_NUM_THREADS=1 '
runtest = 'meson'
sanity_check_commands = [
    'eonclient --help',
    'eonclient --version',
    'python -s -c \'import eon\'',
]
sanity_check_paths = {
    'dirs': [
        'bin',
        'lib',
    ],
    'files': [
        'bin/eonclient',
        'lib/python%(pyshortver)s/site-packages/eon/__init__.py',
    ],
}
testopts = 'test -C %(builddir)s/easybuild_obj --suite eon --no-suite build --num-processes %(parallel)s'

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

moduleclass = 'chem'
```

Source: [`examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb) in `easybuild-workflow-template`.

:::

The quill easyconfig is short enough to show in one piece:

```python
easyblock = 'CMakeNinja'

name = 'quill'
version = '11.1.0'

homepage = 'https://github.com/odygrd/quill'
description = """Quill is a high-performance, cross-platform asynchronous logging library 
designed for C++17 and onwards"""

toolchain = {'name': 'foss', 'version': '2026.1'}

github_account = 'odygrd'
source_urls = [GITHUB_SOURCE]
sources = [
    {
        'download_filename': 'v%(version)s.tar.gz',
        'filename': SOURCELOWER_TAR_GZ,
    },
]
checksums = [
    'a4c41068ec51979e1c6d95ae9ab6efc09e654b9815dcb7a1b58b7a430a5cbd13',
    '0890d24573ade5cd0b1e86ee186022253e4596c16c588daf8bd68dc253544c72',
]

patches = ['fix.patch']
sanity_check_paths = {
    'dirs': [
        'include/quill',
    ],
    'files': [
        'include/quill/Frontend.h',
        'include/quill/Backend.h',
    ],
}

builddependencies = [('CMake', '4.2.1'), ('make', '4.4.1')]

moduleclass = 'lib'
```

Source: [`examples/eon/easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb) in `easybuild-workflow-template`.

The dependency versions are not typed anywhere in the package config.
The plan resolved each name against the recipes that exist for `foss/2026.1` and recorded the result in `locks/default.lock.json`.
The committed copy starts like this, one object per dependency with the recipe it resolved to and whether it is needed at build time alone:

```json
{
  "schema_version": 1,
  "package": "eOn",
  "version": "3.7.1",
  "profile": "default",
  "toolchain": {
    "name": "foss",
    "version": "2026.1"
  },
  "versionsuffix": "",
  "dependencies": [
    {
      "name": "CMake",
      "version": "4.2.1",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/c/CMake/CMake-4.2.1-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "CapnProto",
      "version": "1.4.0",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "CapnProto-1.4.0-GCCcore-15.2.0.eb",
      "build": false
```

Source: [`examples/eon/plans/core/default.lock.json`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/plans/core/default.lock.json) in `easybuild-workflow-template`, lines 1-30.

::: spoiler

### examples/eon/plans/core/default.lock.json

```json
{
  "schema_version": 1,
  "package": "eOn",
  "version": "3.7.1",
  "profile": "default",
  "toolchain": {
    "name": "foss",
    "version": "2026.1"
  },
  "versionsuffix": "",
  "dependencies": [
    {
      "name": "CMake",
      "version": "4.2.1",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/c/CMake/CMake-4.2.1-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "CapnProto",
      "version": "1.4.0",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "CapnProto-1.4.0-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "Eigen",
      "version": "3.4.1",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/e/Eigen/Eigen-3.4.1-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "Highway",
      "version": "1.4.0",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/h/Highway/Highway-1.4.0-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "Meson",
      "version": "1.10.2",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/m/Meson/Meson-1.10.2-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "Ninja",
      "version": "1.13.2",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/n/Ninja/Ninja-1.13.2-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "PyYAML",
      "version": "6.0.3",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/p/PyYAML/PyYAML-6.0.3-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "Python",
      "version": "3.14.2",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/p/Python/Python-3.14.2-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "Rust",
      "version": "1.94.1",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/r/Rust/Rust-1.94.1-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "SciPy-bundle",
      "version": "2026.05",
      "toolchain": {
        "name": "gfbf",
        "version": "2026.1"
      },
      "easyconfig_path": "easybuild/easyconfigs/s/SciPy-bundle/SciPy-bundle-2026.05-gfbf-2026.1.eb",
      "build": false
    },
    {
      "name": "cargo-c",
      "version": "0.10.23",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/c/cargo-c/cargo-c-0.10.23-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "inih",
      "version": "62",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/i/inih/inih-62-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "nlohmann_json",
      "version": "3.12.0",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/n/nlohmann_json/nlohmann_json-3.12.0-GCCcore-15.2.0.eb",
      "build": false
    },
    {
      "name": "pkgconf",
      "version": "2.5.1",
      "toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "easyconfig_path": "easybuild/easyconfigs/p/pkgconf/pkgconf-2.5.1-GCCcore-15.2.0.eb",
      "build": true
    },
    {
      "name": "quill",
      "version": "11.1.0",
      "toolchain": {
        "name": "foss",
        "version": "2026.1"
      },
      "easyconfig_path": "quill-11.1.0-foss-2026.1.eb",
      "build": false
    }
  ],
  "pin_outcomes": [
    {
      "name": "Eigen",
      "requested": "==3.4.1",
      "requested_toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "requested_versionsuffix": "",
      "selected_version": "3.4.1",
      "selected_toolchain": {
        "name": "GCCcore",
        "version": "15.2.0"
      },
      "fallback": false
    }
  ],
  "exclusions": [],
  "solver": "resolvo"
}
```

Source: [`examples/eon/plans/core/default.lock.json`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/plans/core/default.lock.json) in `easybuild-workflow-template`.

:::

`build-order.json` from the same directory lists the recipes the plan wrote, in the order to build them:

```json
{
  "schema_version": 1,
  "recipes": [
    "easyconfigs/c/CapnProto/CapnProto-1.4.0-GCCcore-15.2.0.eb",
    "easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb",
    "easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb"
  ]
}
```

Source: [`examples/eon/plans/core/build-order.json`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/plans/core/build-order.json) in `easybuild-workflow-template`.

::: spoiler

### By hand

Open `recipe.yaml` beside an empty easyconfig and translate:

1. Copy each of the seven `source:` entries. conda-forge's `target_directory` has no EasyBuild counterpart.
   For each, work out the `extract_cmd` that puts it where Meson expects the subproject.
2. Copy seven SHA-256 values in the same order.
3. For each of about forty conda-forge requirement lines, decide whether it applies on Linux, find the EasyBuild name (`libinih` is `inih`, `numpy` is in `SciPy-bundle`), and look up which version exists at `GCCcore-15.2.0`:

    ```bash
    eb --search '^Eigen-.*GCCcore-15.2.0'
    ```

4. Notice that conda-forge lets Meson download Highway, inih and nlohmann_json at build time, and that an offline EasyBuild build must list them as dependencies.
5. Discover that quill and CapnProto have no recipe at this toolchain, and write those two easyconfigs as well.

Every one of these steps is doable.
The first working easyconfig for eOn on this toolchain took the author most of a day by this route, and nothing recorded why each line has the value it has.
When eOn 3.8 appears, the day is spent again.

:::

## Step 2: check the recipes and order the builds

Before any compiler runs, two questions have cheap answers.
Does every dependency in the new easyconfig resolve to a recipe?
And which of them does EESSI already provide?

```bash
eb-stack recipe check \
    --recipe bundles/eon-core/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --easyconfigs easybuild-easyconfigs/easybuild/easyconfigs \
    --easyconfigs bundles/eon-core/easyconfigs
```

```output
...
    "runtime:quill-11.1.0 (foss-2026.1)",
    "build:CMake-4.2.1 (GCCcore-15.2.0)",
    "build:Rust-1.94.1 (GCCcore-15.2.0)",
    "build:cargo-c-0.10.23 (GCCcore-15.2.0)",
  ]
}
recipe resolves
```

`eb-stack stack order` then walks the dependency graph from eOn, drops every module that the EESSI module tree already provides, and writes what is left in build order.
Run it with EESSI-extend loaded, so it reads the same `EASYBUILD_FILTER_DEPS` list that EasyBuild will use:

```bash
module load EESSI/2026.06
module load EESSI-extend/2026.06-easybuild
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

Fourteen of eOn's dependencies are already in EESSI 2026.06.
Five builds remain:

```output
quill-11.1.0-foss-2026.1.eb
inih-62-GCCcore-15.2.0.eb
Highway-1.4.0-GCCcore-15.2.0.eb
CapnProto-1.4.0-GCCcore-15.2.0.eb
eOn-3.7.1-foss-2026.1.eb
```

The command wrote three files.
`build-order.txt` is the list just shown: one easyconfig on a line, in dependency order.
`eon.hashes` is shown next.
`eon.yml` is an easystack, the YAML file that `eb --easystack` reads: one `easyconfigs` list with the same five file names in the same order.
Written again with `eb-stack` 0.17.1 for this lesson, it is:

```yaml
easyconfigs:
- quill-11.1.0-foss-2026.1.eb
- inih-62-GCCcore-15.2.0.eb
- Highway-1.4.0-GCCcore-15.2.0.eb
- CapnProto-1.4.0-GCCcore-15.2.0.eb
- eOn-3.7.1-foss-2026.1.eb
```

Two of the five, inih and Highway, are stock EasyBuild recipes absent from the EESSI tree.
`eon.hashes` has one [digest](../learners/reference.md#glossary) per build (five lines total; two shown here), computed over the recipe and the digests of everything it depends on:

```output
28bc4d148ffdcf19b3f21bd82babd73e72c9f64fa58ca2c35dd5a615edfe6421  quill-11.1.0-foss-2026.1
6e25af895e122befcfac41eef2c9c85695b5aa57ac23693a996ff8d92a6505c2  eOn-3.7.1-foss-2026.1
```

If a later edit changes the eOn digest and no other, eOn alone needs a rebuild.
If the quill digest changes, eOn's changes with it.

::: spoiler

### By hand

EasyBuild answers the same question from inside a loaded EESSI-extend environment:

```bash
module load EESSI/2026.06
module load EESSI-extend/2026.06-easybuild
eb eOn-3.7.1-foss-2026.1.eb --robot=examples/eon/easyconfigs --missing-modules
```

This prints the missing modules.
It does not write an easystack, it does not give you a digest to compare between two runs, and it needs the EasyBuild environment loaded, so it cannot run in CI on a machine without EESSI.

`eb-stack recipe check` refuses a recipe that is not valid Python, and fails on invalid metadata, checksum structure or [robot](../learners/reference.md#glossary) dependencies.
In the same loaded environment, the stock commands for those three are:

```bash
python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' eOn-3.7.1-foss-2026.1.eb
eb eOn-3.7.1-foss-2026.1.eb --robot=examples/eon/easyconfigs --dry-run
eb --check-contrib eOn-3.7.1-foss-2026.1.eb
```

The first prints nothing for valid Python.
The second fails when a dependency has no recipe, where `recipe check` lists each dependency with its role.
The third is the style and checksum check that EasyBuild's maintainers run on a contribution.

:::

## Step 3: build in an owned prefix

The build itself goes through the template's Snakemake workflow.
Site settings live in `config.local.yaml`, which Git ignores:

```yaml
target: x86_64/amd/zen2
eb_local_version: "3.17.2"
install_root: "~/eessi-workflow-installs"
slurm:
  partition: YOUR_PARTITION
  runtime: 240
  constraint: YOUR_LOCAL_DISK_FEATURE
```

You write this file.
Start from a copy of `config.yaml`, which [Setup](../learners/setup.md) shows in full, and change four things: `target`, `install_root`, and the `partition` and `constraint` (e.g., `scratch-node` on Snellius) under `slurm`.
`target` is the value of `EESSI_SOFTWARE_SUBDIR` on the compute nodes you build for.
`runtime` is the time limit of the build job in minutes.
`eb_local_version` stays as `config.yaml` has it: the workflow refuses an `eb-local` whose `--version` differs.
The file has no `modules` key.
`eb-local` loads EESSI for `target`, and the Snakefile prints `warning: modules is not used` when a config file sets one.

The package settings live in a second file, `examples/eon/core.yaml`, layered on top:

```yaml
# Variant layer for eOn without the PyTorch/metatomic stack.
# Use after the site settings: pixi run build --configfile config.local.yaml examples/eon/core.yaml
recipe: examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb
robot_paths:
  - examples/eon/easyconfigs
source_dir: sources
sources: []
threads: 16
module: eOn/3.7.1-foss-2026.1
# --version prints the compile date; --features names the compiled-in
# backends, which is what tells the variants apart.
smoke_command: [eonclient, --features]
# The feature list as eonclient prints it into a pipe. With the
# colour patch it carries no escape sequences.
expected_output: |-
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

Source: [`examples/eon/core.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/core.yaml) in `easybuild-workflow-template`.

`recipe` and `module` name the easyconfig and the module it installs.
`sources: []` says that EasyBuild downloads the sources itself.
`smoke_command` and `expected_output` are the check of Step 6.
`threads` is how many cores the build job asks for and EasyBuild uses.
Ask for a full node when the site allows it: eOn's compile and its test suite both scale with cores, and a full node is often no harder to get than a slice.
A third file, layered last, keeps a site's node size out of the package settings:

```yaml
# site-threads.yaml
threads: 128
```

`robot_paths` names the directory with the dependency recipes from Step 1.
The workflow passes it to EasyBuild's robot, which builds what Step 2 listed and nothing else.

`eb-local` builds on a node-local disk and refuses shared or memory-backed storage.
A site states once where Slurm mounts that disk:

```bash
eb-local site install slurm \
    --set node_local_root=/path/where/slurm/mounts/local/disks \
    --set shared_scratch=/path/of/shared/scratch --to site.toml
export EB_LOCAL_CONFIG=$PWD/site.toml
```

`site install` prints one line that names the file it wrote, and the `export` prints nothing.

::: spoiler

### By hand

The site file is a short TOML file, and `site install` fills in a template.
Written by hand it is:

```toml
[storage]
node_local_root = "/path/where/slurm/mounts/local/disks"
node_local_mount = "%u.%j"
node_local_fstype = "xfs"
shared_scratch = ["/path/of/shared/scratch"]

[build]
allocation_hint = "salloc -p cpu -n 16 -t 02:00:00"
```

`%u` is your user name and `%j` the job id, so the first two lines together name each job's own mount.
`node_local_mount`, `node_local_fstype` and the partition in `allocation_hint` are the template's defaults; `--set` changes each.
`eb-local site show slurm` with the same `--set` options prints the file and writes nothing.

Two things to check on a file you wrote.
`eb-local` reads it as a site file when it is a regular file that group and others cannot write, owned by root or by the owner of the `eb-local` program, so `chmod 644 site.toml`.
And `eb-local site check site.toml` validates it, after which `eb-local config` shows each value with the file and line it came from.

:::

Then submit the coordinator.
It is a one-core batch job that runs Snakemake; Snakemake submits the build as a second job on the partition named in `config.local.yaml`, waits for it, and submits the check as a third:

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=05:00:00 \
    --wrap "pixi run submit --configfile config.local.yaml examples/eon/core.yaml site-threads.yaml"
```

`sbatch` prints one `Submitted batch job` line with the job number and returns at once.
Nothing else appears in the terminal; the jobs do the work.

`pixi run submit` is the task `submit = "snakemake --configfile config.local.yaml --profile profiles/submit"` in `pixi.toml`, and `--wrap` makes that one line the batch script.
The words after the task name go to Snakemake.
`--configfile` takes every word after it as a config file, read in order, and the template's how-to starts that list with `config.local.yaml` again.
The profile is what makes this Snakemake a coordinator:

```yaml
# Snakemake submits each build and check as its own Slurm job.
# Run it from a login node; partition, time and constraints come from the
# `slurm:` mapping in config.local.yaml.
# Usage, as a one-core coordinator job that stays up for the whole run:
#   sbatch --partition=P --cpus-per-task=1 --time=T --wrap "pixi run submit [targets...]"
executor: slurm
jobs: 1
# Snakemake gives every job --cores equal to this process's CPU count when
# cores is unset. The coordinator has one CPU, so each build would get one
# thread whatever `threads` says. This is only a ceiling on a rule's threads;
# the size of each job still comes from `threads`.
cores: 256
rerun-incomplete: true
printshellcmds: true
keep-going: false
latency-wait: 60
```

Source: [`profiles/submit/config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/profiles/submit/config.yaml) in `easybuild-workflow-template`.

`executor: slurm` has Snakemake call `sbatch` for each rule, and `jobs: 1` keeps it to one job at a time.
The partition, the time limit and the constraint of those jobs come from the `slurm` mapping in `config.local.yaml`.
A target such as `ledger` or `publish` goes directly after the task name, before `--configfile`: `pixi run submit ledger --configfile ...`.

Nothing long-lived runs on the login node, and nothing compiles there.
Put the checkout on project or scratch storage, not in a home directory with a file-count quota: the workflow state, the Pixi environment and the install prefix all live under it.

::: callout

### Running without a scheduler

On a workstation or a single build machine with EESSI mounted, set `workstation: true` in `config.local.yaml` and run the same workflow directly:

```bash
pixi run build --configfile config.local.yaml examples/eon/core.yaml
```

Run for this lesson inside one 32-core batch job on a `zen2` node, with the checkout and `install_root` on the node's own disk.
The build took 1430 seconds.
A later run of the same job, from the template at v0.2.5, took 1646 seconds, and the scheduler's accounting shows how little of the node it used:

```bash
sacct -j JOBID --format=JobID,State,Elapsed,TotalCPU,MaxRSS,AllocCPUS -P
```

```output
JobID|State|Elapsed|TotalCPU|MaxRSS|AllocCPUS
4242|COMPLETED|00:27:48|03:50:27||32
4242.batch|COMPLETED|00:27:48|03:50:27|24481144K|32
```

3 hours 50 minutes of CPU time over 27 minutes 48 seconds is 8.3 busy cores on average, a quarter of the 32 allocated.
`examples/eon/core.yaml` sets `threads: 16`, and `--config threads=N` on the `pixi run build` line changes it without touching the file.
The same build was then timed on one `zen2` node at three sizes, each with `threads` equal to the cores:

| Cores and `threads` | Job time | CPU time | Peak memory | Core-hours |
|---|---|---|---|---|
| 16 | 33 min 26 s | 3 h 55 min | 13.9 GB | 8.9 |
| 32 | 24 min 31 s | 3 h 57 min | 24.2 GB | 13.1 |
| 64 | 21 min 11 s | 3 h 58 min | 46.8 GB | 22.6 |

The work is the same four CPU-hours each time, and four times the cores cut the wall time by a third at two and a half times the cost.
Sixteen cores is the cheap request and 32 with `--config threads=32` the quick one; 64 is rarely worth it.
EasyBuild's own times for the 32-core run say where the 24 minutes go:

| Package | Total | Largest steps |
|---|---|---|
| Highway | 12 min 0 s | build 8 min 21 s, test 1 min 47 s, fetch 1 min 0 s |
| eOn | 7 min 2 s | build 4 min 21 s, test 1 min 25 s, configure 58 s |
| CapnProto | 3 min 34 s | configure 1 min 12 s, build 1 min 11 s, fetch 1 min 0 s |
| quill | 1 min 6 s | fetch 1 min 0 s |
| inih | 7 s | |

Half the run is Highway, a dependency, and its build goes from 8 minutes 21 seconds on 32 threads to 5 minutes 58 seconds on 64.
Those lines come from `install.log`:

```bash
grep -E 'building and installing|COMPLETED: Installation' .work/*/install.log
```

Three of those fetch steps take one minute to the second, and so does a minute of CapnProto's configure step.
EasyBuild wants a recent `config.guess` for recipes built with `configure` or CMake, and the server it downloads the file from did not answer during these runs.
Each try waits out its retries:

```bash
grep -m1 'Failed to download' .work/*/install.log
```

```output
WARNING: Failed to download recent config.guess to /home/alice/eon-stack/sources/generic/eb_v5.4.2/ConfigureMake/config.guess
```

From v0.3.0 the template does this for you: `pixi run tools` fetches the file against its checksum and prints a `file:` line, and each build places it.

```output
file: config.guess ec2577614252326f889df1de97b9a457c03a9a94811048563c211a44496d8ba3
```

A 32-core run from v0.3.0, with no step by hand, built in 1225 seconds where v0.2.5 took 1457.
The steps below are what the template runs, and what a checkout of an older tag needs.

EasyBuild looks in the source directory first, so a copy placed there before the build ends the wait.
It accepts the file when its checksum is the one it expects, and it runs the file, so the copy needs its execute bit:

```bash
d=sources/generic/eb_v5.4.2/ConfigureMake
mkdir -p "$d"
curl -sL -o "$d/config.guess" https://raw.githubusercontent.com/coreutils/gnulib/1a73d62b4f83d362d541a90f76ddd88d614a03a8/build-aux/config.guess
echo "ec2577614252326f889df1de97b9a457c03a9a94811048563c211a44496d8ba3  $d/config.guess" | sha256sum -c
chmod +x "$d/config.guess"
```

```output
sources/generic/eb_v5.4.2/ConfigureMake/config.guess: OK
```

The path in the warning is where the file belongs; `eb_v5.4.2` in it is the EasyBuild version of the stack.
Without `chmod +x` the build stops in seven seconds with `shell command 'config.guess ...' failed with exit code 126`.
With the file in place the 32-core run took 20 minutes 43 seconds in place of 24 minutes 31 seconds, less than the 64-core run without it:

| Package | Without the file | With the file |
|---|---|---|
| CapnProto | 3 min 34 s | 1 min 40 s |
| Highway | 12 min 0 s | 11 min 1 s |
| quill | 1 min 6 s | 7 s |
| eOn | 7 min 2 s | 7 min 7 s |
Snakemake's report, with the long `input` lines and the host line left out:

```output
Provided cores: 32
Rules claiming more threads will be scaled down.
Job stats:
job        count
-------  -------
all            1
install        1
smoke          1
total          3

localrule install:
    output: /home/alice/eessi-workflow-installs/cea9f5bf463d4cbbd25a/.workflow-installed
    log: .work/cea9f5bf463d4cbbd25a/install.log
    threads: 16
Finished job 2.
1 of 3 steps (33%) done

localrule smoke:
    output: .work/cea9f5bf463d4cbbd25a/verified.txt
    log: .work/cea9f5bf463d4cbbd25a/verify.log
Finished job 1.
2 of 3 steps (67%) done

Finished job 0.
3 of 3 steps (100%) done
```

Each rule is a `localrule` here: no `sbatch` call is made.
`install.log` ends with the same lines as a scheduled build:

```output
eb-local audit-isa: 97198 zmm instructions
eb-local audit-isa: no instruction beyond x86_64/amd/zen2

eb-local: done. To use the modules in a new shell or job:
  eval "$(eb-local env)"
```

`pixi run build` is the task `build = "snakemake --configfile config.local.yaml --profile profiles/slurm"`: every rule runs in this process, on the cores it may use.

The prefix identity, the build and the check are the same.
The scheduler alone is absent.

:::

::: callout

### Two ways this run stops, and what each looks like

Both were met while this workflow was run on a 32-core `zen5` build machine with its own Slurm.

**Too little memory for the compilers.** A batch job with no `--mem` line gets the scheduler's default per core, 1024 MB on that machine.
With eight cores, eOn's largest source files were compiled side by side and the kernel killed two compilers:

```output
FAILED: [code=1] client/libeonclib.so.p/InstantonJob.cpp.o
g++: fatal error: Killed signal terminated program cc1plus
```

The job's own log ends with the scheduler's line:

```output
error: Detected 2 oom_kill events in StepId=4242.batch. Some of the step tasks have been OOM Killed.
```

The four dependencies had installed by then, and they stay installed.
The same job with `--cpus-per-task=4 --mem=12G` and `pixi run build --cores 4` finished: 3 GB for each compiler is enough for eOn 3.7.1.
On your cluster, ask for memory in the job script or set `mem_mb` under `slurm` in `config.local.yaml`.

**A `target` that is not this machine's.** With `target: x86_64/amd/zen4` on the `zen5` machine, the install finished and its audit passed, and the smoke check then failed.
`verify.log` shows why:

```output
Configuring for use of EESSI_USER_INSTALL under
/home/alice/eessi-workflow-installs/c0374f48ad9de87fdec5
Lmod has detected the following error: The following module(s) are unknown:
"eOn/3.7.1-foss-2026.1"
```

The install rule passes `--cpu-target` to `eb-local`, so eOn went into the `zen4` tree.
The smoke rule loads the module with `eb-local dev`, which reads the tree of the machine it runs on, here `zen5`, and that tree holds no eOn.
With `target: x86_64/amd/zen5` the same workflow finished all three steps in 4701 seconds on four cores.
So run this workflow on a node of the target.
[Building for another CPU](09-building-for-another-cpu.md) covers a build for a CPU you are not on.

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
module use /cvmfs/software.eessi.io/init/modules
module load EESSI/2026.06    # or module load 2026 on Snellius
module load EESSI-extend/2026.06-easybuild
eb examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --robot=examples/eon/easyconfigs --parallel="$SLURM_CPUS_PER_TASK"
```

This builds eOn.
What it leaves to you:

- `EESSI_USER_INSTALL` must exist before the module loads.
  With EESSI-extend 2026.06 a missing directory refuses to load; 2025.06 installs somewhere else without saying so.
- The build tree goes where EasyBuild's default points.
  On most sites that is shared storage, where a Meson build of this size is slow.
- A rebuild after any recipe edit overwrites the same prefix.
  If the new build is broken, the working one is gone.
- Nothing checks that the node Slurm picked has the CPU the stack was loaded for, or that `eonclient` on `PATH` afterwards is the one you built.

Each of these is one of the failure modes from Episodes 2 and 3.
The template and `eb-local` close them without a line in your job script.

:::

## Step 4: add a variant

eOn can drive machine-learning potentials through the metatomic interface.
That build needs libtorch and three libraries from the metatensor project, none of which EESSI 2026.06 or EasyBuild 5.4.2 provides at `foss/2026.1`.
A site that wants both builds side by side adds a variant: the same package, a different set of decisions, a different module name.

In `eb-stack` a variant that changes dependencies is its own package config.
`packages/eon-metatomic.toml` differs from `eon-core.toml` in four places:

```toml
[dependencies]
# The xtb backend stays out; the metatomic stack is what this variant adds.
exclude_from_solve = [
  "xtb",
  "patch",
]
```

Source: [`examples/eon/packages/eon-metatomic.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-metatomic.toml) in `easybuild-workflow-template`, lines 45-50.

```toml
[[profiles]]
name = "default"
default = true
versionsuffix = ["-metatomic"]
config_options = [
  "--wrap-mode=nodownload",
  "-Dpython.install_env=prefix",
  "-Dbuildtype=release",
  "-Dwith_tests=true",
  "-Dwith_serve=true",
  "-Dwith_rginstanton=true",
  "-Dwith_metatomic=true",
  "-Dtorch_path=$EBROOTPYTORCH/lib/python%(pyshortver)s/site-packages/torch",
  "-Dwith_xtb=false",
]
```

Source: [`examples/eon/packages/eon-metatomic.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-metatomic.toml) in `easybuild-workflow-template`, lines 71-85.

```toml
[profiles.features]
metatomic = true
xtb = false
serve = true
```

Source: [`examples/eon/packages/eon-metatomic.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-metatomic.toml) in `easybuild-workflow-template`, lines 90-93.

The four places: `exclude_from_solve` keeps two names where the core file has six; `versionsuffix` is a new line; `config_options` has `-Dwith_metatomic=true` and a `-Dtorch_path` line; and `metatomic = true` under `[profiles.features]`.
Every other line is the same in both files.

::: spoiler

### examples/eon/packages/eon-metatomic.toml

```toml
# eOn with the metatomic machine-learning potential interface, which needs
# libtorch, metatensor, metatensor-torch and metatomic-torch.
schema_version = 1

[package]
name = "eOn"
homepage = "https://eondocs.org/"
description = "eOn models the evolution of atomic-scale systems over long time scales."
license = "BSD-3-Clause"

[build]
easyblock = "MesonNinja"
build_systems = ["Meson", "Ninja"]
moduleclass = "chem"
# conda-forge unpacks the main tarball without its top directory and places
# each subproject relative to that; EasyBuild keeps eOn-3.7.1/.
source_root = "%(name)s-%(version)s"

[build.easyconfig_parameters]
# meson test --suite eon, the suite the eOn CI runs
runtest = "meson"
# One OpenMP/BLAS thread per test: the suite runs %(parallel)s tests at
# once, and with a thread per core each test_process_search_threading
# saw 16 threads where it expects 1, test_jobs took another reduction
# order (1662 force calls, not 1640) and test_client_timing timed out.
# Cargo links libreadcon_db.so with rustc's default cc, which is not
# EasyBuild's RPATH wrapper, and the sanity check finds no RPATH in it.
# The Cargo easyblock passes -C linker=gcc for the same reason.
prebuildopts = 'RUSTFLAGS="-C linker=gcc" '
pretestopts = "OMP_NUM_THREADS=1 "
# The build suite holds test_build_version, which runs git rev-parse
# HEAD and cannot pass in a release tarball.
testopts = "test -C %(builddir)s/easybuild_obj --suite eon --no-suite build --num-processes %(parallel)s"
sanity_check_commands = [
  "eonclient --help",
  "eonclient --version",
  "python -s -c 'import eon'",
]
modextrapaths = { PYTHONPATH = "lib/python%(pyshortver)s/site-packages" }

[build.easyconfig_parameters.sanity_check_paths]
files = ["bin/eonclient", "lib/python%(pyshortver)s/site-packages/eon/__init__.py"]
dirs = ["bin", "lib"]

[dependencies]
# The xtb backend stays out; the metatomic stack is what this variant adds.
exclude_from_solve = [
  "xtb",
  "patch",
]

# conda-forge lets Meson download these wraps; with --wrap-mode=nodownload
# EasyBuild has to provide them.
[[dependencies.requirements]]
name = "Highway"

[[dependencies.requirements]]
name = "inih"

[[dependencies.requirements]]
name = "nlohmann_json"

[[dependencies.requirements]]
name = "Rust"
roles = ["build"]

[[dependencies.requirements]]
name = "cargo-c"
roles = ["build"]

[[profiles]]
name = "default"
default = true
versionsuffix = ["-metatomic"]
config_options = [
  "--wrap-mode=nodownload",
  "-Dpython.install_env=prefix",
  "-Dbuildtype=release",
  "-Dwith_tests=true",
  "-Dwith_serve=true",
  "-Dwith_rginstanton=true",
  "-Dwith_metatomic=true",
  "-Dtorch_path=$EBROOTPYTORCH/lib/python%(pyshortver)s/site-packages/torch",
  "-Dwith_xtb=false",
]
verification_commands = [
  { program = "bash", args = ["-lc", "module load {module} && eonclient --version"] },
]

[profiles.features]
metatomic = true
xtb = false
serve = true

[profiles.toolchain_options]
pic = true

# The conda-forge build script runs prepare_expanded_sources.py before Meson:
# a subproject unpacked into its directory gets neither its wrap's diff_files
# nor its patch_directory. This patch is the result of those steps on the
# 3.7.1 sources. It replaces the one feedstock patch, which only changes the
# MSVC build of rgpot.
[[build.patches]]
filename = "eOn-3.7.1_expand-subprojects.patch"
sha256 = "889528ae22f000a3293b9114c9f1d40e562a416dd5d4b1df6f13b107fa0fe7aa"
source = "patches/eOn-3.7.1_expand-subprojects.patch"

# A release tarball has no Git metadata, so the version id carries
# "unknown" for the revision; test_relax_engine asks for 40 hex digits.
[[build.patches]]
filename = "eOn-3.7.1_tarball-version-test.patch"
sha256 = "ae4bc24d83cf1a92ef433df6ec68f2fb942d8cce467629c3bd6c84b38f6f05fa"
source = "patches/eOn-3.7.1_tarball-version-test.patch"

# eOn adds the build directory of the bundled readcon-db to install_rpath
# as well as build_rpath, so the installed libraries name a directory
# that is gone after the build, and eb-local closure promote refuses
# them. libreadcon_db is installed beside them, where $ORIGIN finds it.
[[build.patches]]
filename = "eOn-3.7.1_install-rpath.patch"
sha256 = "2f34a7cf6d8b0b47483d81c77aed7e98ae8686b12461eaa856732f194ba4db55"
source = "patches/eOn-3.7.1_install-rpath.patch"

# eonclient wrote colour escapes even into pipes and files; the fix is
# on TheochemUI/eOn develop (8c6883c9b) and is carried here until the
# next release.
[[build.patches]]
filename = "eOn-3.7.1_color-on-tty.patch"
sha256 = "d51d6a2e1054a356ed2c31796d92fcdc10e88d1ccd1b2556c4427e6ca93f0212"
source = "patches/eOn-3.7.1_color-on-tty.patch"
```

Source: [`examples/eon/packages/eon-metatomic.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-metatomic.toml) in `easybuild-workflow-template`.

:::

Running the plan with this config stops twice.
Each stop is the tool declining to guess.

```output
error: ambiguous package sources for PyTorch (>=0): 2 compatible candidates
```

EasyBuild 5.4.2 has PyTorch recipes for the 2025 toolchains, one that compiles PyTorch and one that installs the upstream wheel.
Either could be moved to `foss/2026.1`.
Which one a site wants is a policy question: a from-source PyTorch is a build of several hours with its own patch set, and the wheel is a five-minute install of upstream's binary.
For this walkthrough the wheel is the right size.
`eb-stack package bump` retargets the existing recipe:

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

The bump moved Python to 3.14.2, SciPy-bundle to 2026.05 and networkx to 3.6.1.
It left the wheel checksums keyed by the old file names (`cp313`) because the recipe stores them in a dictionary that the bump skips.
That part is finished by hand: the wheel index publishes the SHA-256 of the `cp314` wheels, and the two keys and two values are replaced.
A person edited the finished recipe, so it lives in `examples/eon/companions/`, apart from generated output.

::: spoiler

### examples/eon/companions/p/PyTorch/PyTorch-2.9.1-foss-2026.1-whl.eb

```python
easyblock = 'PythonBundle'

name = 'PyTorch'
version = '2.9.1'
versionsuffix = '-whl'

homepage = 'https://pytorch.org/'
description = """PyTorch is an optimized tensor library for deep learning using GPUs and CPUs.
Used for applications such as computer vision, deep learning research and
natural language processing.
This module provides the official wheels of PyTorch from pytorch.org"""

toolchain = {'name': 'foss', 'version': '2026.1'}

_torch_wheel_pyver = 'cp%(pymajver)s%(pyminver)s-cp%(pymajver)s%(pyminver)s'
_torch_wheel_source = {
    'aarch64': f'torch-{version}%2Bcpu-{_torch_wheel_pyver}-manylinux_2_28_aarch64.whl',
    'x86_64': f'torch-{version}%2Bcpu-{_torch_wheel_pyver}-manylinux_2_28_x86_64.whl'
}

dependencies = [
    ('Python', '3.14.2'),
    ('SciPy-bundle', '2026.05'),
    ('networkx', '3.6.1'),
]

exts_list = [
    ('sympy', '1.14.0', {
        'source_urls': ['https://download.pytorch.org/whl'],
        'sources': [SOURCE_PY3_WHL],
        'checksums': ['e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5'],
        'skipsteps': ['test'],  # wheel does not provide tests
    }),
    ('torch', '2.9.1+cpu', {
        'source_urls': ['https://download.pytorch.org/whl/cpu'],
        'sources': [_torch_wheel_source[ARCH]],
        'checksums': [{
            'torch-2.9.1%2Bcpu-cp314-cp314-manylinux_2_28_aarch64.whl':
                '65010ab4aacce6c9a1ddfc935f986c003ca8638ded04348fd326c3e74346237c',
            'torch-2.9.1%2Bcpu-cp314-cp314-manylinux_2_28_x86_64.whl':
                '88adf5157db5da1d54b1c9fe4a6c1d20ceef00e75d854e206a87dbf69e3037dc',
        }],
    }),
]

_torch_site_packages = 'lib/python%(pyshortver)s/site-packages/torch'
modextrapaths = {
    'CMAKE_PREFIX_PATH': _torch_site_packages,
    'LD_LIBRARY_PATH': f'{_torch_site_packages}/lib',
    'LIBRARY_PATH': f'{_torch_site_packages}/lib',
}

moduleclass = 'ai'
```

Source: [`examples/eon/companions/p/PyTorch/PyTorch-2.9.1-foss-2026.1-whl.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/companions/p/PyTorch/PyTorch-2.9.1-foss-2026.1-whl.eb) in `easybuild-workflow-template`.

:::

The second stop:

```output
error: no package source for metatomic-torch (>=0.1.15,<0.2): scanned easybuild-easyconfigs/easybuild/easyconfigs, companions, feedstocks but found no compatible recipe.
```

conda-forge calls the feedstock `libmetatomic-torch`, and EasyBuild's name is `metatomic-torch`.
A package catalog states which recipe provides which name, and which decisions apply to it.
The repository does not commit a catalog file.
The `eon_plan` rule writes one from the `catalog` list at the end of `plan.yaml`, shown in Step 1, one entry per line of that list.
The entry for metatensor, with the paths shortened:

```toml
[[packages]]
name = "metatensor"
source = "feedstocks/libmetatensor-feedstock/recipe/meta.yaml"
format = "conda-forge"
toolchain = { name = "foss", version = "2026.1" }
package_config = ["packages/common.toml", "packages/metatensor.toml"]
```

`packages/metatensor.toml` records the one fact conda-forge expresses in a way that does not carry over: metatensor's core is Rust, and conda-forge requests the Rust compiler through a macro.

```toml
# metatensor's core is Rust behind a C API, built through CMake. conda-forge
# names the Rust compiler with a macro, which has no EasyBuild counterpart.
schema_version = 1

[[dependencies.requirements]]
name = "Rust"
roles = ["build"]

[[profiles]]
name = "default"
config_options = ["-DBUILD_SHARED_LIBS=ON"]
```

Source: [`examples/eon/packages/metatensor.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/metatensor.toml) in `easybuild-workflow-template`.

With the catalog and the companion directory passed to the plan (`pixi run maintain eon_plan --config variant=metatomic` does both), it succeeds and writes six easyconfigs (four new ones for the metatomic variant, plus `CapnProto` and `quill`):

```output
easyconfig=bundles/eon-metatomic/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1-metatomic.eb
easyconfig=bundles/eon-metatomic/easyconfigs/c/CapnProto/CapnProto-1.4.0-GCCcore-15.2.0.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatensor/metatensor-0.2.7-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatensor-torch/metatensor-torch-0.10.9-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/m/metatomic-torch/metatomic-torch-0.1.20-foss-2026.1.eb
easyconfig=bundles/eon-metatomic/easyconfigs/q/quill/quill-11.1.0-foss-2026.1.eb
```

The dependency chain between them was derived, not written.
The committed recipe for `metatomic-torch`, whose `dependencies` name the other three:

```python
easyblock = 'CMakeNinja'

name = 'metatomic-torch'
version = '0.1.20'

homepage = 'https://github.com/metatensor/metatomic'
description = "Atomistic machine learning models you can use everywhere for everything"

toolchain = {'name': 'foss', 'version': '2026.1'}

sources = [
    ('https://github.com/metatensor/metatomic/releases/download/metatomic-torch-v0.1.20/'
     + 'metatomic-torch-cxx-0.1.20.tar.gz'),
]
checksums = ['90a400028ebea9ce5ceeb272aca25825eebd9f872b0e9b0f29cc59ff52521f7d']

configopts = '-DBUILD_SHARED_LIBS=ON'
builddependencies = [('CMake', '4.2.1'), ('Ninja', '1.13.2')]
dependencies = [
    ('PyTorch', '2.9.1', '-whl'),
    ('metatensor', '0.2.7'),
    ('metatensor-torch', '0.10.9'),
]

moduleclass = 'lib'
```

Source: [`examples/eon/easyconfigs/m/metatomic-torch/metatomic-torch-0.1.20-foss-2026.1.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/easyconfigs/m/metatomic-torch/metatomic-torch-0.1.20-foss-2026.1.eb) in `easybuild-workflow-template`.

On the workflow side the variant is one more small file, `examples/eon/metatomic.yaml`, which names the other recipe and module:

```yaml
# Variant layer for eOn with the metatomic interface (PyTorch, metatensor,
# metatensor-torch, metatomic-torch).
# Use after the site settings: pixi run build --configfile config.local.yaml examples/eon/metatomic.yaml
recipe: examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1-metatomic.eb
robot_paths:
  - examples/eon/easyconfigs
  - examples/eon/companions
source_dir: sources
sources: []
threads: 16
# eOn, metatensor and the PyTorch wheel carry code paths they select after a
# CPU check, which the instruction audit would otherwise report.
audit_allow: examples/eon/dispatch-allow-metatomic.txt
module: eOn/3.7.1-foss-2026.1-metatomic
# --version prints the compile date; --features names the compiled-in
# backends, which is what tells the variants apart.
smoke_command: [eonclient, --features]
expected_output: |-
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
    Metatomic: enabled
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

Source: [`examples/eon/metatomic.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/metatomic.yaml) in `easybuild-workflow-template`.

`expected_output` differs from the core variant's in one line, `Metatomic: enabled`.
`audit_allow` names a second list: this variant adds metatensor and the PyTorch wheel, and both carry code they select after a CPU check, as eOn does.
The entries were found the way Step 5 shows: PyTorch's are XNNPACK and MKL kernels named for their instruction set and ATen's AVX-512 copies, and metatensor's are the CRC kernels of `crc32fast`.
The site settings do not change:

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=05:00:00 \
    --wrap "pixi run submit --configfile config.local.yaml examples/eon/metatomic.yaml"
```

As before, `sbatch` prints the one `Submitted batch job` line and nothing else.

The workflow hashes the recipe, every dependency recipe under `robot_paths`, the target and the tool version into the name of the install prefix.
The two variants therefore land in two prefixes and never overwrite each other.
Editing one line of one dependency recipe gives a third.

::: spoiler

### By hand

Copy `eOn-3.7.1-foss-2026.1.eb` to a second file, add `versionsuffix = '-metatomic'`, change the two Meson options, and add four dependencies.
Then write the four dependency easyconfigs: find each release tarball and its checksum, work out that metatensor needs Rust at build time, decide how to provide libtorch, and order the three libraries correctly.

The copy is the lasting cost.
From this point two eOn easyconfigs share fifty lines of sources and checksums by duplication, and the next version bump has to be applied to both without a tool that knows they are related.

:::

## Step 5: when a build fails

Builds of this size fail, and the first question is always which command failed and why.
EasyBuild keeps a session log, but `eb-local` builds on the node-local disk of the job, and that disk is wiped when the job ends.
The workflow writes the build's own output to `.work/<identity>/logs/` and, when the build fails, runs `eb-keep-logs` before the job exits:

```bash
eb-keep-logs run --name eOn-3.7.1-foss-2026.1 --log-dir .work/<identity>/logs \
    --tmp-logdir <prefix>/.eb-local/logs -- eb-local --cpu-target x86_64/amd/zen2 eOn-3.7.1-foss-2026.1.eb ...
```

[The rebuild episode](05-safe-rebuilds-logs-and-provenance.md) shows `eb-keep-logs failed` with its output.
That copies the EasyBuild session log, the output of the failing command and, for Meson, the test log next to `eOn-3.7.1-foss-2026.1.stdout.log`.
To read them:

```bash
eb-keep-logs why --root .work/<identity>/logs --latest --package eOn
```

The first build of this example failed exactly this way.
CapnProto, Highway and inih built; quill did not:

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

quill installs headers and nothing else.
The generated recipe set no `sanity_check_paths`, so EasyBuild's default check for a CMake build asked for `bin/`.
The conda-forge recipe already says what to check: its test runs `test -f ${PREFIX}/include/quill/Frontend.h`.
The fix is a decision written down once, in `examples/eon/packages/quill.toml`, and a catalog entry that applies it:

```toml
[build.easyconfig_parameters.sanity_check_paths]
files = ["include/quill/Frontend.h", "include/quill/Backend.h"]
dirs = ["include/quill"]
```

Source: [`examples/eon/packages/quill.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/quill.toml) in `easybuild-workflow-template`, lines 5-7.
The file has nothing else but a comment and `schema_version = 1`.
The catalog entry is the `quill` line under `catalog` in `plan.yaml`, whose `layer: quill` names this file.

Run the `eon_plan` rule again and the regenerated recipe carries the check.
Every recipe under `robot_paths` is part of the prefix identity, so the rerun builds into a new prefix, all five packages again.
The failed prefix stays as it was, with its logs, until you remove it; nothing a user loads ever pointed at it.

The second run got past quill and stopped in eOn's own configure step:

```output
Run-time dependency rginstanton found: NO (tried pkgconfig)
ERROR: Subproject rginstanton is buildable: NO
../eOn-3.7.1/client/meson.build:436:28: ERROR: Automatic wrap-based subproject downloading is disabled
```

This one is a porting gap, and an instructive one. eOn pulls six libraries in as Meson subprojects, each described by a `.wrap` file that says where to fetch it and which patches and extra files to lay over it.
A cluster build cannot download during configure, so the recipe lists the six archives as sources and unpacks each into `subprojects/<name>`.
Meson then finds the directories and uses them as they are: it applies a wrap's patches when it fetches the archive itself and not otherwise.
The conda-forge recipe solves this in its build script, which runs a helper, `prepare_expanded_sources.py`, before Meson.
The port carried the sources over and did not carry that script.

The fix is a patch on the eOn sources, made by running the same steps on an unpacked tree and taking the difference:

```bash
# lay the sources out as EasyBuild does, copy the tree, then on the copy:
cd eOn-3.7.1/subprojects
for w in rgpot readcon-core; do
    for p in $(sed -n 's/^diff_files *= *//p' $w.wrap | tr -d ' ' | tr ',' ' '); do
        patch --batch --no-backup-if-mismatch -p1 -d $w -i "$PWD/packagefiles/$p"
    done
done
for o in readcon-core minimage linkcell rginstanton; do cp -R packagefiles/$o/. $o/; done
sed -i 's/^directory = rginstanton-0.1.0$/directory = rginstanton/' rginstanton.wrap
# then: diff -ruN original copy > eOn-3.7.1_expand-subprojects.patch
```

Run for this lesson on the seven archives of the recipe's `sources` list, unpacked as its `extract_cmd` lines say:

```output
patching file CppCore/meson.build
Hunk #1 succeeded at 1405 (offset 554 lines).
patching file CppCore/rgpot/LennardJones/LJPot.cc
patching file CppCore/meson.build
patching file meson.build
patching file CppCore/rgpot/PotentialCache.hpp
Hunk #1 succeeded at 127 (offset 4 lines).
patching file CppCore/rgpot/Potential.hpp
Hunk #2 succeeded at 375 (offset 15 lines).
patching file CppCore/rgpot/PotentialCache.hpp
Hunk #2 succeeded at 52 (offset 1 line).
patching file CppCore/rgpot/PotentialCache.cc
Hunk #4 succeeded at 107 (offset 1 line).
Hunk #5 succeeded at 210 (offset 5 lines).
Hunk #6 succeeded at 226 (offset 6 lines).
patching file engines/meson.build
patching file include/readcon-core.hpp
```

The `cp` and `sed` lines print nothing.
The `diff` of the two trees then names 15 files, and its hunks are the same as those of the patch in the repository, line for line.
`--no-backup-if-mismatch` matters: several hunks apply at an offset, and without the option `patch` leaves a `.orig` copy beside each such file.
A run without it put four `.orig` files into the diff and made it four times as long.
The package config names it, with its checksum, and the plan copies it beside the generated recipe:

```toml
[[build.patches]]
filename = "eOn-3.7.1_expand-subprojects.patch"
sha256 = "889528ae22f000a3293b9114c9f1d40e562a416dd5d4b1df6f13b107fa0fe7aa"
source = "patches/eOn-3.7.1_expand-subprojects.patch"
```

Source: [`examples/eon/packages/eon-core.toml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/eon-core.toml) in `easybuild-workflow-template`, lines 106-109.
The patch has 1204 lines, too many to show here: [`eOn-3.7.1_expand-subprojects.patch`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/patches/eOn-3.7.1_expand-subprojects.patch).

A first attempt put the same steps into `preconfigopts` as one long shell line.
`eb-stack recipe check` refused it: a staged shell pipeline in a recipe is the kind of thing EasyBuild maintainers send back, and the check says to use a patch or an easyblock instead.
From release 0.11.1, `eb-stack` also names the steps of a conda build script that the generated recipe leaves out, so the gap shows up in the plan rather than in a failed job.

The third run got further, into `rgpot`, which builds a small Rust library with Cargo during configure:

```output
rgpot| error: failed to get `linkcell` as a dependency of package `rgpot_fastnlist v0.1.0`
rgpot| Caused by:
rgpot| failed to download from `https://index.crates.io/config.json`
rgpot| Caused by:
rgpot| [77] Problem with the SSL CA cert (path? access rights?)
       (error adding trust anchors from file: /etc/ssl/certs/ca-certificates.crt)
```

The node can reach the network, so the failure is the certificate path.
EESSI's own `cargo` and `curl` look for the certificate bundle where the EESSI compatibility layer keeps it, `/etc/ssl/certs/ca-certificates.crt`.
Red Hat-family systems keep it at `/etc/pki/tls/certs/ca-bundle.crt`, so any build that downloads crates fails on them.
`eb-local dev` already pointed `SSL_CERT_FILE` and `CARGO_HTTP_CAINFO` at the host's bundle; from release 3.8.1, builds do the same.
With an older `eb-local`, export them in the job script:

```bash
export SSL_CERT_FILE=/etc/pki/tls/certs/ca-bundle.crt
export CARGO_HTTP_CAINFO=$SSL_CERT_FILE
```

The two `export` lines print nothing.
They take effect in the next build the script starts.

The prefix did not change, so this run rebuilt eOn alone: the four dependencies were already installed in it.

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

A test summary says which tests failed, not why.
The why is in Meson's test log, `meson-logs/testlog.txt` in the build directory, and that directory is on the node-local disk.
To read it, build eOn once more by itself with the test output printed, and copy the log out from inside the test command, before `eb-local` removes a finished build's workspace:

```bash
eb-local examples/eon/easyconfigs/e/eOn/eOn-3.7.1-foss-2026.1.eb \
    --robot=examples/eon/easyconfigs --sourcepath=sources \
    --try-amend=testopts="test -C %(builddir)s/easybuild_obj --suite eon --print-errorlogs; cp %(builddir)s/easybuild_obj/meson-logs/testlog.txt $PWD/testlog.txt" \
    --ignore-test-failure --stop=test
```

`--stop=test` ends the build after the test step, so nothing is installed, and `--ignore-test-failure` lets it get there.
The log held three separate causes:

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

- Two tests need a Git checkout.
  `test_build_version` runs `git rev-parse HEAD`, and `test_relax_engine` wants a 40-digit revision in the version string.
  A release tarball has no Git metadata, so eOn writes `unknown` (seven characters) there.
  These are tests of how eOn is developed, not of what it computes.
- The rest is threads.
  Meson runs as many tests at once as there are cores, and each eOn process starts one OpenMP thread per core on top.
  A client asked to run on one thread showed 16; an optimisation summed in another order and took 22 more force calls; the slow tests ran out of time.

The recipe now says all three things, each with its reason in the package config:

```toml
pretestopts = "OMP_NUM_THREADS=1 "
testopts = "test -C %(builddir)s/easybuild_obj --suite eon --no-suite build --num-processes %(parallel)s"

[[build.patches]]
filename = "eOn-3.7.1_tarball-version-test.patch"
```

The patch lets `test_relax_engine` accept `unknown` as the revision and changes nothing else.
With one thread per test the same build passes 79 of 80 tests, and the one left is the test the patch fixes.
Leaving a test out or patching it is a decision for the recipe, written where the next maintainer reads it, never a `--ignore-test-failure` left in a build that installs.

The three lines above are lines 30, 33 and 113 to 114 of `eon-core.toml`, shown in full in Step 1.
The patch is nineteen lines:

```diff
Let the relax engine ABI test pass on a release tarball.
Without Git metadata client/get_version.py writes "unknown" for the
revision, so the version id holds "+git.unknown+feat." and not a
40-digit hash.

--- a/client/unit_tests/RelaxEngineAbiTest.cpp
+++ b/client/unit_tests/RelaxEngineAbiTest.cpp
@@ -317,7 +317,10 @@
   REQUIRE(git_pos != std::string::npos);
   const auto feat_pos = std::string(id).find("+feat.", git_pos);
   REQUIRE(feat_pos != std::string::npos);
-  REQUIRE(feat_pos - (git_pos + 5) == 40);
+  // A release tarball has no Git metadata; get_version.py then writes
+  // "unknown" in place of the 40-digit revision.
+  const auto revision = std::string(id).substr(git_pos + 5, feat_pos - (git_pos + 5));
+  REQUIRE((revision.size() == 40 || revision == "unknown"));
 }
 
 TEST_CASE("relax engine destroy NULL is a no-op", "[relax][abi]") {
```

Source: [`examples/eon/packages/patches/eOn-3.7.1_tarball-version-test.patch`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/patches/eOn-3.7.1_tarball-version-test.patch) in `easybuild-workflow-template`.

The fifth run passed the tests and failed the sanity check:

```output
== FAILED: Installation ended unsuccessfully: Sanity check failed: No '(RPATH)'
found in 'readelf -d' output for
.../software/eOn/3.7.1-foss-2026.1/lib/libreadcon_db.so
```

EESSI builds with [RPATH](../learners/reference.md#glossary): every library records where its dependencies live, so it loads the same ones whatever `LD_LIBRARY_PATH` says.
EasyBuild arranges that by putting wrappers for `gcc`, `g++` and `gfortran` first on `PATH`, and checks the result after installing.
`libreadcon_db.so` is a Rust library that eOn's Meson build hands to Cargo, and Cargo links with `rustc`'s default linker, `cc`, which has no wrapper.
EasyBuild's own Cargo easyblock has to deal with this as well and passes `-C linker=gcc` to `rustc`.
The Meson easyblock does not know a Cargo build is inside, so the recipe says it.
From release 0.11.1, `eb-stack` adds this line when it ports a recipe that builds Rust under another easyblock, and `eb-stack recipe lint` warns with `EB_RUST_LINKER_RPATH` when a recipe lacks it:

```toml
prebuildopts = 'RUSTFLAGS="-C linker=gcc" '
```

That is line 29 of `eon-core.toml`, and line 76 of the committed eOn easyconfig carries it.

This is the general shape of a mixed-language build in EasyBuild: each language's own build tool has to be pointed at the wrapped compilers, and the sanity check is what tells you one was missed.

The sixth run built and installed eOn, and then `eb-local` refused it:

```output
violation: avx512f x22931 in .../software/eOn/3.7.1-foss-2026.1/lib/libeonclib.so, first at 0x466e8a: vbroadcastsd zmm2,QWORD PTR [rip+0x6675dc]
violation: avx512f x2574 in .../software/eOn/3.7.1-foss-2026.1/lib/librgpot_pot.so, first at 0x98942: vbroadcastsd zmm0,QWORD PTR [rdi+0x50]
eb-local audit-isa: 97198 zmm instructions
eb-local audit-isa: 122561 instruction(s) beyond x86_64/amd/zen2 in 6 file(s)
eb-local: the ISA audit of .../software/eOn/3.7.1-foss-2026.1 for x86_64/amd/zen2 failed
```

After a `--cpu-target` build, `eb-local` disassembles what was installed and looks for instructions the target CPU does not have.
A zen2 core has no AVX-512, and a program that reaches one of these instructions there dies with an illegal instruction.
That is the failure the audit exists to catch: a build that picked up `-march=native` on a newer node, or a bundled library that ignored the compiler flags.

This is not that failure, and the way to tell is to ask which function each address lies in:

```bash
nm -C --defined-only -n lib/libeonclib.so | less    # the last symbol at or below 0x466e8a
```

```output
0000000000466e80 T eonc::pbc::N_AVX3::wrapMinimumImage(double*, unsigned long)
```

`N_AVX3` is one of the per-CPU copies that Highway's dynamic dispatch compiles of the same function; the library picks one after a CPU check when it starts.
The other reported addresses lie in `rgpot::simd::exp_fixed_n.avx512f` (a GCC `target_clones` copy), `minimage::fixed::avx512::fixed_many`, `linkcell::pairs::avx512_scan` and the `simd512` kernels of a Rust matrix library, all chosen the same way. eOn carries AVX-512 code on purpose and runs it where the CPU has it and nowhere else.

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

The workflow passes it to `eb-local --audit-allow` (release 3.14.0 and later), which adds the entry to the list of packages `eb-local` already knows to dispatch at run time.
The audit then prints these findings as `dispatch` and passes.
It still fails on a feature the file does not list, and on the same instructions in any other package the build installs, which `--no-audit` would not.
The file is part of the prefix identity, so adding it sends the build into a new prefix.

::: callout

### Downloads during a build

conda-forge's eOn build fetches Rust crates during the build, and so does this recipe.
An offline build site lists the crates as sources instead, which is how EasyBuild's Cargo easyblocks work, at the cost of a recipe several hundred lines longer.

:::

::: spoiler

### By hand

Add `--tmp-logdir` to the `eb` command so the session log goes to shared storage, and copy the build directory out in the job script's error path before Slurm removes the node-local disk.
EasyBuild keeps the session log but not the output of the command that failed; that is in the build directory, and the build directory disappears.

:::

## Step 6: check the build as a user would

The check rule starts a fresh shell, loads the module the way a user would, and runs `eonclient --features`.
Two things must hold: the executable on `PATH` resolves inside the new prefix, not to some other `eonclient` already installed, and its output matches `expected_output` exactly.
`eonclient --version` prints the date eOn was compiled, so no fixed `expected_output` matches the next build.
The feature list is fixed by the recipe, and it is what tells the core build from the metatomic one.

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

Metatomic is disabled and the LI-NEB solver is enabled, as the core variant's recipe asks.
`eonclient` 3.7.1 colours this list even when it is not writing to a terminal.
The fourth patch of the package config, `eOn-3.7.1_color-on-tty.patch`, stops that, so the `expected_output` in `examples/eon/core.yaml` is the plain list above, without colour escapes.

A job that runs eOn on a node of another CPU type needs the stack for that CPU.
`eessi-arch-guard` reloads EESSI for the node the job runs on when the inherited environment was loaded for a different one.
The workflow's jobs call it before they check the target.
In your own job scripts, keep the exit status:

```bash
if guard=$(eessi-arch-guard --shell --strict); then
    eval "$guard"
else
    echo "eessi-arch-guard failed with status $?" >&2
    exit 1
fi
```

[The guard episode](03-guarding-heterogeneous-jobs.md) shows what the guard prints in a job step.
Never write `eval "$(eessi-arch-guard --shell --strict)"`: the command substitution discards the exit status, and the job runs on with the wrong stack.

::: spoiler

### By hand

```bash
module purge
module use /cvmfs/software.eessi.io/init/modules
module load EESSI/2026.06    # or module load 2026 on Snellius
export MODULEPATH=$PREFIX/modules/all:$MODULEPATH
module load eOn/3.7.1-foss-2026.1
command -v eonclient     # check it is under $PREFIX
eonclient --features
```

The feature list above is what the last line prints for this build.
The step most often left out is the `command -v` check.
Without it, a broken install still passes when an older `eonclient` is on `PATH`.

:::

## Step 7: share it, with a record

A colleague on another cluster with the same EESSI version and [CPU target](../learners/reference.md#glossary) can use this build without rebuilding it.
`eb-local closure export` packs the new modules and their software trees into one archive and leaves out everything EESSI already provides.
The workflow's `ledger` rule does the export, then appends a record of the archive to a signed log whose entries are never changed, and writes an [inclusion proof](../learners/reference.md#glossary) beside the archive:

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

`sbatch` prints the one `Submitted batch job` line and returns.
The four keys of the `ledger` block are the ones `config.yaml` lists in a comment:

```yaml
# Optional settings for `snakemake ledger`: record the exported closure in an
# append-only signed log (RFC 9162) and write an inclusion proof beside it.
# ledger:
#   log: ""         # JSON Lines log, e.g. /project/stack/ledger/2026.06.jsonl
#   key: ""         # Ed25519 PKCS#8 PEM signing key, kept outside the log's directory
#   public_key: ""  # the matching public key, given to receivers
#   actor: ""       # who publishes, e.g. a team or site name
#   stack: "2026.06" # the stack the record names; the EESSI version by default
```

Source: [`config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/config.yaml) in `easybuild-workflow-template`, lines 40-47.

Change all four values.
`log` is created by the first record.
`key` and `public_key` are the key pair from "What you need", and the key has to be outside the directory of the log.

The step appends one entry for the archive to the log at `ledger.log` and writes the proof beside the archive; its own output goes to `ledger.log` in the run directory:

```output
appended record 0 id 7d34ae07829d6a50a626ce2149956fd3614fb9a95a8ae57ee59bc3964a9dda47; head size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71
tile log size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71 at /project/stack/ledger/2026.06.jsonl.tiles; 1 appended
checkpoint eb-stack-ledger/2026.06/2026 size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71 to /project/stack/ledger/2026.06.jsonl.tiles/checkpoint
wrote inclusion proof for record 0 id 7d34ae07829d6a50a626ce2149956fd3614fb9a95a8ae57ee59bc3964a9dda47 (head size 1 root 5c7bb7484b7c26cd1bab356320a4af70d87cec0400a2f502ef9ec00b01dd7d71) to .work/6347e37803ad279b4c82/closure.tar.zst.ledger-proof.json
OK: .work/6347e37803ad279b4c82/closure.tar.zst closure_id=91f135b27d95a5b5 modules=5 entries=848 expect=none sig=unsigned ledger=verified
```

The record is the ledger's first, so the tree has one leaf and its root is that record's hash.
The last line is the rule checking its own work: it verifies the archive against the proof it just wrote before it reports success.
`sig=unsigned` means the archive itself carries no signature; the ledger record and its proof are what a receiver checks.
Send the proof and `ledger.pub` with the archive.

The receiver checks the archive against the proof and the public key before importing it:

```bash
eb-local closure verify eon.tar.zst \
    --ledger-proof eon.tar.zst.ledger-proof.json --ledger-pubkey ledger.pub
eb-local closure import eon.tar.zst \
    --ledger-proof eon.tar.zst.ledger-proof.json --ledger-pubkey ledger.pub
```

```output
OK: eon.tar.zst closure_id=91f135b27d95a5b5 modules=5 entries=848 expect=none sig=unsigned ledger=verified manifest=ledger
imported closure 91f135b27d95a5b5 into /home/alice/eessi (mode=rewrite, imported=5, skipped=0, relocated=73, pycache_removed=53, elfs_checked=27)
```

Recorded with `eb-local` 3.17.2 on a compute node, on the archive and proof that the `ledger` rule wrote above, copied to the names shown.
`ledger=verified` says the proof and the key agree on this archive.
No `--project` was given, so the five modules went into the personal prefix `~/eessi`.
`relocated=73` counts the files and symbolic links in which the import rewrote the sender's prefix to that one.
Step 8 of [episode 12](12-user-request-lammps.md) shows `closure verify` and `closure import` with a signature in place of the proof.

::: spoiler

### By hand

```bash
tar -C "$PREFIX" -czf eon.tar.gz software/eOn software/quill software/CapnProto modules/all/eOn ...
sha256sum eon.tar.gz > eon.tar.gz.sha256
```

Step 8 of [episode 12](12-user-request-lammps.md) packs a module by hand and shows the output.
This copies the files and lists nothing that relates them.
Binaries, module files and Python bytecode embed the path, so the receiver has to extract into exactly the same one.
The checksum file says the archive arrived intact.
It says nothing about who made it or when.
Episode 6 covers the relocation problem in detail.

:::

## Step 8: publish into a shared tree and replace it safely

So far the build lives in a prefix named by its inputs, which nothing but the workflow knows about.
Users load software from a project tree.
The `publish` rule puts the verified build there:

```yaml
# config.local.yaml
publish:
  project: /project/team/eessi
```

```bash
sbatch --partition=YOUR_SERVICE_PARTITION --cpus-per-task=1 --time=04:00:00 \
    --wrap "pixi run submit publish --configfile config.local.yaml examples/eon/core.yaml site-threads.yaml"
```

Here too the terminal shows the one `Submitted batch job` line and nothing more.

`publish` is the last block of `config.yaml`:

```yaml
# Optional settings for `snakemake publish`: put the verified build into a
# shared project tree with `eb-local closure publish`. The first publication
# copies it there; a later one rebuilds beside the live tree with
# eb-staged-rebuild and exchanges the directories atomically.
# publish:
#   project: ""        # EESSI_PROJECT_INSTALL of the shared tree
#   ledger_config: ""  # optional eb-staged-rebuild --ledger-config JSON
```

Source: [`config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/config.yaml) in `easybuild-workflow-template`, lines 49-55.

Change `project` to your project directory.
`ledger_config` is optional; it names the JSON file that [the rebuild episode](05-safe-rebuilds-logs-and-provenance.md) shows.

The rule runs `eb-local closure publish`.
The first time, the module is not in the project tree yet, and `publish` copies the verified build there as `eb-local closure promote` does.
Nothing is rebuilt.

On a GPFS file system, use `eb-local` 3.9.0 or later.
EasyBuild leaves each install directory write-protected, and older releases stopped `promote` with `AccessDenied` while moving one into the project tree.
They also forced every rewritten file to disk one at a time, which GPFS answers in about a second each.

The first attempt at this step stopped before copying anything:

```output
eb-local: closure: import: required external path .../build/eOn/3.7.1/foss-2026.1/easybuild_obj/subprojects/readcon-db (from eOn/3.7.1-foss-2026.1:lib/libeonclib.so) does not exist
```

Before it copies a build, `promote` reads the run path of every library and refuses one that names a directory outside the [closure](../learners/reference.md#glossary) and outside EESSI. eOn's Meson build adds the build directory of its bundled `readcon-db` library to the installed run path as well as the build-time one.
The installed library still loads: `libreadcon_db.so` sits beside it and `$ORIGIN` finds it first.
Neither the sanity check nor the smoke check noticed.
But every installed library names a directory that was deleted with the build, and a copy on another system would search a path there that someone else may own.
The fix is a third patch, `eOn-3.7.1_install-rpath.patch`, which keeps that directory in the build-time run path, where eOn's tests need it, and out of the installed one.

::: spoiler

### examples/eon/packages/patches/eOn-3.7.1_install-rpath.patch

```diff
Keep the build tree of the bundled readcon-db out of the installed run path.
libreadcon_db is installed into libdir, which $ORIGIN covers; its build
directory was added to install_rpath as well, so every installed library
named a directory that is gone after the build.

--- a/client/meson.build
+++ b/client/meson.build
@@ -4,6 +4,9 @@
 # thirdparty/ stays beside sources for catch2 etc.
 _incdirs += [include_directories('thirdparty')]
 _runtime_rpath = []
+# Build-tree directories the tests need; installed binaries find the same
+# libraries in libdir through $ORIGIN.
+_build_only_rpath = []
 
 cmake = import('cmake')
 fs = import('fs')
@@ -1186,7 +1189,7 @@
     _readcon_db_inner = readcon_db_proj.get_variable('readcon_dep')
     _readcon_db_so = readcon_db_proj.get_variable('readcon_cargo')[0]
     _readcon_db_version = _readcon_db_inner.version()
-    _runtime_rpath += [fs.parent(_readcon_db_so.full_path())]
+    _build_only_rpath += [fs.parent(_readcon_db_so.full_path())]
     # full_path() in link_args is a string, so ninja has no edge to the
     # cargo target and a parallel link runs while that library is absent.
     # link_with is that edge on Unix. link.exe rejects a DLL (LNK1181 /
@@ -2376,7 +2379,7 @@
         link_depends: _ring_modules,
         cpp_args: _args,
         link_args: _linkargs,
-        build_rpath: ':'.join(_runtime_rpath),
+        build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
         install_rpath: _lib_install_rpath,
         install: true,
     )
@@ -2428,7 +2431,7 @@
     cpp_args: _args + ['-DEON_RELAX_ENGINE_BUILD'],
     link_with: _linkto,
     include_directories: _incdirs + [include_directories('.')],
-    build_rpath: ':'.join(_runtime_rpath),
+    build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
     install_rpath: _lib_install_rpath,
     install: true,
     gnu_symbol_visibility: 'inlineshidden',
@@ -2447,7 +2450,7 @@
         cpp_args: _args + ['-DRGPOT_MTA_ENGINE_BUILD', '-DEON_MTA_POT_BUILD'],
         link_with: [eclib, eoncbase],
         include_directories: _incdirs,
-        build_rpath: ':'.join(_runtime_rpath),
+        build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
         install_rpath: _lib_install_rpath,
         install: true,
         gnu_symbol_visibility: 'default',
@@ -2517,7 +2520,7 @@
     link_with: _linkto,
     cpp_args: [_args, '-w'],
     link_args: _linkargs,
-    build_rpath: ':'.join(_runtime_rpath),
+    build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
     install_rpath: _exe_install_rpath,
     pie: false,
     # Standalone pyeonclient wheels only need the extension + shared libs.
@@ -2854,7 +2857,7 @@
             'unit_tests/fixtures/cpmdc/cpmdc_fake_engine.cc',
             dependencies: [rgpot_dep, _coverage_schema_dep, capnp_dep],
             include_directories: _incdirs,
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             install: false,
         )
     endif
@@ -2914,7 +2917,7 @@
             link_with: test.get(0) == 'test_relax_engine'
             ? test_link + [eon_relax_engine]
             : test_link,
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
         )
         _test_prog = _test_exe
         _test_args = []
@@ -2970,7 +2973,7 @@
                 link_args: _linkargs,
                 dependencies: test_deps,
                 link_with: test_link,
-                build_rpath: ':'.join(_runtime_rpath),
+                build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             ),
             timeout: 60,
             env: _test_env,
@@ -2985,7 +2988,7 @@
             include_directories: _incdirs,
             cpp_args: test_args,
             link_with: test_link,
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             install: false,
         )
     endif
@@ -3038,7 +3041,7 @@
             include_directories: _incdirs,
             cpp_args: test_args,
             link_with: test_link,
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
         )
         _rgpot_test_env = environment()
         _rgpot_test_env.set(
@@ -3107,7 +3110,7 @@
                 cpp_args: test_args,
                 link_args: _linkargs,
                 link_with: test_link,
-                build_rpath: ':'.join(_runtime_rpath),
+                build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             )
             _rgpot_mpi_script = (
                 meson.project_source_root()
--- a/client/python/meson.build
+++ b/client/python/meson.build
@@ -128,7 +128,7 @@
         link_args: _linkargs,
         install: true,
         subdir: 'pyeonclient',
-        build_rpath: ':'.join(_runtime_rpath),
+        build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
         install_rpath: ':'.join(_runtime_rpath),
         gnu_symbol_visibility: 'hidden',
     )
@@ -148,7 +148,7 @@
             link_args: _linkargs,
             install: true,
             subdir: 'pyeonclient',
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             install_rpath: ':'.join(_runtime_rpath),
             gnu_symbol_visibility: 'hidden',
             limited_api: '3.12',
@@ -168,7 +168,7 @@
             link_args: _linkargs,
             install: true,
             subdir: 'pyeonclient',
-            build_rpath: ':'.join(_runtime_rpath),
+            build_rpath: ':'.join(_runtime_rpath + _build_only_rpath),
             install_rpath: ':'.join(_runtime_rpath),
             gnu_symbol_visibility: 'hidden',
         )
```

Source: [`examples/eon/packages/patches/eOn-3.7.1_install-rpath.patch`](https://github.com/stackhands/easybuild-workflow-template/blob/main/examples/eon/packages/patches/eOn-3.7.1_install-rpath.patch) in `easybuild-workflow-template`.

:::

A relocatable closure catches this class of mistake: one that stays hidden until the build is moved is caught on the first move, before anyone else depends on it.

To see a library's run path yourself:

```bash
readelf -d $PREFIX/software/eOn/3.7.1-foss-2026.1/lib/libeonclib.so | grep -E 'RPATH|RUNPATH'
```

For the eOn build of this episode the command prints one `RPATH` line of 12425 characters, too long to show here.
It has 136 entries: 45 start with `$ORIGIN`, 81 are under `/cvmfs/software.eessi.io`, and 10 are under the install prefix (the `lib` and `lib64` directories of eOn, quill, inih, Highway and CapnProto).
No entry names a build directory.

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

`"mode_used": "rewrite"` means the paths inside the build that named its prefix were rewritten to name the project tree.
The closure id is the one the ledger step printed, there cut to its first 16 characters: what was installed in the tree is what the ledger describes.

Later, the recipe changes: a patch, a newer dependency.
The workflow builds and checks the new version in a new prefix as before.
When it publishes, the module already exists in the project tree, and jobs may be running from it.
Overwriting the directory in place would change files under those jobs.
`eb-local closure publish` instead runs `eb-staged-rebuild`, which builds into a staging directory under its state root, on the same file system as the live directory, checks the stage, and exchanges the two directories in one `renameat2` call:

```output
eb-staged-rebuild: run 20261212-161823-866675 backend installpath generation /project/team/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/.eb-staged-rebuild/generations/20261212-161823-866675
   * [SUCCESS] eOn/3.7.1-foss-2026.1
eb-staged-rebuild: verify 20261212-161823-866675: pass (elf 0, references 0, modules 0, access 0); 11 ELF object(s); report /project/team/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/.eb-staged-rebuild/runs/20261212-161823-866675/verify.json
eb-staged-rebuild: swapped all/eOn/3.7.1-foss-2026.1.lua (rename-fallback)
eb-staged-rebuild: published module all/eOn/3.7.1-foss-2026.1.lua
eb-staged-rebuild: run 20261212-161823-866675 published 1 module(s)
```

The build ran in a hidden generation directory beside the live one.
`verify` then checked the stage before anything users see changed: that every library in it finds what it needs, that nothing in it names the build directory, that the module file loads, and that publishing would not change who may use the installation.
The directories were swapped after that.
`rename-fallback` says how: this run was on GPFS, which has no atomic exchange, as described below.

The first attempt at this replacement failed that last check, and nothing was swapped:

```output
eb-staged-rebuild: verify: access: eOn/3.7.1-foss-2026.1: the staged tree has mode 2555 and the live tree 2550; publishing would change what group and others may do
eb-staged-rebuild: verify failed; the live directory was not swapped. Fix the stage and resume 20261212-154208-666772, or resume it with --force to publish it anyway
```

That output is from release 3.3.1.
From release 3.4.0 `--force` does not publish past this check: a tree more open than the live one is published with `--prepare` and not otherwise, so the fix is the stage, as the next block shows.

The first publication had copied a build whose files the owner and the group could read and nobody else.
The rebuild ran under the project install's default umask, 002, and produced a tree anyone on the system could read.
Whether that matters depends on the site and the licence of what is installed; the point is that a replacement should not decide it by accident.
From release 3.14.1, `eb-local closure publish` reads the mode of the published installation and gives the rebuild the `--umask` that reproduces it, 027 here, and says so.

```output
eb-local: closure publish: the rebuild uses --umask=027, the access of /project/team/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/software/eOn/3.7.1-foss-2026.1
```

A third publication, with 3.14.1 and no `--umask` in `eb_options`, printed that line, passed `verify` with `access 0`, and left the installation directory `dr-xr-s---` as before.
Where a site wants different access for a new build, an `--umask` among `eb_options`, or an `eb-staged-rebuild run --prepare` program, states it on purpose.

The ledger gains a second record, and its tree a second leaf:

```output
appended record 1 id 84f9ca3822551d092132dc0cb99b4d72677a8b9ca89f81cbedc2704492e26ba9; head size 2 root 4495a0229d31c90c75228d15bf22dbc1dff7a1a819aafb8a8ae9f4f627ace814
OK: .work/0723bb5dc6448c633104/closure.tar.zst closure_id=230d51550d09b2f9 modules=5 entries=848 expect=none sig=unsigned ledger=verified
```

A job that started before the exchange keeps the files it has open, under the old directory's new hidden name.
A job that starts after it loads the new build.
If the new build turns out to be wrong:

```bash
eb-staged-rebuild rollback --state-root "$TREE/.eb-staged-rebuild" --latest
```

[Episode 11](11-fix-a-base-module-and-give-it-back.md) shows a `rollback` with its output.

::: spoiler

### By hand

```bash
export EESSI_PROJECT_INSTALL=/project/team/eessi
module load EESSI/2026.06
module load EESSI-extend/2026.06-easybuild
eb eOn-3.7.1-foss-2026.1.eb --robot=examples/eon/easyconfigs --rebuild
```

`--rebuild` removes the installed directory and builds into the same path.
For the length of the build, which for eOn is tens of minutes, the module points at a directory that is empty or half written, and every job that loads it in that window fails.
If the build fails, the old one is already gone.

:::

## Step 9: the same chain at site scale

So far the episode has built one package and its dependencies.
A site keeps hundreds.
`eb-pipeline` runs the same steps for a full stack from one site file: it reads the build order `eb-stack` writes, builds each line through `eb-local` or `eb-staged-rebuild`, keeps failed logs with `eb-keep-logs`, and publishes closures with ledger proofs.
Episodes 4 and 5 cover it.
The package config, catalog and stack policy from this episode are its inputs unchanged: `eb-pipeline run --package-plan` takes the directory `eb-stack package plan` wrote.

## What you have now

| Step | Tool | Kept in the repository |
|---|---|---|
| Port | `eb-stack package plan` | package config, stack policy, catalog, generated easyconfigs, lock |
| Order | `eb-stack stack order` | build order and input hashes |
| Build and check | workflow template, `eb-local` | site settings, variant files, prefix identity |
| Failure | `eb-keep-logs` | logs under `.work/` |
| Run | `eessi-arch-guard` | nothing: it runs in each job |
| Share | `eb-local closure`, `eb-stack ledger` | archive, signed log, proof |
| Publish | `eb-local closure publish`, `eb-staged-rebuild` | journal under the tree's state root |

Every line in the right-hand column is a file someone can read in a review.
That is the difference from the manual route, which in each step produces the same software and leaves the reasons in somebody's shell history.

:::: challenge
## Which digests change?

After the first failed build you add `sanity_check_paths` to the quill recipe through its package config and run `eb-stack stack order` again with `--hashes-out eon.hashes`.
Which of the five lines in `eon.hashes` have a new digest?
How many packages does the workflow then build, and why are the two numbers different?

::: solution
## Solution

Two digests change: quill's and eOn's.
A digest covers the recipe and the digests of everything it depends on.
The quill recipe changed, and eOn lists `('quill', '11.1.0')` among its dependencies. inih, Highway and CapnProto are `GCCcore` builds, which cannot depend on a `foss` build such as quill, so their lines stay as they were.

The workflow builds all five again.
It names the install prefix by a hash over the recipe, every dependency recipe under `robot_paths`, the target and the tool version.
One edited dependency recipe gives a new prefix, and a new prefix is empty.
The failed prefix stays where it was, with its logs.

The digests say what has to be rebuilt in a tree that is kept.
The prefix identity says which tree a build belongs to.

:::

::::

:::: challenge
## Which file gets the fix?

The first build stops with `Sanity check failed: no (non-empty) directory found at 'bin'` for quill.
A colleague opens the generated `quill-11.1.0-foss-2026.1.eb` under `bundles/eon-core/easyconfigs/` and starts to type `sanity_check_paths` into it.
Which file do you edit instead, where does the content of the fix come from, and what do you run next?

::: solution
## Solution

Edit `examples/eon/packages/quill.toml`, and make sure the catalog has an entry that applies it:

```toml
[build.easyconfig_parameters.sanity_check_paths]
files = ["include/quill/Frontend.h", "include/quill/Backend.h"]
dirs = ["include/quill"]
```

The easyconfig under `bundles/` is generated output, and the next plan writes it again.
A fix there is lost at the next run and leaves no record of why the check has that value.
The package config is the file a person writes and keeps.

The content comes from the conda-forge recipe, whose test already runs `test -f ${PREFIX}/include/quill/Frontend.h`: quill consists of headers alone, so there is no `bin/` to find.

Then run the `eon_plan` rule again (`pixi run maintain eon_plan --config variant=core`).
The regenerated recipe carries the check, and the next coordinator job builds into a new prefix.

:::

::::

## More commands for this problem

Two questions about a recipe that somebody else wrote and sent with a ticket.
Both commands were run with `eb-stack` 0.14.0, and every output block is what the command printed.

### Is this recipe well formed?

Save this recipe as `~/recipe-demo/greet-1.0-GCCcore-15.2.0.eb`.
The software does not exist; the file has four faults of the kind a reviewer of `easybuild-easyconfigs` sends back.

```python
easyblock = 'ConfigureMake'

name = 'greet'
version = '1.0'

homepage = 'https://example.org/greet'
description = "A program and a library that print a greeting."

toolchain = {'name': 'GCCcore', 'version': '15.2.0'}

source_urls = ['https://example.org/download']
sources = [SOURCE_TAR_GZ]
checksums = ['0000000000000000000000000000000000000000000000000000000000000000']

builddependencies = [('binutils', '2.45')]

dependencies = [
    ('zlib', '1.3.1'),
    ('zlib', '1.3.1'),
]

greeting = 'hello'
configopts = '--with-greeting=%s' % greeting

sanity_check_paths = {
    'files': ['bin/greet', 'lib/libgreet.so'],
    'dirs': ['include'],
}

sanity_check_commands = ['greet --version']

moduleclass = 'tools'
```

`recipe lint` reports style and review findings as JSON.
When `eb` is on `PATH` it also runs `eb --check-contrib` and adds what that finds; `EB_STACK_EB=none` leaves that out, so the output here is the same on a machine with no EasyBuild.

```bash
cd ~/recipe-demo
EB_STACK_EB=none eb-stack recipe lint greet-1.0-GCCcore-15.2.0.eb
```

```output
{
  "check_contrib": {
    "detail": "EB_STACK_EB=none: eb --check-contrib skipped; local easyconfig style checks still ran",
    "ran": false
  },
  "clean": false,
  "error_free": false,
  "maintainer_acceptability": [],
  "style": [
    {
      "code": "EB_DEP_DUPLICATE",
      "column": 5,
      "line": 19,
      "mechanical": false,
      "message": "duplicate entry ('zlib', '1.3.1') in dependencies (first on line 18)",
      "path": "greet-1.0-GCCcore-15.2.0.eb",
      "severity": "warning"
    },
    {
      "code": "EB_LOCAL_VAR_NAMING",
      "column": 1,
      "line": 22,
      "mechanical": false,
      "message": "'greeting' is not a generic easyconfig parameter; if it is a local variable rename it to 'local_greeting' (unless it is an extra option of the easyblock in use)",
      "path": "greet-1.0-GCCcore-15.2.0.eb",
      "severity": "error"
    },
    {
      "code": "EB_FMT_PERCENT",
      "column": 14,
      "line": 23,
      "mechanical": false,
      "message": "%-formatting of a string literal; use an f-string instead (e.g. f'lib/libfoo.{SHLIB_EXT}') and keep %(...)s templates as they are. `'--with-greeting=%s' % greeting` becomes `f'--with-greeting={greeting}'`",
      "path": "greet-1.0-GCCcore-15.2.0.eb",
      "severity": "warning"
    },
    {
      "code": "EB_SHLIB_HARDCODED",
      "column": 28,
      "line": 26,
      "mechanical": false,
      "message": "hardcoded '.so'; use SHLIB_EXT in an f-string (e.g. f'lib/libfoo.{SHLIB_EXT}')",
      "path": "greet-1.0-GCCcore-15.2.0.eb",
      "severity": "warning"
    }
  ]
}
error: 1 style errors (4 findings in total), 0 maintainer-acceptability errors
```

There are four findings, each with its line and column.
The one of severity `error` is the variable `greeting`, which EasyBuild would take for an unknown parameter, and it makes the exit status 1.
The last line goes to standard error, so a pipe gets the JSON alone:

```bash
EB_STACK_EB=none eb-stack recipe lint greet-1.0-GCCcore-15.2.0.eb 2>/dev/null | jq -r '.style[] | [.line, .severity, .code] | @tsv'
```

```output
19	warning	EB_DEP_DUPLICATE
22	error	EB_LOCAL_VAR_NAMING
23	warning	EB_FMT_PERCENT
26	warning	EB_SHLIB_HARDCODED
```

`recipe check`, in step 2 above, asks another question: whether the dependencies exist and the checksums have the right form.

::: spoiler

### By hand

The first line used EasyBuild 5.4.2.
With EasyBuild loaded, its own style check covers the line-length and whitespace codes, and `flake8` covers the Python ones:

```bash
eb --check-contrib greet-1.0-GCCcore-15.2.0.eb
flake8 --max-line-length 120 greet-1.0-GCCcore-15.2.0.eb
```

```output
...
ERROR: Failed to process easyconfig /home/alice/recipe-demo/greet-1.0-GCCcore-15.2.0.eb: Use of 1 unknown easyconfig parameters detected in greet-1.0-GCCcore-15.2.0.eb: greeting
If these are just local variables please rename them to start with 'local_', or try using --fix-deprecated-easyconfigs to do this automatically.
For more information, see https://docs.easybuild.io/easyconfig-files-local-variables/ .
...
```

EasyBuild stops at the variable `greeting` and exits 1 before its style check starts.
With the variable renamed to `local_greeting`, the same command passes its style check and its checksum check.
`flake8` was not installed on that machine, so the second line was not run.
`flake8` reads the file as Python with no knowledge of EasyBuild, so it reports `SOURCE_TAR_GZ` as an undefined name.
The duplicate dependency, the `local_` prefix and the hard-coded `.so` are review conventions and tests of the `easybuild-easyconfigs` repository; by hand you find them by reading.

:::

### Which easyblock does a name get?

A recipe with no `easyblock` line gets the class that EasyBuild derives from the software name.
`recipe easyblock` prints that class name:

```bash
eb-stack recipe easyblock GROMACS
eb-stack recipe easyblock netCDF-Fortran
```

```output
EB_GROMACS
EB_netCDF_minus_Fortran
```

A dash in the name becomes `_minus_`.
If no easyblock of that name exists, the recipe has to name a generic one, as the `greet` recipe does with `ConfigureMake`.

::: spoiler

### By hand

With EasyBuild 5.4.2.
With EasyBuild loaded, list the easyblocks it has and search for the name:

```bash
eb --list-easyblocks | grep -i -E 'gromacs|netcdf'
```

```output
|   |   |-- EB_GROMACS
|   |   |-- EB_netCDF
|   |-- EB_netCDF_minus_Fortran
|   |   |-- EB_netcdf4_minus_python
|   |   |-- EB_netcdf4_minus_python
```

The lines are cut from a tree, so each starts with the marks of its depth, and `EB_netcdf4_minus_python` is in it twice.
The list has the classes that exist.
It does not say which name a new package would get; that rule is `encode_class_name` in the EasyBuild framework.

:::

### What do the templates of a recipe expand to?

A recipe writes `%(namelower)s` or `%(version_major_minor)s` and EasyBuild fills them in.
`recipe templates` prints the values for one name and version:

```bash
eb-stack recipe templates --name greet --version 1.0
```

```output
{
  "arch": "x86_64",
  "bitbucket_account": "greet",
  "github_account": "greet",
  "name": "greet",
  "nameletter": "g",
  "nameletterlower": "g",
  "namelower": "greet",
  "toolchain_name": "system",
  "toolchain_version": "",
  "version": "1.0",
  "version_major": "1",
  "version_major_minor": "1.0",
  "version_minor": "0",
  "versionsuffix": ""
}
```

These are the values that depend on name and version alone; the toolchain is taken as `system`.

::: spoiler

### By hand

With EasyBuild loaded, `eb --avail-easyconfig-templates` lists every template with its meaning, and you work out the values yourself.

:::

### Which findings can be fixed mechanically?

`recipe format` wraps lines longer than 120 characters and leaves every other finding to the author.
With `--dry-run` it writes nothing:

```bash
eb-stack recipe format greet-1.0-GCCcore-15.2.0.eb --dry-run
```

```output
greet-1.0-GCCcore-15.2.0.eb: rewritten=0 remaining=4
greet-1.0-GCCcore-15.2.0.eb:19:5: EB_DEP_DUPLICATE duplicate entry ('zlib', '1.3.1') in dependencies (first on line 18)
greet-1.0-GCCcore-15.2.0.eb:22:1: EB_LOCAL_VAR_NAMING 'greeting' is not a generic easyconfig parameter; if it is a local variable rename it to 'local_greeting' (unless it is an extra option of the easyblock in use)
greet-1.0-GCCcore-15.2.0.eb:23:14: EB_FMT_PERCENT %-formatting of a string literal; use an f-string instead (e.g. f'lib/libfoo.{SHLIB_EXT}') and keep %(...)s templates as they are. `'--with-greeting=%s' % greeting` becomes `f'--with-greeting={greeting}'`
greet-1.0-GCCcore-15.2.0.eb:26:28: EB_SHLIB_HARDCODED hardcoded '.so'; use SHLIB_EXT in an f-string (e.g. f'lib/libfoo.{SHLIB_EXT}')
```

No line of the `greet` recipe is too long, so `rewritten=0`, and the four findings of `recipe lint` remain, each as `FILE:LINE:COLUMN`.

::: spoiler

### By hand

```bash
awk 'length > 120 { print FILENAME ":" FNR ": " length }' greet-1.0-GCCcore-15.2.0.eb
```

It prints nothing: no line of the recipe is longer than 120 characters.
That finds the long lines; breaking one inside a list or a string so that it stays valid Python is by hand.

:::

### Which compilers belong to a toolchain generation?

A recipe built with `foss/2026.1` may depend on software built with `GCCcore/15.2.0`, because both are members of one generation.
`recipe hierarchy` prints the generations `eb-stack` knows, as JSON:

```bash
eb-stack recipe hierarchy | jq -r '.generations[] | [.parent.name + "/" + .parent.version, (.members | map(.name + (if .version == "" then "" else "/" + .version end)) | join(" "))] | @tsv'
```

```output
foss/2023b	system GCCcore/13.2.0 GCC/13.2.0 gfbf/2023b gompi/2023b foss/2023b
foss/2024a	system GCCcore/13.3.0 GCC/13.3.0 gfbf/2024a gompi/2024a foss/2024a
foss/2025a	system GCCcore/14.2.0 GCC/14.2.0 gfbf/2025a gompi/2025a foss/2025a
foss/2025b	system GCCcore/14.3.0 GCC/14.3.0 gfbf/2025b gompi/2025b foss/2025b
foss/2026.1	system GCCcore/15.2.0 GCC/15.2.0 gfbf/2026.1 gompi/2026.1 foss/2026.1
```

Each line is a generation, named by its largest toolchain, with its members from the smallest up.

::: spoiler

### By hand

With EasyBuild 5.4.2.
With EasyBuild loaded, ask it for the members of one toolchain:

```bash
eb --list-toolchains | grep -E 'foss|gfbf|gompi'
eb --search '^foss-2026.1.eb'
```

```output
	cgompi: Clang, GCC, OpenMPI
	foss: BLACS, FFTW, GCC, OpenBLAS, OpenMPI, ScaLAPACK
	fosscuda: BLACS, CUDA, FFTW, GCC, OpenBLAS, OpenMPI, ScaLAPACK
	gfbf: FFTW, FlexiBLAS, GCC
	gompi: GCC, OpenMPI
	gompic: CUDA, GCC, OpenMPI
	lfoss: BLACS, FFTW, FlexiBLAS, OpenMPI, ScaLAPACK, llvm-compilers
	rfoss: BLACS, FFTW, FlexiBLAS, OpenMPI, ScaLAPACK, rocm-compilers
...
 * /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen5/software/EasyBuild/5.4.2/easybuild/easyconfigs/f/foss/foss-2026.1.eb
```

The `grep` also matches `fosscuda`, `lfoss` and the other names that hold one of the three words, and the `...` stands for three lines EasyBuild printed about its index.
The first names the components of each toolchain, and the versions are in the dependencies of the `foss-2026.1.eb` the second finds.

:::

### Which site file templates does `eb-local` have?

Step 3 installs a site file from a template.
`site list` prints the templates built into the program and the placeholders each one asks for:

```bash
eb-local site list
```

```output
slurm        placeholders: node_local_root, node_local_mount, node_local_fstype, shared_scratch, partition
workstation  placeholders: prefix
```

There are two: `slurm`, which needs the node-local storage and the partition of your cluster, and `workstation`, which needs a prefix alone.
`eb-local site show slurm` prints the file a template would write.

::: spoiler

### By hand

The templates are compiled into the program, so by hand you read them in the source:

```bash
git clone https://github.com/stackhands/eb-local.git
ls eb-local/src/sites eb-local/examples/sites
```

`src/sites` holds the two built-in templates, and `examples/sites` a worked site file.

:::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html)
- [`eb-stack` package bundles](https://eb-stack.rgoswami.me/reference/package-bundles.html)
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`easybuild-workflow-template` reference](https://stackhands.github.io/easybuild-workflow-template/reference/index.html)
- [`eb-keep-logs` command reference](https://stackhands.github.io/eb-keep-logs/reference/cli.html)
- [`eessi-arch-guard` command reference](https://stackhands.github.io/eessi-arch-guard/reference/cli.html)
- [`eb-staged-rebuild` command reference](https://stackhands.github.io/eb-staged-rebuild/reference/cli.html)

::: keypoints
- A foreign recipe is ported from facts it records; the decisions it cannot carry go in a package config that a person writes and keeps.
- `eb-stack` stops and names what is missing rather than choosing a version or a provider for you.
- A variant that changes dependencies is its own package config and its own small workflow file; its prefix never collides with the first build's.
- The workflow builds and checks as batch jobs, keeps failure logs, and writes nothing long-running on a login node.
- A closure with a ledger proof says who made an archive and when; a staged rebuild replaces a live installation without breaking running jobs.

:::
