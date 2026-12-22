---
title: "A user request: GROMACS with PLUMED"
teaching: 30
exercises: 20
---

::: questions
- A user asks for a variant of a package the stack already has.
  What do you run, in what order?
- How do you know the result is what was asked for, and hand it over?

:::

::: objectives
- Derive a variant easyconfig from the recipe of an installed module.
- Build it into a project prefix with `eb-local` in one job, and read the four lines that say what happened.
- Check the result the way it will be used, and without any stackhands tool on `PATH`.
- Pack the build, verify it, and import it somewhere else.
- Do each step by hand, and count what the hand version leaves to you.

:::

The eOn episode followed a package nobody had packaged.
This one is the common case at a service desk.
The stack has GROMACS 2026.4 and PLUMED 2.10.0 as separate modules.
Somebody wants GROMACS that can run PLUMED.
Under a "two versions per package" policy a variant with a plugin counts as its own package, so it is not going into the central stack this week.
They have a project directory.

Everything below was run on a production cluster on 10 December 2026.
Paths, user names and job numbers are replaced; outputs are otherwise as printed.

## What you need

- `eb-local` 3.17.4 on `PATH` ([Setup](../learners/setup.md)).
- A Slurm cluster with EESSI 2026.06 mounted and nodes with a node-local disk.
- An existing setgid (`chmod g+s`) project directory your group can write, for the install prefix.
  The commands use `/project/mygroup/eb-overlay` in its place.
- About 75 minutes on a full node for the build.
- No file from a repository and no result of an earlier episode.
  The recipe comes out of EESSI in Step 2, and the job script is shown in full in Step 4.

## Step 1: is it already there?

```bash
module load YOUR_SITE_STACK    # EESSI 2026.06 plus the site's own layer on top of it (e.g., 2026 on Snellius)
module -t avail GROMACS PLUMED
```

```output
GROMACS/2026.4-foss-2026.1
PLUMED/2.10.0-foss-2026.1
```

