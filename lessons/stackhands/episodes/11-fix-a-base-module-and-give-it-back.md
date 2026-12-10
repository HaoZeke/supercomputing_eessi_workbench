---
title: "Fix a base module locally, then give it back"
teaching: 25
exercises: 10
---

::: questions
- A library in EESSI needs a patch today. I build the fix in our tree and put it first on `MODULEPATH`. Why does nothing load it?
- When EESSI publishes the fix, how do I go back without rebuilding what was built in between?
- What can a local fix never reach?
:::

::: objectives
- Explain why a module name and a binary resolve a dependency separately.
- Set up a forwarder so that EasyBuild records a path in your tree for a module the base provides.
- Switch a consumer between the base copy and a local copy, and back, without rebuilding it.
- Check a replacement copy before the switch, and state what the switch does not cover.
:::

EESSI on CernVM-FS cannot be written by a site. A site tree on GPFS, BeeGFS, Lustre, NFS or a local disk can. This episode moves one module, GSL, from the base to a local copy and back, and watches what one program loads at each step.

::: caution
This episode works by hand in a scratch prefix, so that every step is visible. It is not a procedure for a production tree: it keeps no record, takes no lock, and points a link at a second writable prefix. Do not run `eb --rebuild` or `--force` for a forwarded name: EasyBuild cleans an existing install directory by listing through it, so a link to a writable tree gets that tree emptied. The last two sections say what a production tree needs on top.
::: The GSL output comes from batch jobs on a production cluster with EESSI 2026.06, EasyBuild 5.4.2 and `eb-local` 3.8.3, on GPFS, for the `amd/zen2` CPU target. The two short blocks in the next section come from a workstation with the same EESSI release, for `intel/haswell`.

## Stock first: two lookups that do not know about each other

`module load GSL/2.8-GCC-15.2.0` is a lookup by name. Lmod takes the first directory on `MODULEPATH` that has that name. You can change the answer any day.

A program built against GSL does a second lookup, by path, and it did most of it at build time. EESSI builds with `EASYBUILD_RPATH=1`: the linker writes the directory of every dependency into the binary.

```bash
readelf -d "$(command -v python3.14)" | grep -E 'RPATH|RUNPATH'
```

```output
 0x000000000000000f (RPATH)              Library rpath: [/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/intel/haswell/software/Python/3.14.2-GCCcore-15.2.0/lib:...]
```

The tag is `DT_RPATH`, not `DT_RUNPATH`. The loader reads `DT_RPATH` before `LD_LIBRARY_PATH` (see `man ld.so`). Two consequences follow.

- A patched GSL earlier on `MODULEPATH` changes what new builds link against. No existing binary loads it.
- Setting `LD_LIBRARY_PATH` to the patched copy changes nothing either.

A small test shows the second point. Two copies of a library have the same soname, and a program has the first copy's directory in its `DT_RPATH`:

```bash
./app
LD_LIBRARY_PATH=$PWD/patched/lib ./app
```

```output
app loads zz 1.0 (base, vulnerable)
app loads zz 1.0 (base, vulnerable)
```

So "use ours now, use EESSI's again later" costs nothing for the name and, by default, a rebuild for every binary. The rest of the episode removes that default for what you build yourself.

## Where EasyBuild gets the path from

EasyBuild's RPATH wrappers add one run-path entry for each `-L` directory on the link line. Those directories come from the dependency's module file: its `root` becomes `EBROOTGSL`, and `EBROOTGSL/lib64` becomes `-L` and then `-rpath`.

If the module file your build loads for GSL has a root inside your tree, EasyBuild writes your tree's path into the consumer. It does this by itself; no binary is edited afterwards.

## A forwarder: your path, the base's bytes

A forwarder for a base module is two small things in your layer:

- `software/GSL/2.8-GCC-15.2.0`, a symbolic link to the base tree;
- `modules/all/GSL/2.8-GCC-15.2.0.lua`, the base module file with its root replaced by your path.

::: spoiler

## By hand

```bash
eval "$(eb-local --project /project/mygroup/eb-overlay env)"
T=/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2
basemod=$EESSI_SOFTWARE_PATH/modules/all/GSL/2.8-GCC-15.2.0.lua
B=$(grep -m1 '^local root' "$basemod" | sed -E 's/.*"(.*)".*/\1/')
F=$T/software/GSL/2.8-GCC-15.2.0
mkdir -p "$T/software/GSL" "$T/modules/all/GSL"
ln -s "$B" "$F"
sed "s|$B|$F|g" "$basemod" > "$T/modules/all/GSL/2.8-GCC-15.2.0.lua"
```

`$T` must be the real path of the tree. `eb-local` resolves links in the prefix you give it, and `MODULEPATH` carries the resolved spelling.

:::

Lmod now resolves the name to your module file, because the project layer comes before the base on `MODULEPATH`:

```bash
module --redirect --location show GSL/2.8-GCC-15.2.0
module load GSL/2.8-GCC-15.2.0 && echo "$EBROOTGSL"
```

