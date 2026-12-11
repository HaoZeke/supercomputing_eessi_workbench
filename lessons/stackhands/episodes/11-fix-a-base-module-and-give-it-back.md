---
title: "Fix a base module locally, then give it back"
teaching: 40
exercises: 20
---

::: questions
- A library in EESSI needs a patch today.
  I build the fix in our tree and put it first on `MODULEPATH`.
  Why does nothing load it?
- Which programs does a local fix reach, and what reaches the rest?
- When EESSI publishes the fix, how do I go back without rebuilding what was built in between?
- What can a local fix never reach?

:::

::: objectives
- Explain why a module name and a binary resolve a dependency separately.
- Set up a forwarder so that EasyBuild records a path in your tree for a module the base provides.
- Switch a consumer between the base copy and a local copy, and back, without rebuilding it: by hand, and with `eb-local adopt`, `takeover` and `giveback`.
- Check a replacement with `eb-staged-rebuild abi` before the switch, and read a refusal.
- Choose the link, the loader hook or the mount for a given program, and state what none of the three covers.
- Read from the ledger what provided a module at a given time.

:::

## What you need

- `eb-local` 3.11.0, `eb-staged-rebuild` 3.3.0 and `eb-stack` 0.14.0 on `PATH`, installed as [Setup](../learners/setup.md) shows.
  The Setup table lists `eb-staged-rebuild` 3.2.1; write 3.3.0 in the two download lines.
- EESSI 2026.06 mounted, and a scratch prefix on a shared file system that you may write.
  `/project/mygroup/eb-overlay` stands for it.
  Do not use a tree that other people load modules from.
- For the GSL steps: a Slurm job for two builds.
  The GSL rebuild took 251 s on 32 cores.
- For the loader hook: a glibc system.
- For the mount: a kernel and a site that let an unprivileged user create a user namespace.
- For the record: a ledger configuration file.
  This episode shows one.
- No result of an earlier episode.

You write two files, `fwdhello.c` and `fwdhello-1.0-GCC-15.2.0.eb`, and this episode shows both.
The `demo/1` commands run against fixture trees that one script in the `eb-staged-rebuild` repository makes and removes:

```bash
git clone https://github.com/stackhands/eb-staged-rebuild.git
bash eb-staged-rebuild/docs/examples/forward.sh
```

The script needs `eb-staged-rebuild` and a C compiler on `PATH`.
It works under `~/forward-howto`, prints each command before it runs it, and stops at the first one that does not do what the how-to page says.

::: caution

### The first half is by hand, in a scratch prefix

The GSL steps work by hand so that every step is visible.
They are not a procedure for a production tree: they keep no record, take no lock, and point a link at a second writable prefix.
Do not run `eb --rebuild` or `--force` for a forwarded name: EasyBuild cleans an existing install directory by listing through it, so a link to a writable tree gets that tree emptied.
The tool sections say what a production tree needs on top.

:::

The outputs of this episode come from three places.

- The GSL outputs come from batch jobs on a production cluster with EESSI 2026.06 and EasyBuild 5.4.2, on GPFS, for the `amd/zen2` CPU target.
  The by-hand steps ran with `eb-local` 3.8.3, and the `providers` and `consumers` outputs with `eb-local` 3.10.0.
- The two short blocks in the next section come from a workstation with the same EESSI release, for `intel/haswell`.
- The `demo/1`, `val/1.0` and PETSc outputs are copied from the how-to and reference pages of the tools, which ran the commands against fixture trees.
  Each section names its page.

## The problem: two lookups that do not know about each other

`module load GSL/2.8-GCC-15.2.0` is a lookup by name.
Lmod takes the first directory on `MODULEPATH` that has that name.
You can change the answer any day.

