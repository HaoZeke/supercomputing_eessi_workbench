---
title: "Building for a CPU you are not on"
teaching: 30
exercises: 15
---

::: questions
- The users run on one CPU type and the only free node is another. Can you still build for them?
- Why is setting `EESSI_SOFTWARE_SUBDIR_OVERRIDE` not enough?
- When does a masked CPU, a virtual machine, or an emulator do the job, and what does each cost?
:::

::: objectives
- Say which CPU targets a given machine can build for, and why some are out of reach whatever the tool.
- Read `eb-local doctor --cpu-target` and `--explain --cpu-target` before spending a job.
- Check an installed tree for instructions its target does not have, with `eb-local audit-isa` and by hand.
- Do the same build by hand, and list what the hand version leaves unchecked.
:::

Every episode so far built on the node type that runs the software. That is the right default, and [the eb-local episode](02-user-builds-with-eb-local.md) makes it a rule: build in a job, on the partition the users run on. This episode is for the days when that is not possible. The partition is full for a week. The cluster of the new CPU type is not delivered yet. The build service runs on one machine and the stack serves five CPU types.

## Try the stock answers first

- **Wait and build natively.** Nothing below is as well tested as a build on the real CPU. If a node of the right type is free tomorrow, use it.
- **Use the target EESSI already has.** EESSI ships a tree per CPU type. A package that is in EESSI for `zen4` needs no build from you.
- **Build generic.** `x86_64/generic` runs everywhere. For a tool that spends no time in vector code, that is the whole answer and it needs no mask.
- **Use the EESSI build bot.** If the package belongs in EESSI, the bot has builders for each target.

What is left is a site or project build that has to be tuned for one CPU type and built on another.

## The trap: the override alone only changes the label

EESSI has a variable for this, and it is the first thing most people reach for:

```bash
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
module load EESSI/2026.06
```

@@OVERRIDE@@

The directory the software installs into now says one CPU. The compiler, asked for `-march=native`, still looks at the CPU it runs on and builds for that one. So does archspec, which several EasyBuild easyblocks consult, and so does every `configure` script that reads `/proc/cpuinfo`. The result is a tree labelled for the old CPU that holds instructions only the new CPU has. A job on the old CPU loads it without complaint and dies with `Illegal instruction` somewhere inside a hot loop.

The override changes where the build is filed. To change what the build is, every place that detects the CPU has to see the target.

## What a machine can and cannot present

One rule decides everything, and no tool gets around it:

> A build can be shown a CPU with fewer instructions than the machine has. It cannot be shown one with more and stay fast.

A newer machine can pretend to be an older one, because the older CPU's instructions are a subset of its own. An older machine cannot run AVX-512 code however it is asked. Only a full emulator supplies instructions the hardware lacks, at 16 to 28 times the compile time, and QEMU's emulator has no AVX-512 at all.

`eb-local` has three ways to present a target, and it calls them routes:

| Route | How the build sees the target | Reaches | Cost of a compile, from the eb-local documentation |
|---|---|---|---|
| `cpuid` | The kernel makes the `CPUID` instruction fault, and a preloaded library answers it as the target; `/proc/cpuinfo` is replaced in a mount namespace. No virtual machine. | Older targets of the same vendor, on a kernel that can fault `CPUID` (Intel since Linux 4.12, AMD since 6.17) | none measurable |
| `kvm` | A virtual machine with the target's CPU model, running on the host CPU | Older targets of the same architecture, where `/dev/kvm` and QEMU are available | 1.45 to 2.3 times native |
| `tcg` | An emulated CPU | Another architecture, such as Arm from x86-64 | 16 to 28 times native |

`--mask auto`, the default, takes the first that works.

## Ask before you build

`doctor` takes the target and says what this machine can do. On a login node with a Zen 2 CPU, asking for the newer Zen 4:

```bash
eb-local doctor --cpu-target zen4
```