```output
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all/GSL/2.8-GCC-15.2.0.lua
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0
```

Two inodes, and nothing copied.

## Build a consumer and read what it recorded

The consumer is one C file that prints the GSL version, with an easyconfig that names GSL as a dependency:

```python
easyblock = 'CmdCp'
name = 'fwdhello'
version = '1.0'
homepage = 'https://example.org'
description = "Prints the version of the GSL library it loads."
toolchain = {'name': 'GCC', 'version': '15.2.0'}
sources = [{'filename': 'fwdhello.c', 'extract_cmd': 'cp %s .'}]
checksums = [None]
dependencies = [('GSL', '2.8')]
cmds_map = [('fwdhello.c', '$CC $CFLAGS %%(source)s $LDFLAGS -lgsl -lgslcblas -lm -o fwdhello')]
files_to_copy = [(['fwdhello'], 'bin')]
sanity_check_paths = {'files': ['bin/fwdhello'], 'dirs': []}
sanity_check_commands = ['fwdhello']
moduleclass = 'tools'
```

```bash
eb-local --project /project/mygroup/eb-overlay fwdhello-1.0-GCC-15.2.0.eb --robot="$PWD"
eb-local check "$T/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello"
```

```output
/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello: x86_64
  loader   /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib64/ld-linux-x86-64.so.2
  needs    libgsl.so.28 => /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib64/libgsl.so.28   [RPATH]
  needs    libgslcblas.so.0 => /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib64/libgslcblas.so.0   [RPATH]
  needs    libm.so.6 => /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib/../lib64/libm.so.6   [RPATH]
  needs    libc.so.6 => /cvmfs/software.eessi.io/versions/2026.06/compat/linux/x86_64/lib/../lib64/libc.so.6   [RPATH]
eb-local check: no problems
```

The two GSL lines name the project tree. Its module file follows the name, as every EasyBuild module does:

```bash
grep depends_on "$T/modules/all/fwdhello/1.0-GCC-15.2.0.lua"
```

```output
depends_on("GCC/15.2.0")
depends_on("GSL/2.8-GCC-15.2.0")
```

## Take over

Build the patched GSL as a real tree: same name, same version, same toolchain module. Here the replacement is an unpatched rebuild into a second prefix, which is enough to show which file is loaded. EasyBuild skips a module that is already available, so the build needs `--rebuild`:

```bash
eb-local --project /project/mygroup/gsl-fix GSL-2.8-GCC-15.2.0.eb --rebuild
```

The build took 251 s on 32 cores.

Check the replacement before anything points at it. Same soname, and every GSL symbol the consumer uses is defined:

```bash
new=/project/mygroup/gsl-fix/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0
readelf -d "$B/lib64/libgsl.so.28" "$new/lib64/libgsl.so.28" | grep SONAME | tr -s ' '
nm -D "$T/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello" | awk '{print $NF}' | grep -i gsl | sort > need.txt
nm -D --defined-only "$new/lib64/libgsl.so.28" "$new/lib64/libgslcblas.so.0" | awk '{print $NF}' | sort -u > have.txt
echo "needs $(wc -l < need.txt), missing $(comm -23 need.txt have.txt | wc -l)"
```

```output
 0x000000000000000e (SONAME) Library soname: [libgsl.so.28]
 0x000000000000000e (SONAME) Library soname: [libgsl.so.28]
needs 1, missing 0
```

The one symbol is `gsl_version`. It is data, and the linker copied it into the program, so `nm --undefined-only` does not list it. Search all dynamic symbols of the consumer, as above.

Then switch. A new link is made beside the old one and renamed over it; `rename(2)` replaces a name in one step, so no process on this node finds the path missing:

```bash
ln -s "$new" "$F.next" && mv -T "$F.next" "$F"
fwdhello
LD_DEBUG=libs fwdhello 2>&1 | grep 'calling init:.*libgsl\.' | awk '{print $NF}' | xargs realpath
```

```output
fwdhello loads GSL 2.8
/project/mygroup/gsl-fix/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib/libgsl.so.28.0.0
```

The consumer was not rebuilt and not edited. Its run path still names `/project/mygroup/eb-overlay/.../GSL/2.8-GCC-15.2.0/lib64`.

## Give back

EESSI publishes the fix. Point the link at the base tree again:

```bash
ln -s "$B" "$F.next" && mv -T "$F.next" "$F"
LD_DEBUG=libs fwdhello 2>&1 | grep 'calling init:.*libgsl\.' | awk '{print $NF}' | xargs realpath
```

```output
/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib/libgsl.so.28.0.0
```

| Step | Link target | Run path in the consumer | File loaded (sha256, first 16) |
|---|---|---|---|
| before | base | project tree | `169d9382aecbc2c3` |
| take over | fix tree | unchanged | `eedc4fbbaa7c203c` |
| give back | base | unchanged | `169d9382aecbc2c3` |

