---
title: "Building for a CPU you are not on"
teaching: 30
exercises: 15
---

::: questions
- The jobs run on one CPU type and the one free node is another.
  Can you still build for them?
- Why is setting `EESSI_SOFTWARE_SUBDIR_OVERRIDE` not enough?
- When does a masked CPU, a virtual machine, or an emulator do the job, and what does each cost?

:::

::: objectives
- Say which CPU targets a given machine can build for, and why some are out of reach whatever the tool.
- Read `eb-local doctor --cpu-target` and `--explain --cpu-target` before spending a job.
- Check an installed tree for instructions its target does not have, with `eb-local audit-isa` and by hand.
- Run a command as a CPU of another architecture under full emulation, and say when that is worth its cost.
- Do the same build by hand, and list what the hand version leaves unchecked.

:::

Every episode so far built on the node that runs the software.
[The eb-local episode](02-user-builds-with-eb-local.md) makes that the rule: the build runs in a job, on the partition the jobs run on.
This episode is the build that cannot run there.
The partition is full for a week, or the machines of the new CPU type have not arrived, or one build service has to serve five CPU types.

## What you need

- `eb-local` 3.15.1 on `PATH` ([Setup](../learners/setup.md)).
- A Linux machine with EESSI 2026.06 mounted.
  The first two sections need nothing more than a compute node, the EESSI 2026.06 stack (`module load EESSI/2026.06`, or `module load 2026` on Snellius), and `module load GCC/15.2.0`.
- For a masked build: `/dev/kvm`, or a kernel that can fault `CPUID` (Linux 4.12 on Intel, 6.17 on AMD).
  `eb-local doctor --cpu-target TARGET` reports which you have.
- For the last section: `qemu-aarch64` (or `qemu-aarch64-static`) on `PATH`.
- Two C files of a few lines each, `saxpy.c` and `hello.c`, which you write.
  This episode shows both.