```output
info host: x86_64, AMD EPYC 7F72 24-Core Processor, kernel 5.14.0-687.69.1.el9_8.x86_64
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

Read that against the rule above. The first three `info` lines are right: this is a Zen 2 machine, and its kernel is too old to fault `CPUID` on AMD. The last `ok` line is wrong. A Zen 2 CPU has no AVX-512, and a KVM guest runs on the host CPU, so no Zen 4 guest can start here. `eb-local` 3.8.0 chose the route from `/dev/kvm` alone. The build would have been refused later, by QEMU, after the job had queued and started.

This lesson found that while it was being written. The fix checks the target's instructions against the host for the `kvm` route as the `cpuid` route already did, and the last line becomes a `warn` that the target cannot be built here, with this reason:

```output
this CPU lacks avx512f, which x86_64/amd/zen4 has; a KVM guest runs on this CPU and cannot add it, so build on a machine that has it
```

It is [eb-local pull request 503](https://github.com/stackhands/eb-local/pull/503). Two things to take from it. A tool's `ok` is a claim, and the rule above is how you check it. And a refusal before the job is worth more than one inside it.

The other direction is the one that works. On a node with the newer CPU:

@@DOCTOR_GENOA@@

## See what a build would do

`--explain` takes `--cpu-target` like any other option and runs nothing:

```bash
eb-local --project /project/mygroup/eb-overlay --cpu-target zen2 \
    --explain GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb --robot="$PWD"
```

@@EXPLAIN@@

Two variables carry the target: `EESSI_SOFTWARE_SUBDIR_OVERRIDE`, the label from the trap above, and `EB_LOCAL_CPU_TARGET`, which switches on the checks that make the label true.

## What a masked build checks

Inside the mask and before EasyBuild starts, the build asks every detector which CPU it sees, and stops unless all of them name the target. From the eb-local documentation, a Zen 4 build on a Zen 5 workstation:

```output
eb-local: --cpu-target x86_64/amd/zen4, cpuid route (CPUID faulting, namespaced /proc/cpuinfo)
eb-local: preflight ok: /dev/fd exists
eb-local: preflight ok: EESSI archdetect names x86_64/amd/zen4
eb-local: preflight ok: archspec names zen4
eb-local: preflight ok: gcc -march=native is znver4
eb-local: preflight ok: CPUID vendor is AuthenticAMD
eb-local: preflight ok: CPUID faulting is active
```

Each line is one of the places the trap section named. The first looks odd and is there because it has bitten: EESSI's detection script uses `/dev/fd`, and where that is missing it fails quietly and EESSI picks the generic target.

After the build, each installed directory gets a record of how it was made:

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

It disassembles every ELF file under `DIR` and reports each instruction the target CPU does not have. Run on a library EESSI built for Zen 4, and asked whether it would run on Zen 2:

@@AUDIT@@

This is the check to keep even if you use nothing else from this episode. It needs no mask, no virtual machine and no special kernel. It answers the question a user's crash report asks, and it works on builds made by hand.

::: spoiler

### By hand

The audit by hand is `objdump` and `grep`:

```bash
objdump -d lib/libopenblas.so | grep -c '%zmm'
```

@@AUDIT_HAND@@

A count above zero means 512-bit registers, which Zen 2 and Zen 3 do not have. It is a fair first look and it misses a lot. AVX-512 also has 256-bit and 128-bit forms that never name `zmm`. Other extensions have no register of their own to grep for. And some libraries, OpenBLAS among them, carry code for several CPUs and pick at run time, so a hit there is not a bug. `audit-isa` decodes each instruction against a table of what each target has, and keeps a list of packages that dispatch at run time.

The build by hand is a virtual machine you start yourself:

```bash
qemu-system-x86_64 -accel kvm -machine q35 -display none -nodefaults \
    -cpu EPYC-Rome,enforce \
    -smp 8 -m 8192M \
    -kernel /boot/vmlinuz-$(uname -r) \
    -append 'console=ttyS0 rootfstype=virtiofs root=hostroot ro' \
    ...   # a virtiofsd and a vhost-user-fs-pci device for the root, CernVM-FS, the build and install directories