The fix tree stays on disk until no process uses it. A process keeps the libraries it has already loaded. A later `dlopen`, a new job step, or MPI ranks started after the switch get the new target, so one job can run two builds of a library. Switch MPI libraries and libraries loaded as plugins when nothing uses them. Remove the tree when the usage log has been quiet for your site's grace period; `eb-keep-logs used` reads that log (episode 5).

## What a production tree needs on top

- **A link that stays a link.** The switch above renames one link over another. That is one step on every file system. Exchanging a directory with a link needs `renameat2(RENAME_EXCHANGE)`, which GPFS refuses, and the fallback leaves the path missing for a moment. So the replacement is built as a hidden generation inside the same `software/GSL` directory, and the stable path is retargeted between the base tree and that generation.
- **Targets you trust.** Whoever can write the link's target decides what every consumer runs. Allow the base repository and the tree's own generations, nothing else.
- **A record.** Who switched, when, why, the checksum of both copies, and the condition that ends the takeover.
- **A standing check.** The link's target and the base module file compared against the last record, on a schedule and after a restore from backup. A restore can put a link back to its state before a fix.
- **The base path kept off link lines.** See the first item of the next section.

`eb-staged-rebuild run` already builds into a generation directory with a journal and a rollback, and `retire` moves a site module file aside when another stack provides the name (episode 5).

## What a switch does not reach

- **Consumers that asked the library where it lives.** The forwarder shows the base tree's files unchanged, and `gsl.pc` and `gsl-config` in it name `/cvmfs/...`. A build that takes link flags from them can put the base directory first on the link line. EasyBuild's wrapper keeps the first path to a directory and drops later ones, so that consumer records `/cvmfs` and never follows a switch. Build with the base root of each forwarded module added to EasyBuild's `--rpath-filter` (and repeat the defaults `/lib.*,/usr.*`, which the option replaces); the wrapper then skips the base path and records yours. Judge a consumer by the `needs` lines of `eb-local check`, not by the presence of a run-path entry.
- **Use through a base library.** If your program links base library B and B links GSL, B loads GSL through its own run path, from `/cvmfs`.
- **Plugins.** A Python extension or another plugin gets the copy its host process loaded first under that soname.
- **The base's own binaries.** A program in EESSI that links GSL names the `/cvmfs` path. To give it the fix, rebuild that program into your tree.
- **What you built before the forwarder existed.** It names `/cvmfs` too. It moves at its next rebuild.
- **Anything compiled in.** A static library, a library that is all headers, or a vendored copy leaves no path. The consumer's easyconfig is the evidence: a dependency declared there that no run path names was built in, and needs a rebuild.
- **Other CPU targets.** A forwarder lives in one `software/linux/<arch>` tree. Build and switch once for each target your nodes use, and say which targets are done. Never point a link at a tree for another target: compare the `software/linux/<arch>` part of both paths before a switch.
- **Other nodes, at once.** On GPFS, six switches reached a second node in 6 to 299 ms, and the path was never missing there. On NFS a client can serve the old link target for up to 60 s by default (`acdirmax` in `man 5 nfs`). Wait before you call a fix in effect, and count processes started after that.
- **A give back to a base some nodes do not have yet.** CernVM-FS clients pick up a new revision after their catalog time-to-live. Before a give back, check on each kind of node that the base file has the checksum of the fixed library.
- **A replacement that is not compatible.** Equal sonames are required, and a copy can still differ in layout or behaviour. Use the same toolchain module as the copy you replace, and run `abicompat` from libabigail when it is installed.

::::: challenge

## Read a switch from the outside

A colleague says a fix for `GSL/2.8-GCC-15.2.0` is active in `/project/mygroup/eb-overlay`. Without running any program that uses GSL, say which copy a consumer built there will load, and whether a consumer built last month, before the forwarder, loads it too.

:::: solution

## Solution

```bash
T=/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2
readlink "$T/software/GSL/2.8-GCC-15.2.0"
readelf -d "$T/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello" | grep RPATH | tr ':' '\n' | grep GSL
```

The first command prints the active copy. The second prints the directory the consumer recorded. If that directory is under `$T`, the consumer follows the link. If it is under `/cvmfs`, the consumer loads the base copy whatever the link says, and needs a rebuild to get the fix.

::::
:::::

::: keypoints
- Lmod resolves a module by name at load time; a binary resolves its libraries by the paths written at build time. `DT_RPATH` beats `LD_LIBRARY_PATH`.
- EasyBuild takes those paths from the root in the dependency's module file. A forwarder gives a base module a root in your tree.
- A consumer built through a forwarder moves between the base copy and a local copy with one rename of a link, in both directions, with no rebuild.
- Check soname, symbols, toolchain and CPU target before a switch. Keep the old tree until no process uses it.
- The by-hand steps show the mechanism. A production tree needs a link that stays a link, trusted targets, a record and a standing check.
- Base binaries, earlier builds and compiled-in code do not follow a switch.
:::
