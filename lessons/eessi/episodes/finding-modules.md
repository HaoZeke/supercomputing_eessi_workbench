---
title: "Finding and loading a module"
teaching: 20
exercises: 20
---

::: questions
- Which command lists only the modules you can load right now, and which command searches the rest?
- Which Python module is the EESSI 2025.06 default, and what does `python3 --version` print?
- Where do you load `QCG-PilotJob` if `module spider` cannot find it in EESSI?
:::

::: objectives
- Use `module avail`, `module spider`, `module load`, `module list`, `module unload`, and `module purge`.
- Load `Python/3.13.5-GCCcore-14.3.0` and read `Python 3.13.5`.
- Switch to EESSI 2023.06 only after a purge, and read `Python 3.11.5`.
- State that `QCG-PilotJob` is a site module and is not in the EESSI tree.
:::

## Two lists

`module avail` prints modules you can load in this shell, right now. EESSI is hierarchical. A Python build sits behind the stack module, and often behind a compiler module. Until those are loaded, `module avail Python` can be empty or short. That does not mean Python is missing.

`module spider` searches the whole tree. It finds names that `module avail` hides. `module spider Python` is the search you want when you know the program and not the compiler.

`module help` prints the command options. `module whatis Python/3.13.5-GCCcore-14.3.0` prints the short description stored in that module file. `module list` prints what this shell has loaded. `ml` is the short form of `module` once the init script has run. `ml Python/3.13.5-GCCcore-14.3.0` is the same action as `module load Python/3.13.5-GCCcore-14.3.0` (always pass the full `Name/Version-Toolchain`; with `LMOD_EXACT_MATCH=yes`, as on Snellius, bare names such as `module load Python` fail).

| Command | What it does |
| --- | --- |
| `module avail` | Modules you can load right now |
| `module spider` | Every matching module, including hidden ones |
| `module load` | Puts a module in this shell |
| `module unload` | Removes one module |
| `module list` | Shows what is loaded |
| `module purge` | Removes all modules |
| `module whatis` | Prints the module's short description |

## One Python from the 2025.06 stack

Load the stack the way your tab shows, then search.

::: sites module-python
:::

In EESSI 2025.06 the Python modules include:

- `Python/3.12.3-GCCcore-13.3.0`
- `Python/3.13.1-GCCcore-14.2.0`
- `Python/3.13.5-GCCcore-14.3.0` (the default)

The name has the version and the `GCCcore` it was built with. Load the default:

``` bash
module load Python/3.13.5-GCCcore-14.3.0
python3 --version
```

`python3 --version` prints `Python 3.13.5`. `which python3` prints a path under `/cvmfs/software.eessi.io/versions/2025.06/`. The CPU directory in the middle of that path is the one the init script chose. It is not `/usr/bin/python3`.

On Snellius, `module load 2026` selects the 2026 stack, built on EESSI 2026.06. It has `Python/3.13.5-GCCcore-14.3.0`. Snellius sets `LMOD_EXACT_MATCH=yes`, so load the full `Name/Version-Toolchain` that `module spider Python` prints and write it in your notes. Do not invent a version.

A faded load, for the stack this course uses:

``` bash
module load Python/________
python3 --version
```

The module is `Python/3.13.5-GCCcore-14.3.0`. The version line is `Python 3.13.5`.

## Unload one, or clear the shell

`module unload Python/3.13.5-GCCcore-14.3.0` removes that Python. The stack module can stay loaded. `module list` no longer includes the Python name.

`module purge` removes every module. `module list` then reports that no modules are loaded. Purge is the step between stacks.

EESSI 2023.06 has `Python/3.11.5-GCCcore-13.2.0`. After a purge:

``` bash
module load EESSI/2023.06
module load Python/3.11.5-GCCcore-13.2.0
python3 --version
```

`python3 --version` prints `Python 3.11.5`. Do not load `EESSI/2025.06` and `EESSI/2023.06` in one shell. Do not source an EESSI init script and then `module load 2025` or `module load 2026` on top of it. Two stacks in one shell is how two Pythons end up on `PATH`.

::: callout
## Conda stays separate

A Conda environment and a loaded module often conflict. The site stack is the supported copy. Do not mix a Conda `activate` with these modules in the same shell.
:::

## QCG-PilotJob is not in EESSI