Both exist, and they share a [toolchain](../learners/reference.md#glossary).
On this cluster PLUMED comes from EESSI itself and GROMACS from the site's layer, built with EESSI-extend; `module load EESSI/2026.06` alone shows the first and not the second.
A project build can depend on both, so that split changes nothing below.
Does this GROMACS already talk to PLUMED?
PLUMED's own patch list answers for the patch route:

```bash
module load PLUMED/2.10.0-foss-2026.1
plumed-patch -l
```

```output
PLUMED patching tool

Available MD engines:
  gromacs-2022.5
  gromacs-2023.5
  gromacs-2024.3
  gromacs-2025.0
  namd-2.12
  ...
```

PLUMED 2.10 has no patch for GROMACS 2026.
It does not need one: since 2025 GROMACS carries its own PLUMED interface and loads the PLUMED kernel at run time.
EasyBuild's GROMACS [easyblock](../learners/reference.md#glossary) switches it on with `plumed = 'native'`, and upstream has a recipe that does so for 2025.2 (`GROMACS-2025.2-foss-2025a-PLUMED-2.9.4-native.eb`).
So the job is a four-line variant of a recipe the site already trusts.

## Step 2: write the variant

Every installed module keeps the recipe it was built from, under `easybuild/` in its install directory.
Start from that recipe:

```bash
module load GROMACS/2026.4-foss-2026.1
src=$EBROOTGROMACS/easybuild
mkdir gmx-plumed && cd gmx-plumed
cp "$src"/*.patch .
cp "$src"/GROMACS-2026.4-foss-2026.1.eb GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb
chmod u+w GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb
```

The six commands print nothing.
The `chmod` is needed because `cp` keeps the mode of the installed recipe, which was `-r--r-----` on this cluster; without it your editor refuses to save the edit that follows.
`ls` afterwards lists the copied recipe and the patch files.

The copied recipe is EasyBuild's own [easyconfig](../learners/reference.md#glossary) for GROMACS 2026.4.
`less GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb` shows it: 93 lines, of which the first 15 are a comment header with the copyright and the authors.
The other 78 are in the box that follows, and the difference shown after it is everything the variant changes.

::: spoiler

### The recipe as installed, without its comment header

```python
name = 'GROMACS'
version = '2026.4'

homepage = 'https://www.gromacs.org'
description = """
GROMACS is a versatile package to perform molecular dynamics, i.e. simulate the
Newtonian equations of motion for systems with hundreds to millions of
particles.

This is a CPU only build, containing both MPI and threadMPI binaries
for both single and double precision.

It also contains the gmxapi extension for the single precision MPI build.
"""

toolchain = {'name': 'foss', 'version': '2026.1'}
toolchainopts = {'openmp': True, 'usempi': True}

source_urls = [
    'https://ftp.gromacs.org/pub/gromacs/',
    'ftp://ftp.gromacs.org/pub/gromacs/',
]
sources = [SOURCELOWER_TAR_GZ]
patches = [
    'GROMACS-2023.1_set_omp_num_threads_env_for_ntomp_tests.patch',
    'GROMACS-2023.1_fix_tests_for_gmx_thread_mpi.patch',
    'GROMACS-2026.4_fix-PositionRestraintsTwoCOMs-ld-seed.patch',
]
checksums = [
    {'gromacs-2026.4.tar.gz': '58eda60979b124fcf9dff8b1b63cedfbc72fdb36d99e921dc1bdc310571098b6'},
    {'GROMACS-2023.1_set_omp_num_threads_env_for_ntomp_tests.patch':
     '7f41bda16c9c2837624265dda4be252f655d1288ddc4486b1a2422af30d5d199'},
    {'GROMACS-2023.1_fix_tests_for_gmx_thread_mpi.patch':
     '6df844bb3bbc51180446a3595c61a4ef195e5f975533a04cef76841aa763aec1'},
    {'GROMACS-2026.4_fix-PositionRestraintsTwoCOMs-ld-seed.patch':
     '37532ca1588b7287075c4bb470efbbfdb18e24a2923bfb432452446eaa9eecc7'},
]

builddependencies = [
    ('CMake', '4.2.1'),
    ('scikit-build-core', '0.12.2'),
    ('pybind11', '3.0.4'),
]

dependencies = [
    ('Python', '3.14.2'),
    ('SciPy-bundle', '2026.05'),
    ('networkx', '3.6.1'),
    ('mpi4py', '4.1.2'),
    ('HDF5', '2.1.1'),
]

# be a bit more forgiving w.r.t. timeouts for GROMACS test suite,
# see also https://gitlab.com/gromacs/gromacs/-/issues/5062
configopts = "-DGMX_TEST_TIMEOUT_FACTOR=3"

exts_defaultclass = 'PythonPackage'

_gmxapi_source_version = version

exts_list = [
    # gmxapi version can be found in python_packaging/gmxapi/src/gmxapi/version.py
    ('gmxapi', '0.5.0a1', {
        'patches': ['GROMACS-2024.1-fix-gmxapi-version.patch'],
        'preinstallopts': 'export CMAKE_ARGS="-Dgmxapi_ROOT=%(installdir)s ' +
                          '-C %(installdir)s/share/cmake/gromacs_mpi/gromacs-hints_mpi.cmake" && ',
        'source_tmpl': 'gromacs-%s.tar.gz' % _gmxapi_source_version,
        'start_dir': 'python_packaging/gmxapi',
        'checksums': [
            {'gromacs-2026.4.tar.gz': '58eda60979b124fcf9dff8b1b63cedfbc72fdb36d99e921dc1bdc310571098b6'},
            {'GROMACS-2024.1-fix-gmxapi-version.patch':
                'df30b21352a26d8e01d693e2822db0ea45015c23f900a6ceb68522d44e6e790c'},
        ],
    }),
]

moduleclass = 'bio'
```

Copied from `$EBROOTGROMACS/easybuild/GROMACS-2026.4-foss-2026.1.eb` on the cluster of this episode.
The `patches` list names three of the four patch files that `cp "$src"/*.patch .` copied; the fourth, `GROMACS-2024.1-fix-gmxapi-version.patch`, belongs to the `gmxapi` extension in `exts_list`.

:::

Then make the edit.
The full difference:

```diff
 name = 'GROMACS'
 version = '2026.4'
+local_plumedver = '2.10.0'
+plumed = 'native'
+versionsuffix = f'-PLUMED-{local_plumedver}-{plumed}'

 dependencies = [
     ('Python', '3.14.2'),
     ('SciPy-bundle', '2026.05'),
     ('networkx', '3.6.1'),
     ('mpi4py', '4.1.2'),
-    ('HDF5', '2.1.1'),
+    ('PLUMED', local_plumedver),
 ]
```

The variant swaps the HDF5 line for PLUMED to keep the diff to one dependency.
GROMACS uses HDF5 for H5MD trajectories; add the PLUMED line beside it instead if you need those.

The version suffix gives the module its own name, so it sits beside the stock GROMACS and never shadows it.
The recipe and its four patch files are now in one directory, which is all the [robot](../learners/reference.md#glossary) needs.

This step is the same with or without stackhands.
Writing the recipe is the judgement; no tool does it for you.

## Step 3: ask what a build would do

```bash
eb-local --project /project/mygroup/eb-overlay \
    --explain GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb --robot="$PWD"
```

```output
# eb-local --explain: the script a build runs, with its environment and arguments. Nothing was created or run.
# Installs as a project install into /project/mygroup/eb-overlay (prefix from option --project).
# Checks first: a Slurm job (there is none here, so a build would stop now),
#   for example: salloc -p cpu -n 16 -t 02:00:00
#   then its own node-local xfs mount under /scratch-node,
#   and a prefix, sources and logs that are not on shared or node-local scratch.
...
```

Nothing ran.
`/scratch-node` is the node-local scratch path of the example cluster; yours will differ.
[The eb-local episode](02-user-builds-with-eb-local.md) walks through the 200 lines that follow.
Here the point is the habit: `--explain` took 7 ms here and tells you where the software will go before a node-hour is spent.

## Step 4: build in a job

GROMACS builds four times (thread-MPI and MPI, each in mixed and double precision) and runs its tests each time, so give it a full node.
Ask for tasks, not CPUs per task; the next section shows what happens otherwise:

```bash
#!/bin/bash
#SBATCH --job-name=gmx-plumed-build
#SBATCH --partition=YOUR_PARTITION
#SBATCH --constraint=YOUR_LOCAL_DISK_FEATURE
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=128
#SBATCH --cpus-per-task=1
#SBATCH --time=02:30:00
#SBATCH --output=build-%j.out
set -euo pipefail
module purge

eb-local --project /project/mygroup/eb-overlay \
    GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb --robot="$PWD"
```

The job script has one command in it.
Save it as `build.sh`.
For your site, change the partition, the constraint (`scratch-node` on Snellius), `--ntasks-per-node` to the core count of your nodes, and the project path (an existing setgid directory under `/projects/...` on Snellius).
If your site provides `eb-local` as a module rather than in `~/.local/bin`, load it after `module purge` (on Snellius: `module load 2026` then `module load eb-local/3.15.1`).
Submit it with `sbatch build.sh`, which prints one `Submitted batch job` line with the job number and returns.
The build writes to `build-JOBID.out`.
The start of that log:

```output
eb-local: what this runs: eb-local --project /project/mygroup/eb-overlay --explain GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb --robot=/home/you/gmx-plumed
eb-local: installing into /project/mygroup/eb-overlay (project)
eb-local: target x86_64/amd/zen2, build space /scratch-node/you.1234567/eb-local.ytVzBwcf
== Temporary log file in case of crash /project/mygroup/eb-overlay/.eb-local/logs/easybuild-6rg8m0al.log
== resolving dependencies ...
== building and installing GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native...
  >> installation prefix: /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
== fetching files and verifying checksums...
  >> download succeeded: https://ftp.gromacs.org/pub/gromacs/gromacs-2026.4.tar.gz
```

The robot found PLUMED, Python and the toolchain in the stack and built GROMACS alone.
The build tree is on the node's own disk; the crash log is under the project prefix, so a failed build leaves it where you can read it after the job is gone.

## Step 4b: the first attempt failed, and why that is in this lesson

The job script above is the second one.
The first asked for `--ntasks-per-node=1 --cpus-per-task=128`, which reads like the right shape for a compile.
It ran for 30 minutes and failed:

```output
== testing...
ERROR: Shell command failed!
    full command              ->  make check -j 16
    exit code                 ->  2
    output (stdout + stderr)  ->  /scratch-node/you.1234567/eb-local.ytVzBwcf/tmp/eb-yo4wipkh/run-shell-cmd-output/make-2bd3o4v2/out.txt
== FAILED: Installation ended unsuccessfully: shell command 'make ...' failed in test step for GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb (took 30 mins 21 secs)
== Results of the build can be found in the log file(s)
/project/mygroup/eb-overlay/.eb-local/logs/easybuild-GROMACS-2026.4-20261210.135817.wIifr.log
```

Two paths are named.
The command's output is under `/scratch-node`, the job's own disk, and was gone when the job ended.
The EasyBuild log is under the project prefix and was still there after the job had ended.
One `grep` in it:

```bash
grep -a -nE 'Error [0-9]|tests failed' \
    /project/mygroup/eb-overlay/.eb-local/logs/easybuild-GROMACS-2026.4-20261210.135817.wIifr.log
```

```output
8137:100% tests passed, 0 tests failed out of 106
14403:make[3]: *** [python_packaging/gmxapi/test/CMakeFiles/gmxapi_pytest_mpi.dir/build.make:73: python_packaging/gmxapi/test/CMakeFiles/gmxapi_pytest_mpi] Error 1
```

The first of the four builds passed all 106 tests.
The second, the MPI build, failed in the `gmxapi` Python tests, and the lines above line 14403 say why:

```output
There are not enough slots available in the system to satisfy the 4
slots that were requested by the application:

  /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/Python/3.14.2-GCCcore-15.2.0/bin/python
```

That test runs `mpiexec -n 4 python`.
The job had one Slurm task with 128 CPUs, so Open MPI was given one slot and refused to start four processes.
Nothing is wrong with GROMACS, PLUMED or the recipe.
The job had the wrong shape: 128 tasks of one CPU give `make` the same 128 cores and give `mpiexec` its slots.

Name the cause before submitting again.
A second `sbatch` of the same script would have cost another 30 minutes of a full node for the same error.
And note which tool did what here: `eb-local` did not prevent this failure and could not have.
What it did was put the log where it could still be read.
By hand, `eb --tmp-logdir` on project storage does the same; with EasyBuild's default, the log would have been under `/tmp` on a node you can no longer log in to.

The second job asked for `--ntasks-per-node=128 --cpus-per-task=1` and nothing else changed:

```output
== COMPLETED: Installation ended successfully (took 1 hour 15 mins 11 secs)
== Results of the build can be found in the log file(s)
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/easybuild/easybuild-GROMACS-2026.4-20261210.155417.log.bz2
== Build succeeded for 1 out of 1 (total: 1 hour 15 mins 11 secs)
== Summary:
   * [SUCCESS] GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native

eb-local: done. To use the modules in a new shell or job:
  eval "$(eb-local --project /project/mygroup/eb-overlay env)"
```

One hour and fifteen minutes covers four builds of GROMACS (thread-MPI and MPI, each in mixed and double precision) and the test suite of each.

::: spoiler

### By hand

The job script is the By hand block under "Build in a job" in [the eb-local episode](02-user-builds-with-eb-local.md), with this recipe on its last line.
Its four numbered parts:

1. `unset` the loader variables `LD_LIBRARY_PATH`, `LD_PRELOAD` and `LD_AUDIT`, then `BASH_ENV` and `ENV`, then the twelve install variables: `EESSI_CVMFS_INSTALL`, `EESSI_SITE_INSTALL`, `EESSI_USER_INSTALL`, `EESSI_PROJECT_INSTALL`, `EESSI_SITE_SOFTWARE_PREFIX`, `EESSI_SOFTWARE_SUBDIR_OVERRIDE`, `EESSI_ACCELERATOR_TARGET_OVERRIDE`, `EESSI_OVERRIDE_GPU_CHECK`, `EASYBUILD_INSTALLPATH`, `EASYBUILD_INSTALLPATH_SOFTWARE`, `EASYBUILD_INSTALLPATH_MODULES` and `EASYBUILD_PREFIX`.
2. Make a workspace `W` on the node disk and export ten paths.
   Eight are under `W`: `WORKING_DIR`, `TMPDIR`, `TMP`, `TEMP`, `EASYBUILD_BUILDPATH`, `EASYBUILD_TMPDIR`, `XDG_CACHE_HOME` and `CARGO_HOME`.
   Two are under the prefix: `EASYBUILD_SOURCEPATH` and `EASYBUILD_TMP_LOGDIR`.
   Then `export LMOD_EXACT_MATCH=no` and `umask 002`, so that the group can write what a project install creates; a personal install gets `umask 077`.
3. `export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay`, then load `EESSI/2026.06` and `EESSI-extend/2026.06-easybuild`, on the build node.
4. Stop unless `EASYBUILD_INSTALLPATH` is under `/project/mygroup/eb-overlay/versions/`, then run `eb` with the recipe and `--robot="$PWD"`.

For a build of this size two of those lines matter most.
`EASYBUILD_BUILDPATH` on the node disk keeps GROMACS's object files, four builds' worth, off the parallel file system.
And loading EESSI inside the job, on the node, is what makes the `zen2` in the install path accurate: load it on a login node of another CPU type and submit, and the binaries are compiled for one CPU and filed under another.

:::

## Step 5: check it the way it will be used

The build job goes on to use the module the way a production job will: a fresh environment from `eb-local env`, a `module load`, and the two facts the request was about.

```bash
eb-local --project /project/mygroup/eb-overlay list
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
module load GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
command -v gmx_mpi
gmx_mpi --version 2>&1 | grep -E 'GROMACS version|Precision|MPI library|SIMD|Plumed'
gmx_mpi mdrun -h 2>&1 | grep -A1 -- '-plumed'
eb-local --project /project/mygroup/eb-overlay check "$(command -v gmx_mpi)"
```

```output
/project/mygroup/eb-overlay: 1 module(s) for 1 CPU target(s)
MODULE                                           zen2
GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native  x
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/bin/gmx_mpi
GROMACS version:     2026.4-EasyBuild_5.4.2
Precision:           mixed
MPI library:         MPI
SIMD instructions:   AVX2_256
Plumed support:      enabled
 -plumed [<.dat>]           (plumed.dat)     (Opt.)
           Generic data file
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/bin/gmx_mpi: x86_64
  loader   /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib64/ld-linux-x86-64.so.2
eb-local check: no problems
```

`Plumed support: enabled` and the `-plumed` option answer the ticket.
`AVX2_256` is the right instruction set for this node type.
`check` read the binary's loader and each library it needs, seven of them, and found every one under EESSI or the project tree, with `LD_LIBRARY_PATH` unset.

::: spoiler

### By hand

`list` is the `ls` from the By hand block under "See and use what was built" in [the eb-local episode](02-user-builds-with-eb-local.md).
`check` is three commands on the binary:

```bash
bin=$(command -v gmx_mpi)
readelf -l "$bin" | grep 'program interpreter'          # the loader
readelf -d "$bin" | grep -E 'RPATH|RUNPATH|NEEDED'      # the run path, and the libraries it names
env -u LD_LIBRARY_PATH ldd "$bin" \
    | grep -v -e linux-vdso -e /cvmfs/software.eessi.io -e /project/mygroup/eb-overlay
```

The loader has to be the one under the EESSI compatibility layer.
The last command prints each library that resolves outside EESSI and the project tree, so no output is the good answer.
Two things `check` reports are not in these lines.
A `RUNPATH` in the second command is a finding because `LD_LIBRARY_PATH` overrides it, and EESSI builds with `RPATH`.
And a [run path](../learners/reference.md#glossary) into the tree of another [CPU target](../learners/reference.md#glossary) is a finding, which by hand means reading each path for `zen2`.

:::

## Step 6: load it with nothing from this lesson on `PATH`

A fair worry about any wrapper is what happens when it is gone.
This job has no stackhands tool available and loads the build with EESSI-extend alone:

```bash
module purge
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
module load EESSI-extend/2026.06-easybuild
module avail 2>&1 | grep -oE '(GROMACS|PLUMED)/[^ ]+'
module load GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
command -v gmx_mpi
gmx_mpi --version 2>&1 | grep -E 'GROMACS version|MPI library|SIMD'
echo "LD_LIBRARY_PATH has GROMACS: $(echo "${LD_LIBRARY_PATH-}" | grep -c GROMACS || true)"
```

```output
PLUMED/2.10.0-foss-2026.1
GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/bin/gmx_mpi
GROMACS version:     2026.4-EasyBuild_5.4.2
MPI library:         MPI
SIMD instructions:   AVX2_256
LD_LIBRARY_PATH has GROMACS: 0
```

The job took 12 seconds.
The tree is 849 files and 199 MB.

The install is an ordinary EESSI-extend project tree.
`eb-local` chose the variables and checked the result; it left nothing behind that needs it.

## Step 7: hand it over

The reply to the group is four lines for their job script and one fact:

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
module load EESSI-extend/2026.06-easybuild
module load GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
```

Step 6 ran these four lines in a job (with the two `module load` calls separated so `EESSI-extend` adds the project tree to `MODULEPATH` before Lmod resolves the GROMACS module, and with the full `EESSI-extend/2026.06-easybuild` name required under `LMOD_EXACT_MATCH=yes`) and shows what the module then provides.
The fact: this build is for the `zen2` nodes.
A job on another node type loads EESSI for that CPU and will not see this module, which is the safe outcome; [the guard episode](03-guarding-heterogeneous-jobs.md) covers the case where a job inherits the wrong environment and does see it.

To give the same build to a group on another cluster, pack it.
[The closure episode](06-sharing-and-relocating-closures.md) runs `closure plan` and `closure export` on this module: one module to bundle, six dependencies left to EESSI, a 52 MB signed archive in 5.5 seconds.

## What the request cost

| Job | Shape | Slurm wall time | Core-hours |
|---|---|---|---|
| First build, failed in the test step | 1 task, 128 CPUs | 30 min 36 s | 65 |
| Second build, four variants with tests | 128 tasks, 1 CPU each | 1 h 15 min 33 s | 161 |
| Closure plan, export and verify; log and rebuild checks | 16 CPUs | 2 min 40 s | 0.7 |
| Load with EESSI-extend alone | 16 CPUs | 12 s | 0.05 |

The failed attempt is 29% of the total.
The wrong job shape set the cost, and a hand build would have cost the same.
What the tool changed is the time from failure to cause: the EasyBuild log was in the project prefix after the job's disk had gone, and one `grep` named the failing test.

:::: challenge
## The same request for another CPU type

The group also runs on a partition with a newer CPU, where `EESSI_SOFTWARE_SUBDIR` is `x86_64/amd/zen4`.
What do you change in the build job, where does the second build go, and what does a job on either partition put in its script to load the right one?

::: solution
## Solution

Change the partition line of the job script and nothing else.
`eb-local` builds for the node it runs on, so the second install goes to `.../versions/2026.06/software/linux/x86_64/amd/zen4/software/GROMACS/...`, beside the first.

A job on either partition uses the same three lines:

```bash
module purge
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
module load GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
```

The build was repeated for this lesson on a `zen4` node with 192 tasks, `eb-local` 3.17.2 and the project directory on the node's own disk.
`eb-local` named the target in its second line, and EasyBuild's summary came 1 hour 4 minutes later (`JOBID` stands for the job number):

```output
eb-local: installing into /project/mygroup/eb-overlay (project)
eb-local: target x86_64/amd/zen4, build space /scratch-node/alice.JOBID/eb-local-78851/work/eb-local.tdJB5GWQ
== COMPLETED: Installation ended successfully (took 1 hour 4 mins 5 secs)
== Build succeeded for 1 out of 1 (total: 1 hour 4 mins 5 secs)
== Summary:
   * [SUCCESS] GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
```

The same job then ran the checks of Step 5:

```output
/project/mygroup/eb-overlay: 1 module(s) for 1 CPU target(s)
MODULE                                           zen4
GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native  x
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen4/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/bin/gmx_mpi
GROMACS version:     2026.4-EasyBuild_5.4.2
Precision:           mixed
MPI library:         MPI
SIMD instructions:   AVX_512
Plumed support:      enabled
eb-local check: no problems
```

The install path has `zen4` where the first build has `zen2`.
The `SIMD instructions` line reads `AVX_512` on this node and `AVX2_256` on the first: the same recipe, built for each CPU.

Also recorded is the middle line on each partition, in a one-core job with `eb-local` 3.17.2 and a project directory that has no builds in it yet, followed by two lines that show what it set:

```bash
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
echo "EESSI_SOFTWARE_SUBDIR=$EESSI_SOFTWARE_SUBDIR"
echo "$MODULEPATH" | tr ':' '\n' | grep -n eb-overlay
```

On a node of the partition with the older CPU (`AMD EPYC 7H12`):

```output
EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen2
1:/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all
```

On a node of the partition with the newer CPU (`AMD EPYC 9654`):

```output
EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen4
1:/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all
```

The `1:` is the line number `grep -n` prints: the project's module directory for that node's CPU is the first entry of `MODULEPATH`.
The output of `eval` itself, about ten lines from the EESSI and EESSI-extend modules, is left out here.
`eb-local env` loads EESSI on the node the job runs on, so `MODULEPATH` gets the tree for that node's CPU.
Without `eb-local`: `export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay`, `module load EESSI/2026.06`, and `module load EESSI-extend/2026.06-easybuild`, also inside the job and after `module purge`.

:::

::::

:::: challenge
## The build fails in its tests

Suppose one of GROMACS's test binaries fails on your cluster and the build stops.
Which file do you open first, where is it, and what would you have had to do beforehand to have it without `eb-local`?

::: solution
## Solution

The log named on the "Temporary log file in case of crash" line, under `<prefix>/.eb-local/logs/`.
`eb-local` sets `EASYBUILD_TMP_LOGDIR` on project storage, so the log outlives the job.
By hand you would pass `--tmp-logdir` on project storage to `eb`.
The failing test's own output is under `EASYBUILD_TMPDIR`, on the node disk; [the log episode](05-safe-rebuilds-logs-and-provenance.md) shows how to keep that too.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`eb-local` configuration files](https://stackhands.github.io/eb-local/reference/configuration.html) and [environment variables](https://stackhands.github.io/eb-local/reference/environment.html)

::: keypoints
- For a variant of an installed package, start from the recipe in the installed module's `easybuild/` directory; the edit is the judgement and no tool makes it for you.
- `eb-local --explain`, then one command in a job script, builds into a project prefix under the EESSI version and CPU target of the build node.
- The result is a plain EESSI-extend tree: it loads without any stackhands tool.
- Each step has a manual equivalent.
  The tools are worth it when the same request comes in every week.

:::

