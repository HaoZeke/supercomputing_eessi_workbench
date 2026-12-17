---
title: "A user request: LAMMPS with an extra package"
teaching: 50
exercises: 20
---

::: questions
- A requester needs one pair style that the LAMMPS in the stack was built without.
  Do you have to rebuild LAMMPS?
- What do you do when the build fails twice for reasons that have nothing to do with LAMMPS?

:::

::: objectives
- Find out which packages an installed LAMMPS has, and why one is missing, from the module's own files.
- Write an easyconfig that builds one LAMMPS package as a plugin for the installed LAMMPS.
- Build it into a project prefix with `eb-local` in one job, and find the cause of a failed build in the log that the job leaves.
- Run the requester's input with the plugin, on one process and on two.
- Pack the installed module into a signed archive, check it, and import it under another prefix.
- Do each step by hand, with `eb` and `module` alone, and for the archive with `tar`, `sha256sum`, `ssh-keygen` and `patchelf`.

:::

[The GROMACS request](08-user-request-gromacs-plumed.md) took 75 minutes on a full node, because a variant of GROMACS means building GROMACS.
This request is smaller, and it is the more common kind.
Somebody has a machine-learned potential in the UF3 format and an input file that starts `pair_style uf3 3`.
The LAMMPS module in EESSI stops at that line.
LAMMPS can load a pair style from a shared object at run time, so the answer here is four source files compiled in two seconds, not a second LAMMPS.

The commands below were run on a one-node Slurm cluster with a Zen 5 CPU on 11 December 2026.
The tools were `eb-local` 3.13.0, EasyBuild 5.4.2 from EESSI-extend, EESSI 2025.06 and LAMMPS 22Jul2025_update4.
Paths, user names, the host name and job numbers are replaced; outputs are otherwise as printed.
EasyBuild wraps its messages at 80 columns, and the replaced paths are shorter than the real ones, so some lines break earlier than 80.

## What you need

- `eb-local` 3.15.1 on `PATH` ([Setup](../learners/setup.md)).
- A Slurm cluster with EESSI 2025.06 mounted.
  EESSI 2026.06, which the other episodes use, has no LAMMPS module yet.
- An existing setgid (`chmod g+s`) project directory your group can write, for the install prefix.
  The commands use `/project/mygroup/eb-overlay` in its place.
- For the By hand blocks of Step 8: `zstd`, `ssh-keygen` and `patchelf`.
  The recording used patchelf 0.19.2.
- About three minutes on two cores for the build.
- No file from a repository and no result of an earlier episode.
  The three files of the recipe are shown in full in Step 2, the input comes out of EESSI in Step 1, and the job script is in Step 4.

`eb-local` builds on EESSI 2026.06 unless told otherwise.
Three variables select the older stack, and they go into every shell and job script of this episode:

```bash
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
```

The two lines print nothing.
`eb-local config --check` prints each value with the place it came from.
These are the lines that differ from the defaults:

```bash
eb-local --project /project/mygroup/eb-overlay config --check
```

```output
...
project                      /project/mygroup/eb-overlay   [option --project]
stack.module                 EESSI/2025.06   [environment EB_LOCAL_STACK_MODULE]
stack.extend                 EESSI-extend/2025.06-easybuild   [environment EB_LOCAL_STACK_EXTEND]
...
build.allocation_hint        salloc -p cpu -n 4 -t 01:00:00   [site /etc/eb-local/site.toml:8]
...
storage.mode                 local   [site /etc/eb-local/site.toml:5]
...
```

The last two lines come from the site file, which the administrators of this cluster installed.
It is this:

```toml
# Site file of the cluster this episode was recorded on: one node, and no
# mount of the node disk for each job. Builds use TMPDIR, which the site
# points at the node disk.
[storage]
mode = "local"

[build]
allocation_hint = "salloc -p cpu -n 4 -t 01:00:00"
```

This cluster has one node and does not mount a disk for each job, so `storage.mode = "local"` tells `eb-local` to make its build space under `TMPDIR`.
On a cluster with a node-local mount for each job the site file names that mount, as in [the eb-local episode](02-user-builds-with-eb-local.md).
Then ask whether anything stops a build:

```bash
eb-local --project /project/mygroup/eb-overlay doctor
```

```output
ok   eb-local 3.13.0
ok   site file /etc/eb-local/site.toml
ok   builds use a private workspace on this workstation's local disk
ok   installs go to /project/mygroup/eb-overlay: a project install, prefix from option --project
ok   no other EESSI or EasyBuild install variable is set in this shell
ok   `eb-local eb` sources /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
ok   `eb-local eb` exports EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay, the project selected by configuration
...
warn rtrash is not on PATH: clean and uninstall remove nothing unless given --delete

Nothing above stops a build.
```

## Step 1: is it already there?

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
module -t avail LAMMPS
```

```output
/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/modules/all:
LAMMPS/22Jul2025_update4-foss-2025a-kokkos
LAMMPS/22Jul2025_update4-foss-2025b-kokkos
LAMMPS/22Jul2025-foss-2024a-kokkos
```

Three LAMMPS builds, all with Kokkos.
The 2026.06 tree for this CPU has none:

```bash
ls /cvmfs/software.eessi.io/versions/2026.06/software/linux/$EESSI_SOFTWARE_SUBDIR/software/ | grep -ci lammps
```

```output
0
```

Take the newest release with the older of its two toolchains, and list what it was built with:

```bash
module load LAMMPS/22Jul2025_update4-foss-2025a-kokkos
command -v lmp
lmp -h | sed -n '/^Installed packages/,/^List of individual/p'
```

```output
/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/bin/lmp
Installed packages:

AMOEBA APIP ASPHERE ATC AWPMD BOCS BODY BPM BROWNIAN CG-DNA CG-SPICA CLASS2 
COLLOID COLVARS COMPRESS CORESHELL DIELECTRIC DIFFRACTION DIPOLE DPD-BASIC 
DPD-MESO DPD-REACT DPD-SMOOTH DRUDE EFF ELECTRODE EXTRA-COMPUTE EXTRA-DUMP 
EXTRA-FIX EXTRA-MOLECULE EXTRA-PAIR FEP GRANULAR H5MD INTERLAYER KIM KOKKOS 
KSPACE LATBOLTZ LEPTON MACHDYN MANIFOLD MANYBODY MC MDI MEAM MGPT MISC ML-IAP 
ML-PACE ML-POD ML-RANN ML-SNAP MOFFF MOLECULE MOLFILE NETCDF OPENMP OPT ORIENT 
PERI PHONON PLUGIN PLUMED POEMS PTM PYTHON QEQ QTB REACTION REAXFF REPLICA 
RHEO RIGID SCAFACOS SHOCK SMTBQ SPH SPIN SRD TALLY UEF VORONOI VTK YAFF 
```

Five `ML-` packages are there and `ML-UF3` is not.
`PLUGIN` is, which matters in a moment.
The installed module carries an example for the missing package, so the request can be reproduced without the requester's files:

```bash
mkdir -p ~/uf3-test && cd ~/uf3-test
cp "$EBROOTLAMMPS"/examples/PACKAGES/uf3/in.uf3.Nb "$EBROOTLAMMPS"/examples/PACKAGES/uf3/Nb.uf3 .
lmp -in in.uf3.Nb -log none
```

```output
...
Created 128 atoms
  using lattice units in orthogonal box = (0 0 0) to (13.202 13.202 13.202)
  create_atoms CPU = 0.000 seconds
ERROR: Unrecognized pair style 'uf3' is part of the ML-UF3 package which is not enabled in this LAMMPS binary.
For more information see https://docs.lammps.org/err0010 (src/force.cpp:275)
Last input line: pair_style uf3 3
```

That is the ticket, reproduced.
The input file is short, and it is the test for the rest of the episode:

```text
# Demonstrate UF3 W potential

# # ============= Initialize simulation

variable        nsteps index 100
variable        nrep equal 4
variable        a equal 3.3005
units           metal

# generate the box and atom positions using a BCC lattice

variable        nx equal ${nrep}
variable        ny equal ${nrep}
variable        nz equal ${nrep}

boundary        p p p

lattice         bcc $a
region          box block 0 ${nx} 0 ${ny} 0 ${nz}
create_box      1 box
create_atoms    1 box

mass            1 92.906

# # ============= set pair style

pair_style      uf3 3
pair_coeff      * * Nb.uf3 Nb


# # ============= Setup output

thermo          10
thermo_modify   norm yes

# # ============= Set up NVE run

timestep        0.5e-3
neighbor        1.0 bin
neigh_modify    once no every 1 delay 0 check yes

# # ============= Run MD

velocity        all create 300.0 2367804 loop geom
fix             1 all nve
run             ${nsteps}
```

`Nb.uf3`, the potential for niobium, is 136 lines of spline coefficients beside it.

Why is the package missing?
The recipe that built the module is in the module's `easybuild/` directory:

```bash
grep -n "ML-" "$EBROOTLAMMPS"/easybuild/LAMMPS-22Jul2025_update4-foss-2025a-kokkos.eb
```

```output
143:    'ML-IAP',
144:    'ML-PACE',
145:    'ML-POD',
146:    'ML-RANN',
147:    'ML-SNAP',
148:    'ML-UEF3',
186:# - ML-HDNNP (requires N2P2)
187:# - ML-QUIP
```

Line 148 says `ML-UEF3`.
LAMMPS has a package `ML-UF3` and a package `UEF`, and no `ML-UEF3`.
The build log of the module, also in that directory, shows what reached CMake:

```bash
log=$(ls "$EBROOTLAMMPS"/easybuild/easybuild-LAMMPS-*.log.bz2)
bzcat "$log" | grep -a -o -e "-DPKG_ML-[A-Z0-9]*=[a-z]*" | sort -u
```

```output
-DPKG_ML-IAP=on
-DPKG_ML-PACE=on
-DPKG_ML-POD=on
-DPKG_ML-RANN=on
-DPKG_ML-SNAP=on
-DPKG_ML-UEF3=on
```

CMake accepts a `-D` option for a variable that no project file reads, so the misspelled option switched nothing on and the build passed.
The durable fix is one word in that recipe, and a rebuild of LAMMPS by the people who maintain the stack.
Report it to them.
The requester still has a deadline, and a LAMMPS rebuild is a long build for one pair style.

The `PLUGIN` package is the short route.
A LAMMPS that has it loads every file named `*plugin.so` from the directories in `LAMMPS_PLUGIN_PATH` when it starts.
Nothing is loaded yet:

```bash
echo "plugin list" | lmp -log none
```

```output
...
Currently loaded plugins: 0
...
```

A plugin is compiled against the headers of the LAMMPS that will load it.
Check which ones the module has:

```bash
ls "$EBROOTLAMMPS"/include/lammps | wc -l
ls "$EBROOTLAMMPS"/include/lammps/pair.h "$EBROOTLAMMPS"/include/lammps/lammpsplugin.h "$EBROOTLAMMPS"/include/lammps/version.h "$EBROOTLAMMPS"/include/lammps/math_const.h
```

```output
41
ls: cannot access '/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/include/lammps/lammpsplugin.h': No such file or directory
ls: cannot access '/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/include/lammps/version.h': No such file or directory
ls: cannot access '/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/include/lammps/math_const.h': No such file or directory
/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/include/lammps/pair.h
```

The module installs 41 headers.
`pair.h` is among them; `lammpsplugin.h`, `version.h` and `math_const.h`, which the plugin also needs, are not.
So the build needs the LAMMPS source tree of the same release for the rest.

## Step 2: write the recipe

Make a directory and put three files in it.

```bash
mkdir ~/lammps-uf3 && cd ~/lammps-uf3
```

The line prints nothing.
The first is `uf3plugin.cpp`.
It is the one piece of new code: a function that LAMMPS calls when it loads the shared object, which registers the name `uf3` with a function that makes a `PairUF3`.

```cpp
// Registers pair style uf3, from the ML-UF3 package, with a LAMMPS that has
// the PLUGIN package and was built without ML-UF3.

#include "lammpsplugin.h"
#include "version.h"

#include "pair_uf3.h"