`module spider QCG-PilotJob` in an EESSI-only shell does not find it. The tool is not part of the 2025.06 release. Do not spend the episode walking the CVMFS tree looking for it.

On the clusters it is a site module. Take the load line from the tab.

::: sites qcg-modules
:::

Course scripts name `QCG-PilotJob/0.14.1-GCCcore-14.2.0` after initializing EESSI 2025.06 and adding the course CVMFS module path. If `module spider QCG-PilotJob` prints a different full name on your cluster, load the exact full name it prints. The container will still not have it. Later episodes that need the pilot use the cluster.

::: caution
## Login node

`python3 --version` and `module list` are fine on the login node. A long Python script is not. The login node is shared. Send the long run to the queue.
:::

:::: challenge
## Predict the version lines

Write down the two version lines before you run the block. Use a shell you are allowed to purge.

In the container, or on any machine where `/cvmfs/software.eessi.io` is mounted:

``` bash
command -v module >/dev/null && module purge
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
module load Python/3.13.5-GCCcore-14.3.0
python3 --version
module purge
module load EESSI/2023.06
module load Python/3.11.5-GCCcore-13.2.0
python3 --version
```

On a cluster, do not source the init script in a shell where you also ran `module load 2025` or `module load 2026`. Use the tab's load command for your cluster's stack (`2026` on Snellius, `2025` on the course cluster), check `python3 --version`, purge, and only then try `EESSI/2023.06`. If that module name does not exist on Snellius, stop. Do not load a second stack on top of the first.

::: solution
## Solution

In the EESSI client the two `python3 --version` lines are:

``` text
Python 3.13.5
Python 3.11.5
```

The first comes from `Python/3.13.5-GCCcore-14.3.0` on EESSI 2025.06. The second comes from `Python/3.11.5-GCCcore-13.2.0` on EESSI 2023.06. `module purge` between them is required. `which python3` for the first load starts with `/cvmfs/software.eessi.io/versions/2025.06/`.

On Snellius, if the 3.13.5 module name is absent, the version line is the one for the module you actually loaded. Record that name. If `EESSI/2023.06` is missing, stop there and keep the purge.

If the init script stops on an unset variable, run `set +u` before `source` and `set -u` afterwards. The two version lines do not change.
:::
::::

:::: challenge
## List, unload, purge

Load the 2025.06 default Python. Run `module list`. Unload that Python module and run `module list` again. Purge and run `module list` a third time. What happens to the Python name?

::: solution
## Solution

After the load, `module list` includes `Python/3.13.5-GCCcore-14.3.0`. Loading Python also loads the libraries it needs, so `module list` shows those too. That is expected.

After `module unload Python/3.13.5-GCCcore-14.3.0`, that name is gone. The stack module can still be listed.

After `module purge`, `module list` reports that no modules are loaded. The next `python3` is no longer the stack copy unless something else on `PATH` provides one.
:::
::::

:::: challenge
## Search for a module that is not in the stack

Run `module spider QCG-PilotJob` in a shell that has only EESSI loaded. Then look at the tab above and say where the tool actually comes from.

::: solution
## Solution

Spider reports that it cannot find `QCG-PilotJob` in the EESSI tree. That result is correct. The tool is not in the 2025.06 release.

On a cluster, load it the way the tab shows: on the course cluster, source the EESSI 2025.06 init script, run `module use /cvmfs/course.surf-src.cvmfs/eessi/versions/2025.06/software/linux/x86_64/amd/zen2/modules/all`, and load `QCG-PilotJob/0.14.1-GCCcore-14.2.0`; on Snellius, load `2026` first, check `module spider QCG-PilotJob`, and load the exact full module name it prints (`LMOD_EXACT_MATCH=yes` rejects bare names). `module list` then includes `QCG-PilotJob`.

The container has no site module to add. A failed spider search there does not mean you should install a private copy during this lesson.
:::
::::

::: keypoints
- `module avail` is the current level. `module spider` searches the rest.
- `module load` selects. `module unload` removes one. `module purge` clears the shell.
- EESSI 2025.06 default Python is `Python/3.13.5-GCCcore-14.3.0`, and `python3 --version` prints `Python 3.13.5`.
- EESSI 2023.06 has `Python/3.11.5-GCCcore-13.2.0`. Purge before you load it.
- `QCG-PilotJob` is a site module. Spider does not find it in EESSI.
:::