A program built against GSL does a second lookup, by path, and it did most of it at build time.
EESSI builds with `EASYBUILD_RPATH=1`: the linker writes the directory of every dependency into the binary, as its [RPATH](../learners/reference.md#glossary).

```bash
readelf -d "$(command -v python3.14)" | grep -E 'RPATH|RUNPATH'
```

```output
 0x000000000000000f (RPATH)              Library rpath: [/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/intel/haswell/software/Python/3.14.2-GCCcore-15.2.0/lib:...]
```

The tag is `DT_RPATH`, not `DT_RUNPATH`.
The loader reads `DT_RPATH` before `LD_LIBRARY_PATH` (see `man ld.so`).
Two consequences follow.

- A patched GSL earlier on `MODULEPATH` changes what new builds link against.
  No existing binary loads it.
- Setting `LD_LIBRARY_PATH` to the patched copy changes nothing either.

A small test shows the second point.
Two copies of a library have the same [soname](../learners/reference.md#glossary), and a program has the first copy's directory in its `DT_RPATH`:

```bash
./app
LD_LIBRARY_PATH=$PWD/patched/lib ./app
```

```output
app loads zz 1.0 (base, vulnerable)
app loads zz 1.0 (base, vulnerable)
```

::: spoiler

### The files of this test

The sources of the recorded test are not in a repository.
These two files and six commands make a test of the same shape; they have not been run for this lesson.

`zz.c`:

```c
const char *zz_version(void) { return "1.0 (base, vulnerable)"; }
```

`app.c`:

```c
#include <stdio.h>

const char *zz_version(void);

int main(void)
{
    printf("app loads zz %s\n", zz_version());
    return 0;
}
```

```bash
mkdir -p base/lib patched/lib
cc -shared -fPIC -Wl,-soname,libzz.so.1 -o base/lib/libzz.so.1 zz.c
ln -s libzz.so.1 base/lib/libzz.so
sed 's/base, vulnerable/patched/' zz.c > zz-patched.c
cc -shared -fPIC -Wl,-soname,libzz.so.1 -o patched/lib/libzz.so.1 zz-patched.c
cc -o app app.c -L base/lib -lzz -Wl,--disable-new-dtags,-rpath,"$PWD/base/lib"
```

`-Wl,--disable-new-dtags` makes the linker write `DT_RPATH`, as EESSI's builds have it.
Leave it out, and the tag is `DT_RUNPATH` and the second run of `./app` loads the patched copy.

:::

So "use ours now, use EESSI's again later" costs nothing for the name and, by default, a rebuild for every binary.
The rest of the episode removes that default for what you build yourself, and then reaches further.

## Where EasyBuild gets the path from

EasyBuild's RPATH wrappers add one run-path entry for each `-L` directory on the link line.
Those directories come from the dependency's module file: its `root` becomes `EBROOTGSL`, and `EBROOTGSL/lib64` becomes `-L` and then `-rpath`.

If the module file your build loads for GSL has a root inside your tree, EasyBuild writes your tree's path into the consumer.
It does this by itself; no binary is edited afterwards.

## A forwarder: a stable path that is a link

A [forwarder](../learners/reference.md#glossary) for a base module is two small things in your layer:

- `software/GSL/2.8-GCC-15.2.0`, a symbolic link to the base tree;
- `modules/all/GSL/2.8-GCC-15.2.0.lua`, the base module file with its root replaced by your path.

The path stays the same for as long as consumers exist.
What the link leads to changes twice, in a [take over and a give back](../learners/reference.md#glossary).
The `eb-staged-rebuild` explanation page draws it for a module `demo/1`:

```text
adopt        local/software/demo/1  ->  base/software/demo/1
take over    local/software/demo/1  ->  local/software/demo/.1.RUN_ID
give back    local/software/demo/1  ->  base/software/demo/1
```

Make the forwarder for GSL by hand:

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

`$T` must be the real path of the tree.
`eb-local` resolves links in the prefix you give it, and `MODULEPATH` carries the resolved spelling.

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

The consumer is one C file that prints the GSL version.
The recorded file is not in a repository; this `fwdhello.c` prints the line the recorded run printed:

```c
#include <stdio.h>
#include <gsl/gsl_version.h>

int main(void)
{
    printf("fwdhello loads GSL %s\n", gsl_version);
    return 0;
}
```

Its [easyconfig](../learners/reference.md#glossary), `fwdhello-1.0-GCC-15.2.0.eb`, names GSL as a dependency.
Save both files in one directory.
For another stack, change the version in the [toolchain](../learners/reference.md#glossary) line, the GSL version in the `dependencies` line, and the file name to match:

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

The two GSL lines name the project tree.
Its module file follows the name, as every EasyBuild module does:

```bash
grep depends_on "$T/modules/all/fwdhello/1.0-GCC-15.2.0.lua"
```

```output
depends_on("GCC/15.2.0")
depends_on("GSL/2.8-GCC-15.2.0")
```

## Take over, by hand

Build the patched GSL as a real tree: same name, same version, same toolchain module.
Here the replacement is an unpatched rebuild into a second prefix, which is enough to show which file is loaded.
EasyBuild skips a module that is already available, so the build needs `--rebuild`:

```bash
eb-local --project /project/mygroup/gsl-fix GSL-2.8-GCC-15.2.0.eb --rebuild
```

The build took 251 s on 32 cores.

Check the replacement before anything points at it.
Same soname, and every GSL symbol the consumer uses is defined:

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

The one symbol is `gsl_version`.
It is data, and the linker copied it into the program, so `nm --undefined-only` does not list it.
Search all dynamic symbols of the consumer, as above.

Then switch.
A new link is made beside the old one and renamed over it; `rename(2)` replaces a name in one step, so no process on this node finds the path missing:

```bash
ln -s "$new" "$F.next" && mv -T "$F.next" "$F"
fwdhello
LD_DEBUG=libs fwdhello 2>&1 | grep 'calling init:.*libgsl\.' | awk '{print $NF}' | xargs realpath
```

```output
fwdhello loads GSL 2.8
/project/mygroup/gsl-fix/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib/libgsl.so.28.0.0
```

The consumer was not rebuilt and not edited.
Its run path still names `/project/mygroup/eb-overlay/.../GSL/2.8-GCC-15.2.0/lib64`.

## Give back, by hand

EESSI publishes the fix.
Point the link at the base tree again:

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

The fix tree stays on disk until no process uses it.
Remove it when the usage log has been quiet for your site's grace period; `eb-keep-logs used` reads that log ([the rebuild episode](05-safe-rebuilds-logs-and-provenance.md)).

## The same cycle with the tools

The steps above keep no record and take no lock.
`eb-staged-rebuild` 3.3.0 owns the link, the hidden [generations](../learners/reference.md#glossary) and their journal.
`eb-local` 3.11.0 knows which layer is selected, which [CPU target](../learners/reference.md#glossary) the shell works for, where the base repository is, and which trees bind to a name.
Three `eb-local` commands join the two:

| Command | Runs underneath | What `eb-local` adds |
|---|---|---|
| `eb-local adopt` | `eb-staged-rebuild forward` | the software and module trees of the layer, the base tree and module file, the base root as the trusted root |
| `eb-local takeover` | `eb-staged-rebuild run` | the module the easyconfig installs, the check that it is a forwarder, the coverage line, the build environment |
| `eb-local giveback` | `eb-staged-rebuild forward` | the base tree as the target, the coverage line and the recorded end condition before the switch |

The outputs in this part come from fixture modules, `demo/1` and `val/1.0`, so that a cycle fits on a page.
For GSL, write `GSL/2.8-GCC-15.2.0` where a command has `demo/1`, and add `--project /project/mygroup/eb-overlay` after `eb-local`.

### Say which names stay forwarded

A forwarder helps the consumers built after it exists.
A consumer built the day before recorded the base path, and nothing at build time says so.
So the order is: adopt each name for each CPU target first, then build what depends on it.
`[forwarders] names` states the list, in the site file or in your user file, `~/.config/eb-local/config.toml`.
The `eb-local` configuration reference shows the table:

```toml
[forwarders]
names = ["GSL", "OpenSSL/3", "zlib/1.3.1"]   # NAME, NAME/VERSION-PREFIX or NAME/VERSION
missing = "fail"                              # ignore, warn or fail; warn when unset
```

To use it, change the entries of `names` to the modules your site patches.
`GSL` covers every version, `zlib/1.3.1` one version, and `OpenSSL/3` covers `OpenSSL/3.5.1` and not `OpenSSL/30`.
`missing` says what a build does when it depends on a listed module that the base provides and that has no forwarder in the selected prefix or below it.
With `fail` the build stops with status 2 before `eb` builds and lists each such module.
With `warn`, the default, it prints the same list on stderr and builds.
`eb-local doctor` warns for the same case, and `eb-local providers` ends the base line of such a module with `[listed, not forwarded]`.

::: spoiler

### By hand

Two variables carry the same policy for one shell, with blanks between the entries:

```bash
export EB_LOCAL_FORWARDERS_NAMES='GSL OpenSSL/3 zlib/1.3.1'
export EB_LOCAL_FORWARDERS_MISSING=fail
```

With no `eb-local` at all, nothing checks the order.
Before a build, read the link of each dependency you mean to patch later:

```bash
readlink "$T/software/GSL/2.8-GCC-15.2.0" || echo 'no forwarder: this build will record the base path'
```

:::

### Adopt

Adopt the module before anything is installed under its name.
This is the documented fixture run of the `eb-local` how-to [Take a base module over](https://stackhands.github.io/eb-local/howto/take-a-base-module-over.html):

```bash
eb-local adopt demo/1 --reason 'use the base demo until the fix is built' --end-condition 'base 1.1 ships the fix'
```

```output
eb-staged-rebuild: forward forward-20261210T230000Z: adopt of /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1
eb-staged-rebuild: swapped all/demo/1.lua (rename)
eb-staged-rebuild: published module /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all/demo/1.lua
eb-staged-rebuild: forwarded /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1 -> /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1
```

`software/demo/1` in the prefix of the fixture is now a link to the base tree.
`adopt` runs `eb-staged-rebuild forward --software TREE/software --modules TREE/modules --module NAME/VERSION --to BASE/software/NAME/VERSION --module-file BASE/modules/all/NAME/VERSION.lua --base-root REPOSITORY --reason TEXT`, and adds `--end-condition`, `--dry-run` and `--json` when you give them.
It refuses, with status 2 and nothing changed, in three cases: the base lacks the module, the layer holds a real directory at that path, or the path is a forwarder already.
`eb-local adopt --all-listed` adopts each base module that matches an entry of `forwarders.names` and that an installed tree of the prefix binds to, or that the entry names exactly as `NAME/VERSION`.

::: spoiler

### By hand

The command underneath, with every path written out.
This is the documented fixture run of the `eb-staged-rebuild` how-to [Take a base module over for a fix and give it back](https://stackhands.github.io/eb-staged-rebuild/howto/take-over-a-base-module.html), where `EASYBUILD_INSTALLPATH_SOFTWARE` and `EASYBUILD_INSTALLPATH_MODULES` name the layer:

```bash
eb-staged-rebuild forward --module demo/1 --to /home/user/forward-howto/base/software/demo/1 --module-file /home/user/forward-howto/base/modules/all/demo/1.lua --base-root /home/user/forward-howto/base --reason 'use the base demo until the fix is built' --end-condition 'base 1.1 ships the fix' --run-id adopt
```

```output
eb-staged-rebuild: forward adopt: adopt of /home/user/forward-howto/local/software/demo/1
eb-staged-rebuild: swapped all/demo/1.lua (rename)
eb-staged-rebuild: published module /home/user/forward-howto/local/modules/all/demo/1.lua
eb-staged-rebuild: forwarded /home/user/forward-howto/local/software/demo/1 -> /home/user/forward-howto/base/software/demo/1
```

`--base-root` names the tree a link may point into.
A target anywhere else is refused unless you pass `--allow-foreign-target`, and so is a target for another CPU target unless you pass `--allow-target-mismatch`.
Whoever can write the target decides what every consumer of the path runs.
With `--dry-run`, `forward` runs every check, prints what would change, and changes nothing.

The link and the module file it wrote:

```bash
ls -l local/software/demo
```

```output
total 0
lrwxrwxrwx 1 user user 64 Dec 10 10:00 1 -> /home/user/forward-howto/base/software/demo/1
```

```bash
cat local/modules/all/demo/1.lua
```

```output
local root = "/home/user/forward-howto/local/software/demo/1"
conflict("demo")
setenv("EBROOTDEMO", root)
setenv("EBVERSIONDEMO", "1")
```

With no tool, the same two things are the `ln -s` and `sed` lines of the forwarder section above.

:::

### See what a switch reaches: `providers` and `consumers`

`eb-local providers` prints every provider of a module across the layers on `MODULEPATH`, highest first.
The active one, which Lmod loads, has a `*`.
On the GSL forwarder of this episode:

::: caution

### Recorded with an earlier release

The two GSL outputs of this section were recorded with `eb-local` 3.10.0, and the `consumers` output of release 3.11.0 has more lines, as the fixture output at the end of this section shows: a block for the forwarder itself and a line that starts `Consumers are counted in:`.

:::

```bash
eb-local --project /project/mygroup/eb-overlay providers GSL/2.8-GCC-15.2.0
```

```output
GSL/2.8-GCC-15.2.0  [x86_64/amd/zen2]
  * project 2026-12-10 18:44     4 consumer(s)  /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0  forwarder -> /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0 (base)
    base    2026-09-11 14:27     1 consumer(s)  /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0
```

`eb-local consumers` prints the installed trees that bind to a module, in four groups, and ends a forwarded name with a coverage line.
Here a second consumer, `fwdleak`, took its link flags from `gsl-config`, and no filter was set for that build:

```bash
eb-local --project /project/mygroup/eb-overlay consumers GSL/2.8-GCC-15.2.0
```

```output
GSL/2.8-GCC-15.2.0 [base] 2026-09-11 14:27 /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0
  bypasses the forwarder (1)
    project fwdleak/1.0-GCC-15.2.0  rpath 1, needed 1  /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/fwdleak/1.0-GCC-15.2.0  via: cache
Coverage of /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0: 4 load it through the forwarder, 1 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
```

| Group | A switch of the link |
|---|---|
| `bound by path`, into the forwarder | reaches it: it loads the library through the link |
| `bypasses the forwarder` | does not reach it: it recorded the base path, and a rebuild is needed to follow the link |
| `follows the name` | its module file loads whichever provider is active |
| `built in` | nothing to switch: static linking, header use or a vendored copy; a rebuild takes a fix |

Read the coverage line before a switch.
It is the list of what the switch reaches.
The current format, on the fixture of the `eb-local` how-to, where one consumer `app/1.0` loads `demo/1` through the forwarder:

```bash
eb-local consumers demo/1
```

```output
demo/1 [user] active, 2026-12-10 23:08 /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1  forwarder -> /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1 (base)
  bound by path (1)
    user    app/1.0  rpath 1, needed 1  /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0  via: scan
demo/1 [base] 2026-12-10 23:08 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1
  no consumers
Consumers are counted in: /home/alice/fixture/prefix. The base is not scanned.
Coverage of /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1: 1 load it through the forwarder, 0 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
```

::: spoiler

### By hand

Read the run path of each binary of each installed tree, and sort the trees yourself:

```bash
for f in "$T"/software/*/*/bin/* "$T"/software/*/*/lib*/*.so*; do
  [ -f "$f" ] && readelf -d "$f" 2>/dev/null | grep -E 'RPATH|RUNPATH' | tr ':' '\n' | grep -q '/GSL/2.8-GCC-15.2.0' && echo "$f"
done
readelf -d "$T/software/fwdleak/1.0-GCC-15.2.0/bin/fwdleak" | grep RPATH | tr ':' '\n' | grep GSL
```

A directory under `$T` follows the link.
A directory under `/cvmfs` is a bypass.
When both are listed, the first one that holds the soname decides, as it does for the loader.
The loop misses what `consumers` also reads: script interpreters, text files that name the path, module files, and dependencies an easyconfig declares.

:::

### Keep the base path out of new builds

A build in a prefix that holds a forwarder prints one extra line:

```output
eb-local: 1 forwarded module(s): EASYBUILD_RPATH_FILTER=/lib.*,/usr.*,/cvmfs/software\.eessi\.io/versions/2026\.06/software/linux/x86_64/amd/zen2/software/GSL/2\.8-GCC-15\.2\.0/.*
```

The filter matters for a program that asks the library where it lives.
`gsl-config --libs` prints `-L/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0/lib`, the base path, because the forwarder shows the base tree's files unchanged.
EasyBuild's wrapper keeps the first path to a directory and drops later ones, so such a consumer records `/cvmfs` and never follows a switch.
Three builds of one program that takes its flags from `gsl-config`:

| build | exit | `libgsl.so.28` loads from |
|---|---|---|
| no filter | 0 | `/cvmfs`, directly |
| filter set by hand | 0 | your path |
| `eb-local` 3.10.0, nothing set by hand | 0 | your path |

The first build passes every check EasyBuild runs and will never follow a switch.
It is the `fwdleak` that `consumers` listed above.
`eb-local` adds `<base root>/.*` for each forwarded module to the value in force, and keeps a value that you or EESSI-extend set.

::: spoiler

### By hand

```bash
export EASYBUILD_RPATH_FILTER='/lib.*,/usr.*,/cvmfs/software\.eessi\.io/versions/2026\.06/software/linux/x86_64/amd/zen2/software/GSL/2\.8-GCC-15\.2\.0/.*'
```

`--rpath-filter` is EasyBuild's own option.
Setting it replaces its defaults, `/lib.*` and `/usr.*`, so repeat them.
`eb-staged-rebuild` prints the value for every forwarder of a tree; on the `demo/1` fixture of its how-to:

```bash
eb-staged-rebuild forward --print-rpath-filter
```

```output
/lib.*,/usr.*,/home/user/forward-howto/base/software/demo/1/.*
```

:::

### Check the replacement before the switch: `abi`

Equal sonames are not enough.
A replacement has to export what the programs built against the old copy use.
`eb-staged-rebuild abi OLD NEW` compares two trees, or two library files, before anything changes: it reads the shared libraries under `lib` and `lib64`, pairs them by soname, writes no journal and needs no state root.
The outputs are the documented fixture run of the how-to [Check a replacement before a switch](https://stackhands.github.io/eb-staged-rebuild/howto/check-a-replacement-before-a-switch.html), and their paths start at `/stacks`.

A tree that can stand in, exit status 0:

```bash
eb-staged-rebuild abi stacks/old/software/demo/1 stacks/new-ok/software/demo/1
```

```output
result: /stacks/new-ok/software/demo/1 can stand in for /stacks/old/software/demo/1: 2 libraries compared, 0 findings
```

A tree that cannot, exit status 1.
This is what a refusal looks like, one line for each finding:

```bash
eb-staged-rebuild abi stacks/old/software/demo/1 stacks/new-bad/software/demo/1
```

```output
/stacks/new-bad/software/demo/1 lacks the shared library libdemo-util.so.2 that /stacks/old/software/demo/1 provides
libdemo.so.1 in /stacks/new-bad/software/demo/1 lacks 1 exported symbol(s) that /stacks/old/software/demo/1 defines: demo_legacy_open
libdemo.so.1 in /stacks/new-bad/software/demo/1 lacks 1 symbol version definition(s) that /stacks/old/software/demo/1 has: DEMO_1.1
result: /stacks/new-bad/software/demo/1 cannot stand in for /stacks/old/software/demo/1: 1 library compared, 3 findings
```

A library is gone, a function is gone, and a symbol version is gone.
A program that needs one of the three fails when it starts or at its first call into the library, long after the switch.
Nothing fails at the switch itself, which is why the check comes first.

The third kind of finding is the one `nm` on function names misses.
`new-limits` grows a data symbol, `demo_limits`, from 64 to 128 bytes.
`--consumer` narrows the result to the executables that matter:

```bash
eb-staged-rebuild abi stacks/old/software/demo/1 stacks/new-limits/software/demo/1 --consumer app/bin/demo-solver
```

```output
libdemo.so.1 in /stacks/new-limits/software/demo/1 changes the size of 1 data symbol(s) of /stacks/old/software/demo/1: demo_limits (64 to 128 bytes); a consumer's copy relocation fixes the size of a data symbol when it is linked, so a consumer built against the old size breaks
result: /stacks/new-limits/software/demo/1 cannot stand in for /stacks/old/software/demo/1 for 1 consumer: 2 libraries compared, 1 finding
```

`demo-solver` holds a copy of `demo_limits`, 64 bytes long, sized when it was linked.
The new library has 128 bytes there, so a consumer built against the old size breaks.
A second program imports one function and no data:

```bash
eb-staged-rebuild abi stacks/old/software/demo/1 stacks/new-limits/software/demo/1 --consumer app/bin/demo-post
```

```output
libdemo.so.1 in /stacks/new-limits/software/demo/1 changes the size of 1 data symbol(s) of /stacks/old/software/demo/1 that no consumer copies: demo_limits (64 to 128 bytes); not counted
result: /stacks/new-limits/software/demo/1 can stand in for /stacks/old/software/demo/1 for 1 consumer: 2 libraries compared, 0 findings
```

The resize is printed and does not count: exit status 0.
`gsl_version` in `fwdhello` is such a copied data symbol, which is why the by-hand check above had to search all dynamic symbols.

`forward` and the take over by `run` make the same comparison at the moment of the switch.
A difference refuses the switch with exit status 2 and leaves the link and the module file as they were.
`--allow-abi-change` turns each refusal into a warning line and records the override.
The check does not read types, struct layouts, function signatures or inline code; `abidiff` from libabigail, with debug information, covers those.

::: spoiler

### By hand

The soname and symbol comparison is the `readelf` and `nm` block of the by-hand take over.
Add two reads for what `abi` adds:

```bash
# data symbols and their sizes, old against new
readelf --dyn-syms -W "$B/lib64/libgsl.so.28" | awk '$4 == "OBJECT" && $7 != "UND" {print $8, $3}' | sort > old-data.txt
readelf --dyn-syms -W "$new/lib64/libgsl.so.28" | awk '$4 == "OBJECT" && $7 != "UND" {print $8, $3}' | sort > new-data.txt
diff old-data.txt new-data.txt

# the data symbols this consumer copied
readelf -rW "$T/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello" | grep _COPY

# symbol versions, old against new: compare the "Version definition" sections
readelf -V "$B/lib64/libgsl.so.28"
readelf -V "$new/lib64/libgsl.so.28"
```

A name in the `diff` output that also appears in the `_COPY` list breaks that consumer.
These reads have not been run for this lesson.

:::

### Take over

`takeover` finds the module the easyconfig installs, checks that it is a forwarder, prints the coverage line, builds into a hidden generation and swaps the link.
Arguments after `--` go to `eb-staged-rebuild run`.
The documented fixture run of the `eb-local` how-to, where `--workstation` selects the machine's local disk for the build:

```bash
eb-local --workstation takeover demo-1.eb --run-id fix --end-condition 'base 1.1 ships the fix' -- --backend installpath
```

```output
Coverage of /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1: 1 load it through the forwarder, 0 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
eb-local: what this runs: eb-local takeover demo-1.eb --run-id fix --end-condition 'base 1.1 ships the fix' -- --backend installpath --explain
eb-local: 1 forwarded module(s): EASYBUILD_RPATH_FILTER=/lib.*,/usr.*,/home/alice/fixture/cvmfs/software\.eessi\.io/versions/2026\.06/software/linux/x86_64/amd/zen4/software/demo/1/.*
eb-local: installing into /home/alice/fixture/prefix (user)
eb-local: target x86_64/amd/zen4, build space /home/alice/fixture/tmp/eb-local-1000/work/eb-local.XXXXXXXX
eb-staged-rebuild: module preflight: eb --dry-run demo-1.eb --rebuild
eb-staged-rebuild: run fix backend installpath generation /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/.eb-staged-rebuild/generations/fix
eb-staged-rebuild: running eb --installpath-software=/home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/.eb-staged-rebuild/generations/fix/software --installpath-modules=/home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/.eb-staged-rebuild/generations/fix/modules demo-1.eb --rebuild
eb-staged-rebuild: swapped all/demo/1.lua (link-retarget)
eb-staged-rebuild: published module all/demo/1.lua
eb-staged-rebuild: run fix published 1 module(s)

eb-local: done. To use the modules in a new shell or job:
  eval "$(eb-local env)"
```

`demo-1.eb` stands for the easyconfig of the module you take over, with your fix in it.
The fixture has no such file: its stand-in for EasyBuild takes the name and writes every file of an install.
For GSL the file is `GSL-2.8-GCC-15.2.0.eb` with a patch added to its `patches` list; the base keeps the unpatched file under `easybuild/` in its install directory.

The fixed tree is a hidden directory beside the link, `software/demo/.1.fix`, on the same file system and under the same CPU target.
The stable path is still a link.
A plain rebuild of a forwarded name would clean the tree behind the link; `eb-local` stops it, here for GSL:

```output
eb-local: /project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/software/GSL/2.8-GCC-15.2.0 is a symbolic link, and this run would install into it. EasyBuild cleans an install directory through the path, which empties the tree behind the link. A forwarded name is rebuilt with the staged-rebuild tool; nothing was built.
```

::: spoiler

### By hand

The command underneath.
The documented fixture run of the `eb-staged-rebuild` how-to:

```bash
eb-staged-rebuild run --backend installpath --run-id fix -- demo-1.eb
```

```output
eb-staged-rebuild: module preflight: eb --dry-run demo-1.eb --rebuild
eb-staged-rebuild: run fix backend installpath generation /home/user/forward-howto/local/.eb-staged-rebuild/generations/fix
eb-staged-rebuild: running eb --installpath-software=/home/user/forward-howto/local/.eb-staged-rebuild/generations/fix/software --installpath-modules=/home/user/forward-howto/local/.eb-staged-rebuild/generations/fix/modules demo-1.eb --rebuild
eb-staged-rebuild: swapped all/demo/1.lua (link-retarget)
eb-staged-rebuild: published module all/demo/1.lua
eb-staged-rebuild: run fix published 1 module(s)
```

```bash
ls -lA local/software/demo
```

```output
total 0
drwxr-x--- 4 user user 84 Dec 10 10:00 .1.fix
lrwxrwxrwx 1 user user 70 Dec 10 10:00 1 -> /home/user/forward-howto/local/software/demo/.1.fix
```

`run` builds into `software/demo/.1.fix` and renames a new link to it over `software/demo/1`.
The `bwrap` backend cannot mount over a link, so `run` refuses `--backend bwrap` and `--backend auto` for a forwarder and names `installpath` and `userns`.

With no tool, the switch is the `ln -s` and `mv -T` pair of the by-hand take over: a new link beside the old one, then one `rename(2)` over it.
Build the tree first with its own install path, and rewrite that path in its files to the stable path before the rename, as `run` does.

:::

### Who still runs the old copy: `forward --users` and `forward --list`

A switch changes what the path resolves to.
A process keeps what it already loaded.
`forward --users` lists, for each forwarder, the processes of this node that hold a file under a tree the link led to before:

```bash
eb-staged-rebuild forward --users --state-root "$T/.eb-staged-rebuild"
```

No recorded output exists for this command yet.
The reference gives the layout:

```text
LIVE (MODULE) leads to TARGET
  stale: N process(es)
    pid PID uid UID COMM started TIME: WHAT PATH
  current: M process(es)
```

`WHAT` is `executable`, `working directory`, `root directory`, `open file` or `mapped file`.
A stale process holds a file under an earlier target and none under the current one: it runs the old copy until it exits.
The last line is `F forwarder(s) checked on this node, S stale process(es)`, and the exit status is 1 while a stale process exists, so a script can wait for the old copy to drain.
The command reads one node, so run it on every node.
It reads the processes your account may read, and counts the rest as `unreadable`.
And a process of the base stack that never went through the link is listed under the base tree.

`forward --list` is the table of what a site has taken over:

```bash
eb-staged-rebuild forward --list --state-root "$T/.eb-staged-rebuild"
```

No recorded output exists for this command either.
It prints one row for each forwarder, with the columns `MODULE`, `TARGET-KIND` (`generation`, `base`, `other` or `none`), `SINCE`, `CHECK` (`ok` or `findings`), `LIVE`, `TARGET`, `REASON` and `END-CONDITION`.
Read it for end conditions that have passed.

::: spoiler

### By hand

```bash
old=$T/software/GSL/.2.8-GCC-15.2.0.fix
grep -l "$old" /proc/[0-9]*/maps 2>/dev/null
ls -l /proc/[0-9]*/exe /proc/[0-9]*/cwd 2>/dev/null | grep "$old"
```

Each file named by `grep -l` belongs to a process that mapped a file of the old tree.
The limits of the command apply here too, and nothing tells you which trees the link led to before: you have to remember `$old`.

The table by hand is one `readlink` for each link of the tree:

```bash
for l in "$T"/software/*/*; do [ -L "$l" ] && echo "$l -> $(readlink "$l")"; done
```

It shows where each link points today, and neither the reason nor the end condition.

:::

### Check on a schedule, and undo

```bash
eb-staged-rebuild forward --check
```

```output
eb-staged-rebuild: 1 forwarder(s) checked, 0 finding(s)
```

`forward --check` exits 1 on any finding: a live path that is not a link, a link that someone moved by hand, a missing target, a changed module file, a base module file that the base republished, or a library file whose digest differs from the recorded one.
`--max-age-days N` adds a finding for a take over older than that.
Run it after a restore from backup: a restore can put a link back to where it pointed before a fix.

`rollback RUN_ID` undoes a `forward` or a take over at any point.
The fixture run of the how-to gave the module back under the run id `back`, and then undid that:

```bash
eb-staged-rebuild rollback --state-root /home/user/forward-howto/local/.eb-staged-rebuild back
```

```output
eb-staged-rebuild: restored the link /home/user/forward-howto/local/software/demo/1 -> /home/user/forward-howto/local/software/demo/.1.fix
eb-staged-rebuild: run back rolled back; /home/user/forward-howto/local/software/demo/1 restored
```

`rollback` refuses when the live path or the module file is no longer what the run made, so roll a later change back first.

::: spoiler

### By hand

The check by hand compares each link with a list you kept:

```bash
readlink "$F"
sha256sum "$T/modules/all/GSL/2.8-GCC-15.2.0.lua" "$F"/lib64/libgsl.so.28
```

The undo by hand is the same link rename with the previous target, which you also have to have kept:

```bash
ln -s "$new" "$F.next" && mv -T "$F.next" "$F"
```

:::

## Three levels of reach

The link reaches the consumers built above it.
Two more levels reach what names the base path, and neither edits a file of a consumer.

| Level | What it changes | Reaches | Does not reach |
|---|---|---|---|
| Link | `software/NAME/VERSION` in your prefix is a link | consumers built in your prefix, whose run path names the local path | anything that names the base path |
| Loader hook | an audit library in each process sends a load from the base directory to the forwarder | a tree that recorded the base path; a library that comes in through a base-built library; plugins | programs that open the base path themselves; setuid programs |
| Mount | in a namespace, the forwarder's target sits over the base directory | every open of the base path, by programs of the base stack too | processes outside the namespace |

The outputs of this part are the documented fixture run of the `eb-local` how-to [Reach every consumer of a forwarded module](https://stackhands.github.io/eb-local/howto/reach-every-consumer-of-a-forwarded-module.html).
In that fixture the base has `val/1.0` and `mid/1.0`, and `libmid.so.1` of the base has a run path into the base `val/1.0`.
The prefix of the fixture forwards `val/1.0` to a generation, `.1.0.g1`.
Its `app/1.0` loads `libmid.so.1` and prints the value its `libval.so.1` returns: `1` from the base copy, `2` from the generation.
`tool/1.0` was built before the forwarder existed.

### Level 1, the link: what it leaves out

```bash
eb-local consumers val/1.0
```

```output
val/1.0 [user] active, 2026-12-10 23:48 /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0  forwarder -> /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 (generation)
  no consumers
val/1.0 [base] 2026-12-10 23:48 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0
  bypasses the forwarder (1)
    user    tool/1.0  rpath 1, needed 1  /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/tool/1.0  via: scan
Consumers are counted in: /home/alice/fixture/user. The base is not scanned.
Coverage of /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0: 0 load it through the forwarder, 1 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
```

`tool/1.0` binds to the base copy directly.
`app/1.0` is not listed at all: no file of it names `val/1.0`.
It gets the library through `libmid.so.1` of the base, and runs the base copy:

```bash
/home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

```output
val 1
7fded7a6f000-7fded7a70000 r-xp 00001000 00:22 38560933                   /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0/lib/libval.so.1
```

The link is enough for a program built in your prefix against the forwarder.
You need more for `tool/1.0`, for `app/1.0`, and for every program of the base stack.

### Level 2, the loader hook: base libraries in between, and plugins

The [loader hook](../learners/reference.md#glossary) is an rtld-audit library, `libeb-local-forward.so`, that `eb-local` carries.
In a process that loads it, each path the dynamic loader is about to try below a base directory of a forwarded module is tried below the forwarder.
Write the hook and its table into the prefix:

```bash
eb-local forward-map --write
```

```output
eb-local: wrote the loader hook /home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so and its table of 1 row(s), /home/alice/fixture/user/.eb-local/forward/x86_64/forward.map.
eb-local: to load it in a shell or a job, set both variables, or set forwarders.hook to env and use eb-local env:
  export LD_AUDIT=/home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so
  export EB_LOCAL_FORWARD_MAP=/home/alice/fixture/user/.eb-local/forward/x86_64/forward.map
```

The table, `forward.map`, has one line for each forwarder whose module the base also has: the base directory, a tab and the forwarder.
`eb-local forward-map` alone prints it.
Run the program with the hook in `LD_AUDIT`:

```bash
LD_AUDIT=/home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

```output
val 2
7f167ae9b000-7f167ae9c000 r-xp 00001000 00:22 38560940                   /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1/lib/libval.so.1
```

The loader asked for `libval.so.1` in the base directory, and the hook answered with the path through the forwarder.
The inode before the path, `38560940`, is the generation's file, where the first run had the base's, `38560933`.
The path goes through the link, so a later `takeover` or `giveback` needs no new table.
A new forwarder does: `adopt` rewrites a table that exists.

To have every shell of the prefix set the variables, put this in your user file, or in the project or site file:

```toml
[forwarders]
hook = "env"
```

`eval "$(eb-local env)"` and `eval "$(eb-local dev)"` then end with the two `export` lines.
The default, `off`, sets nothing, and an `LD_AUDIT` the shell had is replaced.
`consumers` then counts what the hook covers:

```output
val/1.0 [user] active, 2026-12-10 23:48 /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0  forwarder -> /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 (generation)
  no consumers
val/1.0 [base] 2026-12-10 23:48 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0
  bypasses the forwarder (1)
    user    tool/1.0  rpath 1, needed 1  /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/tool/1.0  via: cache  [covered by the loader hook]
Consumers are counted in: /home/alice/fixture/user. The base is not scanned.
Coverage of /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0: 0 load it through the forwarder, 1 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
The loader hook covers the 1 that bind to the base copy directly: in a process that loads the hook, their loads from the base directory go to the forwarder and follow a switch without a rebuild.
```

`eb-local doctor` checks the hook when `forwarders.hook` is `env` or `LD_AUDIT` names it:

```bash
eb-local doctor | grep 'loader hook'
```

```output
ok   the loader hook /home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so has a current table of 1 row(s) (forwarders.hook = env [environment EB_LOCAL_FORWARDERS_HOOK])
```

It is for dynamically linked programs on glibc.
A setuid program ignores it, and so does a process started with a cleared environment.
It rewrites loads of shared objects by the dynamic loader; a program that opens a data file under the base path gets the base file.
And with a glibc older than 2.35, any audit library makes lazily bound calls between objects slower.

::: spoiler

### By hand

The hook in the environment is two variables, the lines `forward-map --write` printed:

```bash
export LD_AUDIT=/home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so
export EB_LOCAL_FORWARD_MAP=/home/alice/fixture/user/.eb-local/forward/x86_64/forward.map
```

`EB_LOCAL_FORWARD_MAP` is optional: without it the hook reads `forward.map` beside itself.

To link the hook into one program, add this flag to the link of the executable:

```bash
-Wl,--depaudit=/home/alice/fixture/user/.eb-local/forward/x86_64/libeb-local-forward.so
```

The program then loads the hook with no variable set.
`eb-local forward-map --write --explain` prints the flag with the path of your prefix and writes nothing.
No setting adds the flag to every build: EasyBuild has no option that passes a linker flag to every easyblock.

The table by hand is one line for each forwarder, written with `printf '%s\t%s\n' BASE_DIR FORWARDER_DIR` after the header line that `eb-local forward-map` prints.
The audit library itself comes from `eb-local`; there is no stock one to use in its place.

:::

### Level 3, the mount: programs of the base stack itself

A program of the base stack names the base path in its own run path, and may open files of the module by that path.
`eb-local forward-exec` runs one command in a user and mount namespace where the directory each forwarder leads to is bound over the base directory, with no write access.
`--dry-run` prints the mounts and runs nothing:

```bash
eb-local forward-exec --dry-run -- /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

```output
# eb-local forward-exec --dry-run: what it would run. Nothing was run.
# 1 forwarder(s) of /home/alice/fixture/user, for every CPU target, point away from the base. Each target is bound read-only over the base directory, in a user and mount namespace:
# val/1.0 [x86_64/amd/zen4]: /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 over /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0
# This task gets a namespace of its own: no share key (--share KEY, SLURM_JOB_ID or PMIX_NAMESPACE).
# The same mounts with bubblewrap, a namespace per call:
bwrap --dev-bind / / --ro-bind /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0 -- /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
# The same with util-linux, a namespace per call; the mounts stay writable where the target is:
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' sh /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0 /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

Without `--dry-run` the command runs in the namespace:

```bash
eb-local forward-exec -- /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

```output
val 2
7f6362ab7000-7f6362ab8000 r-xp 00001000 00:22 38560940                   /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0/lib/libval.so.1
```

The path is the base path, and the inode, `38560940`, is the generation's file.
The command keeps its user, its directory and its environment, and its exit status is the command's.
A forwarder that points at the base needs no mount, and with none to make the command runs as it is.
Where the kernel or the site refuses unprivileged user namespaces, `forward-exec` says so and exits 125.

In a job, put `forward-exec` in front of each task:

```bash
srun eb-local forward-exec -- app
```

A namespace made around `srun` does not reach the tasks.

`--share` and `--no-share` decide who is in one namespace, and that matters for MPI.
Processes in separate user namespaces may not open each other's files under `/proc/PID`, and the shared-memory transport of an MPI library does that between the ranks of a node.
With a namespace for each rank, UCX refuses the transport with `mm_posix.c: UCX ERROR open(file_name=/proc/PID/fd/N) failed: Permission denied`.
So the tasks that start with one share key on one node join one namespace.
The key is `--share KEY`, else `slurm-` and `SLURM_JOB_ID`, else `pmix-` and `PMIX_NAMESPACE`.
`--no-share` gives a call a namespace of its own, and warns once when the environment is an MPI launcher's.
A rank started outside `forward-exec`, or under another key, is in another namespace and has the limit.
For an MPI program of your own prefix, prefer the loader hook: it needs no namespace, so the ranks of a node keep their shared-memory transport whatever starts them.

::: spoiler

### By hand

`forward-exec --dry-run` printed both hand forms above.
With util-linux, `unshare` makes a user namespace and a mount namespace, and `mount --bind` puts the target over the base directory; the fixture run:

```bash
unshare --user --map-root-user --mount sh -c 'mount --bind "$1" "$2" && shift 2 && exec "$@"' sh /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0 /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

```output
val 2
7f398a5fb000-7f398a5fc000 r-xp 00001000 00:22 38560940                   /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0/lib/libval.so.1
```

With bubblewrap, where the mount cannot be written:

```bash
bwrap --dev-bind / / --ro-bind /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/.1.0.g1 /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/val/1.0 -- /home/alice/fixture/user/versions/2026.06/software/linux/x86_64/amd/zen4/software/app/1.0/bin/app
```

Each run of either makes a namespace of its own.
That is the `--no-share` case: start MPI ranks this way and they lose the shared-memory transport.

:::

### Which level for which program

- A program built in your prefix: the link.
  Nothing to do.
- A program of your prefix that reaches the library through a base-built library, a Python extension or another plugin: the loader hook.
- An MPI program: the loader hook.
- A program of the base stack, or one that opens files of the module by the base path, such as data files or helper programs: the mount.

### What no level covers

- **A running process.** It keeps the files it mapped.
  The hook and the mount act when a process loads a library or opens a file.
  `forward --users` lists the processes that hold the old tree, and they get the fix when they restart.
  A later `dlopen`, a new job step, or MPI ranks started after the switch get the new target, so one job can run two builds of a library.
  Switch MPI libraries and libraries loaded as plugins when nothing uses them.
- **Anything compiled in.** A static library, a library that is all headers, or a vendored copy leaves no path.
  The consumer's easyconfig is the evidence: a dependency declared there that no run path names was built in, and needs a rebuild.
  `consumers` counts these under `built in`.
- **Other CPU targets.** A forwarder lives in one `software/linux/<arch>` tree.
  Build and switch once for each target your nodes use, and say which targets are done.
- **Other nodes, at once.** On GPFS, six switches reached a second node in 6 to 299 ms, and the path was never missing there.
  On NFS a client can serve the old link target for up to 60 s by default (`acdirmax` in `man 5 nfs`).
  Wait before you call a fix in effect, and count processes started after that.
- **A replacement that is not compatible.** `abi` reads names, sizes of data symbols and version definitions.
  A copy can still differ in a struct layout or in behaviour.
  Use the same toolchain module as the copy you replace.

## The record

A link shows where it points today.
It does not show where it pointed last Tuesday, when a user's job gave a wrong answer.
With `--ledger-config FILE`, `eb-staged-rebuild forward` appends two `forward` records to the site's [ledger](../learners/reference.md#glossary), `started` and `finished`, and a take over by `run` appends its records with the same keys.
A `rollback` appends `unforward` records that name the forward they undo.
Each record carries the stable path, the old and the new target, the reason and the end condition.

`FILE` is a JSON file that you write.
The `eb-staged-rebuild` how-to on the ledger shows it:

```json
{
  "eb_stack": "/opt/site/bin/eb-stack",
  "log": "/opt/site/ledger/stack.jsonl",
  "key": "/opt/site/keys/ledger.pem",
  "public_key": "/opt/site/keys/ledger.pub",
  "head": "/opt/site/ledger-heads/head.json",
  "actor": "alice",
  "stack": "2026.06",
  "target": "x86_64/amd/zen4"
}
```

Source: [`docs/orgmode/howto/record-in-a-ledger.org`](https://github.com/stackhands/eb-staged-rebuild/blob/main/docs/orgmode/howto/record-in-a-ledger.org) in `eb-staged-rebuild`, lines 44-53.

Change every path to one on your site, and `actor`, `stack` and `target` to yours.
[The rebuild episode](05-safe-rebuilds-logs-and-provenance.md) makes the key.

`eb-local adopt` and `giveback` pass no `--ledger-config`.
For a recorded forward, run `eb-staged-rebuild forward` with the arguments that `eb-local adopt --explain` prints, and add the option.
`takeover` passes what follows `--`:

```bash
eb-local --project /project/mygroup/eb-overlay takeover GSL-2.8-GCC-15.2.0.eb \
  --run-id fix --end-condition 'EESSI 2026.06 has the patched GSL' \
  -- --ledger-config /project/mygroup/ledger/config.json
```

This command has no recorded output yet; it prints what the fixture take over printed, with the GSL paths.

`eb-stack ledger show --provider MODULE --at TIME` answers what provided a module at a time.
`MODULE` is the full module name, and `--at` is an RFC 3339 time; records with a later time are left out.
The example of the `eb-stack` reference, for a PETSc that a site took over on 3 November:

```bash
eb-stack ledger show --log ledger/2026.06.jsonl \
  --provider PETSc/3.25.0-foss-2026.1 --at 2026-11-05T00:00:00Z
```

```output
index	ts	action	stage	status	location	leads to
0	2026-11-03T10:00:00Z	forward	started	started	/project/mygroup/eb-overlay/software/PETSc/3.25.0-foss-2026.1	/project/mygroup/eb-overlay/state/generations/r1/software/PETSc/3.25.0-foss-2026.1
1	2026-11-03T10:00:05Z	forward	finished	effective	/project/mygroup/eb-overlay/software/PETSc/3.25.0-foss-2026.1	/project/mygroup/eb-overlay/state/generations/r1/software/PETSc/3.25.0-foss-2026.1
provider of PETSc/3.25.0-foss-2026.1 on x86_64/amd/zen4 at 2026-11-05T00:00:00Z: forwarded /project/mygroup/eb-overlay/software/PETSc/3.25.0-foss-2026.1 -> /project/mygroup/eb-overlay/state/generations/r1/software/PETSc/3.25.0-foss-2026.1; end condition: the base stack carries PETSc 3.25.1; record 1 id 9f2c... (forward at 2026-11-03T10:00:05Z)
```

The table lists the records of the module, oldest first.
The last line is the answer: at that time the stable path led to the site's own tree, record 1 says so, and the take over ends when the base carries PETSc 3.25.1.
A `started` record with no `finished` after it has the status `open`, is never the provider, and gets a line of its own.
For GSL, write `--provider GSL/2.8-GCC-15.2.0` and the path of your log.

`eb-stack ledger verify` checks that a record is in a signed head.
With `--links` it then checks that every record that names another one names an earlier record of the same module and target:

```bash
eb-stack ledger verify --log ledger/2026.06.jsonl --public-key KEY.pub \
  --record 1 --head HEAD.json --links
```

This command has no recorded output yet.
By the reference it prints `every link names an earlier record of the same module and target`, or one line `link problem: record N FIELD ID PROBLEM` for each bad link, and then exits with status 1.
Run it before you trust a chain of `forward` and `unforward` records.

The bindings that `consumers` reads also answer what has to be rebuilt after a fix.
`eb-local consumers NAME/VERSION --json` prints them as one JSON document:

```bash
eb-local --project /project/mygroup/eb-overlay consumers GSL/2.8-GCC-15.2.0 --json > consumers.json
```

`eb-stack component-reach` and `eb-stack rebuild-set` read that file with `--bindings` and join it with what the easyconfigs declare.
The example of the `eb-stack` how-to [Which modules carry a component](https://eb-stack.rgoswami.me/howto/component-reach.html) runs against a fixture in its repository, where a library `libfoo/2.1` has a forwarder and seven dependents:

```bash
eb-stack component-reach \
  --component libfoo \
  --version 2.1 \
  --generation 2026.1 \
  --easyconfigs tests/fixtures/bindings/easyconfigs \
  --bindings tests/fixtures/bindings/consumers-forwarder.json \
  --generated-at 2026-10-22T12:00:00Z \
  --out-dir /tmp/component-reach-bindings
```

```output
component=libfoo version=2.1 generation=2026.1 reach=unclassified carriers=8 changed=1 must-rebuild=1 review=1 no-rebuild=6 out=/tmp/component-reach-bindings action-switch=2 action-rebuild=3 action-reload=1 action-review=1 action-none=1 observed-only=1
```

Read the five `action` counts.
`switch` is a dependent that recorded the forwarder's path: retargeting the link reaches it, and no rebuild is needed.
`rebuild` is a dependent in the bypass group, and the library itself.
`reload` is a dependent that loads the library by name in its module file.
`review` is a dependent that declares the library while no installed file names a path into it.
`none` is a dependent with no scanned installed tree.
`observed-only` counts installed trees that bind to the library and that no easyconfig declares.
`rebuild-set --bindings` adds the same columns and the same counts to a rebuild set.

::: spoiler

### By hand

<!-- vale rgoswami.ReviewRegister = NO -->

The journal of `eb-staged-rebuild` is the record you have without a ledger.
The fixture run of its how-to, after an adopt, a take over and a give back:

<!-- vale rgoswami.ReviewRegister = YES -->

```bash
eb-staged-rebuild status --state-root /home/user/forward-howto/local/.eb-staged-rebuild
```

```output
adopt  complete  forward  demo/1
  live /home/user/forward-howto/local/software/demo/1 -> /home/user/forward-howto/base/software/demo/1; before: missing
  reason: use the base demo until the fix is built
back  complete  forward  demo/1
  live /home/user/forward-howto/local/software/demo/1 -> /home/user/forward-howto/base/software/demo/1; before: a link to /home/user/forward-howto/local/software/demo/.1.fix
  reason: the fix is upstream
fix  complete  backend=installpath  modules=1/1
  published
  published  all/demo/1.lua  live=/home/user/forward-howto/local/software/demo/1 retired=/home/user/forward-howto/local/software/demo/.1.fix
```

With no tool at all, the record is a line you append yourself at each switch:

```bash
printf '%s %s %s -> %s  # %s\n' "$(date -u +%FT%TZ)" "$USER" "$F" "$(readlink "$F")" 'reason; end condition' >> /project/mygroup/forwarders.log
```

Neither is signed.
Anyone who can write the file can change last Tuesday's line, and the ledger exists for that case.

:::

## Give back when the base has the fix

EESSI publishes the fix.
`giveback` prints the coverage line and the recorded end condition, then points the link at the base tree.
The documented fixture run of the `eb-local` how-to:

```bash
eb-local giveback demo/1 --reason 'the fix is upstream'
```

```output
Coverage of /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1: 1 load it through the forwarder, 0 bind to the base copy directly (a rebuild follows a switch), 0 follow the name only, 0 have it compiled in. Consumers that load the library as a plugin of another program (Python extensions, MPI components) get the copy the host process loaded first; this scan does not determine them.
eb-staged-rebuild: warning: the libraries of /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1 are the bytes recorded when /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1 was taken over (record fix); the base stack does not hold a new library yet; pass --expect-lib-change to refuse such a give back
eb-staged-rebuild: forward forward-20261210T230000Z-2: give back of /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1
eb-staged-rebuild: end condition recorded for this take over: base 1.1 ships the fix
eb-staged-rebuild: swapped all/demo/1.lua (rename-over)
eb-staged-rebuild: published module /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/modules/all/demo/1.lua
eb-staged-rebuild: forwarded /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1 -> /home/alice/fixture/cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/1; the link pointed at /home/alice/fixture/prefix/versions/2026.06/software/linux/x86_64/amd/zen4/software/demo/.1.fix
```

Read the second line.
The base of the fixture still holds the library that the take over replaced, so this give back removed the fix from every consumer.
The tool compared the digests of the files under `lib` and `lib64` of the base tree with those it recorded at the take over, found them equal, warned, and went on.

`--expect-lib-change` turns the warning into a refusal:

```bash
eb-local giveback demo/1 --reason 'the fix is upstream' --expect-lib-change
```

This command has no recorded output yet.
By the reference, the refusal comes before any change, exits with status 2, and names the base tree and the take over record.
Pass the flag on every give back that is meant to keep a fix.

Before a give back:

- CernVM-FS clients pick up a new revision after their catalog time-to-live.
  Check on each kind of node that the base file has the checksum of the fixed library.
- `forward` checks that the base tree carries every soname of the local one, and compares the exported interface, as for a take over.
- The generation stays on disk after the give back.
  `eb-staged-rebuild gc` removes it after its grace period, 144 hours unless set, and keeps a tree that the usage log shows in use.

`rollback` undoes a give back, as shown above: the link leads to the generation again.

::: spoiler

### By hand

The command underneath is `eb-staged-rebuild forward` again, with the base tree as `--to`.
The documented fixture run of its how-to, which gave the module back under the run id `back`:

```bash
eb-staged-rebuild forward --module demo/1 --to /home/user/forward-howto/base/software/demo/1 --module-file /home/user/forward-howto/base/modules/all/demo/1.lua --base-root /home/user/forward-howto/base --reason 'the fix is upstream' --run-id back
```

```output
eb-staged-rebuild: forward back: give back of /home/user/forward-howto/local/software/demo/1
eb-staged-rebuild: end condition recorded for this take over: base 1.1 ships the fix
eb-staged-rebuild: swapped all/demo/1.lua (rename-over)
eb-staged-rebuild: published module /home/user/forward-howto/local/modules/all/demo/1.lua
eb-staged-rebuild: forwarded /home/user/forward-howto/local/software/demo/1 -> /home/user/forward-howto/base/software/demo/1; the link pointed at /home/user/forward-howto/local/software/demo/.1.fix
```

Add `--expect-lib-change` to this command for the refusal.

With no tool, the give back is the link rename of the by-hand section, with the base tree as the target:

```bash
ln -s "$B" "$F.next" && mv -T "$F.next" "$F"
```

Nothing warns you when the base has not changed.
Compare the library with the checksum you noted before the take over:

```bash
sha256sum "$B/lib64/libgsl.so.28" | cut -c1-16
```

In the recorded GSL run the base copy was `169d9382aecbc2c3` before the take over.
The same 16 digits after EESSI's update mean the base lacks the fix.

:::

## What the tools add to the by-hand steps

| by hand | with the tools |
|---|---|
| `ln -s` and `mv -T` | the same link rename, journaled, with a rollback |
| a second prefix as target | targets limited to the base and the tree's own generations |
| you compare sonames and symbol names | sonames, exported symbols, sizes of data symbols and version definitions compared before every switch; the CPU target of both paths compared |
| you remember why | reason and end condition in the record, printed at give back |
| nothing | `forward --check` against the last record; `forward --users` for the processes on the old copy |
| nothing | the base path kept out of run paths; bypassing consumers listed |
| nothing | the loader hook and the mount for what names the base path |
| `eb --rebuild` empties the tree behind the link | stopped before EasyBuild starts |
| a line in a text file | signed `forward` records, and `ledger show --provider` for any past time |

Killed at every write, sync and rename, each of the 124 cases of adopt, convert, retarget and their rollbacks ends with the path as it was or as the command leaves it.

:::: challenge

## Read a switch from the outside

A colleague says a fix for `GSL/2.8-GCC-15.2.0` is active in `/project/mygroup/eb-overlay`.
Without running any program that uses GSL, say which copy a consumer built there will load, and whether a consumer built last month, before the forwarder, loads it too.

::: solution

## Solution

```bash
T=/project/mygroup/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2
readlink "$T/software/GSL/2.8-GCC-15.2.0"
readelf -d "$T/software/fwdhello/1.0-GCC-15.2.0/bin/fwdhello" | grep RPATH | tr ':' '\n' | grep GSL
```

The first command prints the active copy.
The second prints the directory the consumer recorded.
If that directory is under `$T`, the consumer follows the link.
If it is under `/cvmfs`, the consumer loads the base copy whatever the link says.
It needs a rebuild, or the loader hook in each process that runs it.
`eb-local consumers GSL/2.8-GCC-15.2.0` gives the same answer for every tree at once, under `bypasses the forwarder`.

:::

::::

:::: challenge

## Which level?

Your prefix forwards `GSL/2.8-GCC-15.2.0` to a patched generation.
For each program, name the level that gives it the patched library, or say that none does.

1. `fwdhello`, built in your prefix after the adopt.
2. `fwdleak`, built in your prefix, which `consumers` lists under `bypasses the forwarder`.
3. A Python script of yours that imports a module of the base stack, and that module loads `libgsl.so.28`.
4. An MPI solver of the base stack that links GSL, started with `srun` on 4 nodes.
5. A program that linked `libgsl.a`.
6. A job that started an hour before the take over and is still running.

::: solution

## Solution

1. The link.
   Its run path names your path.
2. The loader hook, with `LD_AUDIT` set in the process, or a rebuild.
   After `[forwarders] hook = "env"`, `consumers` marks it `[covered by the loader hook]`.
3. The loader hook.
   The base-built module asks for the library through its own run path, and the hook sends that load to the forwarder.
4. The mount: `srun eb-local forward-exec -- solver`.
   The share key defaults to the job, so the ranks of a node join one namespace and keep the shared-memory transport.
   With `--no-share`, UCX refuses the transport.
5. None.
   The code is inside the program; rebuild it.
6. None.
   It keeps the files it mapped.
   `eb-staged-rebuild forward --users` on its nodes lists it as stale until it ends.

:::

::::

:::: challenge

## Read a refusal

`eb-staged-rebuild abi OLD NEW --consumer app/bin/demo-solver` printed this, in the fixture run above:

```output
libdemo.so.1 in /stacks/new-limits/software/demo/1 changes the size of 1 data symbol(s) of /stacks/old/software/demo/1: demo_limits (64 to 128 bytes); a consumer's copy relocation fixes the size of a data symbol when it is linked, so a consumer built against the old size breaks
result: /stacks/new-limits/software/demo/1 cannot stand in for /stacks/old/software/demo/1 for 1 consumer: 2 libraries compared, 1 finding
```

The same comparison with `--consumer app/bin/demo-post` ended with `0 findings`.
Say why the two programs differ, what would happen to `demo-solver` after a switch, and what you would do.

::: solution

## Solution

`demo-solver` references the data symbol `demo_limits`.
The linker gave it a copy of the symbol in its own data, 64 bytes long, and the loader fills that copy from the library when the program starts.
The new library has 128 bytes there, so the program and the library disagree about the object.
`demo-post` imports the function `demo_init` and no data, so the resize does not touch it.

After a switch `demo-solver` would run with a 64-byte copy of a 128-byte object.
The switch itself would not happen: `forward` and `run` make the same comparison and refuse with exit status 2.

Rebuild `demo-solver` against the new library before the switch, or build the fix without the change of size.
`--allow-abi-change` accepts a difference and records it.
Before you pass it, run `abi` with `--consumer` once for each program that uses the library.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local`: take a base module over for a fix and give it back](https://stackhands.github.io/eb-local/howto/take-a-base-module-over.html)
- [`eb-local`: reach every consumer of a forwarded module](https://stackhands.github.io/eb-local/howto/reach-every-consumer-of-a-forwarded-module.html)
- [`eb-local`: providers, consumers and shadows](https://stackhands.github.io/eb-local/explanation/providers-consumers-shadows.html)
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html) and [configuration files](https://stackhands.github.io/eb-local/reference/configuration.html)
- [`eb-staged-rebuild`: take a base module over for a fix and give it back](https://stackhands.github.io/eb-staged-rebuild/howto/take-over-a-base-module.html)
- [`eb-staged-rebuild`: check a replacement before a switch](https://stackhands.github.io/eb-staged-rebuild/howto/check-a-replacement-before-a-switch.html)
- [`eb-staged-rebuild`: why a forwarder](https://stackhands.github.io/eb-staged-rebuild/explanation/forwarder.html)
- [`eb-staged-rebuild` command reference](https://stackhands.github.io/eb-staged-rebuild/reference/cli.html)
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html): `ledger`, `rebuild-set` and `component-reach`
- [`ld.so(8)`](https://man7.org/linux/man-pages/man8/ld.so.8.html) and [`rtld-audit(7)`](https://man7.org/linux/man-pages/man7/rtld-audit.7.html): `DT_RPATH`, `LD_LIBRARY_PATH` and `LD_AUDIT`
- [`user_namespaces(7)`](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
- [EasyBuild: RPATH support](https://docs.easybuild.io/rpath-support/)

::: keypoints
- Lmod resolves a module by name at load time; a binary resolves its libraries by the paths written at build time.
  `DT_RPATH` beats `LD_LIBRARY_PATH`.
- EasyBuild takes those paths from the root in the dependency's module file.
  A forwarder gives a base module a root in your tree, and that root is a link.
- A consumer built through a forwarder moves between the base copy and a local copy with one rename of a link, in both directions, with no rebuild.
- `eb-local adopt`, `takeover` and `giveback` run `eb-staged-rebuild forward` and `run` with a journal, a rollback and a standing check.
  List the names in `[forwarders] names`, and adopt before you build.
- `eb-staged-rebuild abi OLD NEW` compares sonames, exported symbols, sizes of data symbols and version definitions before a switch.
- The link reaches consumers built above it, the loader hook reaches loads through base libraries and plugins, and the mount reaches programs of the base stack.
  With the mount, keep the MPI ranks of a node in one namespace.
- A running process keeps the files it mapped, and compiled-in code has no path.
  `forward --users` lists the first; a rebuild is the answer to the second.
- With `--ledger-config`, each switch is a signed record, and `eb-stack ledger show --provider MODULE --at TIME` says what a path led to at that time.
- Give back with `--expect-lib-change`, so that a base without the fix is refused.

:::