using namespace LAMMPS_NS;

static Pair *pair_uf3_creator(LAMMPS *lmp)
{
  return new PairUF3(lmp);
}

extern "C" void lammpsplugin_init(void *lmp, void *handle, void *regfunc)
{
  lammpsplugin_t plugin;
  lammpsplugin_regfunc register_plugin = (lammpsplugin_regfunc) regfunc;

  plugin.version = LAMMPS_VERSION;
  plugin.style = "pair";
  plugin.name = "uf3";
  plugin.info = "ML-UF3 pair style built as a plugin";
  plugin.author = "LAMMPS developers (ML-UF3 package)";
  plugin.creator.v1 = (lammpsplugin_factory1 *) &pair_uf3_creator;
  plugin.handle = handle;
  (*register_plugin)(&plugin, lmp);
}
```

The second is `CMakeLists.txt`.
It compiles that file with the three source files of the ML-UF3 package into one shared object.

```cmake
# Builds the ML-UF3 package of LAMMPS as a plugin for an installed LAMMPS of
# the same release. This file and uf3plugin.cpp go into src/ML-UF3 of the
# LAMMPS source tree, beside pair_uf3.cpp.
cmake_minimum_required(VERSION 3.16)
project(uf3plugin VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# What the installed LAMMPS was compiled with: MPI, OpenMP and 64-bit counters.
find_package(MPI REQUIRED COMPONENTS CXX)
find_package(OpenMP REQUIRED COMPONENTS CXX)
set(LAMMPS_HEADER_DIR "" CACHE PATH "include/lammps of the installed LAMMPS")
if(NOT EXISTS ${LAMMPS_HEADER_DIR}/pair.h)
  message(FATAL_ERROR "Set LAMMPS_HEADER_DIR to include/lammps of the installed LAMMPS")
endif()

# Headers the installation does not have come from the source tree.
get_filename_component(LAMMPS_SOURCE_DIR ${PROJECT_SOURCE_DIR}/.. ABSOLUTE)

add_library(uf3plugin MODULE uf3plugin.cpp pair_uf3.cpp
  uf3_bspline_basis2.cpp uf3_bspline_basis3.cpp)
target_compile_definitions(uf3plugin PRIVATE LAMMPS_SMALLBIG LAMMPS_OMP_COMPAT=4)
target_link_libraries(uf3plugin PRIVATE MPI::MPI_CXX OpenMP::OpenMP_CXX)
# The installed headers come first.
target_include_directories(uf3plugin PRIVATE
  ${LAMMPS_HEADER_DIR} ${LAMMPS_SOURCE_DIR})
set_target_properties(uf3plugin PROPERTIES PREFIX "" SUFFIX ".so"
  LINK_FLAGS "-rdynamic")

install(TARGETS uf3plugin LIBRARY DESTINATION lib/lammps/plugins)
```

`LAMMPS_SMALLBIG` and `LAMMPS_OMP_COMPAT=4` are on the compile lines in the build log of the installed LAMMPS.
The first fixes the integer sizes of atom counts and time steps, and a plugin has to agree with the program about those.
The include order puts the 41 installed headers in front of the source tree, so a header the module has wins over the copy in the tarball.

The third is the easyconfig, `LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb`.

```python
easyblock = 'CMakeMake'

name = 'LAMMPS-UF3-plugin'
version = '22Jul2025_update4'

homepage = 'https://docs.lammps.org/Packages_details.html#pkg-ml-uf3'
description = """Pair style uf3 from the ML-UF3 package of LAMMPS, built as a
plugin for the LAMMPS module of the same release, which has the PLUGIN package
and lacks ML-UF3."""

toolchain = {'name': 'foss', 'version': '2025a'}
toolchainopts = {'openmp': True, 'usempi': True}

# the same source archive, with the same checksum, as the installed LAMMPS
source_urls = ['https://github.com/lammps/lammps/archive/']
# -m: extracted files get the time of extraction, not the time in the archive
sources = [{'filename': 'stable_%(version)s.tar.gz', 'extract_cmd': 'tar -xzmf %s'}]
# a file that is not a patch is copied into the named directory of the source tree
patches = [
    ('CMakeLists.txt', 'src/ML-UF3'),
    ('uf3plugin.cpp', 'src/ML-UF3'),
]
checksums = [
    {'stable_22Jul2025_update4.tar.gz': '411088d9c03339e025f6a975e0a5741bb9e3f351cc39eda220ab22ac318fe2fb'},
    {'CMakeLists.txt': '1bc1c77e6fa6207e57327d55de007262873eb4a3ce45244df5b888f850ba6b31'},
    {'uf3plugin.cpp': 'aeb4c7d0ad34bcb028fcff50fb9e0e239d5854c450c0b5d267c72705a5ff116e'},
]

builddependencies = [('CMake', '3.31.3')]
dependencies = [('LAMMPS', version, '-kokkos')]

srcdir = 'src/ML-UF3'
configopts = '-DLAMMPS_HEADER_DIR=$EBROOTLAMMPS/include/lammps'

sanity_check_paths = {
    'files': ['lib/lammps/plugins/uf3plugin.so'],
    'dirs': [],
}
# lmp loads each *plugin.so in LAMMPS_PLUGIN_PATH when it starts
sanity_check_commands = ["echo plugin list | lmp -log none | grep -w uf3"]

modextrapaths = {'LAMMPS_PLUGIN_PATH': 'lib/lammps/plugins'}

moduleclass = 'chem'
```

Read it against the recipe of the installed LAMMPS.

- The source is the same archive with the same checksum as in the installed recipe.
- A `patches` entry that is not a patch file is copied into the named directory of the source tree.
  That puts the two new files beside `pair_uf3.cpp`.
- `dependencies` names the installed LAMMPS, so the module of the plugin loads it, and the robot finds it in EESSI and builds nothing for it.
- `modextrapaths` adds the plugin directory to `LAMMPS_PLUGIN_PATH` in the module file.
  The requester loads one module and changes nothing in the input.
- `sanity_check_commands` starts the installed `lmp` with the new module loaded and looks for `uf3` in its plugin list.
  A plugin that compiles and does not load fails the build.
- `extract_cmd` with `tar -m` and the `configopts` line are there because of two failed builds; Steps 4b and 4c tell why.

The checksum of the archive is on line 29 of the installed recipe:

```bash
grep -n -A2 "^source_urls\|stable_22Jul2025_update4.tar.gz" "$EBROOTLAMMPS"/easybuild/LAMMPS-22Jul2025_update4-foss-2025a-kokkos.eb
```

```output
21:source_urls = [GITHUB_LOWER_SOURCE]
22-sources = ['stable_%(version)s.tar.gz']
...
29:    {'stable_22Jul2025_update4.tar.gz': '411088d9c03339e025f6a975e0a5741bb9e3f351cc39eda220ab22ac318fe2fb'},
...
```

The two checksums of the copied files are yours to compute:

```bash
ls
sha256sum CMakeLists.txt uf3plugin.cpp
```

```output
CMakeLists.txt
LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb
uf3plugin.cpp
1bc1c77e6fa6207e57327d55de007262873eb4a3ce45244df5b888f850ba6b31  CMakeLists.txt
aeb4c7d0ad34bcb028fcff50fb9e0e239d5854c450c0b5d267c72705a5ff116e  uf3plugin.cpp
```

## Step 3: ask what a build would do

```bash
eb-local --project /project/mygroup/eb-overlay --explain LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb --robot=/home/alice/lammps-uf3
```

```output
# eb-local --explain: the script a build runs, with its environment and arguments. Nothing was created or run.
# Installs as a project install into /project/mygroup/eb-overlay (prefix from option --project).
# Checks first: a private workspace on this workstation's local disk,
#   and a prefix, sources and logs that are not on shared or node-local scratch.
# W is a new private workspace eb-local makes there; it is removed after a good build.
# The script gets this environment without the install variables and BASH_ENV ENV SHELLOPTS BASHOPTS LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT,
# and with these:
export WORKING_DIR="$W/source-index"
export TMPDIR="$W/tmp"
export TMP="$W/tmp"
export TEMP="$W/tmp"
export EASYBUILD_BUILDPATH="$W/build"
export EASYBUILD_TMPDIR="$W/tmp"
export XDG_CACHE_HOME="$W/cache"
export CARGO_HOME="$W/cargo"
export EASYBUILD_SOURCEPATH=/project/mygroup/eb-overlay/.eb-local/sources
export EASYBUILD_TMP_LOGDIR=/project/mygroup/eb-overlay/.eb-local/logs
export LMOD_EXACT_MATCH=no
# The forwarder checks run `/home/alice/.local/bin/eb-local __plan-check` on the plan of one eb -D run.
export EB_LOCAL_PLAN_CHECK=/home/alice/.local/bin/eb-local
umask 002
...
```

Nothing ran.
The first lines say where the software will go and what is checked first.
On this cluster the build space is "a private workspace on this workstation's local disk"; with a node-local mount for each job the same lines name the Slurm job and the mount, as in [the GROMACS request](08-user-request-gromacs-plumed.md).
[The eb-local episode](02-user-builds-with-eb-local.md) walks through the lines that follow.

## Step 4: build in a job

Four source files need no full node.

```bash
#!/bin/bash
#SBATCH --job-name=lmp-uf3-build
#SBATCH --partition=YOUR_PARTITION
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=2G
#SBATCH --time=00:40:00
#SBATCH --output=build-%j.out
set -euo pipefail
module purge
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild

cd ~/lammps-uf3
eb-local --project /project/mygroup/eb-overlay \
    LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb --robot="$PWD"
```

Save it as `build.sh`, change the partition and the project path (on Snellius, also add `#SBATCH --constraint=scratch-node`), and submit it with `sbatch build.sh`.
The recorded job ran this command with these `#SBATCH` values; around it the job printed each file of Step 2 into its log, which is where the listings of this episode come from.
With the recipe of Step 2 the log reads:

```output
eb-local: what this runs: eb-local --project /project/mygroup/eb-overlay --explain LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb --robot=/home/alice/lammps-uf3
eb-local: installing into /project/mygroup/eb-overlay (project)
eb-local: target x86_64/amd/zen5, build space /local/tmp/eb-local-1000/work/eb-local.oD1hMv3r
== Temporary log file in case of crash /project/mygroup/eb-overlay/.eb-local/logs/easybuild-277b1jup.log
...
== building and installing LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a...
  >> installation prefix: 
/project/mygroup/eb-overlay/versions/2025.06
/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-fos
s-2025a
...
  >> patches:
  >> /home/alice/lammps-uf3/CMakeLists.txt 
[SHA256: 1bc1c77e6fa6207e57327d55de007262873eb4a3ce45244df5b888f850ba6b31]
  >> /home/alice/lammps-uf3/uf3plugin.cpp 
[SHA256: aeb4c7d0ad34bcb028fcff50fb9e0e239d5854c450c0b5d267c72705a5ff116e]

WARNING: Failed to download recent config.guess to /project/mygroup/eb-overlay/.eb-local/sources/generic/eb_v5.4.2/ConfigureMake/config.guess

  >> download failed: 
https://git.savannah.gnu.org/cgit/config.git/plain/config.guess?id=28ea239c53a2d
5d8800c472bc2452eaa16e37af2
== ... (took 2 mins 0 secs)
...
== patching...
  >> applying patch CMakeLists.txt
  >> applying patch uf3plugin.cpp
== ... (took < 1 sec)
...
  >> loading toolchain module: foss/2025a
  >> loading modules for build dependencies:
  >>  * CMake/3.31.3-GCCcore-14.2.0
  >> loading modules for (runtime) dependencies:
  >>  * LAMMPS/22Jul2025_update4-foss-2025a-kokkos
  >> defining build environment for foss/2025a toolchain
...
== building...
  >> running shell command:
        make  -j 2
...
  >> command completed: exit 0, ran in 00h00m02s
== ... (took 2 secs)
...
== sanity checking...
== Running pre-sanitycheck hook...
  >> file 'lib/lammps/plugins/uf3plugin.so' found: OK
  >> loading modules: LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a...
  >> running command 'echo plugin list | lmp -log none | grep -w uf3' ...
  >> result for command 'echo plugin list | lmp -log none | grep -w uf3': OK
...
== COMPLETED: Installation ended successfully (took 2 mins 14 secs)
== Results of the build can be found in the log file(s) 
/project/mygroup/eb-overlay/versions/2025.06
/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-fos
s-2025a/easybuild/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.220954.
log.bz2
== Running post-easyblock hook...
== Build succeeded for 1 out of 1 (total: 2 mins 14 secs)
== Summary:
   * [SUCCESS] LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
...
eb-local: done. To use the modules in a new shell or job:
  eval "$(eb-local --project /project/mygroup/eb-overlay env)"
```

The robot found the toolchain, CMake and LAMMPS in EESSI and built the plugin alone.
`make -j 2` ran for two seconds.
The sanity check loaded the new module, started `lmp` and found `uf3`.
Two minutes of the two minutes and fourteen seconds are the `config.guess` warning.
EasyBuild tries to fetch a current copy of that file for every build, the download from this cluster failed after two minutes, and a CMake build does not use the file.

This was the third job.
The first two failed, and both failures are worth the space.

## Step 4b: the first build failed in its configure step

The first `CMakeLists.txt` asked the installed LAMMPS for its own CMake package, the way a CMake project normally uses an installed library:

```cmake
find_package(LAMMPS REQUIRED)
target_link_libraries(uf3plugin PRIVATE LAMMPS::lammps)
```

The job ended after 1 minute 37 seconds:

```output
...
== configuring...
== Running pre-configure hook...


ERROR: Shell command failed!
...
    exit code                 ->  1
...
== FAILED: Installation ended unsuccessfully: shell command 'cmake ...' failed 
with exit code 1 in configure step for 
LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb (took 1 min 4 secs)
== Results of the build can be found in the log file(s) 
/project/mygroup/eb-overlay/.eb-local/logs/e
asybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.220040.yMZOG.log
...
eb-local: build workspace kept at /local/tmp/eb-local-1000/work/eb-local.Ain72IWZ;
  or now with: eb-local clean --workspaces --no-logs
```

The output of the `cmake` command was under the build space on the node disk.
The EasyBuild log is under the project prefix, and one `grep` in it names the cause:

```bash
grep -a -n -A9 'CMake Error' /project/mygroup/eb-overlay/.eb-local/logs/easybuild-LAMMPS-UF3-plugin-*.log
```

```output
1424:CMake Error at /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/lib64/cmake/LAMMPS/LAMMPS_Targets.cmake:65 (set_target_properties):
1425-  The link interface of target "LAMMPS::lammps" contains:
1426-
1427-    LAMMPS::PLUMED
1428-
1429-  but the target was not found.  Possible reasons include:
1430-
1431-    * There is a typo in the target name.
1432-    * A find_package call is missing for an IMPORTED target.
1433-    * An ALIAS target is missing.
```

The CMake package of the installed LAMMPS names a target `LAMMPS::PLUMED` and does not define it:

```bash
grep -n "INTERFACE_" "$EBROOTLAMMPS"/lib64/cmake/LAMMPS/LAMMPS_Targets.cmake
```

```output
66:  INTERFACE_COMPILE_DEFINITIONS "LAMMPS_SMALLBIG"
67:  INTERFACE_INCLUDE_DIRECTORIES "${_IMPORT_PREFIX}/include"
68:  INTERFACE_LINK_LIBRARIES "MPI::MPI_CXX;LAMMPS::PLUMED"
```

So a project that links `LAMMPS::lammps` from this module cannot configure, whatever the project is.
Nothing in the plugin is wrong.
The fix is to stop asking the package and state what it would have said: find MPI and OpenMP directly, define `LAMMPS_SMALLBIG`, and take the header directory from a `-D` option that the easyconfig passes.
The change to `CMakeLists.txt`:

```diff
@@ -7,18 +7,25 @@
 set(CMAKE_CXX_STANDARD 17)
 set(CMAKE_CXX_STANDARD_REQUIRED ON)
 
-# The installed LAMMPS: its compile definitions, its headers, MPI and OpenMP.
-find_package(LAMMPS REQUIRED)
+# What the installed LAMMPS was compiled with: MPI, OpenMP and 64-bit counters.
+find_package(MPI REQUIRED COMPONENTS CXX)
+find_package(OpenMP REQUIRED COMPONENTS CXX)
+set(LAMMPS_HEADER_DIR "" CACHE PATH "include/lammps of the installed LAMMPS")
+if(NOT EXISTS ${LAMMPS_HEADER_DIR}/pair.h)
+  message(FATAL_ERROR "Set LAMMPS_HEADER_DIR to include/lammps of the installed LAMMPS")
+endif()
 
 # Headers the installation does not have come from the source tree.
 get_filename_component(LAMMPS_SOURCE_DIR ${PROJECT_SOURCE_DIR}/.. ABSOLUTE)
 
 add_library(uf3plugin MODULE uf3plugin.cpp pair_uf3.cpp
   uf3_bspline_basis2.cpp uf3_bspline_basis3.cpp)
-target_link_libraries(uf3plugin PRIVATE LAMMPS::lammps)
+target_compile_definitions(uf3plugin PRIVATE LAMMPS_SMALLBIG LAMMPS_OMP_COMPAT=4)
+target_link_libraries(uf3plugin PRIVATE MPI::MPI_CXX OpenMP::OpenMP_CXX)
 # The installed headers come first.
 target_include_directories(uf3plugin PRIVATE
-  ${LAMMPS_INCLUDE_DIR}/lammps ${LAMMPS_SOURCE_DIR})
-set_target_properties(uf3plugin PROPERTIES PREFIX "" SUFFIX ".so")
+  ${LAMMPS_HEADER_DIR} ${LAMMPS_SOURCE_DIR})
+set_target_properties(uf3plugin PROPERTIES PREFIX "" SUFFIX ".so"
+  LINK_FLAGS "-rdynamic")
 
 install(TARGETS uf3plugin LIBRARY DESTINATION lib/lammps/plugins)
```

And to the easyconfig, a new checksum for the changed file and the option:

```diff
24c24
<     {'CMakeLists.txt': '0d37a685f11972d049a9db03309c0873d0a0d10f803145ce0de028ffda1156cc'},
---
>     {'CMakeLists.txt': '1bc1c77e6fa6207e57327d55de007262873eb4a3ce45244df5b888f850ba6b31'},
31a32
> configopts = '-DLAMMPS_HEADER_DIR=$EBROOTLAMMPS/include/lammps'
```

`eb-local` kept the build space of the failed build, as its last two lines said.
Look, then remove it:

```bash
eb-local --project /project/mygroup/eb-overlay clean --workspaces --no-logs --dry-run
eb-local --project /project/mygroup/eb-overlay clean --workspaces --no-logs --delete
```

```output
  /local/tmp/eb-local-1000/work/eb-local.Ain72IWZ/ (build workspace)
eb-local: dry run, nothing removed (0 item(s), 1 workspace(s))
  /local/tmp/eb-local-1000/work/eb-local.Ain72IWZ/ (build workspace)
eb-local: removed 1 build workspace(s)
```

`clean` moves things to a trash directory when `rtrash` is installed.
Without it, as `doctor` warned, `clean` removes nothing unless given `--delete`.

## Step 4c: the second build failed in its install step

The second job got through configure and compiled the plugin.
Then:

```output
...
== building...
  >> running shell command:
        make  -j 2
...
  >> command completed: exit 0, ran in 00h00m16s
== ... (took 16 secs)
== testing...
== Running pre-test hook...
== ... (took < 1 sec)
== installing...


ERROR: Shell command failed!
    full command              ->  make install
    exit code                 ->  2
...
== FAILED: Installation ended unsuccessfully: shell command 'make ...' failed 
with exit code 2 in install step for 
LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb (took 2 mins 25 secs)
== Results of the build can be found in the log file(s) 
/project/mygroup/eb-overlay/.eb-local/logs/e
asybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.220231.FZuyH.log
...
eb-local: build workspace kept at /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz;
  or now with: eb-local clean --workspaces --no-logs
```

`make` succeeded in 16 seconds and `make install`, a moment later, failed.
The log again:

```bash
grep -a -n -E 'Error [0-9]+$|No such file' /project/mygroup/eb-overlay/.eb-local/logs/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.220231.FZuyH.log
```

```output
1517:sccache: caused by: No such file or directory (os error 2)
1518:make[2]: *** [CMakeFiles/uf3plugin.dir/build.make:96: CMakeFiles/uf3plugin.dir/pair_uf3.cpp.o] Error 254
1520:make[1]: *** [CMakeFiles/Makefile2:90: CMakeFiles/uf3plugin.dir/all] Error 2
1522:make: *** [Makefile:139: all] Error 2
```

`make install` wanted to compile `pair_uf3.cpp` again, and the file was not there.
The kept build space shows what was:

```bash
find /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4 -printf '%TY-%Tm-%Td %TH:%TM  %p\n'
ls /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/easybuild_obj
```

```output
2026-12-11 22:04  /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4
2026-12-11 22:04  /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4/src
2026-12-11 22:04  /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4/src/ML-UF3
2026-12-11 22:02  /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4/src/ML-UF3/CMakeLists.txt
2026-12-11 22:02  /local/tmp/eb-local-1000/work/eb-local.0MO6ahxz/build/LAMMPSUF3plugin/22Jul2025_update4/foss-2025a/lammps-stable_22Jul2025_update4/src/ML-UF3/uf3plugin.cpp
CMakeCache.txt
CMakeFiles
cmake_install.cmake
Makefile
uf3plugin.so
```

The source tree of LAMMPS has thousands of files.
Five entries are left: three directories and the two files the recipe copied in.
The finished `uf3plugin.so` is in the build directory, so the sources were there during the compile and gone a few seconds later.
What the two survivors have in common is their date.
The archive says what the others had:

```bash
tar -tvzf /project/mygroup/eb-overlay/.eb-local/sources/l/LAMMPS-UF3-plugin/stable_22Jul2025_update4.tar.gz lammps-stable_22Jul2025_update4/src/ML-UF3/ lammps-stable_22Jul2025_update4/src/pair.h
```

```output
drwxrwxr-x root/root         0 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/
-rw-rw-r-- root/root     83906 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/pair_uf3.cpp
-rw-rw-r-- root/root      3348 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/pair_uf3.h
-rw-rw-r-- root/root      3098 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/uf3_bspline_basis2.cpp
-rw-rw-r-- root/root      1463 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/uf3_bspline_basis2.h
-rw-rw-r-- root/root     17132 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/uf3_bspline_basis3.cpp
-rw-rw-r-- root/root      1761 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/ML-UF3/uf3_bspline_basis3.h
-rw-rw-r-- root/root     12320 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/pair.h
```

`tar` gives an extracted file the modification time stored in the archive, here 15 April.
This cluster cleans its node disk by age.
A timer runs this every hour:

```bash
find /local/tmp -mindepth 1 -mtime +3 -delete
```

The timer's journal has a run at 22:04:52.
The EasyBuild log puts the compile between 22:04:39 and 22:04:56:

```bash
grep -a -n -E 'INFO (building|testing|installing)\.\.\.|Built target|INFO \.\.\. \(took' /project/mygroup/eb-overlay/.eb-local/logs/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.220231.FZuyH.log
```

```output
...
1396:== 2026-12-11 22:04:39,086 build_log.py:330 INFO building...
1442:[100%] Built target uf3plugin
1446:== 2026-12-11 22:04:56,020 build_log.py:330 INFO ... (took 16 secs)
1448:== 2026-12-11 22:04:56,020 build_log.py:330 INFO testing...
1466:== 2026-12-11 22:04:56,021 build_log.py:330 INFO ... (took < 1 sec)
1468:== 2026-12-11 22:04:56,022 build_log.py:330 INFO installing...
...
```

The cleaner ran in the middle of the compile and deleted every file older than three days, which was every file `tar` had written twenty seconds before.
The object files, the copied files and the directories were new and stayed.
`make install` then saw a target whose source was missing and tried to rebuild it.

Any site that purges scratch by modification time can do this to any build that unpacks an archive, and a longer build is exposed for longer.
The fix belongs in the recipe, because the recipe is what unpacks.
`tar -m` gives extracted files the time of extraction:

```diff
16c16,17
< sources = ['stable_%(version)s.tar.gz']
---
> # -m: extracted files get the time of extraction, not the time in the archive
> sources = [{'filename': 'stable_%(version)s.tar.gz', 'extract_cmd': 'tar -xzmf %s'}]
```

The same archive member, extracted both ways and shown to the cleaner's test:

```bash
src=/project/mygroup/eb-overlay/.eb-local/sources/l/LAMMPS-UF3-plugin/stable_22Jul2025_update4.tar.gz
tar -xzf $src lammps-stable_22Jul2025_update4/src/pair.h
ls -l --time-style=long-iso lammps-stable_22Jul2025_update4/src/pair.h
find . -name pair.h -mtime +3
tar -xzmf $src lammps-stable_22Jul2025_update4/src/pair.h
ls -l --time-style=long-iso lammps-stable_22Jul2025_update4/src/pair.h
find . -name pair.h -mtime +3
```

```output
-rw-r--r-- 1 alice alice 12320 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/pair.h
./lammps-stable_22Jul2025_update4/src/pair.h
-rw-r--r-- 1 alice alice 12320 2026-12-11 22:10 lammps-stable_22Jul2025_update4/src/pair.h
```

Without `-m` the file is dated April and `find` selects it.
With `-m` it is dated today and `find` prints nothing.
The third build did not meet a run of the cleaner, so what this episode shows for `-m` is the listing above and not a build that survived a sweep.

### One more thing in that error

The error text came from `sccache`, and nothing in the recipe mentions it.
The job had inherited eight variables from the shell that submitted it, among them:

```output
CMAKE_CXX_COMPILER_LAUNCHER=sccache
RUSTC_WRAPPER=sccache
```

CMake reads `CMAKE_CXX_COMPILER_LAUNCHER` from the environment, so every compile of the second build went through a cache that the cluster's login profile sets up for other work.
`eb-local` removes the loader and install variables from a build and passes the rest on.
`doctor` reports such a variable when it runs with it set:

```bash
env CMAKE_CXX_COMPILER_LAUNCHER=sccache RUSTC_WRAPPER=sccache EESSI_VERSION=2025.06 EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild eb-local --project /project/mygroup/eb-overlay doctor | grep -n -i -E 'launcher|wrapper|sccache|Nothing above|FAIL'
```

```output
8:warn CMAKE_CXX_COMPILER_LAUNCHER resolves to /usr/bin/sccache, outside the approved prefixes; a build keeps it until build.clear_foreign_prefixes is set
9:warn RUSTC_WRAPPER resolves to /usr/bin/sccache, outside the approved prefixes; a build keeps it until build.clear_foreign_prefixes is set
19:Nothing above stops a build.
```

The warning names the setting that makes a build drop such a variable.
The launcher did not cause the failure; it was the program that reported the missing file.
The third job unset the launcher variables before the build, so that its result did not depend on a cache.
In your own job script, `module purge` does not clear variables like these; `unset` them, as the By hand script does.

::: spoiler

### By hand

The build without `eb-local` is `eb` with the variables that `--explain` prints.
This script ran as the body of a job of the same shape as the one in Step 4, after the third build, and rebuilt the module in place (hence `--rebuild`):

```bash
prefix=/project/mygroup/eb-overlay

# 1. Nothing from the submitting shell may steer the install, the link or the compiler.
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT BASH_ENV ENV
unset EESSI_CVMFS_INSTALL EESSI_SITE_INSTALL EESSI_USER_INSTALL EESSI_PROJECT_INSTALL
unset EESSI_SITE_SOFTWARE_PREFIX
unset EESSI_SOFTWARE_SUBDIR_OVERRIDE EESSI_ACCELERATOR_TARGET_OVERRIDE EESSI_OVERRIDE_GPU_CHECK
unset EASYBUILD_INSTALLPATH EASYBUILD_INSTALLPATH_SOFTWARE EASYBUILD_INSTALLPATH_MODULES EASYBUILD_PREFIX
unset CMAKE_C_COMPILER_LAUNCHER CMAKE_CXX_COMPILER_LAUNCHER

# 2. Build tree, temp files and caches on the node disk; sources and logs kept.
W=$(mktemp -d "$TMPDIR/eb.XXXXXXXX")
mkdir -p "$W"/{source-index,tmp,build,cache,cargo} "$prefix"/.eb-local/{sources,logs}
export WORKING_DIR=$W/source-index
export TMPDIR=$W/tmp TMP=$W/tmp TEMP=$W/tmp
export EASYBUILD_BUILDPATH=$W/build EASYBUILD_TMPDIR=$W/tmp
export XDG_CACHE_HOME=$W/cache CARGO_HOME=$W/cargo
export EASYBUILD_SOURCEPATH=$prefix/.eb-local/sources
export EASYBUILD_TMP_LOGDIR=$prefix/.eb-local/logs
export LMOD_EXACT_MATCH=no
umask 002

# 3. One install variable, set before EESSI-extend loads, EESSI loaded on this node.
export EESSI_PROJECT_INSTALL=$prefix
module use /cvmfs/software.eessi.io/init/modules
module load EESSI/2025.06
module load EESSI-extend/2025.06-easybuild

# 4. EESSI-extend chose the install path as it loaded. Check it is the one meant.
case $EASYBUILD_INSTALLPATH in
    "$prefix"/versions/*) ;;
    *) echo "install path is $EASYBUILD_INSTALLPATH, not under $prefix" >&2; exit 2 ;;
esac

cd ~/lammps-uf3
eb LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a.eb --robot="$PWD" --rebuild
rm -rf "$W"
```

Its four numbered parts are those of the By hand block under "Build in a job" in [the eb-local episode](02-user-builds-with-eb-local.md), for EESSI 2025.06.
Its last lines:

```output
...
== COMPLETED: Installation ended successfully (took 2 mins 12 secs)
== Results of the build can be found in the log file(s) 
/project/mygroup/eb-overlay/versions/2025.06
/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-fos
s-2025a/easybuild/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.221443.
log.bz2
== Running post-easyblock hook...
== Build succeeded for 1 out of 1 (total: 2 mins 12 secs)
== Summary:
   * [SUCCESS] LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
...
```

With the same environment, `eb --show-config` confirms where each path points before anything is built:

```bash
eb --show-config | grep -E '^(buildpath|installpath|sourcepath|tmp-logdir|tmpdir|rpath|umask|set-gid-bit|hooks) '
```

```output
buildpath                                (E) = /local/tmp/eb.dch7bFKf/build
hooks                                    (E) = /cvmfs/software.eessi.io/versions/2025.06/init/easybuild/eb_hooks.py
installpath                              (E) = /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5
rpath                                    (D) = True
set-gid-bit                              (E) = True
sourcepath                               (E) = /project/mygroup/eb-overlay/.eb-local/sources
tmp-logdir                               (E) = /project/mygroup/eb-overlay/.eb-local/logs
tmpdir                                   (E) = /local/tmp/eb.dch7bFKf/tmp
umask                                    (E) = 002
```

What the script leaves to you is everything Steps 4b and 4c used.
On a failed build the line `rm -rf "$W"` is not reached, so the build space stays, and you remove it yourself.
The EasyBuild log survives because of `EASYBUILD_TMP_LOGDIR`; with EasyBuild's default it is under `TMPDIR`, which on this cluster is the disk the cleaner sweeps.
The `eb` flags for the same settings are `--buildpath`, `--tmpdir`, `--sourcepath` and `--tmp-logdir`.

:::

## Step 5: check it the way it will be used

A new job, a new environment from `eb-local env`, one `module load`:

```bash
eb-local --project /project/mygroup/eb-overlay list
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
module load LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
command -v lmp
echo "$LAMMPS_PLUGIN_PATH"
ls -l "$LAMMPS_PLUGIN_PATH"
```

```output
/project/mygroup/eb-overlay: 1 module(s) for 1 CPU target(s)
MODULE                                          zen5
LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a  x
Load EESSI (eval "$(eb-local env)") to see what this node's CPU target lacks.
...
/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/bin/lmp
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
total 140
-r-xr-xr-x 1 alice alice 140936 Dec 11 22:09 uf3plugin.so
```

`lmp` is still the binary in EESSI.
The module of the plugin loaded LAMMPS as its dependency and set one variable.
Ask LAMMPS what it loaded:

```bash
echo "plugin list" | lmp -log none
```

```output
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
Currently loaded plugins: 1
   1: pair style plugin uf3
...
```

Now the input that failed in Step 1, unchanged:

```bash
cd ~/uf3-test
lmp -in in.uf3.Nb -log none
```

```output
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
  1 by 1 by 1 MPI processor grid
Created 128 atoms
...
Reading potential file Nb.uf3 with DATE: 2024-04-02
...
  (1) pair uf3, perpetual
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
        20   277.9021      -4.422849       0             -4.387208       91716.126    
        30   251.88303     -4.4195119      0             -4.3872078      92789.12     
        40   218.42803     -4.4152211      0             -4.3872076      94118.45     
        50   180.40641     -4.4103445      0             -4.3872073      95579.009    
        60   141.2326      -4.4053202      0             -4.3872071      97031.816    
        70   104.54429     -4.4006146      0             -4.3872068      98332.882    
        80   73.787889     -4.3966699      0             -4.3872066      99351.332    
        90   51.759956     -4.3938446      0             -4.3872064      99992.934    
       100   40.209821     -4.3923633      0             -4.3872064      100211.98    
Loop time of 0.119854 on 1 procs for 100 steps with 128 atoms
...
```

It runs.
Running is not the same as being right, and the module has the answer to compare with: beside the example input, LAMMPS installs the log of a reference run.

```bash
lmp -in in.uf3.Nb -log log.plugin -screen none
sed -n "/^ *Step/,/^Loop/p" log.plugin | grep -v "^Loop" > thermo.plugin
sed -n "/^ *Step/,/^Loop/p" "$EBROOTLAMMPS"/examples/PACKAGES/uf3/log.13May24.Nb.uf3.g++.1 | grep -v "^Loop" > thermo.reference
wc -l thermo.plugin thermo.reference
diff thermo.plugin thermo.reference && echo "thermo output identical to the reference log"
```

```output
  12 thermo.plugin
  12 thermo.reference
  24 total
thermo output identical to the reference log
```

All twelve lines of thermodynamic output, to every printed digit, match the reference log that comes with LAMMPS.
Then the libraries:

```bash
eb-local --project /project/mygroup/eb-overlay check "$LAMMPS_PLUGIN_PATH/uf3plugin.so"
```

```output
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins/uf3plugin.so: x86_64
...
  needs    libmpi.so.40 => /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/OpenMPI/5.0.7-GCC-14.2.0/lib64/libmpi.so.40   [RPATH]
  needs    libstdc++.so.6 => /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/GCCcore/14.2.0/lib64/libstdc++.so.6   [RPATH]
  needs    libm.so.6 => /cvmfs/software.eessi.io/versions/2025.06/compat/linux/x86_64/lib/../lib64/libm.so.6   [RPATH]
  needs    libgomp.so.1 => /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/GCCcore/14.2.0/lib64/libgomp.so.1   [RPATH]
  needs    libgcc_s.so.1 => /cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/GCCcore/14.2.0/lib64/libgcc_s.so.1   [RPATH]
  needs    libc.so.6 => /cvmfs/software.eessi.io/versions/2025.06/compat/linux/x86_64/lib/../lib64/libc.so.6   [RPATH]
eb-local check: no problems
```

`check` read the shared object, with `LD_LIBRARY_PATH` unset, and found each of the six libraries it needs under EESSI through its run path.
The line left out is the run path itself, which is long.
`eb-local check --module LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a` does the same for every binary of a module and printed the same nine lines.

::: spoiler

### By hand

`list` is an `ls` of the module directory under the prefix.
`eb-local env` prints the shell lines it would run; the ones that matter are an `unset` of the install variables, `export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay`, `module load EESSI/2025.06` and `module load EESSI-extend/2025.06-easybuild`.
`check` on a shared object is two commands:

```bash
so=$LAMMPS_PLUGIN_PATH/uf3plugin.so
readelf -d "$so" | grep -E "RPATH|RUNPATH|NEEDED"
env -u LD_LIBRARY_PATH ldd "$LAMMPS_PLUGIN_PATH/uf3plugin.so" | grep -v -e linux-vdso -e /cvmfs/software.eessi.io -e /project/mygroup/eb-overlay
echo "grep exit status: $?"
```

```output
 0x0000000000000001 (NEEDED)             Shared library: [libmpi.so.40]
 0x0000000000000001 (NEEDED)             Shared library: [libstdc++.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [libm.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [libgomp.so.1]
 0x0000000000000001 (NEEDED)             Shared library: [libgcc_s.so.1]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
grep exit status: 1
```

The seventh line of `readelf`, left out here, is the `RPATH`; a `RUNPATH` in its place would be a finding, because `LD_LIBRARY_PATH` overrides it.
The `ldd` filter prints each library that resolves outside EESSI and the project tree, so no output, and a `grep` status of 1, is the good answer.

A plugin has one more property that a program has not: it does not link to LAMMPS.
Its LAMMPS symbols are undefined until `lmp` loads it, and it must export the one function `lmp` looks for.

```bash
nm -D --defined-only "$LAMMPS_PLUGIN_PATH/uf3plugin.so" | grep -c .
nm -D --defined-only "$LAMMPS_PLUGIN_PATH/uf3plugin.so" | grep lammpsplugin_init
nm -D --undefined-only -C "$LAMMPS_PLUGIN_PATH/uf3plugin.so" | grep -c LAMMPS_NS
```

```output
63
0000000000007d10 T lammpsplugin_init
42
```

`lammpsplugin_init` is exported, and 42 symbols of the `LAMMPS_NS` namespace wait for the program.
That is why the plugin must be built against the release and the settings of the `lmp` that loads it, and why the recipe's version is the LAMMPS version.

The module sets `LAMMPS_PLUGIN_PATH`; by hand you export it yourself, to the `lib/lammps/plugins` directory of the install.
The LAMMPS manual also has a command for the input file, `plugin load /path/to/uf3plugin.so`.

:::

## Step 5b: the first run on two processes failed

The check job had two Slurm tasks, and its last command was the same input under `mpirun`:

```bash
mpirun -n 2 lmp -in in.uf3.Nb -var nsteps 300 -var nrep 8 -log none
```

```output
--------------------------------------------------------------------------
A request was made to bind that would require binding
processes to more cpus than are available in your allocation:

   Application:     lmp
   #processes:      2
   Mapping policy:  BYCORE
   Binding policy:  CORE

You can override this protection by adding the "overload-allowed"
option to your binding directive.
--------------------------------------------------------------------------
```

Open MPI places one process on each core by default, and says the job has fewer cores than two.
The job has two CPUs.
Compare what the hardware is with what Slurm was told:

```bash
lscpu | grep -E '^Thread|^Core|^Socket'
grep Cpus_allowed_list /proc/self/status
```

```output
Thread(s) per core:                      2
Core(s) per socket:                      16
Socket(s):                               1
CoresPerSocket=1
Sockets=32
ThreadsPerCore=1
Cpus_allowed_list:	8,24
```

The three lines in the middle are from `scontrol show node`, filtered to its socket, core and thread counts.

The machine has one socket with 16 cores of two threads each.
The Slurm configuration describes it as 32 sockets of one core, so Slurm hands out hardware threads and calls them CPUs.
This job got CPUs 8 and 24, the two threads of one core.
Open MPI looked at the hardware, saw one core, and refused to bind two processes to it.
The plugin has no part in this; any MPI program fails the same way in such an allocation.

The run asks Open MPI to place and bind by hardware thread:

```bash
mpirun -n 2 --bind-to hwthread --map-by hwthread lmp -in in.uf3.Nb -var nsteps 300 -log none
```

```output
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
  1 by 1 by 2 MPI processor grid
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
...
       280   129.99993     -4.4038794      0             -4.3872069      97832.663    
       290   128.84368     -4.4037312      0             -4.3872069      97730.604    
       300   131.70196     -4.4040978      0             -4.387207       97431.418    
Loop time of 0.326296 on 2 procs for 300 steps with 128 atoms

Performance: 39.719 ns/day, 0.604 hours/ns, 919.412 timesteps/s, 117.685 katom-step/s
99.7% CPU use with 2 MPI tasks x 1 OpenMP threads
...
```

Three hundred steps on a 1 by 1 by 2 processor grid, each rank with the plugin.
The energies at steps 0 and 10 are those of the serial run.

The first command also had `-var nrep 8`, to make the box larger.
That fails for a reason inside the input, which defines `nrep` with `variable nrep equal 4`:

```output
...
ERROR: Cannot redefine variable nrep with a different style (src/variable.cpp:480)
Last input line: variable nrep equal 4 
...
```

A command-line variable has the style `index`, and LAMMPS does not let the input redefine it with another style.
`-var nsteps 300` works because the input declares `nsteps` with `index`.
If the requester wants a larger box from the command line, the input has to change, and that is theirs to decide.

## Step 6: load it with nothing from this lesson on `PATH`

This job has no stackhands tool available and loads the plugin with EESSI-extend alone:

```bash
module purge
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
module load EESSI-extend/2025.06-easybuild
module avail 2>&1 | grep -oE 'LAMMPS[^ ]*/[^ ]+'
module load LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
command -v lmp eb-local
echo "$LAMMPS_PLUGIN_PATH"
cd ~/uf3-test
lmp -in in.uf3.Nb -var nsteps 300 -log none
echo "LD_LIBRARY_PATH has LAMMPS: $(echo "${LD_LIBRARY_PATH-}" | grep -c LAMMPS || true)"
```

```output
...
LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
LAMMPS/22Jul2025_update4-foss-2025a-kokkos
LAMMPS/22Jul2025_update4-foss-2025b-kokkos
LAMMPS/22Jul2025-foss-2024a-kokkos
/cvmfs/software.eessi.io/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS/22Jul2025_update4-foss-2025a-kokkos/bin/lmp
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
LAMMPS (22 Jul 2025 - Update 4)
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
...
       290   128.84368     -4.4037312      0             -4.3872069      97730.604    
       300   131.70196     -4.4040978      0             -4.387207       97431.418    
Loop time of 0.366243 on 1 procs for 300 steps with 128 atoms
...
LD_LIBRARY_PATH has LAMMPS: 0
```

`command -v lmp eb-local` printed one path, the `lmp` in EESSI; there is no `eb-local` in this job.
The job took 4 seconds.
The project tree is 25 files and 179 MB, of which 146 MB are the kept LAMMPS source archive and 844 kB the install.

The install is an ordinary EESSI-extend project tree with one shared object in it.

## Step 7: hand it over

The reply to the requester is four lines for the job script and three facts:

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
module load EESSI-extend/2025.06-easybuild
module load LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
```

Keep the two `module load` lines apart.
On EESSI 2025.06 one `module load` with both names fails:

```output
...
Lmod has detected the following error: These module(s) or extension(s) exist
but cannot be loaded as requested:
"LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a"
   Try: "module spider LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a" to see
how to load the module(s).
...
```

EESSI-extend adds the project tree to `MODULEPATH` as it loads, so give Lmod the second name after that.

The facts:

- The plugin is for LAMMPS `22Jul2025_update4-foss-2025a-kokkos` and loads that module itself.
  It does nothing for the other two LAMMPS modules.
- This build is for the `zen5` node.
  A job on another CPU type loads EESSI for that CPU and does not see this module.
- The cause is a misspelled package name in the recipe of the stack's LAMMPS, which goes to the stack's maintainers as a report of its own.
  When a LAMMPS with ML-UF3 arrives in the stack, drop the plugin module from the job script; the input stays as it is.

## Step 8: pack it for another cluster

A second group asks for the same plugin, and their project directory is not yours.
For a module that compiles in two seconds, the recipe of Step 2 is the better thing to send: they build it themselves and the paths are theirs from the start.
This step packs the installed module all the same, because it is small enough to show every command of [sharing and relocating closures](06-sharing-and-relocating-closures.md) with its output, and next to each one the same operation with `tar`, `sha256sum`, `ssh-keygen` and `patchelf`.

Four more jobs of the same shape as the others ran these commands, each in under 11 seconds.
Three shell variables keep the lines short:

```bash
mod=LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a
src=/project/mygroup/eb-overlay
tree=versions/2025.06/software/linux/x86_64/amd/zen5
```

The three lines print nothing.

### What goes in

```bash
eb-local --project "$src" closure plan "$mod"
```

```output
closure plan for /project/mygroup/eb-overlay
  modules to bundle: 1 (delta skipped: 0, base EESSI refs: 2, external: 0, host warnings: 0, missing: 0)
  + LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a [2025.06/x86_64/amd/zen5] 802585B 13 files elf=1 bin_refs=yes
  ~ foss/2025a [2025.06/x86_64/amd/zen5] (base EESSI)
  ~ LAMMPS/22Jul2025_update4-foss-2025a-kokkos [2025.06/x86_64/amd/zen5] (base EESSI)
```

One module goes into the archive (`+`): 13 files and 802585 bytes.
The toolchain and LAMMPS stay in EESSI (`~`), where the receiver has them at the same path.
`elf=1 bin_refs=yes` says that one ELF file embeds the install prefix, and that decides later what an import can do.

::: spoiler

### By hand

`plan` reads the module file, the recipe and the shared object.
Each has a stock reader:

```bash
eval "$(eb-local --project "$src" env)"
module load "$mod"
module show "$mod" 2>&1 | grep depends_on
root=$src/$tree/software/$mod
grep -E "^(toolchain|builddependencies|dependencies) " "$root"/easybuild/*.eb
```

```output
depends_on("foss/2025a")
depends_on("LAMMPS/22Jul2025_update4-foss-2025a-kokkos")
toolchain = {'name': 'foss', 'version': '2025a'}
builddependencies = [('CMake', '3.31.3')]
dependencies = [('LAMMPS', version, '-kokkos')]
```

The module file loads two modules, and both are in EESSI.
The recipe names a third, CMake, as a build dependency; nothing loads it at run time, so `plan` does not list it.

```bash
so=$root/lib/lammps/plugins/uf3plugin.so
readelf -d "$so" | grep -c NEEDED
readelf -d "$so" | grep -E "RPATH|RUNPATH" | grep -o "\[.*\]" | tr -d "[]" | tr ":" "\n" > ~/rpath.txt
wc -l < ~/rpath.txt
grep -c "^/cvmfs/software.eessi.io/" ~/rpath.txt
grep -v "^/cvmfs/software.eessi.io/" ~/rpath.txt
grep -rl "$src" "$root"
```

```output
6
115
110
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib64
$ORIGIN
$ORIGIN/../lib
$ORIGIN/../lib64
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins/uf3plugin.so
/project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/easybuild/LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a-easybuild-devel
```

The shared object needs 6 libraries and has 115 `RPATH` entries.
Of those, 110 start with `/cvmfs/software.eessi.io` and stay as they are on any cluster with EESSI.
Two name the install prefix, and three are relative to the file itself.
`grep` finds the prefix in two files of the install directory: the shared object and a text file that EasyBuild leaves.
That is the `bin_refs=yes` of the plan.

:::

### Pack and sign

The signing key is a new one, made for this episode with no passphrase.
`allowed_signers` is the file the receiver checks a signature against: a name, the key type and the public key.

```bash
mkdir ~/uf3-closure && cd ~/uf3-closure
ssh-keygen -t ed25519 -N '' -C lesson -f key
printf 'lesson %s\n' "$(cut -d' ' -f1,2 key.pub)" > allowed_signers
cat allowed_signers
```

```output
Generating public/private ed25519 key pair.
Your identification has been saved in key
Your public key has been saved in key.pub
The key fingerprint is:
SHA256:xrJlHOXG1XPzfreOJbfmuJmQ1H0bZhrcdxOY6qQcJ/k lesson
...
lesson ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAICs4YxeGoToDTPdKDvoCiEfnnrQy82/PhdR1C0rTGR+c
```

For real use, sign with your own key, write your mail address in place of `lesson`, and send `allowed_signers` by another channel than the archive.

```bash
eb-local --project "$src" closure export "$mod" -o uf3-plugin.tar.zst --sign key
ls -l uf3-plugin.tar.zst uf3-plugin.tar.zst.sig
```

```output
exported closure f7bb7680bcffcbdf -> uf3-plugin.tar.zst (1 modules, 21 entries, 131572 bytes, sha256=004f0eb3851704637bcc227c13d41c026e29af5401f4807ab98bcac227a35cd3)
-rw-r--r-- 1 alice alice 131572 Dec 11 23:43 uf3-plugin.tar.zst
-rw-r--r-- 1 alice alice    314 Dec 11 23:43 uf3-plugin.tar.zst.sig
```

The archive is 131572 bytes for 802585 bytes of files, and the signature beside it is 314 bytes.
The first entry of the archive is `closure-manifest.json`, which lists every other entry with its digest:

```bash
zstd -dc uf3-plugin.tar.zst | tar -tf - | wc -l
zstd -dc uf3-plugin.tar.zst | tar -xOf - closure-manifest.json | python3 -m json.tool > manifest.json
sed -n 1,7p manifest.json
```

```output
22
{
    "schema_version": 1,
    "kind": "eb-local-closure-manifest",
    "closure_id": "f7bb7680bcffcbdfdf8b8f66eea0685ab407e285b32f7642960285ae739c0a72",
    "created_at": "2026-12-12T05:43:42Z",
    "tool_version": "3.13.0",
    "source_prefix": "/project/mygroup/eb-overlay",
```

The archive has 22 tar entries: this file and the 21 that the export line counts.
`created_at` is in UTC, and it is part of the archive.
A second export of the same module two seconds later shows the effect:

```bash
sleep 2
eb-local --project "$src" closure export "$mod" -o again.tar.zst
sha256sum uf3-plugin.tar.zst again.tar.zst
zstd -dc again.tar.zst | tar -xOf - closure-manifest.json | python3 -m json.tool > manifest-again.json
diff manifest.json manifest-again.json
```

```output
exported closure f7bb7680bcffcbdf -> again.tar.zst (1 modules, 21 entries, 131572 bytes, sha256=c96816aad7eda5ea83884065400ad6cb669555c245d355955564e3d42a7059b3)
004f0eb3851704637bcc227c13d41c026e29af5401f4807ab98bcac227a35cd3  uf3-plugin.tar.zst
c96816aad7eda5ea83884065400ad6cb669555c245d355955564e3d42a7059b3  again.tar.zst
5c5
<     "created_at": "2026-12-12T05:43:42Z",
---
>     "created_at": "2026-12-12T05:43:44Z",
```

The `closure_id` and the size are the same, and the SHA-256 of the archive file is not.
The two copies of `closure-manifest.json` differ in `created_at` and nowhere else.
So the `closure_id` names the content, and the checksum of an archive file names one export of it.
Compare `closure_id` values when you ask whether two archives hold the same thing.

::: spoiler

### By hand

```bash
cd "$src"
tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - versions | zstd -19 -o ~/uf3-closure/uf3-hand.tar.zst
cd ~/uf3-closure
sha256sum uf3-hand.tar.zst > uf3-hand.tar.zst.sha256
cat uf3-hand.tar.zst.sha256
ssh-keygen -Y sign -f key -n eb-local-closure-v1 uf3-hand.tar.zst
ls -l uf3-hand.tar.zst uf3-hand.tar.zst.sha256 uf3-hand.tar.zst.sig
```

```output
/*stdin*\            : 33.29%   (   830 KiB =>    276 KiB, /home/alice/uf3-closure/uf3-hand.tar.zst) 
34407df3221e8b559bc977624d2cb13736583bec86736d95df9c39082f4a1905  uf3-hand.tar.zst
Signing file uf3-hand.tar.zst
Write signature to uf3-hand.tar.zst.sig
-rw-r--r-- 1 alice alice 282934 Dec 11 23:43 uf3-hand.tar.zst
-rw-r--r-- 1 alice alice     83 Dec 11 23:43 uf3-hand.tar.zst.sha256
-rw-r--r-- 1 alice alice    314 Dec 11 23:43 uf3-hand.tar.zst.sig
```

`-n eb-local-closure-v1` is the signature namespace that `closure export --sign` uses, so both signatures are checked the same way.
The hand archive is 282934 bytes, more than twice the size of the other one.
The two listings say why:

```bash
zstd -dc uf3-plugin.tar.zst | tar -tf - | sed 's#/$##' | sort > tool.list
zstd -dc uf3-hand.tar.zst | tar -tf - | sed 's#/$##' | sort > hand.list
wc -l < tool.list
wc -l < hand.list
comm -13 tool.list hand.list | grep -e locks -e log.bz2
```

```output
22
37
versions/2025.06/software/linux/x86_64/amd/zen5/software/.locks
versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/easybuild/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.221443.log.bz2
```

`tar` packed everything under `versions`: 15 more entries than the export, among them EasyBuild's lock directory and the build log.
`closure export` leaves build logs out unless you pass `--include-logs`.
The hand archive has no `closure-manifest.json`, so nothing inside it says what it should contain.

With `--sort=name --mtime=@0 --owner=0 --group=0`, a second `tar` of the same tree gives the same file:

```bash
(cd "$src" && tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - versions | zstd -19 -q -o ~/uf3-closure/hand-again.tar.zst)
sha256sum uf3-hand.tar.zst hand-again.tar.zst
```

```output
34407df3221e8b559bc977624d2cb13736583bec86736d95df9c39082f4a1905  uf3-hand.tar.zst
34407df3221e8b559bc977624d2cb13736583bec86736d95df9c39082f4a1905  hand-again.tar.zst
```

:::

### Check the archive

```bash
eb-local closure verify uf3-plugin.tar.zst --sig uf3-plugin.tar.zst.sig --allowed-signers allowed_signers
echo "exit status: $?"
```

```output
OK: uf3-plugin.tar.zst closure_id=f7bb7680bcffcbdf modules=1 entries=21 expect=none sig=lesson ledger=none
exit status: 0
```

`sig=lesson` is the name from `allowed_signers` whose key made the signature.
Now change one byte in a copy and run the same command:

```bash
cp uf3-plugin.tar.zst bad.tar.zst
printf X | dd of=bad.tar.zst bs=1 seek=20000 conv=notrunc status=none
cmp uf3-plugin.tar.zst bad.tar.zst
eb-local closure verify bad.tar.zst --sig uf3-plugin.tar.zst.sig --allowed-signers allowed_signers
echo "exit status: $?"
```

```output
uf3-plugin.tar.zst bad.tar.zst differ: byte 20001, line 74
eb-local: closure: verify: FAILED for bad.tar.zst (DecompressionFailed)
exit status: 1
```

The word in parentheses depends on where the damage is.
Byte 20001 is in the compressed data, and the archive no longer unpacks.
A changed byte two bytes before the end gives another answer:

```bash
cp uf3-plugin.tar.zst bad3.tar.zst
printf X | dd of=bad3.tar.zst bs=1 seek=$(( $(stat -c %s bad3.tar.zst) - 2 )) conv=notrunc status=none
cmp uf3-plugin.tar.zst bad3.tar.zst
eb-local closure verify bad3.tar.zst --sig uf3-plugin.tar.zst.sig --allowed-signers allowed_signers
echo "exit status: $?"
eb-local closure verify bad3.tar.zst
echo "exit status: $?"
...
zstd -t bad3.tar.zst
echo "exit status: $?"
```

```output
uf3-plugin.tar.zst bad3.tar.zst differ: byte 131571, line 495
eb-local: closure: verify: FAILED for bad3.tar.zst (BadSignature)
exit status: 1
OK: bad3.tar.zst closure_id=f7bb7680bcffcbdf modules=1 entries=21 expect=none sig=unsigned ledger=none
exit status: 0
...
bad3.tar.zst : Decoding error (36) : Restored data doesn't match checksum 
exit status: 1
```

That byte is in the checksum that zstd writes after the data, as `zstd -t` reports.
With the signature and `allowed_signers`, `closure verify` fails it.
With neither, `closure verify` prints `OK` and `sig=unsigned`: the files inside still match `closure-manifest.json`, and nothing was given to check the archive file against.
Read the `sig=` field of an `OK` line before you trust it.

A signature that is good, from a key that the receiver's file does not list, fails as well:

```bash
ssh-keygen -q -t ed25519 -N '' -C stranger -f stranger
printf 'lesson %s\n' "$(cut -d' ' -f1,2 stranger.pub)" > stranger_signers
eb-local closure verify uf3-plugin.tar.zst --sig uf3-plugin.tar.zst.sig --allowed-signers stranger_signers
echo "exit status: $?"
```

```output
eb-local: closure: verify: FAILED for uf3-plugin.tar.zst (UntrustedSigner)
exit status: 1
```

All three failures exit with status 1.

::: spoiler

### By hand

```bash
sha256sum --check uf3-hand.tar.zst.sha256
ssh-keygen -Y verify -f allowed_signers -I lesson -n eb-local-closure-v1 -s uf3-hand.tar.zst.sig < uf3-hand.tar.zst
echo "exit status: $?"
```

```output
uf3-hand.tar.zst: OK
Good "eb-local-closure-v1" signature for lesson with ED25519 key SHA256:xrJlHOXG1XPzfreOJbfmuJmQ1H0bZhrcdxOY6qQcJ/k
exit status: 0
```

The same two commands on a copy with byte 20001 changed:

```bash
mkdir damaged
cp uf3-hand.tar.zst damaged/
printf X | dd of=damaged/uf3-hand.tar.zst bs=1 seek=20000 conv=notrunc status=none
(cd damaged && sha256sum --check ../uf3-hand.tar.zst.sha256)
echo "exit status: $?"
ssh-keygen -Y verify -f allowed_signers -I lesson -n eb-local-closure-v1 -s uf3-hand.tar.zst.sig < damaged/uf3-hand.tar.zst
echo "exit status: $?"
```

```output
uf3-hand.tar.zst: FAILED
sha256sum: WARNING: 1 computed checksum did NOT match
exit status: 1
Signature verification failed: incorrect signature
Could not verify signature.
exit status: 255
```

And on the good archive, with the file that lists the other key:

```bash
ssh-keygen -Y verify -f stranger_signers -I lesson -n eb-local-closure-v1 -s uf3-hand.tar.zst.sig < uf3-hand.tar.zst
echo "exit status: $?"
```

```output
Could not verify signature.
exit status: 255
```

`sha256sum` exits with 1 and `ssh-keygen` with 255.
`ssh-keygen` does not say which of the two things went wrong for the unknown key, where `closure verify` printed `UntrustedSigner`.
The checksum file guards against a damaged copy and not against a person: whoever can replace the archive can replace the `.sha256` file beside it.
`ssh-keygen -Y verify` with the same namespace also accepts the `.sig` that `eb-local` wrote, and `closure verify` accepts a signature that `ssh-keygen -Y sign -n eb-local-closure-v1` made for its archive.
`closure verify` on the hand archive fails with `MissingManifest`.

:::

### Import under another prefix

Two directories stand for the project prefixes of two other groups:

```bash
dest=/project/collab/eb-overlay
other=/project/othergroup/eb-overlay
mkdir -p "$dest" "$other"
chmod g+s "$dest" "$other"
```

The four lines print nothing.
An import with nothing to check the archive against stops:

```bash
eb-local --project "$dest" closure import uf3-plugin.tar.zst
echo "exit status: $?"
```

```output
eb-local: closure: import: refusing unverified archive; pass --expect sha256:f7bb7680bcffcbdfdf8b8f66eea0685ab407e285b32f7642960285ae739c0a72 or configure --allowed-signers / --ledger-pubkey
exit status: 2
```

The message carries the full `closure_id` for `--expect`.
With the signer file, the import into the first prefix stops for another reason:

```bash
eb-local --project "$other" closure import uf3-plugin.tar.zst --allowed-signers allowed_signers
echo "exit status: $?"
```

```output
eb-local: closure: import: destination prefix (66 B) is longer than source prefix (63 B) and archive contains ELF binary prefix refs; use `eb-local closure exec` or export with --include-sources and import with --mode rebuild
exit status: 2
```

`/project/othergroup/eb-overlay` is three bytes longer than `/project/mygroup/eb-overlay`.
The byte counts in the message are those of the real paths on the recording machine, which this page replaces with shorter ones; the difference of three is the same.
The shared object holds the prefix in a slot of fixed size, and `closure import` does not grow the file.
The second prefix is shorter than the source, by one byte as printed here and by two on the recording machine:

```bash
eb-local --project "$dest" closure import uf3-plugin.tar.zst --allowed-signers allowed_signers
grep -rl "$src" "$dest"/versions | wc -l
find "$dest" -lname "$src*" | wc -l
ls "$dest"/.eb-local/closures
so=$dest/$tree/software/$mod/lib/lammps/plugins/uf3plugin.so
readelf -d "$so" | grep -E "RPATH|RUNPATH" | grep -o "\[.*\]" | tr -d "[]" | tr ":" "\n" | grep -v "^/cvmfs/software.eessi.io/"
```

```output
imported closure f7bb7680bcffcbdf into /project/collab/eb-overlay (mode=rewrite, imported=1, skipped=0, relocated=4, pycache_removed=0, elfs_checked=1)
0
0
f7bb7680bcffcbdfdf8b8f66eea0685ab407e285b32f7642960285ae739c0a72.json
/project/collab/eb-overlay///versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib
/project/collab/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib64
$ORIGIN
$ORIGIN/../lib
$ORIGIN/../lib64
```

`relocated=4` counts what was rewritten: one ELF file, two text files and one symbolic link.
After the import no file under `versions` and no symbolic link names the old prefix, and a receipt named after the `closure_id` is in `.eb-local/closures`.
The first `RPATH` entry shows how the shorter path went into the old slot: the two spare bytes are extra slashes, which the loader ignores.

Load the module from the new prefix and run the input of Step 1 for 20 steps:

```bash
eval "$(eb-local --project "$dest" env)"
module load "$mod"
echo "$LAMMPS_PLUGIN_PATH"
cd ~/uf3-test
lmp -in in.uf3.Nb -var nsteps 20 -log none
```

```output
...
/project/collab/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
LAMMPS (22 Jul 2025 - Update 4)
...
Loaded 1 plugins from /project/collab/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
        20   277.9021      -4.422849       0             -4.387208       91716.126    
...
```

The plugin loads from `/project/collab/eb-overlay`, and the energies at steps 0 and 10 are those of Step 6.

A second import of the same archive, the list of receipts, and a check of what is installed against them:

```bash
eb-local --project "$dest" closure import uf3-plugin.tar.zst --allowed-signers allowed_signers
eb-local --project "$dest" closure list
eb-local --project "$dest" closure verify --installed
echo "exit status: $?"
```

```output
imported closure f7bb7680bcffcbdf into /project/collab/eb-overlay (mode=rewrite, imported=0, skipped=1, relocated=0, pycache_removed=0, elfs_checked=0)
f7bb7680bcffcbdf  2026-12-12T05:45:38Z  mode=rewrite  modules=1  from=/project/mygroup/eb-overlay
OK: verified 1 installed closure(s) in /project/collab/eb-overlay (modules=1, elfs_checked=1)
exit status: 0
```

`imported=0, skipped=1`: the second import changed nothing.
`closure verify --installed` reads the receipt and checks the module's files and its ELF file again.

::: spoiler

### By hand

By hand, the longer prefix is no obstacle, because `patchelf` grows the file.
The hand archive goes into `/project/othergroup/eb-overlay`:

```bash
zstd -dc uf3-hand.tar.zst | tar -x --no-same-owner -C "$other"
ls -l --time-style=long-iso "$other/$tree/modules/all/LAMMPS-UF3-plugin/"
find "$other" -mtime +3 | wc -l
```

```output
total 4
-rw-r--r-- 1 alice alice 1404 1969-12-31 18:00 22Jul2025_update4-foss-2025a.lua
37
```

`tar` restores the dates of the archive, and `--mtime=@0` made them 1 January 1970 (31 December 1969 in the time zone of the recording).
The cleaner of Step 4c deletes what is older than three days, and `find` counts all 37 entries as that old.
Give them the date of the unpacking, or unpack with `tar -m`, which does the same for files:

```bash
find "$other" -mindepth 1 -exec touch -h {} +
find "$other" -mtime +3 | wc -l
```

```output
0
```

The same `find` after the import by `closure import` printed 0 with no extra step.

Now the prefix.
Three files and one symbolic link name the old one:

```bash
grep -rl "$src" "$other"
find "$other" -lname "$src*"
```

```output
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/all/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/easybuild/LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a-easybuild-devel
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins/uf3plugin.so
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/chem/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
```

`sed` handles the text files, on the second attempt:

```bash
grep -rIl "$src" "$other" | xargs -r sed -i "s#$src#$other#g"
echo "exit status: $?"
```

```output
sed: couldn't open temporary file /project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/easybuild/sedGQehdi: Permission denied
exit status: 123
```

EasyBuild installs without write permission, `tar` restored that, and `sed -i` cannot make its temporary file in such a directory.

```bash
root=$other/$tree/software/$mod
chmod -R u+w "$root"
grep -rIl "$src" "$other" | xargs -r sed -i "s#$src#$other#g"
echo "exit status: $?"
grep -rl "$src" "$other"
find "$other" -lname "$src*"
```

```output
exit status: 0
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins/uf3plugin.so
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/chem/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
```

`sed` cannot fix the two that are left.
The link is made again, and the shared object needs `patchelf`:

```bash
ln -sfn "$other/$tree/modules/all/$mod.lua" "$other/$tree/modules/chem/$mod.lua"
so=$root/lib/lammps/plugins/uf3plugin.so
readelf -d "$so" | grep -o -E "\((RPATH|RUNPATH)\)"
patchelf --set-rpath "$(patchelf --print-rpath "$so" | sed "s#$src#$other#g")" "$so"
readelf -d "$so" | grep -o -E "\((RPATH|RUNPATH)\)"
patchelf --force-rpath --set-rpath "$(patchelf --print-rpath "$so")" "$so"
readelf -d "$so" | grep -o -E "\((RPATH|RUNPATH)\)"
chmod -R a-w "$root"
grep -rl "$src" "$other" | wc -l
find "$other" -lname "$src*" | wc -l
bzcat "$root"/easybuild/*.log.bz2 | grep -a -c "$src"
```

```output
(RPATH)
(RUNPATH)
(RPATH)
0
0
364
```

The three lines in parentheses are the trap.
`patchelf --set-rpath` writes the path list as `RUNPATH`, where the file had `RPATH`.
The two differ: `LD_LIBRARY_PATH` goes before `RUNPATH` and after `RPATH`, so the rewritten plugin would take libraries from the environment of the job.
`--force-rpath` puts it back.
After that, `grep` and `find` report nothing with the old prefix.
The last number is the count of lines in the build log that still name it; the log is compressed, so `grep -r` does not see them.

The plugin loads and runs from the hand-made tree:

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=$other
module load EESSI-extend/2025.06-easybuild
module load "$mod"
echo "$LAMMPS_PLUGIN_PATH"
cd ~/uf3-test
lmp -in in.uf3.Nb -var nsteps 20 -log none
```

```output
...
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
LAMMPS (22 Jul 2025 - Update 4)
...
Loaded 1 plugins from /project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
        20   277.9021      -4.422849       0             -4.387208       91716.126    
...
```

What the hand import does not have is a record:

```bash
eb-local --project "$other" closure verify --installed
echo "exit status: $?"
```

```output
eb-local: closure: verify: no imported closure receipts matched under /project/othergroup/eb-overlay
exit status: 1
```

No receipt says where these files came from or what they were when they arrived, so nothing can check them later.
The shared object is also no longer the file that was built: `patchelf` grew it from 140936 to 178433 bytes.

A second unpacking is not the quiet no-op of a second `closure import`:

```bash
zstd -dc uf3-hand.tar.zst | tar -x --no-same-owner -C "$other" 2>&1 | tail -n 3
grep -rl "$src" "$other"
find "$other" -lname "$src*"
find "$other" -mtime +3 | wc -l
```

```output
tar: versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins/uf3plugin.so: Cannot open: File exists
tar: versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib64: Cannot create symlink to 'lib': File exists
tar: Exiting with failure status due to previous errors
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/all/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
/project/othergroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/chem/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
25
```

`tar` fails on the files in the directories without write permission, 12 messages in all, and replaces the two it can write: the module file and the link, with the old prefix in both.
Afterwards 25 entries have the old dates again.
A job that loaded the module at that moment got a module file that points to the other group's prefix.

:::

### What the receiver already has

`closure have` writes the list of modules in a prefix with a digest of each tree, and `--have` on the sending side leaves out what matches.
After the import, both prefixes hold the plugin:

```bash
eb-local --project "$dest" closure have -o dest-have.json
eb-local --project "$src" closure have -o src-have.json
grep -o '"tree_sha256":"[0-9a-f]*"' src-have.json dest-have.json
eb-local --project "$src" closure plan "$mod" --have dest-have.json
```

```output
src-have.json:"tree_sha256":"a4a29d74831eb931780cf2daea64eed286a8f09dc124d0eb9e592f893dbfd6b7"
dest-have.json:"tree_sha256":"c0b6ec8ee03d76d66e80d7e44f26d3ed7539f67ce111d41155087179bace136a"
closure plan for /project/mygroup/eb-overlay
  modules to bundle: 1 (delta skipped: 0, base EESSI refs: 2, external: 0, host warnings: 0, missing: 0)
  + LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a [2025.06/x86_64/amd/zen5] 802585B 13 files elf=1 bin_refs=yes
  ~ foss/2025a [2025.06/x86_64/amd/zen5] (base EESSI)
  ~ LAMMPS/22Jul2025_update4-foss-2025a-kokkos [2025.06/x86_64/amd/zen5] (base EESSI)
```

The two digests differ, and the plan still bundles the module (`delta skipped: 0`).
One cause is the build log: the default export left it out, so the imported tree has one file fewer than the source tree.
An export with `--include-logs`, imported into a third prefix of the same length as the source, gives the digest of the source, and the plan then skips the module:

```bash
third=/project/withlog/eb-overlay
mkdir -p "$third" && chmod g+s "$third"
eb-local --project "$src" closure export "$mod" --include-logs -o uf3-withlog.tar.zst --sign key
eb-local --project "$third" closure import uf3-withlog.tar.zst --allowed-signers allowed_signers
eb-local --project "$third" closure have -o third-have.json
grep -o '"tree_sha256":"[0-9a-f]*"' third-have.json
eb-local --project "$src" closure plan "$mod" --have third-have.json
```

```output
exported closure 0fea716e0de0454d -> uf3-withlog.tar.zst (1 modules, 22 entries, 308017 bytes, sha256=d11ffd1396f62e5018592c8d276afc540c316847d29dd39a4c41b6b6b67a3af1)
imported closure 0fea716e0de0454d into /project/withlog/eb-overlay (mode=rewrite, imported=1, skipped=0, relocated=4, pycache_removed=0, elfs_checked=1)
"tree_sha256":"a4a29d74831eb931780cf2daea64eed286a8f09dc124d0eb9e592f893dbfd6b7"
closure plan for /project/mygroup/eb-overlay
  modules to bundle: 0 (delta skipped: 1, base EESSI refs: 2, external: 0, host warnings: 0, missing: 0)
  = LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a [2025.06/x86_64/amd/zen5] (already present via --have)
  ~ foss/2025a [2025.06/x86_64/amd/zen5] (base EESSI)
  ~ LAMMPS/22Jul2025_update4-foss-2025a-kokkos [2025.06/x86_64/amd/zen5] (base EESSI)
```

For a module that went out by a default `closure export`, expect `--have` to send it again.

::: spoiler

### By hand

The names are an `ls`, and a digest of a tree is three commands in a pipe.
Run it from inside the directory, so that the file names in the list do not start with the prefix:

```bash
ls -d "$dest/$tree"/modules/all/*/*
(cd "$src/$tree/software/$mod" && find . -type f -exec sha256sum {} + | sort -k2 | sha256sum)
(cd "$dest/$tree/software/$mod" && find . -type f -exec sha256sum {} + | sort -k2 | sha256sum)
```

```output
/project/collab/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/modules/all/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a.lua
a47a60f3de696edfa0586f9d285aae17fde526255ac3bef96af4ae18264dedb6  -
52d8bc96be0a4419bca1bf42e3137796edc3c92762e179b4673067bcc14d7ecc  -
```

The module is there under the same name, and the two digests do not agree.
A list of the files behind the two digests says which ones differ:

```bash
(cd "$src/$tree/software/$mod" && find . -type f -exec sha256sum {} + | sort -k2) > src.sums
(cd "$dest/$tree/software/$mod" && find . -type f -exec sha256sum {} + | sort -k2) > dest.sums
diff src.sums dest.sums | grep '^[<>]' | cut -c1-14,67-
```

```output
< b8de866906a1  ./easybuild/LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a-easybuild-devel
> 174cfaba998b  ./easybuild/LAMMPS-UF3-plugin-22Jul2025_update4-foss-2025a-easybuild-devel
< 4a89a427b2a4  ./easybuild/easybuild-LAMMPS-UF3-plugin-22Jul2025_update4-20261211.221443.log.bz2
< 236432c88013  ./lib/lammps/plugins/uf3plugin.so
> 8e8e7220a090  ./lib/lammps/plugins/uf3plugin.so
```

Two files hold the prefix and so differ after any relocation, and the build log is missing on the receiving side.
A digest by hand tells two trees apart; it does not say whether the difference matters.

:::

### Run it from the archive

`closure exec` does not install anything.
It unpacks the archive to a temporary directory and runs one command in a user and mount namespace where that directory is mounted at the original prefix.
That needs a kernel and a site that let an unprivileged account make a user namespace:

```bash
unshare --user --map-root-user true; echo "exit status: $?"
```

```output
exit status: 0
```

Where this prints an error, `closure exec` and its stand-in by hand both fail, and import or a rebuild is what remains.

```bash
ls -A "$src"
eb-local closure exec --allowed-signers allowed_signers uf3-plugin.tar.zst -- ls -A "$src"
```

```output
.eb-local
versions
versions
```

The first `ls` is the real prefix, with `.eb-local` in it; the second is the content of the archive at the same path.
Options go before the archive name, and everything after `--` is the command.
Inside:

```bash
eb-local closure exec --allowed-signers allowed_signers uf3-plugin.tar.zst -- sh -c 'id -u; findmnt -n -o TARGET,VFS-OPTIONS "$0"; touch "$0/new-file"' "$src"
echo "exit status: $?"
```

```output
1000
/project/mygroup/eb-overlay ro,noatime
touch: cannot touch '/project/mygroup/eb-overlay/new-file': Read-only file system
exit status: 1
```

`id -u` prints your own number, the mount has the `ro` option, and a write fails.
No module file is in play, so the run sets `LAMMPS_PLUGIN_PATH` itself:

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
module load LAMMPS/22Jul2025_update4-foss-2025a-kokkos
export LAMMPS_PLUGIN_PATH=$src/$tree/software/$mod/lib/lammps/plugins
cd ~/uf3-test
eb-local closure exec --allowed-signers ~/uf3-closure/allowed_signers ~/uf3-closure/uf3-plugin.tar.zst -- lmp -in in.uf3.Nb -var nsteps 20 -log none
echo "exit status: $?"
```

```output
...
LAMMPS (22 Jul 2025 - Update 4)
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
        20   277.9021      -4.422849       0             -4.387208       91716.126    
...
exit status: 0
```

The plugin loads from `/project/mygroup/eb-overlay`, a path that on the receiving cluster exists inside this one command.
`closure exec` asks for the same trust as `closure import`: without `--allowed-signers` or `--expect` it exits with status 2.

::: spoiler

### By hand

```bash
d=$(mktemp -d)
zstd -dc uf3-hand.tar.zst | tar -xm -C "$d"
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' _ "$d" "$src" ls -A "$src"
```

```output
versions
```

`unshare` makes the two namespaces, and `mount --bind` puts the unpacked directory over the prefix for the processes inside.
The same questions as before:

```bash
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' _ "$d" "$src" sh -c 'id -u; findmnt -n -o TARGET,VFS-OPTIONS "$0"; touch "$0/new-file"' "$src"
echo "exit status: $?"
ls -A "$d"
```

```output
0
/project/mygroup/eb-overlay rw,noatime
exit status: 0
new-file
versions
```

Here `id -u` prints 0, because `--map-root-user` is what lets `mount` run.
The mount is read-write, the `touch` succeeds, and `new-file` is in the unpacked directory afterwards: the command changed the copy it ran from.
The directory also stays until you delete it, where `closure exec` removes its own.

LAMMPS runs the same way:

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
module load LAMMPS/22Jul2025_update4-foss-2025a-kokkos
export LAMMPS_PLUGIN_PATH=$src/$tree/software/$mod/lib/lammps/plugins
cd ~/uf3-test
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' _ "$d" "$src" lmp -in in.uf3.Nb -var nsteps 20 -log none
echo "exit status: $?"
```

```output
...
LAMMPS (22 Jul 2025 - Update 4)
...
Loaded 1 plugins from /project/mygroup/eb-overlay/versions/2025.06/software/linux/x86_64/amd/zen5/software/LAMMPS-UF3-plugin/22Jul2025_update4-foss-2025a/lib/lammps/plugins
...
   Step          Temp          E_pair         E_mol          TotEng         Press     
         0   300           -4.4256832      0             -4.3872081      90756.437    
        10   294.36659     -4.4249607      0             -4.3872081      91006.427    
        20   277.9021      -4.422849       0             -4.387208       91716.126    
...
exit status: 0
```

The bind mount needs its mount point to exist.
On this machine `/project/mygroup/eb-overlay` does; on the receiving cluster it would not:

```bash
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' _ "$d" /project/nowhere/eb-overlay ls -A /project/nowhere/eb-overlay
echo "exit status: $?"
```

```output
mount: /project/nowhere/eb-overlay: mount point does not exist.
       dmesg(1) may have more information after failed mount system call.
exit status: 32
```

`closure exec` ran with the real prefix present, as the first `ls` showed, so this recording does not show it on a machine without that directory.

:::

## What the request cost

This cluster does not keep Slurm accounting, so `sacct` has nothing to say.
Each job printed its own `scontrol show job` record as its last step; the times are the `RunTime` of that record and the CPUs its `NumCPUs`.

| Job | CPUs | Run time | Core-seconds |
|---|---|---|---|
| Questions of "What you need" and Step 1 | 2 | 11 s | 22 |
| First build, failed in the configure step | 2 | 1 min 37 s | 194 |
| Second build, failed in the install step | 2 | 2 min 29 s | 298 |
| Third build | 2 | 2 min 20 s | 280 |
| Checks of Step 5 and the first MPI run | 2 | 12 s | 24 |
| Load with EESSI-extend alone | 1 | 4 s | 4 |
| MPI run, three jobs | 2 | 1 s, 6 s, 6 s | 26 |
| By hand: build, then `eb --show-config` | 2, 1 | 2 min 15 s, 7 s | 277 |
| Step 8, four jobs | 2 | 6 s, 10 s, 8 s, 1 s | 50 |

That is 1175 core-seconds, less than a third of a core-hour.
The two failed builds are 42% of it.
The compile was two seconds of each build; about two minutes of the second and third were the download that timed out.
A rebuild of LAMMPS with its Kokkos backend, the other way to answer this request, is a job of a different size.

The prefix, the build space and the home directory of the recording together peaked at 678 MB during a build, and came to 191 MB afterwards.
Step 8 added 14 MB in a directory of its own: the archives, the damaged copies and four more prefixes.

:::: challenge
## The durable fix

Suppose you maintain the stack and the report from Step 1 reaches you.
What do you change, how do you know the change worked before the long build ends, and what happens to the plugin module afterwards?

::: solution
## Solution

Change `'ML-UEF3'` to `'ML-UF3'` in the `general_packages` list of the LAMMPS easyconfig; in the recipe of Step 1 that is line 148.
EasyBuild turns each name of that list into `-DPKG_<name>=on`, as the `grep` of the build log in Step 1 showed.

One check needs no finished build.
In the configure step, LAMMPS's CMake prints a line that starts `-- Enabled packages:`; the build log of the installed module has it, and `ML-UF3` has to be in yours.
Do not wait for CMake's warning about unused `-D` options: the build log of the installed module has the misspelled option and no such warning.

After the build, `lmp -h` lists `ML-UF3`, the input of Step 1 runs with no plugin, and the comparison of Step 5 with the reference log is the acceptance test.
A LAMMPS that has the pair style built in and also loads a plugin of the same name is a case to avoid: take the plugin module out of the job scripts first.

:::

::::

:::: challenge
## Will your scratch do the same?

Your site deletes files from scratch that are older than some number of days.
Before a long build, how do you find out whether its unpacked sources are at risk, without waiting for the cleaner?

::: solution
## Solution

Find out which time stamp the policy tests; `mtime` is the dangerous one for an unpacked archive.
Then look at the dates inside the archive and apply the policy's own test to one extracted file, as Step 4c did:

```bash
src=/project/mygroup/eb-overlay/.eb-local/sources/l/LAMMPS-UF3-plugin/stable_22Jul2025_update4.tar.gz
tar -xzf $src lammps-stable_22Jul2025_update4/src/pair.h
ls -l --time-style=long-iso lammps-stable_22Jul2025_update4/src/pair.h
find . -name pair.h -mtime +3
```

```output
-rw-r--r-- 1 alice alice 12320 2026-04-15 21:16 lammps-stable_22Jul2025_update4/src/pair.h
./lammps-stable_22Jul2025_update4/src/pair.h
```

A line of output from `find` means the cleaner would take the file.
For a recipe of your own, `extract_cmd` with `tar -m` is the fix of this episode.
For a recipe you do not want to edit, put `EASYBUILD_BUILDPATH` on a file system that is not purged by age; with `eb-local` that is the site file's storage setting, and by hand it is `eb --buildpath`.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`eb-local closure` archive and command reference](https://stackhands.github.io/eb-local/reference/closure.html)
- [`eb-local` configuration files](https://stackhands.github.io/eb-local/reference/configuration.html) and [environment variables](https://stackhands.github.io/eb-local/reference/environment.html)
- [The `plugin` command](https://docs.lammps.org/plugin.html) and [the ML-UF3 package](https://docs.lammps.org/Packages_details.html#pkg-ml-uf3) in the LAMMPS manual

::: keypoints
- Ask the installed module first: `lmp -h` lists its packages, and its `easybuild/` directory holds the recipe and the build log that say why one is missing.
- A LAMMPS with the PLUGIN package takes one more style from a shared object in `LAMMPS_PLUGIN_PATH`; an easyconfig with `modextrapaths` turns that into one `module load`.
- Build the plugin from the source archive of the installed release, with the installed headers first and the same compile definitions.
- A failed build leaves its EasyBuild log under the project prefix; read it and name the cause before the next `sbatch`.
- An age-based cleaner on scratch deletes freshly unpacked sources that carry old dates; `tar -m` in `extract_cmd` gives them the date of the build.
- The result is a plain EESSI-extend tree: it loads without any stackhands tool, with two `module load` lines.
- `closure export`, `verify` and `import` move the module to another prefix and leave a receipt; by hand it is more steps and no record.
- A `closure_id` names what an archive holds; the file's checksum changes with every export.

:::