- The variant recipe of [the GROMACS episode](08-user-request-gromacs-plumed.md), for the one `--explain` command that names it.
  Step 2 of that episode makes it; any other [easyconfig](../learners/reference.md#glossary) works too.

## Try the stock answers first

- **Wait and build natively.** No masked build is as well tested as a build on the real CPU.
  If a node of the right type is free tomorrow, use it.
- **Use the target EESSI already has.** EESSI has a tree per CPU type.
  A package that is in EESSI for `zen4` needs no build from you.
- **Build generic.** `x86_64/generic` runs everywhere.
  For a tool that spends no time in vector code, that is the full answer, and it needs no mask.
- **Use the EESSI build bot.** If the package belongs in EESSI, the bot has builders for each target.

What remains is a site or project build tuned for one CPU type and compiled on another.

## The trap: the override alone changes the label and nothing else

EESSI has a variable for this, and it is the first thing to reach for:

```bash
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
module load EESSI/2026.06
```

The `export` prints nothing, and the load prints at most a one-line confirmation.
On a node with a Zen 4 CPU (AMD EPYC 9654), three checks show what changed:

```bash
env | grep '^EESSI_SOFTWARE_SUBDIR='
/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath | tr : '\n' | head -1
module load GCC/15.2.0
gcc -march=native -Q --help=target | awk '/-march=/{print $2; exit}'
```

```output
EESSI_SOFTWARE_SUBDIR=x86_64/amd/zen2
x86_64/amd/zen2
znver4
```

EESSI now reports Zen 2, and its detection script follows the override.
The compiler reports `znver4`.
The label and the object code have come apart.
Compile a five-line loop both ways and count the 512-bit register uses.

`saxpy.c` is a file you write.
The one behind the recorded counts is not in a repository.
A loop of this shape does the same job:

```c
void saxpy(long n, float a, const float *x, float *y)
{
    for (long i = 0; i < n; i++)
        y[i] = a * x[i] + y[i];
}
```

With another loop the first count changes.
The second is 0 for any source: Zen 2 has no 512-bit registers for the compiler to use.

```bash
gcc -O3 -march=native -mprefer-vector-width=512 -c saxpy.c -o native.o
gcc -O3 -march=znver2 -c saxpy.c -o znver2.o
objdump -d native.o | grep -c '%zmm'
objdump -d znver2.o | grep -c '%zmm'
```

```output
4
0
```

The directory the software installs into now names one CPU.
The compiler, asked for `-march=native`, still reads the CPU it is running on and builds for that CPU. archspec, which several EasyBuild [easyblocks](../learners/reference.md#glossary) consult, does the same, and so does every `configure` script that reads `/proc/cpuinfo`.
A [toolchain](../learners/reference.md#glossary) that passes an explicit `-march=znver2` is safe from the compiler and not from archspec or from `configure`.
The tree is labelled for the old CPU and contains instructions the old CPU lacks.
A job on the old CPU loads it and dies with `Illegal instruction` inside a hot loop.

The override changes where the build is filed.
Changing what the build contains requires every detector of the CPU to see the target.

## What a machine can and cannot present

One rule decides the rest, and no tool gets around it:

> A build can be shown a CPU with fewer instructions than the machine has.
> It cannot be shown one with more and stay fast.

A newer machine can present an older CPU because the older instruction set is a subset of its own.
An older machine cannot run AVX-512 however it is asked.
An instruction the hardware lacks has to come from a full emulator, at 16 to 28 times the compile time, and QEMU's emulator has no AVX-512 at all.

`eb-local` has three ways to present a target, and it calls them routes:

| Route | How the build sees the target | Reaches | Cost of a compile, from the eb-local documentation |
|---|---|---|---|
| `cpuid` | The kernel makes the `CPUID` instruction fault, and a preloaded library answers it as the target; `/proc/cpuinfo` is replaced in a mount namespace. No virtual machine. | Older targets of the same vendor, on a kernel that can fault `CPUID` (Intel since Linux 4.12, AMD since 6.17) | none measurable |
| `kvm` | A virtual machine with the target's CPU model, running on the host CPU | Older targets of the same architecture, where `/dev/kvm` and QEMU are available | 1.45 to 2.3 times native |
| `tcg` | An emulated CPU | Another architecture, such as Arm from x86-64 | 16 to 28 times native |

`--mask auto`, the default, takes the first that works.

## Ask before you build

`doctor` takes the target and says what this machine can do.
On a login node with a Zen 2 CPU, asking for the newer Zen 4:

```bash
eb-local doctor --cpu-target zen4
```

Release 3.8.0 printed:

```output
info host: x86_64, AMD EPYC 7F72 24-Core Processor, kernel 5.14.0-...
info EESSI detects this host as x86_64/amd/zen2
info CPUID faulting is not available (AMD CPUs need Linux 6.17 or later); the cpuid route is out
ok   /dev/kvm is usable: the kvm route can run a CPU model of this architecture
info qemu-system-x86_64 is not on PATH; the tcg route for that architecture is out
info qemu-system-aarch64 is not on PATH; the tcg route for that architecture is out
ok   cc: /usr/bin/cc
ok   unshare: /usr/bin/unshare
ok   mount: /usr/bin/mount
ok   this eb-local has the virtual machine routes (__vm-run)
ok   this eb-local has audit-isa
ok   a mask profile exists for x86_64/amd/zen4
ok   --mask auto builds x86_64/amd/zen4 by the kvm route

Nothing above stops a build.
```

The kernel string on the first line is cut after its version number, here and in the next `doctor` output.
Read the report against the rule above.
The first three `info` lines are right: this is a Zen 2 machine, and its kernel is too old to fault `CPUID` on AMD.
The last `ok` line is wrong.
A Zen 2 CPU has no AVX-512, and a KVM guest runs on the host CPU, so no Zen 4 guest can start here.
Release 3.8.0 chose the `kvm` route from `/dev/kvm` alone.
QEMU would have refused the build after the job had queued.

From 3.8.2 the `kvm` route checks the target's instructions against the host, which the `cpuid` route already did.
The setup above asks for 3.15.1, which includes that check.
The same command on 3.8.2 ends:

```output
info qemu-system-x86_64 is not on PATH; the kvm route on a host of that architecture needs it, there or in EB_LOCAL_QEMU_DIR
info no qemu-x86_64 or qemu-x86_64-static; the tcg route to that architecture is out
ok   a mask profile exists for x86_64/amd/zen4
warn x86_64/amd/zen4 cannot be built here: cannot present x86_64/amd/zen4 here: this CPU lacks avx512f, which x86_64/amd/zen4 has; a KVM guest runs on this CPU and cannot add it, so build on a machine that has it
```

A tool's `ok` is a claim about the machine, and the rule above is the check.
A refusal before the job costs less than a refusal after the job has queued.

The "mask profile" of the last lines is an entry in `share/eb-local/mask/profiles.conf`, a file in the `eb-local` repository that a script generates and that you do not edit.
The start of the entry for Zen 2:

```ini
[x86_64/amd/zen2]
arch = x86_64
vendor = AuthenticAMD
family = 23
model = 49
model_name = AMD EPYC-Rome (eb-local mask)
gcc_march = znver2
host_vendors = AuthenticAMD
needs = 
```

Source: [`share/eb-local/mask/profiles.conf`](https://github.com/stackhands/eb-local/blob/main/share/eb-local/mask/profiles.conf) in `eb-local`, lines 3-11.

`family`, `model` and `model_name` are what the masked build reports in place of the host's.
`gcc_march` is what `gcc -march=native` has to answer inside the mask.
`host_vendors` says which hosts can present this target at all.
The lines after these list the CPU flags to hide and the `CPUID` values to rewrite.

The other direction is the one that works.
On a node with the newer CPU:

```bash
eb-local doctor --cpu-target zen2
```

```output
info host: x86_64, AMD EPYC 9654 96-Core Processor, kernel 5.14.0-...
info EESSI detects this host as x86_64/amd/zen4
info CPUID faulting is not available (AMD CPUs need Linux 6.17 or later); the cpuid route is out
ok   /dev/kvm is usable: the kvm route can run a CPU model of this architecture
info qemu-system-x86_64 is not on PATH; the tcg route for that architecture is out
ok   this eb-local has the virtual machine routes (__vm-run)
ok   this eb-local has audit-isa
ok   a mask profile exists for x86_64/amd/zen2
ok   --mask auto builds x86_64/amd/zen2 by the kvm route
```

Zen 4 has every instruction Zen 2 has, so this is the direction the rule allows.
The `ok` is still a claim.
Run the helper the route would call, on a command that does nothing:

```bash
eb-local __vm-run --mode kvm --cpu-target x86_64/amd/zen2 -- true; echo "status $?"
```

```output
eb-local: vm-run: qemu-system-x86_64 not found: put it on PATH or set EB_LOCAL_QEMU_DIR to its directory
status 2
```

`/dev/kvm` is there and QEMU is not, so no virtual machine starts on this node either.
`doctor` had noticed, on its fifth line, and filed the missing program under the wrong route.
Release 3.8.2 corrects that too: when the route it picks is `kvm` and QEMU is absent, the last line is a `warn` that names the program.

So on this cluster, today, the answer to "can I build the Zen 2 tree on a Zen 4 compute node" is no, for a reason that has nothing to do with CPUs: the compute nodes carry no QEMU, and their kernel predates `CPUID` faulting on AMD.
It took two commands and no build to find out.
The site's choices are to install QEMU on a build node, to wait for a newer kernel, or to keep building natively.

The same `doctor` on the same node for three more targets, showing the last line of each:

| Target | 3.8.0 says | By the rule |
|---|---|---|
| `x86_64/amd/zen3` | `kvm` route | works, given QEMU |
| `x86_64/intel/icelake` | `kvm` route | works, given QEMU; the guest needs an Intel vendor string |
| `x86_64/intel/sapphirerapids` | `kvm` route | cannot work: Zen 4 has no AVX512-FP16 and no AMX |
| `aarch64/neoverse_n1` | `tcg` route | works, slowly, given the QEMU user-mode emulator ([below](#full-emulation-another-architecture)) |

::: spoiler

### By hand

`doctor --cpu-target` asks five questions, and each has a command:

```bash
grep -m1 'model name' /proc/cpuinfo; uname -r                 # the host CPU and its kernel
/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath | cut -d: -f1   # what EESSI calls this host
[ -r /dev/kvm ] && [ -w /dev/kvm ] && echo "kvm usable"       # the kvm route needs the device
command -v qemu-system-x86_64 qemu-x86_64 qemu-aarch64        # and QEMU; the tcg route needs QEMU's user-mode emulator
grep -m1 -o -w avx512f /proc/cpuinfo || echo "no avx512f"     # does this CPU have what the target has
```

On a machine with an AMD Zen 5 CPU and a 7.0 kernel the five lines printed this, with `...` in place of the kernel release:

```output
model name	: AMD Ryzen 9 9950X 16-Core Processor
...
x86_64/amd/zen5
kvm usable
/usr/bin/qemu-x86_64
/usr/bin/qemu-aarch64
avx512f
```

The device is usable, `command -v` found the two user-mode emulators and no `qemu-system-x86_64`, and the CPU has `avx512f`.
The `cpuid` route needs a kernel that can fault `CPUID`: Linux 4.12 on Intel, 6.17 on AMD.
Compare `uname -r` with those.
The last line is the rule from above for one flag, the one release 3.8.2 names when it refuses Zen 4 on a Zen 2 host.
For another pair of CPUs you need the list of flags each target has.
That list is the mask profile `doctor` reports on, and by hand it is the vendor's documentation.

:::

## See what a build would do

`--explain` takes `--cpu-target` like any other option and runs nothing:

```bash
eb-local --project /project/mygroup/eb-overlay --cpu-target zen2 \
    --explain GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb --robot="$PWD"
```

```output
# --cpu-target x86_64/amd/zen2: the kvm route.
# The build runs in a virtual machine: eb-local __vm-run --mode kvm --cpu-target x86_64/amd/zen2 -- COMMAND...
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
export EB_LOCAL_CPU_TARGET=x86_64/amd/zen2
# After a successful build: eb-local audit-isa DIR --target x86_64/amd/zen2, for each installed directory.
# Each installed directory gets easybuild/eb-local-build-mode.json: route, profile, host CPU, kernel, eb-local version, audit result.
```

These six lines sit in the middle of the script that [the eb-local episode](02-user-builds-with-eb-local.md) walked through; the rest is unchanged.

Two variables carry the target: `EESSI_SOFTWARE_SUBDIR_OVERRIDE`, the label from the trap above, and `EB_LOCAL_CPU_TARGET`, which switches on the checks that make the label accurate.

::: spoiler

### By hand

One of the two variables has a hand counterpart.
`EESSI_SOFTWARE_SUBDIR_OVERRIDE` is EESSI's own.
In the hand job script from [the eb-local episode](02-user-builds-with-eb-local.md), export it after the `unset` lines, which clear it, and before the EESSI module loads.

`EB_LOCAL_CPU_TARGET` means nothing to EESSI or EasyBuild.
It tells `eb-local` to run the build behind the mask and to make the checks of the next section.
By hand those are the virtual machine and the four detector commands in the By hand block [further down](#check-the-result-the-instruction-audit), typed before `eb` starts.
The build record, `easybuild/eb-local-build-mode.json`, is a file you would write yourself.

:::

## What a masked build checks

Inside the mask and before EasyBuild starts, the build asks every detector which CPU it sees, and stops unless all of them name the target.
From the eb-local documentation, a Zen 4 build on a Zen 5 workstation:

```output
eb-local: --cpu-target x86_64/amd/zen4, cpuid route (CPUID faulting, namespaced /proc/cpuinfo)
eb-local: preflight ok: /dev/fd exists
eb-local: preflight ok: EESSI archdetect names x86_64/amd/zen4
eb-local: preflight ok: archspec names zen4
eb-local: preflight ok: gcc -march=native is znver4
eb-local: preflight ok: CPUID vendor is AuthenticAMD
eb-local: preflight ok: CPUID faulting is active
```

Each line is one detector named in the trap above.
The first has failed in practice.
EESSI's detection script uses `/dev/fd`, and where that node is missing the script exits without a message and EESSI selects the generic target.

After the build, each installed directory gets a record of how it was made:

The file is `easybuild/eb-local-build-mode.json` in the install directory.
`isa_audit` is `pass`, `fail` or `skipped`.
The copy here is the one in the eb-local how-to, from release 3.6.0:

```json
{
  "cpu_target": "x86_64/amd/zen4",
  "route": "cpuid",
  "profile": "x86_64/amd/zen4",
  "host_cpu": "AMD Ryzen 9 9950X 16-Core Processor",
  "kernel": "...",
  "eb_local_version": "3.6.0",
  "isa_audit": "pass"
}
```

A year later, when somebody asks why a module crashes on one partition, this file says whether it was built there.

## Check the result: the instruction audit

The last field comes from a check you can run on any tree, whoever built it:

```bash
eb-local audit-isa DIR --target x86_64/amd/zen2
```

It disassembles every ELF file under `DIR` and reports each instruction the target CPU does not have.
Run on a library EESSI built for Zen 4, and asked whether it would run on Zen 2:

```bash
eb-local audit-isa \
    /cvmfs/software.eessi.io/versions/2026.06/software/linux/x86_64/amd/zen4/software/OpenBLAS/0.3.32-GCC-15.2.0 \
    --target x86_64/amd/zen2
```

```output
...
violation: avx512dq x3231 in .../zen4/software/OpenBLAS/0.3.32-GCC-15.2.0/lib/libopenblas_cooperlakep-r0.3.32.so, first at 0xb3aaa: vextracti64x2 xmm6,ymm0,...
violation: avx512bw x149 in .../zen4/software/OpenBLAS/0.3.32-GCC-15.2.0/lib/libopenblas_cooperlakep-r0.3.32.so, first at 0x425d14: kmovd k1,eax
violation: avx512f x53992 in .../zen4/software/OpenBLAS/0.3.32-GCC-15.2.0/lib/libopenblas_cooperlakep-r0.3.32.so, first at 0xab822: vpternlogq xmm4,xmm0,...
violation: avx512vl x8646 in .../zen4/software/OpenBLAS/0.3.32-GCC-15.2.0/lib/libopenblas_cooperlakep-r0.3.32.so, first at 0xab822: vpternlogq xmm4,xmm0,...
eb-local audit-isa: 117048 zmm instructions
eb-local audit-isa: 204670 instruction(s) beyond x86_64/amd/zen2 in 3 file(s)
```

And the tree EESSI built for Zen 2, against the same target:

```output
eb-local audit-isa: target x86_64/amd/zen2, 3 ELF files, 9046418 instructions
eb-local audit-isa: no instruction beyond x86_64/amd/zen2
```

Nine million instructions in three libraries, none beyond the target.
The first run took 16.4 seconds for the 34 files of that tree.

The third violation names `vpternlogq xmm4,xmm0,...`, an AVX-512 instruction on a 128-bit `xmm` register.
The hand count below misses it.

`audit-isa` needs no mask, no virtual machine and no special kernel.
It answers the question in a crash report, including for a tree built by hand.

::: spoiler

### By hand

The audit by hand is `objdump` and `grep`:

```bash
objdump -d lib/libopenblas.so | grep -c '%zmm'
```

On the same two libraries this prints `39016` for the Zen 4 build and `0` for the Zen 2 build.

A count above zero means 512-bit registers, which Zen 2 and Zen 3 do not have.
On these two libraries the count gives the right verdict, and it still misses the 256-bit and 128-bit forms of AVX-512, which never name `zmm`.
The `vpternlogq xmm4,xmm0,...` above is one of them: a library built from those forms alone would count zero and still crash on Zen 2.
Other extensions have no register of their own to grep for.
Some libraries carry code for several CPUs and pick at run time, so a hit there is not a bug.
`audit-isa` decodes each instruction against the flags the target has, and it keeps a list of packages that dispatch at run time.

The build by hand is a virtual machine you start yourself:

```bash
qemu-system-x86_64 -accel kvm -machine q35 -display none -nodefaults \
    -cpu EPYC-Rome,enforce \
    -smp 8 -m 8192M \
    -kernel /boot/vmlinuz-$(uname -r) \
    -append 'console=ttyS0 rootfstype=virtiofs root=hostroot ro' \
    ...   # a virtiofsd and a vhost-user-fs-pci device for the root, CernVM-FS, the build and install directories
```

The devices on the last line differ from machine to machine, so the line is a sketch of the virtiofs setup rather than a command timed for this episode.
Inside the guest, before any build:

```bash
grep -m1 'model name' /proc/cpuinfo
/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath
gcc -march=native -Q --help=target | grep -- '-march='
python3 -c 'import archspec.cpu; print(archspec.cpu.host().name)'
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
```

Each of the four has to name the target.
The command was not timed here.
What the hand version still has to get right:

- `enforce` is the word that matters on the `-cpu` line.
  Without it QEMU drops the features it cannot provide and starts anyway, and you have a guest that is not the CPU you asked for.
- A CPU model with the wrong vendor string confuses every detector: an Intel model on an AMD host needs `vendor=GenuineIntel`, and some hosts need more flags switched off before the model starts.
- The guest needs your user id, the file systems, and their access control lists.
  A build as root in the guest writes files your group cannot read.
- Nothing records afterwards that this tree was built in a guest.

`eb-local __vm-run` is that command line with the checks in front of the build.
Whether it is worth having depends on how often you do this: once a year, the commands above and a careful hour will do.

Internally, `eb-local` itself runs every isolation stage natively in Zig rather than embedding shell scripts: the `cpuid` route isolates `/proc/cpuinfo` through its internal `__mask-ns` helper (direct `unshare(2)`/`mount(2)` with ambient capabilities cleared), the `kvm` route boots `eb-local` itself as PID 1 (`__vm-init`, mounting virtual filesystems and virtiofs shares via `mount(2)`, configuring loopback and raw serial TTYs via `ioctl(2)`, and parsing mount entries without shell `eval`), and the `tcg` route registers `binfmt_misc` in a user+mount namespace via its internal `__vm-tcg-ns` helper before dropping back to the caller's uid/gid.

:::

## Full emulation: another architecture

The two routes above present a CPU the hardware could be.
The third presents one it is not: an Arm CPU on an x86-64 machine.
Every instruction of the target is translated in software, so it needs no `/dev/kvm`, no kernel feature and no matching vendor.
It needs two things: the QEMU user-mode emulator for the target (`qemu-aarch64`), and the EESSI compatibility layer for that architecture, which CernVM-FS already serves.

When is this worth 16 to 28 times the compile time?
When there is no Arm machine to log in to and the question is small: does this easyconfig configure on Arm, does the patch apply, does the test suite of a small package pass.
It is the wrong tool for GROMACS.

`hello.c` in the next command is yours to write too.
The recorded one is not in a repository; its output line is the compiler's version string, which this file prints:

```c
#include <stdio.h>

int main(void)
{
    printf("hello from %s\n", __VERSION__);
    return 0;
}
```

The helper runs one command as the target.
On an Intel laptop, as an Arm Neoverse N1:

```bash
eb-local __vm-run --mode tcg --cpu-target aarch64/neoverse_n1 --allow-archspec-mismatch -- \
    bash -c 'uname -m; grep -m1 "CPU part" /proc/cpuinfo;
             gcc -mcpu=native -Q --help=target | grep -m1 -- "-mcpu=";
             gcc -O2 -mcpu=native hello.c -o hello && ./hello && file hello'
```

```output
eb-local: vm-run: warning: archspec reads 'aarch64', aarch64/neoverse_n1 needs 'neoverse_n1'; accepted by --allow-archspec-mismatch
eb-local: vm-run: aarch64/neoverse_n1 presented: vendor=0x41 archdetect=aarch64/neoverse_n1 archspec=aarch64 gcc=neoverse-n1
aarch64
CPU part	: 0xd0c
  -mcpu=                      		neoverse-n1+crc+crypto
hello from 14.3.1 20260604
hello: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, ...
```

The laptop compiled an Arm binary with the Arm GCC from the EESSI compatibility layer and ran it.
The command took 23 seconds, checks included; the compile alone took 4.9 seconds against 0.19 seconds natively, a factor of 26.

Read the first line too.
Without `--allow-archspec-mismatch` the helper refuses:

```output
eb-local: vm-run: refused: archspec reads 'aarch64', aarch64/neoverse_n1 needs 'neoverse_n1'
```

QEMU's user mode writes a `/proc/cpuinfo` that EESSI and GCC read as Neoverse N1. archspec does not: one feature flag it requires is absent, so it reports a generic `aarch64`.
`--allow-archspec-mismatch` accepts that for a command which does not consult archspec.
An easyblock that does consult it would see a generic Arm CPU, so read the easyblock before trusting a package build made this way.

A full build is the same route through the front door:

```bash
eb-local --project /project/mygroup/eb-overlay --cpu-target aarch64/neoverse_n1 --mask tcg \
    --mask-allow-archspec-mismatch RECIPE.eb
```

On a cluster, run it inside a Slurm job (on Snellius: `--constraint=scratch-node`, `module load 2026`, `module load eb-local/3.15.1`, and a setgid `--project` directory you made).
On a machine without Slurm, eb-local builds on local storage by itself.

No timed output of a package build on this route is recorded here.
The eb-local documentation measures bzip2 builds this way at 191 to 283 seconds, against 66 to 71 seconds in a KVM guest.

The run above used `eb-local` 3.8.2.
Older releases look for `qemu-aarch64` and no other name, while Arch Linux, Debian and Fedora package the static build as `qemu-aarch64-static`, and their `doctor` judges the route by `qemu-system-aarch64`, a program the route never starts.

Limits specific to emulation:

- QEMU's emulator has no AVX-512, so x86-64 targets from Skylake-AVX512 and Zen 4 onward cannot be emulated at all.
  Emulation is for crossing architectures, not for reaching a newer x86-64 CPU.
- Timing-sensitive tests and anything that measures performance mean nothing here.

::: spoiler

### By hand

```bash
export QEMU_CPU=neoverse-n1
compat=/cvmfs/software.eessi.io/versions/2026.06/compat/linux/aarch64
PATH=$compat/bin:$compat/usr/bin:$PATH qemu-aarch64 $compat/bin/bash
```

This works where the kernel has a `binfmt_misc` entry for Arm binaries, which the distribution's `qemu-user-static` package registers; otherwise every program the shell starts needs `qemu-aarch64` in front of it, and no build survives that.
Inside that shell, `uname -m` and the detector checks from the previous By hand block apply unchanged; the first three lines print `aarch64`, `CPU part : 0xd0c` and `-mcpu= neoverse-n1+crc+crypto` on the same laptop.
What `eb-local` adds is the `binfmt_misc` registration in a private namespace where the system has none, the detector checks before the command, and the build record after it.

:::

## Where this does not work

Five limits, before a masked build is planned into a workflow:

- **No route adds instructions.** A Zen 2 node cannot build AVX-512 code for Zen 4 at a usable speed.
  Build on the newest CPU type you have, for the older ones.
- **Compute nodes often lack what the routes need.** The `kvm` route needs `/dev/kvm` writable by you and QEMU installed; the `cpuid` route on AMD needs Linux 6.17.
  The `doctor` output above is from a production cluster where neither route runs today.
  On such a site this is a job for a dedicated build machine, not for a batch job.
- **A mask covers the CPU, nothing else.** GPUs, the interconnect and the node's memory layout are the build machine's.
  A masked build of a GPU code is a build on the wrong node.
- **Tests run on the build machine's real CPU.** Under a mask, a test that passes shows the code runs on the newer CPU pretending to be the older one.
  Run the package's tests once on the real target before users get it.
- **Static binaries see through a `cpuid` mask**, and so does anything that asks the CPU by another route than `CPUID`.

## The cost

Measured on a production cluster, unless a row says otherwise:

| Step | Cost |
|---|---|
| `eb-local doctor --cpu-target` | 0.13 s, on a login node |
| `eb-local --explain --cpu-target` | 7 ms |
| `eb-local audit-isa` on one OpenBLAS tree (34 files, 9 million instructions) | 16.4 s |
| A compile under the `cpuid` route | none measurable (eb-local documentation) |
| A compile under the `kvm` route | 1.45 to 2.3 times native (eb-local documentation, Zen 5 workstation) |
| A compile under the `tcg` route | 16 to 28 times native (eb-local documentation) |
| One compile of a C file as an Arm Neoverse N1 on an Intel laptop | 4.9 s against 0.19 s native, a factor of 26; 23 s for the full command with its checks |
| Finding out that neither route runs on these compute nodes | two commands; the compute-node job ran 53 seconds |

The last row is the result that changes the plan: two commands, a job of 53 seconds, and no build.
The other way to learn the same fact is a queued build that fails at its first step.

:::: challenge
## Which direction works?

Your cluster has login nodes with Zen 2 CPUs, a large partition of Zen 4 nodes, and a few Intel Ice Lake nodes.
A group wants one package built for all three.
Which builds can run where, and which cannot be masked at all?

::: solution
## Solution

Zen 4 has every instruction Zen 2 has, so a Zen 4 node can build the Zen 2 tree under a mask or a virtual machine, and builds its own tree natively.
Nothing on a Zen 2 node can build the Zen 4 tree.

Ice Lake and Zen 4 both have AVX-512, and each lacks some of the other's extensions, so check with `eb-local doctor --cpu-target icelake` on the Zen 4 node instead of guessing.
The vendor string differs, which rules out the `cpuid` route (a mask keeps the host's vendor) and leaves `kvm`.
If the Ice Lake nodes are free, the native build there is simpler than either.

:::

::::

:::: challenge
## A crash report

A user reports `Illegal instruction (core dumped)` from a module on one partition; the same module works on another.
Someone else built it.
What do you run first?

::: solution
## Solution

```bash
eb-local audit-isa "$EBROOTNAME" --target TARGET_OF_THE_FAILING_PARTITION
```

The section on the instruction audit above shows this command with its output for an OpenBLAS tree.
It names the file, the instruction and the CPU feature.
If the tree has `easybuild/eb-local-build-mode.json`, read it: `route` and `host_cpu` say where it was built.
If there is no such file and the audit shows instructions beyond the target, the likely history is the trap from the top of this episode: the override was set and the build ran on a newer CPU.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)

::: keypoints
- `EESSI_SOFTWARE_SUBDIR_OVERRIDE` changes where a build is filed, not what the compiler targets.
- A machine can build for CPUs with fewer instructions than its own.
  No tool builds for more at a usable speed.
- `eb-local doctor --cpu-target` and `--explain --cpu-target` answer "can I, and how" before a job is spent; check their answer against the rule.
- `eb-local audit-isa` checks any installed tree for instructions its target lacks, however it was built.
- Native builds on the real node type remain the default.
  Masked builds are for when you cannot get that node type.

:::