```

Then, inside the guest, before any build:

```bash
grep -m1 'model name' /proc/cpuinfo
/cvmfs/software.eessi.io/versions/2026.06/init/eessi_archdetect.sh cpupath
gcc -march=native -Q --help=target | grep -- '-march='
python3 -c 'import archspec.cpu; print(archspec.cpu.host().name)'
export EESSI_SOFTWARE_SUBDIR_OVERRIDE=x86_64/amd/zen2
```

All four have to name the target. What this leaves to you:

- `enforce` is the word that matters on the `-cpu` line. Without it QEMU drops the features it cannot provide and starts anyway, and you have a guest that is not the CPU you asked for.
- A CPU model with the wrong vendor string confuses every detector: an Intel model on an AMD host needs `vendor=GenuineIntel`, and some hosts need more flags switched off before the model starts.
- The guest needs your user id, the file systems, and the ACLs on them. A build as root in the guest writes files your group cannot read.
- Nothing records afterwards that this tree was built in a guest.

`eb-local __vm-run` is that command line with the checks in front of the build. Whether it is worth having depends on how often you do this: once a year, the commands above and a careful hour will do.

:::

## Where this does not work

Say these out loud before anybody plans around the feature:

- **No route adds instructions.** A Zen 2 node cannot build AVX-512 code for Zen 4 at a usable speed. Build on the newest CPU type you have, for the older ones.
- **Compute nodes often lack what the routes need.** The `kvm` route needs `/dev/kvm` writable by you and QEMU installed; the `cpuid` route on AMD needs Linux 6.17. The `doctor` output above is from a production cluster where neither route runs today. On such a site this is a job for a build host, not for a batch job.
- **A mask covers the CPU, nothing else.** GPUs, the interconnect and the node's memory layout are the build machine's. A masked build of a GPU code is a build on the wrong node.
- **Tests run on the build machine's real CPU.** Under a mask, a test that passes shows the code runs on the newer CPU pretending to be the older one. Run the package's tests once on the real target before users get it.
- **Static binaries see through a `cpuid` mask**, and so does anything that asks the CPU by another route than `CPUID`.

## The cost

@@COST@@

:::: challenge
## Which direction works?

Your cluster has login nodes with Zen 2 CPUs, a large partition of Zen 4 nodes, and a few Intel Ice Lake nodes. A group wants one package built for all three. Which builds can run where, and which cannot be masked at all?

::: solution
## Solution

Zen 4 has every instruction Zen 2 has, so a Zen 4 node can build the Zen 2 tree under a mask or a virtual machine, and builds its own tree natively. Nothing on a Zen 2 node can build the Zen 4 tree.

Ice Lake and Zen 4 both have AVX-512, and each lacks some of the other's extensions, so check with `eb-local doctor --cpu-target icelake` on the Zen 4 node instead of guessing. The vendor string differs, which rules out the `cpuid` route (a mask keeps the host's vendor) and leaves `kvm`. If the Ice Lake nodes are free, the native build there is simpler than either.
:::
::::

:::: challenge
## A crash report

A user reports `Illegal instruction (core dumped)` from a module on one partition; the same module works on another. You did not build it. What do you run first?

::: solution
## Solution

```bash
eb-local audit-isa "$EBROOTNAME" --target TARGET_OF_THE_FAILING_PARTITION
```

It names the file, the instruction and the CPU feature. If the tree has `easybuild/eb-local-build-mode.json`, read it: `route` and `host_cpu` say where it was built. If there is no such file and the audit shows instructions beyond the target, the likely history is the trap from the top of this episode: the override was set and the build ran on a newer CPU.
:::
::::

::: keypoints
- `EESSI_SOFTWARE_SUBDIR_OVERRIDE` changes where a build is filed, not what the compiler targets.
- A machine can build for CPUs with fewer instructions than its own. No tool builds for more at a usable speed.
- `eb-local doctor --cpu-target` and `--explain --cpu-target` answer "can I, and how" before a job is spent; check their answer against the rule.
- `eb-local audit-isa` checks any installed tree for instructions its target lacks, however it was built.
- Native builds on the real node type remain the default. Masked builds are for when that node type is not available.
:::
