---
title: "Project and personal builds with eb-local"
teaching: 20
exercises: 15
---

::: questions
- When is `EESSI-extend` on its own enough for a user install?
- Which environment variables decide where a build goes, and what does `eb-local` do with each?

:::

::: objectives
- Say when plain `EESSI-extend` is enough and which three things go wrong when it is not.
- Read `eb-local config --check`, `doctor` and `--explain`, and name every variable a build sets or removes.
- Build an easyconfig into a project prefix inside a job, and load it in a batch script.
- Write the same build by hand from the `--explain` output.

:::

## What you need

- A login on a Slurm cluster with EESSI 2026.06 mounted.
  `ls /cvmfs/software.eessi.io/versions/2026.06` lists it.
- `eb-local` 3.15.1 on `PATH`, installed as [Setup](../learners/setup.md) shows.
  The outputs here were recorded with 3.8.0, which the first line of the `doctor` output names.
- A project directory that your group can write, with the setgid bit set.
  Every command uses `/project/mygroup/eb-overlay` in its place.
  `eb-local --project` refuses a directory that does not exist or is not setgid, so make it once: `mkdir -p /project/mygroup/eb-overlay`, `chgrp mygroup /project/mygroup/eb-overlay`, `chmod 2770 /project/mygroup/eb-overlay` (on Snellius, inside your project space under `/projects/`).
- A site file for your cluster, which says where Slurm mounts a job's own disk.
  The site writes it once.
  This episode shows one, and [the eOn episode](07-from-scratch-eon.md) writes one with `eb-local site install`.
