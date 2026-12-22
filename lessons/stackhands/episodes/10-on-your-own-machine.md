---
title: "No cluster: the same stack on your own Linux machine"
teaching: 20
exercises: 10
---

::: questions
- I use conda on a workstation and have never submitted a job.
  Is any of this for me?
- What replaces `environment.yml`, `conda activate` and `conda install`?
- Where does this do less than conda, and where does it do more?

:::

::: objectives
- Load optimised scientific software on a Linux machine without Slurm, root access or a per-project download.
- Pin a project to an exact set of modules with `eb-local dev --lock`, and load it again with `--locked`.
- Compile your own code against the stack and check what the binary will load at run time.
- Say when conda remains the better tool.

:::

The earlier episodes work on a cluster.
`eb-local` does not need one: on a machine with no `sbatch` it works in workstation mode by itself, with builds in a private directory on the local disk.
The software comes from the same place as on a cluster, EESSI, which a Linux machine mounts over the network with CernVM-FS.
A file is fetched the first time something opens it and cached after that.

## What you need

- A Linux machine, or Linux under WSL, with CernVM-FS installed and the EESSI repository mounted: `ls /cvmfs/software.eessi.io/versions/2026.06` lists directories.
  [The EESSI documentation](https://www.eessi.io/docs/getting_access/native_installation/) has the install steps.
- `eb-local` 3.17.2 on `PATH` ([Setup](../learners/setup.md)).
- A project directory.
  The commands use `~/projects/analysis` in its place.
- One C file, `hello.c`, which you write.
  This episode shows it.
- No cluster, no file from a repository and no result of an earlier episode.

## Stock first: what conda already gives you

If conda works for you, here is what it does well, and it is a lot:

- It runs on Linux, macOS and Windows.
  EESSI is Linux, including Linux under WSL on Windows.
- conda-forge has far more packages than EESSI's 2026.06 release.
- An environment is a directory you own; you need no mount.

It costs you in other places.
Every environment is a new download and a new copy: a scientific Python environment is commonly several gigabytes and tens of thousands of files, for each project.
Binaries are built for a baseline CPU, so the linear algebra in your laptop's environment does not use what the laptop's CPU has unless the package dispatches at run time.
And the environment on your laptop is not the environment on the cluster you move to when the problem grows: the MPI library is a different one, and the day you need the cluster's interconnect or GPUs the conda build of your code is the wrong build.

EESSI plus `eb-local` trades in the other direction: nothing to download for each project, one build for each CPU family, and the same EESSI 2026.06 module tree on the laptop and on the cluster (on Snellius, `module load 2026` also applies site runtime overlays such as for `OpenMPI/5.0.10-GCC-15.2.0`).

## What this machine can do

`doctor` reads the machine and says what a build or a load would use.
On a laptop with an Intel CPU, nothing configured:

```bash
eb-local doctor
```

Recorded with `eb-local` 3.8.2:

```output
ok   eb-local 3.8.2
ok   builds use a private workspace on this workstation's local disk
ok   installs go to /home/you/eessi: a user install, prefix from default
ok   no other EESSI or EasyBuild install variable is set in this shell
ok   `eb-local eb` sources /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
ok   `eb-local eb` exports EESSI_USER_INSTALL=/home/you/eessi, the prefix selected by configuration
info timezone target /usr/share/zoneinfo/Region/City
info no runtime-injected host library directory was found
ok   workstation build space /home/you/.cache/eb-local/work: 233617956864 free bytes; this file system does not count inodes
info EESSI is not loaded in this shell; eval "$(eb-local env)" loads it with your modules
info eessi-arch-guard is not on PATH; builds, env and dev load EESSI for the target EESSI detects
warn your modules are not on MODULEPATH in this shell; eval "$(eb-local env)"
info no module command in this shell; builds source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
ok   rtrash is on PATH: clean and uninstall move files to the trash

Nothing above stops a build.
```

No site file, no Slurm, no module command installed on the machine: the report says where each of those comes from instead.
The home directory and the time zone are placeholders.
Without the `/cvmfs/software.eessi.io` mount, the fifth line is a `FAIL` that names the missing file, and [the EESSI installation page](https://www.eessi.io/docs/getting_access/native_installation/) has the two packages to install.

::: spoiler

### By hand

```bash
ls /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash   # EESSI is mounted; this is the file a build sources
command -v sbatch || echo "no Slurm here"                     # so builds run in local storage
env | grep -E '^(EESSI_|EASYBUILD_)'                          # nothing left over from another session
type module 2>/dev/null || echo "no module command"           # then EESSI's own Lmod is used
df -h "${XDG_CACHE_HOME:-$HOME/.cache}"                       # room for a build workspace
```

Run in a batch job on a machine that does have Slurm, with EESSI 2026.06 mounted, the five commands printed:

```output
/cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
/usr/bin/sbatch
no module command
Filesystem             Size  Used Avail Use% Mounted on
/dev/mapper/cryptroot  1.9T  1.2T  656G  65% /home
```

The second line is the path of `sbatch`; a laptop prints `no Slurm here` in its place.
The `env` command printed nothing, and the batch shell had no `module` command.

Five of the fourteen lines, and the five that decide whether anything works.
The rest of the report says where each default comes from, which by hand is reading the `eb-local` reference.

:::

## `conda activate`, without an environment to create

```bash
eval "$(eb-local env)"
module load SciPy-bundle/2026.05-gfbf-2026.1
command -v python
python -c 'import numpy, scipy, sys; print(sys.version.split()[0], numpy.__version__, scipy.__version__)'
echo "LD_LIBRARY_PATH=${LD_LIBRARY_PATH-unset}"
```

```output
/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/intel/haswell/software/Python/3.14.2-GCCcore-15.2.0/bin/python
3.14.2 2.4.6 1.17.1
LD_LIBRARY_PATH=unset
```

The two commands took 4.7 seconds on the first use, most of it fetching files that are cached afterwards.
Three things in the output are worth a second look:

- `intel/haswell` in the path.
  EESSI looked at this CPU and chose the build made for its family.
  On a cluster node with a newer CPU the same two commands give the build for that one.
- `LD_LIBRARY_PATH=unset`.
  Every binary records where its libraries are, so nothing in your shell can make it load a different one.
  Most "it worked yesterday" reports with conda environments on clusters are a library path.
- Nothing was installed.
  EESSI 2026.06 has about 460 modules for each CPU target; `module avail` lists them.

::: spoiler

### By hand

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
module load SciPy-bundle/2026.05-gfbf-2026.1
```

On a machine with an AMD Zen 5 CPU the two commands printed:

```output
Module for EESSI/2026.06 loaded successfully
EESSI has selected x86_64/amd/zen5 as the compatible CPU target for EESSI/2026.06
EESSI did not identify an accelerator on the system
(for debug information when loading the EESSI module, set the environment variable EESSI_MODULE_DEBUG_INIT)
```

All four lines come from the `source` command, and the second names the build EESSI chose for this CPU.
`module load` printed nothing.

That is all `eb-local env` does for software that EESSI already has.
It earns its place once you install something of your own: it adds your prefix to `MODULEPATH` for the [CPU target](../learners/reference.md#glossary) of this machine, which by hand is `export EESSI_USER_INSTALL=$HOME/eessi` and `module load EESSI-extend/2026.06-easybuild`, in that order.

:::

## `environment.yml`: a project pinned to exact modules

`eb-local dev` loads modules plus a build environment, so `gcc`, `make` and `cmake` use the stack's compilers.
With `--lock` it records what was loaded:

```bash
cd ~/projects/analysis
eval "$(eb-local dev --lock SciPy-bundle/2026.05-gfbf-2026.1 matplotlib/3.10.9-gfbf-2026.1)"
```

```output
eb-local: wrote eb-local.lock: 69 modules for x86_64/intel/haswell; `eb-local dev --locked` loads them again
```

Two modules were asked for and 69 were loaded: the lock names every one of them, with the EESSI version and the CPU target.
`dev --lock` runs the lines in a child shell and prints nothing on stdout, so the `eval` around it changes nothing in this shell; the modules are loaded by `dev --locked`, shown next.
It is one line of JSON, small enough to commit:

```output
{"schema_version":1,"kind":"dev-lock","stack":"EESSI/2026.06","eessi_version":"2026.06","cpu_target":"x86_64/intel/haswell","accelerator_target":"","modules":["EESSI/2026.06","EasyBuild/5.4.2","EESSI-extend/2026.06-easybuild", ...]}
```

A collaborator, or you next year, loads exactly that set:

```bash
eval "$(eb-local dev --locked)"
command -v python gcc
python -c 'import numpy, scipy, matplotlib; print(numpy.__version__, scipy.__version__, matplotlib.__version__)'
```

```output
/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/intel/haswell/software/Python/3.14.2-GCCcore-15.2.0/bin/python
/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/intel/haswell/software/buildenv/default-foss-2026.1/bin/rpath_wrappers/gcc_wrapper/gcc
2.4.6 1.17.1 3.10.9
```

`eb-local.lock` is written into the directory you run the command in, and `--locked` reads it from there.
`eb-local dev --envrc` writes the same line into `.envrc`, so with [direnv](https://direnv.net/) the project environment loads when you `cd` into the directory and unloads when you leave it.

The difference from a conda lock file is what the lock points at.
A conda lock lists packages to download and unpack again.
This one lists modules that already exist, not writable and identical for everyone, at a path that is the same on every machine that mounts EESSI.
Loading it downloads nothing new and creates no files in the project.

::: spoiler

### By hand

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
module load SciPy-bundle/2026.05-gfbf-2026.1 matplotlib/3.10.9-gfbf-2026.1 buildenv/default-foss-2026.1
module --terse list 2> modules.txt        # the lock
module purge && module load EESSI/2026.06 && module load $(grep -v '^EESSI/' modules.txt)   # the reload
```

On a machine with an AMD Zen 5 CPU the four commands printed:

```output
Module for EESSI/2026.06 loaded successfully
EESSI has selected x86_64/amd/zen5 as the compatible CPU target for EESSI/2026.06
EESSI did not identify an accelerator on the system
(for debug information when loading the EESSI module, set the environment variable EESSI_MODULE_DEBUG_INIT)
Module for EESSI/2026.06 loaded successfully
```

The first four lines come from the `source` command and the last from the reload.
`modules.txt` had 67 lines (the lock above also names `EasyBuild` and `EESSI-extend`, which this hand version does not load), and after the reload 67 modules were loaded again.
The reload loads `EESSI/2026.06` in a command of its own.
Lmod looks for every module of one `module load` before it loads any, and the other 66 are on `MODULEPATH` once `EESSI/2026.06` is loaded.
With all 67 names in one `module load`, Lmod answered that the modules `exist but cannot be loaded as requested` and loaded `EESSI/2026.06` alone.

The hand version works until the file is used on a machine with another CPU family or another EESSI version, where the same names can mean other builds.
The lock records both and `--locked` checks them.

:::

## Your own code, compiled against the stack

Inside the `dev` environment, a compile is a compile:

`hello.c` is any C program.
The recorded one is not in a repository; this file prints the same line:

```c
#include <stdio.h>

int main(void)
{
    puts("built against the stack");
    return 0;
}
```

```bash
gcc -O2 hello.c -o hello
./hello
eb-local check ./hello
```

```output
built against the stack
./hello: x86_64
  loader   /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib64/ld-linux-x86-64.so.2
  needs    libc.so.6 => /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib/../lib64/libc.so.6   [RPATH]
eb-local check: no problems
```

The `gcc` here is a wrapper that records the library paths in the binary.
`check` reads the result: the loader and the C library both come from EESSI.
That binary runs unchanged on any machine that mounts EESSI and has a CPU of this family or newer, whatever Linux distribution it runs, which is the property people usually reach for a container to get.

::: spoiler

### By hand

```bash
readelf -l ./hello | grep 'program interpreter'
readelf -d ./hello | grep -E 'RPATH|RUNPATH|NEEDED'
env -u LD_LIBRARY_PATH ldd ./hello
```

The interpreter and every library `ldd` resolves have to start with `/cvmfs/software.eessi.io`; the `linux-vdso` line comes from the kernel and has no path.
So does each entry of the [run path](../learners/reference.md#glossary), except an entry that starts with `$ORIGIN`, which stands for the directory of the binary.
For a `hello` compiled with `eb-local` 3.13.0 on a machine with an AMD Zen 5 CPU, the three commands printed six lines.
The `RPATH` line is about 6600 characters long, too long to show here: 57 entries, 54 of them under `/cvmfs/software.eessi.io` and three that start with `$ORIGIN`.
A loader under `/lib64` is the laptop's own, and a binary with it depends on this distribution's C library.
`check` makes the same three reads, ignores `LD_LIBRARY_PATH` as the `env -u` does, and names each problem on a line of its own.

:::

## `conda install` for what EESSI lacks

Software that EESSI does not have is built from an EasyBuild recipe into a directory you own.
`--explain` prints what a build would run, without running it:

```bash
eb-local --explain zlib-1.3.2-GCCcore-15.2.0.eb
```

```output
# eb-local --explain: the script a build runs, with its environment and arguments. Nothing was created or run.
# Installs as a user install into /home/you/eessi (prefix from default).
# Checks first: a private workspace on this workstation's local disk,
#   and a prefix, sources and logs that are not on shared or node-local scratch.
# W is a new private workspace eb-local makes there; it is removed after a good build.
```

The build itself is the one from [the eb-local episode](02-user-builds-with-eb-local.md) without the job script: `eb-local RECIPE.eb --robot`.
[The from-scratch episode](07-from-scratch-eon.md) writes a recipe for a package that has none, and `eb-stack` can draft one from a conda-forge recipe.
Pure-Python packages need none of that: `python -m venv` on top of the loaded Python, and `pip install` into it, as with any Python.

`zlib-1.3.2-GCCcore-15.2.0.eb` is not a file in your directory.
It is one of the [easyconfigs](../learners/reference.md#glossary) that come with the EasyBuild in EESSI, and `eb-local` finds it by name.
`eb-local eb -- --search zlib-1.3` lists the ones whose name matches.
A recipe of your own is named by its path.

## Where conda remains the better tool

- On macOS, or on Windows without WSL.
- On a machine where you cannot have CernVM-FS installed and cannot use a container.
  (`eb-local mirror` copies a chosen part of EESSI to such a machine, at a cost of gigabytes.)
- When the package you need is on conda-forge, is not in EESSI, and you need it today.
  Writing a recipe takes an afternoon.
- For a short-lived environment where neither CPU-specific builds nor moving to a cluster will ever matter.

Where this is the better tool: compiled, numerical work on Linux that has to give the same answer on the laptop and on the cluster, at the speed each CPU allows.

| conda | here | what changes |
|---|---|---|
| `conda create -n proj numpy scipy` | nothing | the software exists already |
| `conda activate proj` | `eval "$(eb-local dev --locked)"` | no environment directory |
| `environment.yml`, `conda-lock.yml` | `eb-local.lock` | names existing modules, with CPU target |
| `conda install pkg` | `module load Name/Version-Toolchain`, or `eb-local PKG.eb --robot` | built for this CPU family |
| `conda env export` to a colleague | commit `eb-local.lock` | nothing to download on their side |
| a container, for another distribution | the same binary | the loader and C library come from EESSI |

:::: challenge
## Move a project off conda

A project has `environment.yml` with `python=3.14`, `numpy`, `scipy`, `matplotlib`, `mpi4py` and one pure-Python package from PyPI that EESSI does not have.
Give the commands that set the project up here, and say what you would commit.

::: solution
## Solution

```bash
cd ~/projects/analysis
eb-local dev --lock SciPy-bundle/2026.05-gfbf-2026.1 matplotlib/3.10.9-gfbf-2026.1 mpi4py/4.1.2-gompi-2026.1
eb-local dev --locked --envrc
eval "$(eb-local dev --locked)"
command -v python
python -m venv --system-site-packages .venv
.venv/bin/pip install the-pypi-package
.venv/bin/python -c 'import numpy, scipy, matplotlib, mpi4py; print(numpy.__version__, scipy.__version__, matplotlib.__version__, mpi4py.__version__)'
```

Run for this lesson with `eb-local` 3.17.2 on a machine with an AMD Zen 2 CPU, with `tomli-w` as the PyPI package:

```output
Module for EESSI/2026.06 loaded successfully
eb-local: wrote eb-local.lock: 68 modules for x86_64/amd/zen2; `eb-local dev --locked` loads them again
eb-local: wrote .envrc in /home/alice/projects/analysis; run `direnv allow` there to load it
Module for EESSI/2026.06 loaded successfully
/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/Python/3.14.2-GCCcore-15.2.0/bin/python
Requirement already satisfied: tomli-w in /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/Python-bundle-PyPI/2026.04-GCCcore-15.2.0/lib/python3.14/site-packages (1.2.0)

[notice] A new release of pip is available: 25.3 -> 26.3.1
[notice] To update, run: /home/alice/projects/analysis/.venv/bin/python -m pip install --upgrade pip
2.4.6 1.17.1 3.10.9 4.1.2
```

Three steps, in this order.
`dev --lock` writes the lock and changes nothing in the shell.
`dev --locked --envrc` writes an `.envrc` whose line is `eval "$(/home/alice/.local/bin/eb-local dev --locked)"`, so direnv loads what the lock names.
`eval "$(eb-local dev --locked)"` loads the 68 modules into this shell, and `python` is then the one from EESSI.

Do not write `eb-local dev --lock --envrc MODULE...` on one line with release 3.17.2: it writes an `.envrc` that names the modules and writes no lock, and it says nothing about the dropped option.
A venv made before the `eval` uses the system `python`; on the machine of this run that was Python 3.9, and `import scipy` failed in it.

`pip` found `tomli-w` in EESSI through `--system-site-packages` and installed nothing, so the stand-in was a poor one: check with `pip` inside the venv before you decide a package is missing.
A package EESSI lacks is downloaded into `.venv`.
Commit `eb-local.lock`, `.envrc` and a `requirements.txt` with the one PyPI package pinned.
Do not commit `.venv`.
`--system-site-packages` lets the virtual environment see NumPy, SciPy and mpi4py from the modules, so `pip` installs the one package and nothing else.
`mpi4py` here (`mpi4py/4.1.2-gompi-2026.1`) is built against the stack's Open MPI (`OpenMPI/5.0.10-GCC-15.2.0`, which on Snellius also gets site runtime settings from `module load 2026`), which is the reason to take it from a module and not from PyPI.

:::

::::

:::: challenge
## The same two commands on a cluster node

You log in to a cluster node with an AMD Zen 4 CPU, where EESSI detects `x86_64/amd/zen4`, and run the same `eval "$(eb-local env)"` and `module load SciPy-bundle/2026.05-gfbf-2026.1`.
Which part of the `command -v python` path is different from the laptop's, and what does the `LD_LIBRARY_PATH` line print?
You then run `eval "$(eb-local dev --locked)"` in a copy of the project whose `eb-local.lock` was written on the laptop.
What happens?

::: solution
## Solution

The CPU target in the path changes from `x86_64/intel/haswell` to `x86_64/amd/zen4`.
The rest stays: the same repository, the same EESSI version, the same `Python/3.14.2-GCCcore-15.2.0`.
EESSI looked at the CPU and chose the build made for its family.
The last line still prints `LD_LIBRARY_PATH=unset`.
Each binary records where its libraries are.

The lock does not load.
It records `"cpu_target":"x86_64/intel/haswell"`, and `--locked` checks that against the shell's target: the lines it prints say that the targets differ and load none of the lock's modules.
The same names would mean other builds here.
Run `eb-local dev --lock` with the same two modules on the Zen 4 node to write a lock for it.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)

::: keypoints
- `eb-local` needs no cluster: with no Slurm it works in workstation mode, with nothing configured.
- `eval "$(eb-local env)"` and `module load` replace creating and activating an environment; the software is already there, built for this CPU family.
- `eb-local dev --lock` pins a project to exact modules, EESSI version and CPU target; `--locked` loads that set again and downloads nothing new.
- A binary compiled in `dev` takes its loader and libraries from EESSI, so it runs on any distribution that mounts EESSI.
- conda remains the better tool on macOS and Windows, and for packages that conda-forge has and EESSI lacks.

:::