- An [easyconfig](../learners/reference.md#glossary) to build.
  The commands use `my-tool-1.2.3-foss-2026.1.eb` in its place.
  `eb-local eb -- --search NAME` lists the ones EasyBuild has, and you name one of those by its file name alone.
- Two values from your site's documentation: a partition name for `YOUR_PARTITION` and the node feature that marks nodes with a local disk for `YOUR_LOCAL_DISK_FEATURE`.
- No result of an earlier episode.
  One output further down comes from the build of [the GROMACS episode](08-user-request-gromacs-plumed.md); the job script in its Step 4 recreates it.

Two files of this episode are in public repositories.
Both files are shown in full, so you can read on without a clone:

```bash
git clone https://github.com/stackhands/eb-local.git
git clone https://github.com/stackhands/easybuild-workflow-template.git
```

```text
examples/
|-- overlays/
|   `-- OpenMPI.site.overlay.toml
`-- sites/
    `-- example.toml
```

```text
recipes/
`-- workflow-hello-1.0.eb
```

An easyconfig is a short file in Python syntax.
This one is the example recipe of the workflow template: a name, a version, a [toolchain](../learners/reference.md#glossary), a source archive with its checksum, and a [sanity check](../learners/reference.md#glossary) that says which file an install has to contain:

```python
easyblock = 'Tarball'

name = 'workflow-hello'
version = '1.0'

homepage = 'https://github.com/stackhands/easybuild-workflow-template'
description = 'Example shell command for an owned-prefix installation.'

toolchain = SYSTEM
sources = [SOURCE_TAR_GZ]
checksums = ['77fa6c38ac57610a368f3ed41cd89a084ed5844199a774c7dd8ee45b635c2482']

sanity_check_paths = {'files': ['bin/workflow-hello'], 'dirs': []}
sanity_check_commands = ['workflow-hello']

moduleclass = 'tools'
```

Source: [`recipes/workflow-hello-1.0.eb`](https://github.com/stackhands/easybuild-workflow-template/blob/main/recipes/workflow-hello-1.0.eb) in `easybuild-workflow-template`.

`my-tool-1.2.3-foss-2026.1.eb` has the same shape, with `toolchain = {'name': 'foss', 'version': '2026.1'}` and a list of `dependencies`.
[The eOn episode](07-from-scratch-eon.md) and [the GROMACS episode](08-user-request-gromacs-plumed.md) show two such recipes.

## When EESSI-extend alone is enough

EESSI already provides the way to install on top of it.
This works, today, with no extra tool:

```bash
export EESSI_USER_INSTALL=$HOME/eessi
mkdir -p "$EESSI_USER_INSTALL"
module load EESSI/2026.06
module load EESSI-extend/2026.06-easybuild
eb my-tool-1.2.3-foss-2026.1.eb --robot
```

`my-tool-1.2.3-foss-2026.1.eb` stands for a recipe of yours, so this lesson shows no output for these four lines.
If you install one package, once, for yourself, on a cluster where every node has the same CPU, use that and skip the rest of this episode.
`eb-local` does not replace EESSI-extend.
It calls it.
What it adds is the set of things around those four lines that go wrong when the build is for somebody else, on a cluster with more than one CPU type, and has to be found again in six months.

Three of them come up in tickets:

1. **One prefix, two CPU types.** EESSI-extend installs under the [CPU target](../learners/reference.md#glossary) of the node the module was loaded on.
   Load it on a `zen2` login node, build in a job on a `zen4` node without reloading, and `zen4` code is installed in the `zen2` tree.
2. **A shell that already has something set.** `EESSI_PROJECT_INSTALL`, `EASYBUILD_INSTALLPATH` or `EASYBUILD_PREFIX` left over from an earlier session changes where the next build goes, and nothing says so.
3. **A build tree on the shared file system.** EESSI-extend's default work directory is `/tmp/$USER`.
   On a login node that is the wrong place to compile.
   In a job, whether it is the node's own disk depends on the site.

## What eb-local decides, and where it says so

Every setting has a source, and one command prints them all:

```bash
eb-local --project /project/mygroup/eb-overlay config --check
```

```output
profile                      (none)
project                      /project/mygroup/eb-overlay   [option --project]
stack.module                 EESSI/2026.06   [default]
stack.extend                 EESSI-extend/2026.06-easybuild   [default]
dev.buildenv                 buildenv/default-foss-2026.1   [default]
build.allocation_hint        salloc -p cpu -n 16 -t 02:00:00   [site /etc/eb-local/site.toml:16]
build.clear_foreign_prefixes false   [default]
storage.node_local_root      /scratch-node   [site /etc/eb-local/site.toml:10]
storage.node_local_mount     %u.%j   [site /etc/eb-local/site.toml:11]
storage.node_local_fstype    xfs   [site /etc/eb-local/site.toml:12]
storage.shared_scratch       /scratch-local   [site /etc/eb-local/site.toml:13]
...
```

The bracket after each value names its source: a default, an option, or a line of the site file.
The `storage` lines are the site saying once where Slurm mounts a job's own disk, so that no user has to know.
`/scratch-node` and `/scratch-local` are the scratch paths of the example cluster; yours will differ.
(The listing is shortened; the full one has 38 lines.)

The site file is TOML.
The `eb-local` repository has a worked one for a made-up cluster.
Its last five lines, a comment about a secrets store, are left out here:

```toml
# Site example: an eb-local site file template for Example University, a
# site that does not exist. It is a worked example of a site's own
# template, not a default, and is not built into eb-local; a site keeps its
# own in a repository of its own. From a checkout of eb-local:
#   eb-local site install examples/sites/example.toml [--set partition=gpu]
# On nodes with the Slurm feature local-disk, each allocation gets its own
# mount of the node's disk, /local/<user>.<job id>. /scratch is the
# parallel file system, which builds must avoid.

[storage]
node_local_root = "/local"
node_local_mount = "%u.%j"
node_local_fstype = "xfs"
shared_scratch = ["/scratch"]

[build]
allocation_hint = "salloc -p {{partition:cpu}} -n 16 -t 02:00:00 --constraint=local-disk"
# site_toolchains = ["intel/2026.1"]

# Software is built for the CPU of the node that builds it, so each
# partition whose nodes have a CPU of their own is a node type, and
# eb-local --explain prints an sbatch line for each.
[build.node_types]
cpu = "-p cpu -n 16 -t 02:00:00 --constraint=local-disk"
gpu = "-p gpu -n 16 -t 02:00:00 --gpus=1 --constraint=local-disk"
```

Source: [`examples/sites/example.toml`](https://github.com/stackhands/eb-local/blob/main/examples/sites/example.toml) in `eb-local`, lines 1-25.

Each `storage` line of the `config --check` output is one key of the `[storage]` table, and `build.allocation_hint` is the first key of `[build]`.
The values on the example cluster differ (`/scratch-node` and `/scratch-local` there, `/local` and `/scratch` here); the keys are the same.
For your site, change the four `[storage]` values and the partition names.
The comment at the top of the file gives the command that installs it.
`eb-local` reads the first site file that exists of four: `config.toml` beside the program, `/etc/eb-local/config.toml`, `eb-local.conf` beside the program, and `/etc/eb-local.conf`.
A file with another name or place is named with `--config FILE` or `EB_LOCAL_CONFIG=FILE`, and counts as the site file when root or the owner of the program owns it.
The example cluster names its file that way, which is why the brackets in the output above show `/etc/eb-local/site.toml`.

::: spoiler

### By hand

A setting takes the last value among the built-in default, the site file, your own file, an `EB_LOCAL_*` variable and an option.
Read them in that order:

```bash
cat /etc/eb-local/config.toml                                            # the site file; use the path the brackets name
cat "${XDG_CONFIG_HOME:-$HOME/.config}/eb-local/config.toml" 2>/dev/null # your own file, if you have one
env | grep '^EB_LOCAL_'                                                  # a variable overrides both files
```

The three commands print the configuration of your site and your account.
`--project` on the command line overrides all three.
Reading leaves two things to you.
The defaults are in no file.
A profile, chosen with `--profile`, `EB_LOCAL_PROFILE` or a `default_profile` line, changes settings from inside either file.
When a script needs one resolved value, `eb-local config --get KEY` prints it.

Your own file is optional and has the same syntax.
This one, from the `eb-local` configuration reference, defines three profiles.
Change the module names and the project path to yours:

```toml
# ~/.config/eb-local/config.toml
default_profile = "mine"

[profile.mine]
dev.modules = ["FFTW/3.3.10-GCC-15.2.0"]

[profile.group]
project = "/path/to/project/eessi"

[profile.gpu]
dev.modules = ["CUDA/13.3.0"]
```

Source: [`docs/orgmode/reference/configuration.org`](https://github.com/stackhands/eb-local/blob/main/docs/orgmode/reference/configuration.org) in `eb-local`, lines 64-74.

:::

`eb-local doctor` reads the shell you are in and says what would get in the way of a build:

```bash
eb-local --project /project/mygroup/eb-overlay doctor
```

```output
ok   eb-local 3.8.0
ok   site file /etc/eb-local/site.toml
ok   builds use the allocation's own xfs mount /scratch-node/%u.%j
ok   installs go to /project/mygroup/eb-overlay: a project install, prefix from option --project
warn project directory /project/mygroup/eb-overlay has no setgid bit, so installs keep the installer's group; chmod g+s it
ok   no other EESSI or EasyBuild install variable is set in this shell
ok   `eb-local eb` exports EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay, the project selected by configuration
info LD_PRELOAD loads only the site's usage tracker; builds leave it out
warn PKG_CONFIG_PATH entry /opt/mellanox/dpdk/lib64/pkgconfig is outside the approved prefixes; a build keeps it until build.clear_foreign_prefixes is set
info not in a Slurm job; builds need one on the node type that will run the software, for example: salloc -p cpu -n 16 -t 02:00:00
warn LMOD_EXACT_MATCH=yes is set; bare `module load EESSI-extend/2026.06-easybuild` fails in manual shells, so builds and `eb-local eb` export LMOD_EXACT_MATCH=no

Nothing above stops a build.
```

Read the two `warn` lines about the shell.
A host `PKG_CONFIG_PATH` entry and a site-wide `LMOD_EXACT_MATCH=yes` are both things that make a hand-run `eb` behave differently from the documentation, and both are invisible until something fails.
The output comes from a production login node.

::: spoiler

### By hand

Each line of the report is a check that takes one command:

```bash
# install variables left in the shell; a build clears these twelve
env | grep -E '^(EESSI_(CVMFS|SITE|USER|PROJECT)_INSTALL|EESSI_SITE_SOFTWARE_PREFIX|EESSI_SOFTWARE_SUBDIR_OVERRIDE|EESSI_ACCELERATOR_TARGET_OVERRIDE|EESSI_OVERRIDE_GPU_CHECK|EASYBUILD_INSTALLPATH(_SOFTWARE|_MODULES)?|EASYBUILD_PREFIX)='
# loader variables, which a build drops
env | grep -E '^(LD_LIBRARY_PATH|LD_PRELOAD|LD_AUDIT)='
# the project directory: an "s" in the group column is the setgid bit
ls -ld /project/mygroup/eb-overlay
# search-path entries from outside EESSI and the prefix
echo "${PKG_CONFIG_PATH-}" | tr ':' '\n'
# the site-wide Lmod setting that breaks a bare module load
echo "LMOD_EXACT_MATCH=${LMOD_EXACT_MATCH-unset}"
# inside a job or not
echo "SLURM_JOB_ID=${SLURM_JOB_ID-unset}"
```

Run in a batch job on a test machine with one node, not on the login node of the report above, the six commands printed:

```output
drwxr-xr-x 1 alice alice 0 Dec 11 22:47 /project/mygroup/eb-overlay

LMOD_EXACT_MATCH=unset
SLURM_JOB_ID=1234567
```

The group column of the directory has no `s`, the empty line is an unset `PKG_CONFIG_PATH`, and the last line is the number of the job.
The two `grep` commands printed nothing.
For the first two, a `grep` that prints nothing is the good answer.
`doctor` reads more search paths than `PKG_CONFIG_PATH`: `PERL5LIB`, `PYTHONPATH`, `R_LIBS*`, `CMAKE_PREFIX_PATH` and the compiler-wrapper variables are on its list too.
By hand you check what you remember to check.
The report makes the same checks every time and exits 1 when a line says `FAIL`.

:::

## What a build runs: `--explain`

Before anything is built, ask for the script:

```bash
eb-local --project /project/mygroup/eb-overlay --explain my-tool-1.2.3-foss-2026.1.eb --robot
```

```output
# eb-local --explain: the script a build runs, with its environment and arguments. Nothing was created or run.
# Installs as a project install into /project/mygroup/eb-overlay (prefix from option --project).
# Checks first: a Slurm job (there is none here, so a build would stop now),
#   for example: salloc -p cpu -n 16 -t 02:00:00
#   then its own node-local xfs mount under /scratch-node,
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
umask 002
# It runs in a clean bash (no profile, no rc file):
...
```

The output goes on for about 200 lines, all of it plain bash with comments.
It is the build in full: there is no second code path that a real build takes.
Three groups of lines carry the content.

**What is removed.** The script starts from your environment minus `LD_LIBRARY_PATH`, `LD_PRELOAD`, `LD_AUDIT`, `BASH_ENV`, `ENV`, `SHELLOPTS` and `BASHOPTS`, then unsets every variable that could redirect the install:

```bash
unset EESSI_CVMFS_INSTALL EESSI_SITE_INSTALL EESSI_USER_INSTALL EESSI_PROJECT_INSTALL
unset EESSI_SITE_SOFTWARE_PREFIX
unset EESSI_SOFTWARE_SUBDIR_OVERRIDE EESSI_ACCELERATOR_TARGET_OVERRIDE EESSI_OVERRIDE_GPU_CHECK
unset EASYBUILD_INSTALLPATH EASYBUILD_INSTALLPATH_SOFTWARE EASYBUILD_INSTALLPATH_MODULES EASYBUILD_PREFIX
```

These four lines are part of the script.
`unset` prints nothing, there or typed in a shell.

**What is set.** Exactly one install variable (`EESSI_PROJECT_INSTALL` here, `EESSI_USER_INSTALL` without `--project`), and the ten paths above.
Build tree, temporary files and caches go to `W`, a private directory on the job's own disk.
Sources and logs go under the prefix, so they survive the job.

**What is checked after loading.** EESSI-extend picks the install path when it loads.
The script then refuses to build unless `EASYBUILD_INSTALLPATH` is inside `<prefix>/versions/`, so a site hook or a leftover variable cannot send the install somewhere else.

## Build in a job

`eb-local` runs every build inside a Slurm allocation, on the node type that will run the software (a machine with no Slurm at all gets its build in private local storage without being asked, and `--workstation` forces that where Slurm is present):

```bash
srun --partition=YOUR_PARTITION --constraint=YOUR_LOCAL_DISK_FEATURE \
    --cpus-per-task=16 --time=01:00:00 \
    eb-local --project /project/mygroup/eb-overlay my-tool-1.2.3-foss-2026.1.eb --robot
```

```output
eb-local: what this runs: eb-local --project /project/mygroup/eb-overlay --explain my-tool-1.2.3-foss-2026.1.eb --robot
eb-local: installing into /project/mygroup/eb-overlay (project)
eb-local: target x86_64/amd/zen2, build space /scratch-node/you.1234567/eb-local.ytVzBwcf
== Temporary log file in case of crash /project/mygroup/eb-overlay/.eb-local/logs/easybuild-6rg8m0al.log
== resolving dependencies ...
== building and installing my-tool/1.2.3-foss-2026.1...
  >> installation prefix: /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/my-tool/1.2.3-foss-2026.1
```

Four lines before EasyBuild starts tell you the command that reproduces the script, the prefix, the CPU target it is building for, and where the build tree is.
The install path carries the EESSI version and the CPU target, so a later build of the same recipe on a `zen4` node is installed beside this one, not on top of it.

On Snellius, `YOUR_LOCAL_DISK_FEATURE` is `scratch-node`, `module load 2026` and `module load eb-local/3.15.1` provide the tool, and `--project` names a setgid directory you made in your project space.

On a login node the same command stops before it does anything:

```output
eb-local: not inside a Slurm job: SLURM_JOB_ID is unset or empty; nothing was built.
  Software is built for the CPU of the node that runs eb-local, so build
  inside an allocation on the node type that will run it, for example:
  salloc -p cpu -n 16 -t 02:00:00
```

The exit status is 2.
The example line comes from the site file, so it names a partition that exists.

::: spoiler

### By hand

This is the job script that does what the `srun` line above does, written from the `--explain` output.
Nothing in it is hidden knowledge.
All of it has to be right every time.

```bash
#!/bin/bash
#SBATCH --job-name=my-tool-build
#SBATCH --partition=YOUR_PARTITION
#SBATCH --constraint=YOUR_LOCAL_DISK_FEATURE
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=16
#SBATCH --time=01:00:00
#SBATCH --output=my-tool-build-%j.out
set -euo pipefail
module purge

prefix=/project/mygroup/eb-overlay

# 1. Nothing from the submitting shell may steer the install or the link.
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT BASH_ENV ENV
unset EESSI_CVMFS_INSTALL EESSI_SITE_INSTALL EESSI_USER_INSTALL EESSI_PROJECT_INSTALL
unset EESSI_SITE_SOFTWARE_PREFIX
unset EESSI_SOFTWARE_SUBDIR_OVERRIDE EESSI_ACCELERATOR_TARGET_OVERRIDE EESSI_OVERRIDE_GPU_CHECK
unset EASYBUILD_INSTALLPATH EASYBUILD_INSTALLPATH_SOFTWARE EASYBUILD_INSTALLPATH_MODULES EASYBUILD_PREFIX

# 2. Build tree, temp files and caches on the job's own disk; sources and logs kept.
# On Snellius with --constraint=scratch-node, node-local NVMe is $TMPDIR.
W=$(mktemp -d "/scratch-node/$USER.$SLURM_JOB_ID/eb.XXXXXXXX")
mkdir -p "$W"/{source-index,tmp,build,cache,cargo} "$prefix"/.eb-local/{sources,logs}
export WORKING_DIR=$W/source-index
export TMPDIR=$W/tmp TMP=$W/tmp TEMP=$W/tmp
export EASYBUILD_BUILDPATH=$W/build EASYBUILD_TMPDIR=$W/tmp
export XDG_CACHE_HOME=$W/cache CARGO_HOME=$W/cargo
export EASYBUILD_SOURCEPATH=$prefix/.eb-local/sources
export EASYBUILD_TMP_LOGDIR=$prefix/.eb-local/logs
export LMOD_EXACT_MATCH=no
umask 002   # a project install is group-writable; a personal install uses 077

# 3. One install variable, set before EESSI-extend loads, EESSI loaded on this node.
export EESSI_PROJECT_INSTALL=$prefix
module use /cvmfs/software.eessi.io/init/modules
module load EESSI/2026.06
module load EESSI-extend/2026.06-easybuild

# 4. EESSI-extend chose the install path as it loaded. Check it is the one meant.
case "${EASYBUILD_INSTALLPATH-}" in
    "$prefix"/versions/*) ;;
    *) echo "install path is ${EASYBUILD_INSTALLPATH-unset}, not under $prefix" >&2; exit 2 ;;
esac

eb my-tool-1.2.3-foss-2026.1.eb --robot
rm -rf "$W"
```

This lesson shows no output of this script: it does what the `srun` line above does.
Forty lines against one.
Each numbered block has produced a ticket when someone left it out:

1. Without the `unset` lines, a variable exported in `~/.bashrc` two years ago decides where the software goes.
2. Without the workspace lines, the build tree of a large package goes to the parallel file system, where extracting and compiling tens of thousands of small files is slow and counts against an inode quota.
3. With the install variable set after the module loads, EESSI-extend has already chosen a different path.
4. Without the check, all of the above fail without a message: the build succeeds and the module is somewhere nobody looks.

The script is also specific to one site (`/scratch-node/$USER.$SLURM_JOB_ID`) and one install type.
`eb-local` reads the first from the site file and the second from `--project`.

:::

## See and use what was built

A build ends by printing the line that loads its modules.
`list` shows what is in a prefix, by CPU target, and `env` prints the shell lines that put it on `MODULEPATH`.
The output here is from the project prefix after [the GROMACS episode](08-user-request-gromacs-plumed.md)'s build:

```bash
eb-local --project /project/mygroup/eb-overlay list
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
module load GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
command -v gmx_mpi
```

```output
/project/mygroup/eb-overlay: 1 module(s) for 1 CPU target(s)
MODULE                                           zen2
GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native  x
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native/bin/gmx_mpi
```

The `zen2` column is the CPU target the module was built for.
A prefix that serves several node types has one column for each, and a blank cell is a build that is still owed.

::: spoiler

### By hand

```bash
source /cvmfs/software.eessi.io/versions/2026.06/init/lmod/bash
export EESSI_PROJECT_INSTALL=/project/mygroup/eb-overlay
module load EESSI-extend/2026.06-easybuild
module avail
```

`module avail` lists what this node's CPU target has.
With EESSI 2026.06 loaded that list has about 2700 lines, so it is not shown here.
Which targets lack a module takes one `ls` of `/project/mygroup/eb-overlay/versions/2026.06/software/linux/*/*/*/modules/all` and a comparison by eye.

:::

## Sharing and relocating modules with `eb-local closure`

When a build succeeds in your personal prefix and your research group, or a collaborator on another cluster with the same [EESSI generation](../learners/reference.md#glossary) and CPU target, needs the exact same module tree without recompiling, `eb-local closure` resolves the local dependency subgraph and relocates it safely:

``` bash
# 1. Inspect the exact module closure and relocation safety before packing
eb-local closure plan my-tool/1.2.3-foss-2026.1 --json

# 2. Promote straight into a shared setgid project prefix on the same cluster (group-locked)
eb-local closure promote my-tool/1.2.3-foss-2026.1 --project /project/mygroup/eb-overlay

# 3. Or export an SSH-signed archive for another machine
eb-local closure export my-tool/1.2.3-foss-2026.1 \
  -o my-tool-closure.tar.zst \
  --sign ~/.ssh/id_ed25519 \
  --ledger-proof my-tool.ledger-proof.json   # from `eb-stack ledger prove ... --out`; optional
```

On the destination machine, verify the file list, SHA-256 [digests](../learners/reference.md#glossary), OpenSSH `SSHSIG` signature, and optional `eb-stack` RFC 9162 [ledger](../learners/reference.md#glossary) [inclusion proof](../learners/reference.md#glossary) before importing:

``` bash
eb-local closure verify my-tool-closure.tar.zst \
  --sig my-tool-closure.tar.zst.sig \
  --allowed-signers ./allowed_signers \
  --ledger-proof my-tool.ledger-proof.json \
  --ledger-pubkey ./ledger.pub.pem

# Import into a new prefix (requires --expect sha256:ID or a trusted signer/ledger proof)
eb-local closure import my-tool-closure.tar.zst \
  --dest /opt/team-eb \
  --sig my-tool-closure.tar.zst.sig \
  --allowed-signers ./allowed_signers

# Recheck imported modules and ELF binaries against recorded receipts
eb-local --project /opt/team-eb closure verify --installed
```

If an archive embeds binaries whose original prefix is shorter than `--dest`, run directly from the archive at its original prefix inside an unprivileged Linux user and mount namespace with `eb-local closure exec --sig my-tool-closure.tar.zst.sig --allowed-signers ./allowed_signers my-tool-closure.tar.zst -- my-tool --version` (options go before the archive; everything after it is the command), or export with `--include-sources` and rebuild with `--mode rebuild`.
See [Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.md) for the full hands-on workflow covering delta archives (`closure have`), trust checks, licence boundaries, and exit codes.

The commands above name five files besides the module.
Each comes from one command, and [the closure episode](06-sharing-and-relocating-closures.md) shows or describes each:

| File | Where it comes from |
|---|---|
| `my-tool-closure.tar.zst` | `closure export -o` writes it |
| `my-tool-closure.tar.zst.sig` | `closure export --sign KEY` writes it beside the archive |
| `allowed_signers` | you write it: one line per trusted signer, in the format of `ssh-keygen` |
| `my-tool.ledger-proof.json` | `eb-stack ledger prove --out` writes it; optional |
| `ledger.pub.pem` | the public half of the key that signs the ledger; its keeper sends it to you |

::: spoiler

### By hand

Each of the five steps has a manual counterpart.
[The closure episode](06-sharing-and-relocating-closures.md) gives the commands under each of its steps:

| `closure` step | By hand | What that leaves to you |
|---|---|---|
| `plan` | `module show` for what the module loads, `readelf -d` on each binary for run paths and needed libraries | sorting the dependencies into those under your prefix and those in EESSI |
| `promote` | `cp -a` the software directory, then the module file, into the project tree | the old prefix in every script, `.pc` file and run path; group permissions; a second person copying at the same time |
| `export` | `tar` piped to `zstd`, then `ssh-keygen -Y sign -n eb-local-closure-v1` | leaving out what EESSI has; build logs with a token in them |
| `verify` | `sha256sum --check`, then `ssh-keygen -Y verify -n eb-local-closure-v1` | a digest for each file inside the archive |
| `import` | `tar -x` into the new prefix, then the same rewriting as for `promote` | a new prefix longer than the one the binaries were built with; refusing an archive nobody checked |

:::

:::: challenge
## Separate a project build from personal experiments

Your lab shares `/project/chem-sim` across eight researchers who run jobs on both `zen2` and `zen4` partitions.
One researcher ran `eb --prefix=/project/chem-sim/eb` on a `zen2` login node and added `module use /project/chem-sim/eb/modules/all` to everyone's `~/.bashrc`.
Name two bugs this introduces and how `eb-local` eliminates both.

::: solution
## Solution

1. Hardcoding one `modules/all` directory serves `zen2` binaries (or missing AVX-512 optimizations, or the reverse `SIGILL` if built on `zen4` and executed on `zen2`) across both microarchitectures.
   `eb-local` partitions installs by `$EESSI_SOFTWARE_SUBDIR`.
2. Modifying `~/.bashrc` leaks modules into Slurm jobs before compute-node EESSI initialization.
   Calling `eval "$(eb-local --project /project/chem-sim/eb-overlay env)"` inside the batch script activates the exact overlay for the node executing the job.

:::

::::

:::: challenge
## One install variable

You run `eb-local --explain my-tool-1.2.3-foss-2026.1.eb --robot` twice: once with `--project /project/mygroup/eb-overlay` and once without.
Which install variable does the printed script set each time?
What happens to the other install variables, and which check after loading catches a wrong result?

::: solution
## Solution

With `--project` the script sets `EESSI_PROJECT_INSTALL`.
Without it the script sets `EESSI_USER_INSTALL`.
It is exactly one of the two, set before EESSI-extend loads.
EESSI-extend picks the install path as it loads.

Before that, the script unsets every variable that could redirect the install: the four `EESSI_*_INSTALL` variables, `EESSI_SITE_SOFTWARE_PREFIX`, the three EESSI overrides and the four `EASYBUILD_INSTALLPATH*` and `EASYBUILD_PREFIX` variables.

After EESSI-extend has loaded, the script refuses to build unless `EASYBUILD_INSTALLPATH` is inside `<prefix>/versions/`.
A site hook or a leftover variable that moved the install path stops the build there.

:::

::::

## More commands for this problem

### Which profiles does my configuration define?

A profile is a named group of settings in the site file or in your own file.
Someone who builds for themselves and for a project keeps one for each.
This was run with `eb-local` 3.11.1 and this file as `~/.config/eb-local/config.toml`, and the output block is what the command printed:

```toml
default_profile = "mine"

[profile.mine]
dev.modules = ["FFTW/3.3.10-GCC-15.2.0"]

[profile.group]
project = "/project/mygroup/eb-overlay"
```

```bash
eb-local profiles
```

```output
mine                 user /home/alice/.config/eb-local/config.toml
group                user /home/alice/.config/eb-local/config.toml
```

Both profiles come from the `user` file.
`mine` is in force unless a command names another, and `eb-local --profile group config` then shows `project` with the file and line that set it.

::: spoiler

### By hand

With the same file:

```bash
grep -n '^\[profile\.' ~/.config/eb-local/config.toml
```

```output
3:[profile.mine]
6:[profile.group]
```

The numbers are the lines of the file where each profile starts.
That reads one file.
`eb-local profiles` also reads the site file, and says for each profile which of the two defines it.

:::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`eb-local` configuration files](https://stackhands.github.io/eb-local/reference/configuration.html) and [environment variables](https://stackhands.github.io/eb-local/reference/environment.html)
- [`eb-local closure` archive and command reference](https://stackhands.github.io/eb-local/reference/closure.html)

::: keypoints
- `eb-local` builds into one project prefix per CPU target on top of EESSI, in place of ad hoc `eb --prefix` directories.
- Reusing EESSI dependencies with `--robot` avoids recompiling compilers and MPI stacks into personal quotas.
- Activate overlays dynamically inside job scripts instead of hardcoding microarchitecture paths in `~/.bashrc`.
- Promote or export signed, relocatable module [closures](../learners/reference.md#glossary) with `eb-local closure` (`plan`, `promote`, `export`, `verify`, `import`, `exec`) instead of copying prefixes by hand.

:::
