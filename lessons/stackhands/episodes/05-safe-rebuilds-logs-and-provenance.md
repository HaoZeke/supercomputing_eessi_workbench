---
title: "Live rebuilds, durable logs, and cryptographic provenance"
teaching: 25
exercises: 15
---

::: questions
- A download link has disappeared. Which saved copy can you reuse, and which builds can you account for?
- Why can `eb --rebuild` crash active jobs on a shared filesystem, and how does `eb-staged-rebuild` avoid that window?
- How do `eb-keep-logs` and `rfc9162` keep failure logs, and a stack history that shows any edit, with no server?

:::

::: objectives
- Check a retained input against a recipe and distinguish a build receipt from a published log entry.
- Stage a rebuild into a parallel tree, swap it in with `eb-staged-rebuild run` (one `renameat2(RENAME_EXCHANGE)` where supported, or three journalled renames on GPFS), and undo it with `eb-staged-rebuild rollback`.
- Match a saved log to a retry when two commands share a job number.
- Capture failed EasyBuild logs with `eb-keep-logs failed` and rotate pipeline log trees with `eb-keep-logs rotate`.
- Generate and offline-verify a standalone RFC 9162 inclusion proof with `rfc9162-sidecar`.

:::

## What you need

- `eb-staged-rebuild` 3.6.3, `eb-keep-logs` 0.7.2, and `eb-stack` 0.21.0 on `PATH`, installed as [Setup](../learners/setup.md) shows.
  `eb-staged-rebuild probe` runs on any Linux machine and changes nothing.
- For the rebuild commands: a software tree on a shared file system that you may write, and EasyBuild on `PATH`.
  The commands use `/software/2026` for the tree.
- For the log section: EasyBuild 5 (`module load EESSI/2026.06`, or `module load 2026` on Snellius, then `module load EESSI-extend/2026.06-easybuild`), a Slurm job whose `TMPDIR` is on the node's own disk (`--constraint=scratch-node` on Snellius), a directory on project storage for logs (`/project/stack-logs` here), and an [easyconfig](../learners/reference.md#glossary) whose build fails.
  This episode shows one.
- For the last section: `rfc9162-sidecar` 0.12.0, from the `cargo install` line in Setup, and an Ed25519 key for the log.
- No result of an earlier episode.

The example files come from two repositories:

```bash
git clone https://github.com/stackhands/eb-keep-logs.git
git clone https://github.com/stackhands/eb-staged-rebuild.git
```

```text
docs/orgmode/tutorials/
|-- index.org
|-- keep-a-failed-build-log.org
`-- keep-a-failed-build-log/
    |-- Example-1.0.eb
    `-- example.c
```

```text
docs/examples/
|-- eb-forward-standin
|-- eb-standin
|-- forward.sh
|-- site.sh
|-- site/
|   |-- Example-1.0-GCCcore-15.2.0.eb
|   |-- GCCcore-15.2.0.lua
|   |-- example-1.0.sh
|   `-- prepare-publication
|-- steps.sh
`-- tutorial.sh
```

## Do you need this at all?

Two of the three tools here have a stock answer for part of their job, and you should know it before reading on.

- **Rebuilds.** On CernVM-FS a rebuild happens inside a transaction, and publishing the transaction is the atomic swap.
  EESSI's build scripts already remove and rebuild an install directory safely there.
  `eb-staged-rebuild` is for a stack on NFS, Lustre or GPFS, where running jobs read the directory you are about to rewrite.
- **Logs.** `eb --tmp-logdir DIR` puts EasyBuild's own log on storage you choose, and `eb --last-log` prints its path.
  If that log is all you read after a failure, you are done.
  The next section covers what it leaves out.
- **Provenance.** There is no stock equivalent short of running a transparency-log server.
  If nobody asks you what was installed from what, skip it.

## Atomic live rebuilds with `eb-staged-rebuild`

When a security patch or compiler bug requires rebuilding a deployed module (`OpenMPI`, `Python`, `GROMACS`), running `eb --rebuild` or `eb --force` directly against the production prefix removes files while compute nodes still have those binaries and `.so` libraries mapped into memory.
Running jobs fail with `SIGBUS`, `FileNotFoundError`, or inconsistent ABI mixes between old and new files.

[`eb-staged-rebuild`](https://stackhands.github.io/eb-staged-rebuild/) eliminates that window:

1. **Stage:** Compile the replacement module into a staging directory on the same filesystem (`<state-root>/generations/<run-id>`, where the state root defaults to a hidden directory beside the software tree) so all files finish writing and pass verification off the live path.
2. **Swap:** Exchange the staged directory and the live directory with one atomic Linux `renameat2(RENAME_EXCHANGE)` syscall.
   New processes see the finished replacement immediately; existing processes keep valid open file descriptors on the retired tree.
3. **Rollback or retire:** The previous directory stays as the retired sibling until `eb-staged-rebuild gc` prunes it after the grace period.
   Rolling back a broken update is one more atomic exchange (`eb-staged-rebuild rollback`).

| Operation | Stock `eb --rebuild` / `--force` | `eb-staged-rebuild` |
|---|---|---|
| Live prefix state during compile | Partially deleted / half-written | Untouched; compile runs in a staging directory under the state root |
| Cutover mechanism | Non-atomic file overwrite | One `renameat2(RENAME_EXCHANGE)` call where the file system has it; three journalled renames where it does not (`probe` says which) |
| Rollback after regression | Recompile old recipe from scratch | One atomic swap back to retired sibling (`eb-staged-rebuild rollback`) |
| Provenance record | None | Optional `--ledger-config` appends every swap, retirement, and rollback to the site's `eb-stack` ledger |

``` bash
# Stage, verify, and atomically swap a rebuilt installation
eb-staged-rebuild run \
  --software /software/2026/software \
  --modules /software/2026/modules \
  --state-root /software/2026/.eb-staged-rebuild \
  --ledger-config /software/2026/.ledger/config.json \
  --verify \
  --require-exchange \
  -- GROMACS-2026.4-foss-2026.1.eb --rebuild
```

Two names in that command are files, and `--require-exchange` must be omitted on GPFS (where `probe` below reports `RENAME_EXCHANGE: no`).
Replace `GROMACS-2026.4-foss-2026.1.eb` with the easyconfig of the module you rebuild; an installed module keeps its own under `easybuild/` in its install directory, as [the GROMACS episode](08-user-request-gromacs-plumed.md) shows.
`--ledger-config` names a JSON file that you write.
The `eb-staged-rebuild` how-to on the ledger makes the signing key and shows the file:

```bash
   openssl genpkey -algorithm ed25519 -out /opt/site/keys/ledger.pem
   chmod 400 /opt/site/keys/ledger.pem
   openssl pkey -in /opt/site/keys/ledger.pem -pubout -out /opt/site/keys/ledger.pub
```

Source: [`docs/orgmode/howto/record-in-a-ledger.org`](https://github.com/stackhands/eb-staged-rebuild/blob/main/docs/orgmode/howto/record-in-a-ledger.org) in `eb-staged-rebuild`, lines 32-34.
The three commands print nothing.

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
`eb_stack` is the full path of the `eb-stack` program.
`log` is the [ledger](../learners/reference.md#glossary) itself, which the first record creates.
`key` has to be outside the directory of `log`.
`head` is a file that `eb-stack` rewrites with the signed head after each record.
Leave `--ledger-config` out and a run records nothing and needs none of this.

`eb-staged-rebuild probe` says what the machine supports before you plan around it:

```bash
eb-staged-rebuild probe
```

```output
bwrap: usable
  version: bubblewrap 0.6.3
user.max_user_namespaces: 1030667
user-namespace sandbox: usable
RENAME_EXCHANGE: no on gpfs
  Invalid argument
EasyBuild: eb was not found on PATH. Install EasyBuild and put eb on PATH, as https://docs.easybuild.io/installation/ describes, or pass --eb with its path
filesystem: gpfs /path/of/shared/scratch
lock: local flock lock plus POSIX record lock; cross-node coherence unmeasured
```

The path on the `filesystem` line is a placeholder; the rest is as printed.
Read the fifth line before anything else in this section.
This is a production GPFS file system, and it refused the directory exchange.
The one-call atomic swap described above exists on ext4 and XFS; here it does not.
On such a file system `run` publishes with three renames instead, and for the moment between two of them the install path is missing.
A run killed in that moment leaves it missing until `eb-staged-rebuild resume` puts the names back from the journal.
With `--require-exchange`, as in the command above, the run refuses before any build starts.

So on GPFS the tool does not give you an atomic swap.
It gives you the rest: the build happens off the live path, the stage is verified before it is published, the window is three renames wide and not as wide as a build, a crash is recoverable from a journal, and the old tree is kept for rollback.
Whether that is enough is a site decision, and `probe` is how you find out which case you are in before you promise anybody anything.

After a run has published, two more commands finish the job.
Both take the state root:

```bash
# put the previous installation back under the stable path
eb-staged-rebuild rollback --state-root /software/2026/.eb-staged-rebuild --latest

# list the replaced trees and what would happen to each; remove nothing
eb-staged-rebuild gc --state-root /software/2026/.eb-staged-rebuild --dry-run
```

Run for this lesson with release 3.6.1 on the small site of the `eb-staged-rebuild` how-to guides: one module, `Example/1.0-GCCcore-15.2.0`, under `/opt/site`, after one published run with the id `example-1`.
The cleanup preview first, then the rollback, then the preview again:

```bash
eb-staged-rebuild gc --state-root /opt/site/.eb-staged-rebuild --dry-run
eb-staged-rebuild rollback --state-root /opt/site/.eb-staged-rebuild --latest
eb-staged-rebuild gc --state-root /opt/site/.eb-staged-rebuild --dry-run
eb-staged-rebuild gc --state-root /opt/site/.eb-staged-rebuild --grace-hours 0 --dry-run
```

```output
keep: /opt/site/software/Example/.1.0-GCCcore-15.2.0.example-1 (within grace (previous live tree))
eb-staged-rebuild: restored all/Example/1.0-GCCcore-15.2.0.lua
eb-staged-rebuild: run example-1 rolled back; replacement kept at its retired path
keep: /opt/site/software/Example/.1.0-GCCcore-15.2.0.example-1 (within grace (rolled-back candidate))
remove: /opt/site/software/Example/.1.0-GCCcore-15.2.0.example-1 (rolled-back candidate)
remove: /opt/site/.eb-staged-rebuild/generations/example-1 (generation of a rolled-back run)
```

The hidden directory beside the live one holds a different tree before and after the rollback: first the installation the run replaced, then the replacement that was rolled back.
`gc` keeps either while its grace period runs.
`--grace-hours 0` shows what a later `gc` removes: the rolled-back tree and the run's staging directory.
[Episode 11](11-fix-a-base-module-and-give-it-back.md) shows a `rollback` of a taken-over module.
`rollback --latest` takes the newest finished run and puts the module file back as it was.
`gc` prints one line for each replaced tree, in the form `ACTION: PATH (REASON)`, where the action is `remove`, `keep` or `manual`.
Without `--dry-run` it removes the trees whose grace period is over: 144 hours, unless the run recorded another value with `--grace-hours`.

::: spoiler

### By hand

The safe rebuild is three steps, and the first two are ordinary EasyBuild:

```bash
live=/software/2026/software/GROMACS/2026.4-foss-2026.1
stage=/software/2026/.stage/$$

# 1. Build somewhere else on the same file system.
eb GROMACS-2026.4-foss-2026.1.eb --rebuild \
    --installpath-software="$stage/software" --installpath-modules="$stage/modules"

# 2. The new tree has its staging path baked into scripts, .pc files, RPATHs
#    and the module file. Rewrite every occurrence to the live path.
chmod -R u+w "$stage"
grep -rIl "$stage" "$stage" | xargs -r sed -i "s#$stage/software/GROMACS/2026.4-foss-2026.1#$live#g"
#    (ELF run paths need patchelf, not sed, and the new string must fit.)

# 3. Swap. `mv` cannot exchange two directories; this needs renameat2(2).
#    On a file system without RENAME_EXCHANGE (GPFS here) this raises
#    "Invalid argument", and you are back to two mv calls and a gap.
python3 - "$stage/software/GROMACS/2026.4-foss-2026.1" "$live" <<'PY'
import ctypes, os, sys
libc = ctypes.CDLL(None, use_errno=True)
AT_FDCWD, RENAME_EXCHANGE = -100, 2
if libc.renameat2(AT_FDCWD, sys.argv[1].encode(), AT_FDCWD, sys.argv[2].encode(), RENAME_EXCHANGE):
    raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
PY
```

Step 1 is a GROMACS build.
Each step has a trap.
Step 1 without a separate install path is the in-place rebuild you set out to avoid.
Step 2 is where hand rebuilds go wrong: a `sed` over binaries corrupts them, and a missed file leaves a path into a directory you are about to delete.
Step 3 fails on file systems without `RENAME_EXCHANGE`, and the fallback of two `mv` calls has a moment with no directory at all.
After a crash between steps you need to know which step you were in, and the tool's journal and `resume` exist for that.
And the old tree must stay until the last job that opened it has ended, which is `gc` with a grace period.

None of this is beyond a careful administrator.
It is a procedure that has to be executed perfectly on the one day something is on fire.

The check before the swap, the rollback and the cleanup by hand, with the variables from the block above:

```bash
# --verify, between steps 2 and 3. The tool makes four checks: elf, references, modules, access.
new=$stage/software/GROMACS/2026.4-foss-2026.1
find "$new" -type f -exec sh -c 'file -b "$1" | grep -q ELF && ldd "$1" 2>/dev/null | grep "not found"' _ {} \;
grep -rIlE "$HOME/.local/easybuild/build|/tmp/eb-[a-z0-9_]{8}" "$new" --exclude-dir=easybuild
module use "$stage/modules/all" && module load GROMACS/2026.4-foss-2026.1 && [ -d "$EBROOTGROMACS" ]
#   after step 2 EBROOTGROMACS names the live path, so this shows that the module file loads and no more
ls -ld "$new" "$live"      # same owner, group and mode

# rollback: the exchange from step 3 once more, with the tree the tool kept
old=/software/2026/software/GROMACS/.2026.4-foss-2026.1.RUN_ID
#   the python3 call from step 3, given "$old" and "$live"; then copy the old module file back

# gc: once the longest job that could have opened the old tree has ended
rm -rf "$old"
```

No output of these lines is recorded here.
The first two `find` and `grep` lines should print nothing.
The tool looks for a build directory in four places and for an EasyBuild temporary directory in four more; the `grep` above covers one of each, so add the `--buildpath` and `--tmpdir` you built with.
`run --verify` leaves a stage that fails unpublished and exits 2.

The hand rollback depends on two things nobody wrote down: where the old tree went, and what the module file held before.
The tool keeps the tree at `software/NAME/.VERSION.RUN_ID`, and it keeps the module file's earlier bytes.
It also refuses a rollback when a later run has replaced the same installation, where the hand exchange would swap in the wrong tree without a message.

:::

## Never lose a failure trace with `eb-keep-logs`

EasyBuild writes temporary build logs into `/tmp/eb-*` by default.
Inside a Slurm job, node-local `/tmp` or `$TMPDIR` vanishes seconds after a failed build exits, leaving an operator with a truncated Slurm stdout line and no CMake/Meson/configure trace.

The recipe `hello-fail-1.0.eb` that this section builds is not in a repository, so its outputs cannot be recreated byte for byte.
The `eb-keep-logs` tutorial has a recipe that fails for a like reason and needs two files, both shown here.
Save them side by side:

```python
easyblock = 'Binary'

name = 'Example'
version = '1.0'

homepage = 'https://example.org'
description = "A program whose build fails, to show what eb-keep-logs keeps."

toolchain = SYSTEM

sources = ['example.c']
checksums = ['6f3d50a25fc7773d3eb35ec1da673acd588e5af0c610acfb4c81918fe4c87231']

install_cmd = "cc example.c -o %(installdir)s/example"

sanity_check_paths = {
    'files': ['example'],
    'dirs': [],
}

moduleclass = 'tools'
```

Source: [`docs/orgmode/tutorials/keep-a-failed-build-log/Example-1.0.eb`](https://github.com/stackhands/eb-keep-logs/blob/main/docs/orgmode/tutorials/keep-a-failed-build-log/Example-1.0.eb) in `eb-keep-logs`.

```c
#include <stdio.h>

int main(void)
{
    printf("%d\n", answer);
    return 0;
}
```

Source: [`docs/orgmode/tutorials/keep-a-failed-build-log/example.c`](https://github.com/stackhands/eb-keep-logs/blob/main/docs/orgmode/tutorials/keep-a-failed-build-log/example.c) in `eb-keep-logs`.

The C file prints a variable it never declares, so the compiler stops in the install step.
With these two files, write `Example-1.0` where the commands of this section have `hello-fail-1.0`.
The kept files are then named `Example-1.0.failed.ebout.log` and `Example-1.0.failed.command-out.txt`, and the second has the compiler's error in place of the `configure` message.

Start with what stock EasyBuild keeps.
A recipe whose `configure` fails, built in a job with the log directory on the node's own disk:

```bash
logdir=/project/stack-logs/$(date +%Y%m%d_%H%M%S)
mkdir -p "$logdir"
export EASYBUILD_TMPDIR=$TMPDIR/eb-tmp
rc=0
eb hello-fail-1.0.eb --tmp-logdir "$TMPDIR/eb-logs" \
  > "$logdir/hello-fail-1.0.stdout.log" 2>&1 || rc=$?
tail -5 "$logdir/hello-fail-1.0.stdout.log"
```

```output
== Results of the build can be found in the log file(s)
/scratch-node/you.1234567/eb-logs/easybuild-hello-fail-1.0-20261210.141318.XSmBR.log
== Summary:
   * [FAILED]  hello-fail/1.0
ERROR: Installation of hello-fail-1.0.eb failed: shell command 'configure ...' failed with exit code 1 in configure step for hello-fail-1.0.eb
```

The saved standard output says `configure` failed.
It does not say why.
The reason, `configure: error: libfrobnicate 2.0 or newer is required; found 1.4 in /usr/lib64`, is in the log file that line two names, and that path is on the job's disk, which is wiped when the job ends.
`grep -c libfrobnicate` on the saved file gives 0.

[`eb-keep-logs`](https://stackhands.github.io/eb-keep-logs/) runs right after `eb` returns and copies what would be lost:

```bash
eb-keep-logs failed "$rc" hello-fail-1.0 "$logdir" "$TMPDIR/eb-logs"
ls -la "$logdir"
```

```output
Failed build log: /project/stack-logs/20261210_141743/hello-fail-1.0.failed.ebout.log
Failed command output: /project/stack-logs/20261210_141743/hello-fail-1.0.failed.command-out.txt
-rw-r----- 1 you you     210 Dec 10 14:18 .licensed-logs
-rw------- 1 you you     122 Dec 10 14:18 hello-fail-1.0.failed.command-out.txt
-rw------- 1 you you 4091951 Dec 10 14:18 hello-fail-1.0.failed.ebout.log
-rw-r----- 1 you you    5644 Dec 10 14:18 hello-fail-1.0.stdout.log
```

```bash
cat "$logdir/hello-fail-1.0.failed.command-out.txt"
```

```output
checking for libfrobnicate >= 2.0... no
configure: error: libfrobnicate 2.0 or newer is required; found 1.4 in /usr/lib64
```

Two files were added.
The 4 MB one is EasyBuild's full session log.
The 122-byte one is the answer: the failing command's own output, the file to read first.
Both are mode 0600 and named in `.licensed-logs`.

`.licensed-logs` is a text file that `eb-keep-logs failed` writes in the log directory: the full path of each copy it kept, one on a line.
In this run it lists the two `.failed.` paths.

The `export EASYBUILD_TMPDIR` line above matters.
EasyBuild writes a command's output below that directory, and `eb-keep-logs` copies it from there and from nowhere else.
Without the variable the same run keeps the session log and says so:

```output
Failed build log: /project/stack-logs/20261210_141314/hello-fail-1.0.failed.ebout.log
Failed command output not kept: EASYBUILD_TMPDIR is not set.
```

`rotate` keeps the log tree bounded.
With `--dry-run` it reports and removes nothing:

```bash
eb-keep-logs rotate /project/stack-logs --compress-after 7 --delete-after 30 --dry-run
```

```output
eb-keep-logs rotate dry-run: 0 files would be compressed, 0 runs would be deleted under /project/stack-logs
```

::: spoiler

### By hand

Put EasyBuild's log on storage that outlives the job, and you have most of it with no tool:

```bash
eb hello-fail-1.0.eb --tmp-logdir /project/stack-logs/eb-tmp || {
    cp "$(eb --last-log)" /project/stack-logs/
}
```

`hello-fail-1.0.eb` is not in a repository.
`eb --last-log` prints the path of the most recent session log.
What this leaves open:

- With several builds running as one account, "most recent" is whichever finished last, not necessarily yours.
  `eb-keep-logs` takes the log directory of this build as an argument and refuses a log that belongs to another one.
- The failing command's own output files live under `EASYBUILD_TMPDIR`, not under `--tmp-logdir`, so they are still on the node's disk.
  So is Meson's `testlog.txt`, the one place a failing test's output goes.
- Build logs can hold licence keys and tokens.
  The copies above are world-readable under a default umask.
  `eb-keep-logs` removes access for others from each copy (mode 0600 in the listing above) and lists them in `.licensed-logs` so a later cleanup knows which files need care.
- A log tree grows without bound, and a `find -mtime +30 -delete` in cron will delete a run that a slow build is still writing into.

If your builds run one at a time, with `--tmp-logdir` on project storage, the first bullet does not apply and the one-line `cp` may be all you need.

:::

:::: challenge
## Which attempt failed?

A job runs the same EasyBuild dry run twice, then asks for the EasyBuild version.
A colleague sees a successful command and closes the incident.
The first table lists the verified receipts in command order.
A, B and C stand for three different run UUIDs.

| Job | Run | Command | Exit code |
|-----|-----|---------|-----------|
| 41 | A | Check the recipe | 1 |
| 41 | B | Check the recipe again | 1 |
| 41 | C | Print the version | 0 |

The log collector shows the messages in a different order.
Use the two tables to answer the questions. You need no extra software.

| Message | Run | Detail |
|---------|-----|--------|
| `EB_KEEP_FAILED` | B | One file kept |
| `bless.run.finished` | C | Record 93 |
| `EB_KEEP_FAILED` | A | One file kept |
| `bless.run.finished` | C | Record 93 again |

Which file would you read to diagnose the retry?
How many commands succeeded?
What evidence would justify saying that a new module was installed?

::: solution
## Solution

Read the file for B. Both attempts have the same job number.
The warning tells you that a file survived. Open it to find the cause.
If the warning had no run ID, the job number alone would leave two candidates.

One command succeeded. Both copies of record 93 refer to the same version query.
Neither dry run installed anything. To check an installation, find the change for
the right release and CPU target and check its inclusion under a trusted log head.

[Bind a receipt to a run with Bless](https://github.com/HaoZeke/bless/tree/v0.7.0)
when you need to make this comparison on your own system.
An operator can pass a run UUID to the child with `--export-run-uuid`.
A collector that records this field can match it to `bless.run.id` in the
[OpenTelemetry log](https://opentelemetry.io/docs/specs/otel/logs/data-model/)
from `bless verify run.bin --otlp`.
Compare the receipt digest with a trusted copy. The UUID helps locate the receipt.
Use `log.record.uid` to recognise repeated deliveries of the same completion.

:::
::::

## Tamper-evident offline provenance with `rfc9162`

After a stack is built and swapped into production, audits and reproducibility reviews ask two hard questions: *what exact recipe, patch, and binary [digest](../learners/reference.md#glossary) was live at date T*, and *did anyone edit or delete prior history afterward*?

Flat JSONL logs can be truncated without a trace; Git repositories multiply inodes and require full history clones; hosted transparency servers (Trillian, Rekor) require running a networked database daemon unavailable on air-gapped HPC login nodes.

[`rfc9162`](https://stackhands.github.io/rfc9162/) solves this directly on plain POSIX storage with zero external daemon.
Its three Rust crates (`rfc9162`, `rfc9162-tiles`, `rfc9162-log`) and `rfc9162-sidecar` binary store an RFC 9162 Merkle tree in the C2SP `tlog-tiles` layout inside one `PackStore` file that is appended to and never rewritten, sign checkpoints as Ed25519 C2SP signed notes, and export self-contained offline [inclusion proofs](../learners/reference.md#glossary):

``` bash
# Initialize and sync a software-stack metadata directory into DIR/.sidecar/pack
rfc9162-sidecar init --dir /software/2026/provenance
rfc9162-sidecar sync --dir /software/2026/provenance --meta release=2026a
rfc9162-sidecar snapshot \
  --dir /software/2026/provenance \
  --key /secure/keys/site-log.pem \
  --origin hpc.example.org/stack-2026a

# Export a standalone JSON inclusion proof for one deployed module spec
rfc9162-sidecar prove \
  --dir /software/2026/provenance \
  --path modules/GROMACS-2026.4.lua > gromacs-proof.json

# Verify offline on any compute node or auditor laptop without opening the log
rfc9162-sidecar verify-proof \
  --proof gromacs-proof.json \
  --trusted "$SITE_VERIFIER_LINE" \
  --blob-file /software/2026/provenance/modules/GROMACS-2026.4.lua
```

`$SITE_VERIFIER_LINE` is the site's published trust line for its Ed25519 checkpoint key, in `name+keyid+base64` form (the same value an `eb-pipeline` site file lists under `[attest] trusted`).
Distribute it out of band, never alongside the proof it verifies.

The commands name three more files.
`/secure/keys/site-log.pem` is the Ed25519 private key that signs checkpoints; the [`rfc9162-sidecar` reference](https://stackhands.github.io/rfc9162/reference/sidecar.html) says how to make one.
`modules/GROMACS-2026.4.lua` is any file under the directory you track.
`gromacs-proof.json` is what `prove` prints: one JSON object with the fields that the next paragraph names.
The question "Can someone check one file without the log?" under "More commands for this problem" runs `prove` on a small directory and shows the size of the file and its ten keys.

`prove` embeds the signed checkpoint note, the exact entry bytes, the hex inclusion path and the blob SHA-256 digest.
`verify-proof` still verifies offline after later snapshots advance the log.
The next episode ([Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.md)) combines these same `zig-common` swap primitives and `eb-stack` RFC 9162 inclusion proofs to move verified user and project builds across prefixes and clusters.

::: spoiler

### By hand

There is no stock equivalent of the proof.
The nearest thing with ordinary tools is a signed list of digests:

```bash
cd /software/2026/provenance
find . -type f ! -path './.sidecar/*' -print0 | sort -z | xargs -0 sha256sum > ~/stack-2026a.sha256
ssh-keygen -Y sign -f ~/.ssh/id_ed25519 -n file ~/stack-2026a.sha256

# auditor, for one module file:
ssh-keygen -Y verify -f allowed_signers -I site@hpc.example.org -n file \
    -s stack-2026a.sha256.sig < stack-2026a.sha256
grep ' ./modules/GROMACS-2026.4.lua$' stack-2026a.sha256
sha256sum modules/GROMACS-2026.4.lua       # compare with the line above by eye
```

That shows the file is in a list the site signed.
It cannot show that the list was never rewritten: a new list with one line changed and a fresh signature verifies as well as the old one did.
Entries are appended to the log and never changed, and a later checkpoint can be checked against an earlier one, so a rewritten history fails.
The hand version also sends the auditor every line of the list to check one file.
A proof from `prove` carries one entry, the hashes on its path to the root, and the signed checkpoint.

:::

## The download link has gone

Two jobs need the same input. One starts reading `input.dat` while the other is still writing it.
Both builds can fail even when the upstream file is correct.
Separate build phases order work within one run. Two runs can still overlap.

Start with the [resolved source paths](04-planning-and-pipelining-a-stack.md#what-does-a-target-resolve-to).
Give each run and target a private first directory. Keep older archives later in the search path.
A retained file needs a checksum from a recipe or another independently reviewed source.
Check the copy the build will read, even when the name on disk is the checksum.

:::: challenge
## Which copy can you reuse?

The upstream URL has stopped working. Three releases use `Example-1.eb`.
The reviewed recipe expects the three bytes `abc`, without a newline.
Two saved files have the right name and length. Predict which one passes, then run this in Python 3.
The files live in a temporary directory and the exercise needs no network or cluster account.

```python
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

with TemporaryDirectory() as work:
    for release, data in [("A", b"abc"), ("B", b"abd")]:
        saved = Path(work) / release / "input.dat"
        saved.parent.mkdir()
        saved.write_bytes(data)
        copy = saved.read_bytes()
        ok = len(copy) == 3 and sha256(copy).hexdigest() == expected
        print(release, saved.name, len(copy), "match" if ok else "stop")
```

The builder signed a successful run for release A on one CPU target.
The last published checkpoint predates that run.
Can you use the same bytes for release C? Can you say that A or C appears in the published history?

::: solution
## Solution

```output
A input.dat 3 match
B input.dat 3 stop
```

A matches. Stop the run that found B and preserve that file for inspection.
A missing file and a corrupt file require different responses.
For C, first check that the licence permits reuse and that C's recipe pins the same digest.
Then copy A into C's private run directory and verify that copy.
The builder's receipt covers only A, its target and that run.
The checkpoint cannot establish either installation. Look for a matching event and verify its inclusion under a trusted checkpoint for that release.

:::
::::

### When the next release becomes production

Keep the release identifier when the role changes.
One saved object can supply all three releases, while their installation paths and histories stay distinct.

| Release | Before promotion | After promotion | History to check |
| --- | --- | --- | --- |
| A | Previous | Retired | A |
| B | Production | Previous | B |
| C | Next | Production | C |

In versions of `eb-pipeline` that support `[sources.cache]`, a site can index a retained object by its SHA-256.
The following fragment is for release C. The operator supplies the storage path and approves each input.
Use a new run ID for every overlapping invocation.

```toml
[filesystems]
source_paths = ["/scratch/builds/{run_id}/{target}", "/archive/legacy"]

[sources.cache]
root = "/archive/verified"
tree = "C"
mode = "read-write"
publish_for = ["production"]

[[sources.cache.files]]
recipe = "Example-1.eb"
name = "e/Example/input.dat"
bytes = 3
sha256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
```

A test run can read the object. Only the configured production build type can publish it.
The writer links a complete, verified file into place. If another writer wins, the loser checks the winner's bytes.
An operator can choose `read-only` for consumers or `off` to bypass the cache.
Keep the approved digests and trusted public keys outside directories that cache writers can replace.

A site can have one build service perform both signing jobs.
Give the build step a key for receipts and the publication step a different key for checkpoints.
Restrict each key to its step. A reviewer checks the release, target, recipe, input digest and result before accepting a receipt.
The publisher signs the log head. A reader verifies the head against a pinned key and checks inclusion of the event.
To check continuity with a saved head, verify that the newer log extends it.
A valid head alone cannot tell you whether a particular source file is still available.

:::: challenge
## Trace a production incident from start to finish

A site operator needs to patch an OpenSSL vulnerability inside an active 2026 stack during business hours, preserve full diagnostic logs if any downstream build fails on compute nodes, and hand an auditor an offline-verifiable cryptographic proof of the replaced build afterward.
Which three `stackhands` tools combine for this workflow, and in what order do they act?

::: solution
## Solution

1. `eb-staged-rebuild run` compiles the replacement on the same file system and checks it before cutover. The swap takes one `renameat2(RENAME_EXCHANGE)` call where supported, or three journalled renames with a brief gap. With `--ledger-config`, check the ledger for the swap event.
2. `eb-keep-logs failed` runs immediately after any non-zero build exit so ephemeral `/tmp/eb-*` traces, Meson testlogs, and command stderr are copied to persistent storage before Slurm cleans `$TMPDIR`.
3. `rfc9162` (`rfc9162-sidecar snapshot` + `prove`) signs the Merkle checkpoint and produces a standalone JSON proof the auditor checks offline with `verify-proof`.

:::

::::

:::: challenge
## The variable that was not exported

A colleague's build script runs the same `eb hello-fail-1.0.eb --tmp-logdir "$TMPDIR/eb-logs"` and the same `eb-keep-logs failed` line as above, without the `export EASYBUILD_TMPDIR=$TMPDIR/eb-tmp` line.
The build fails in `configure`.
What does `eb-keep-logs failed` print, which file is missing from the log directory, and what does the missing file cost?

::: solution
## Solution

It prints two lines.
The first names the kept session log, `hello-fail-1.0.failed.ebout.log`.
The second is `Failed command output not kept: EASYBUILD_TMPDIR is not set.`

The file `hello-fail-1.0.failed.command-out.txt` is missing.
EasyBuild writes a command's output below `EASYBUILD_TMPDIR`, and `eb-keep-logs` copies it from there and from nowhere else.

That file was the 122-byte answer, the `configure: error: libfrobnicate 2.0 or newer is required` line.
The saved standard output says that `configure` failed and does not say why.
The fix is the one `export` line before `eb`.

:::

::::

## More commands for this problem

Seven more questions about rebuilds and logs, each answered in about a second by a command that reads files and changes nothing.
They were run with `eb-stack` 0.14.0, `eb-keep-logs` 0.5.0 and `eb-staged-rebuild` 3.3.0, and every output block is what the command printed.
The first uses the directory `~/stack-demo` that [episode 4](04-planning-and-pipelining-a-stack.md#more-commands-for-this-problem) makes.

For the others, save this script as `setup-logs-demo.sh` in your home directory and run it once with `bash setup-logs-demo.sh`:

```bash
#!/bin/bash
# setup-logs-demo.sh: a log tree of two runs, a module-usage log with an
# install tree to compare it with, and one module file with its install.
set -euo pipefail
cd ~

# ~/build-logs: what EasyBuild printed last for three builds, cut to four lines each.
log() {    # log RUN NAME/VERSION RESULT-LINE MARK
    local dir=build-logs/$1/zen4 file=${2/\//-}
    mkdir -p "$dir"
    {
        printf '%s\n' "== building and installing $2..." "== $3" "== Summary:"
        printf '   * %-9s %s\n' "[$4]" "$2"
    } > "$dir/$file.stdout.log"
}
log 20261201_091500 hello/2.12.2-GCCcore-15.2.0 \
    "FAILED: Installation ended unsuccessfully: shell command 'make ...' failed with exit code 2 in build step for hello-2.12.2-GCCcore-15.2.0.eb (took 3 mins 6 secs)" FAILED
log 20261202_101000 hello/2.12.2-GCCcore-15.2.0 \
    "COMPLETED: Installation ended successfully (took 2 mins 40 secs)" SUCCESS
log 20261202_101000 pv/1.10.3-GCCcore-15.2.0 \
    "FAILED: Installation ended unsuccessfully: shell command 'configure ...' failed with exit code 1 in configure step for pv-1.10.3-GCCcore-15.2.0.eb (took 41 secs)" FAILED

# ~/usage-demo: three installed modules, and three load records as Lmod sends them to syslog.
mkdir -p usage-demo
cd usage-demo
for m in GROMACS/2026.4-foss-2026.1 zlib/1.3.1-GCCcore-15.2.0 hello/2.12.2-GCCcore-15.2.0; do
    mkdir -p "software/$m" "modules/${m%/*}"
    touch "modules/$m.lua"
done
mods=$HOME/usage-demo/modules
cat > moduleUsage.log <<EOF
Dec  1 09:12:44 login1 ModuleUsageTracking: user=bob module=GROMACS/2026.4-foss-2026.1 path=$mods/GROMACS/2026.4-foss-2026.1.lua host=login1 time=1796116364.120000
Dec  3 14:02:10 login2 ModuleUsageTracking: user=cara module=GROMACS/2026.4-foss-2026.1 path=$mods/GROMACS/2026.4-foss-2026.1.lua host=login2 time=1796306530.500000
Dec  3 14:05:31 login2 ModuleUsageTracking: user=cara module=zlib/1.3.1-GCCcore-15.2.0 path=$mods/zlib/1.3.1-GCCcore-15.2.0.lua host=login2 time=1796306731.000000
EOF

# ~/modules-demo: a module file, and the install it names with the recipe EasyBuild leaves in it.
cd ~
root=$HOME/modules-demo/software/zlib/1.3.1-GCCcore-15.2.0
mkdir -p modules-demo/modules/all/zlib "$root/easybuild"
touch "$root/easybuild/zlib-1.3.1-GCCcore-15.2.0.eb"
cat > modules-demo/modules/all/zlib/1.3.1-GCCcore-15.2.0.lua <<EOF
help([[zlib 1.3.1, a compression library]])
whatis("Description: zlib 1.3.1")

local root = "$root"

conflict("zlib")
prepend_path("LD_LIBRARY_PATH", pathJoin(root, "lib"))
prepend_path("CPATH", pathJoin(root, "include"))
setenv("EBROOTZLIB", root)
setenv("EBVERSIONZLIB", "1.3.1")
EOF
```

The script prints nothing.
The log files hold four of the lines EasyBuild prints for a build, and a real one has some two hundred.
`eb-keep-logs` decides the outcome from the `COMPLETED` or `FAILED` line, so the four are enough.

### What must be rebuilt after a patch to one recipe?

A security fix goes into the zlib recipe, with the same file name and version.
`rebuild-set` walks the recipes of the installed modules and puts each dependent of zlib in a class.

```bash
cd ~/stack-demo
eb-stack rebuild-set --changed zlib-1.3.1-GCCcore-15.2.0.eb --easyconfigs easyconfigs --installed installed.txt --installed-label x86_64/amd/zen4 --generated-at 2026-12-01T00:00:00Z --out-dir rebuild-out
grep '^|' rebuild-out/rebuild-set.md
```

```output
changed=1 rows=4 must-rebuild=1 review=1 no-rebuild=2 missing=0 easystacks=1 skipped_easyconfigs=0 out=rebuild-out
| Changed easyconfig | Dependent | Edge kind | Class | Reason |
|---|---|---|---|---|
| `zlib-1.3.1-GCCcore-15.2.0.eb` | `CMake/4.1.2-GCCcore-15.2.0` | builddependency | review | builddependency only; it may have linked the patched package statically or embedded it |
| `zlib-1.3.1-GCCcore-15.2.0.eb` | `Graphviz/14.0.2-GCCcore-15.2.0` | runtime | no-rebuild | runtime dependency through libpng/1.6.50-GCCcore-15.2.0; links the patched package as a shared library |
| `zlib-1.3.1-GCCcore-15.2.0.eb` | `libpng/1.6.50-GCCcore-15.2.0` | runtime | no-rebuild | runtime dependency; links the patched package as a shared library |
| `zlib-1.3.1-GCCcore-15.2.0.eb` | `zlib/1.3.1-GCCcore-15.2.0` | changed | must-rebuild | patched easyconfig |
```

zlib itself must be rebuilt. libpng and Graphviz load zlib as a shared library, so they get the fix with no rebuild.
CMake needed zlib to build and may hold a copy of it, so a person has to look.
The directory `rebuild-out` also holds `rebuild-set.json` and, under `rebuilds/`, an easystack of the `must-rebuild` class.

::: spoiler

### By hand

```bash
grep -l "('zlib'" easyconfigs/*.eb
```

```output
easyconfigs/CMake-4.1.2-GCCcore-15.2.0.eb
easyconfigs/libpng-1.6.50-GCCcore-15.2.0.eb
```

That finds the recipes that name zlib.
Graphviz reaches zlib through libpng, so each hit needs a `grep` of its own, and whether a hit is a build dependency or a runtime one is for you to read in each file.
On a real stack the recipes are those of the EasyBuild release, some 20 000 files, and the installed ones are `ls` of the module tree.

:::

### How did the builds of one package go, run by run?

```bash
cd ~
eb-keep-logs history hello --root build-logs
```

```output
hello: 2 builds under build-logs: 1 succeeded, 1 failed

RUN              TARGET  OUTCOME  DURATION  NAME
20261201_091500  zen4    failed   3m06s     hello-2.12.2-GCCcore-15.2.0
20261202_101000  zen4    success  2m40s     hello-2.12.2-GCCcore-15.2.0
```

The build of 1 December failed after three minutes and the one a day later succeeded.
`hello` matches every build whose name is `hello` or starts with `hello-`.

::: spoiler

### By hand

The pattern also matches the `[FAILED]` of the summary line, so the failed build appears twice:

```bash
grep -o -H -E 'COMPLETED|FAILED|took [^)]*' build-logs/*/*/hello-*.stdout.log
```

```output
build-logs/20261201_091500/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log:FAILED
build-logs/20261201_091500/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log:took 3 mins 6 secs
build-logs/20261201_091500/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log:FAILED
build-logs/20261202_101000/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log:COMPLETED
build-logs/20261202_101000/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log:took 2 mins 40 secs
```

Compressed runs need `zgrep`, and a log tree with and without target directories needs two patterns.

:::

### Which builds failed, and in which step?

```bash
eb-keep-logs failures --root build-logs
eb-keep-logs failures --root build-logs --since 2026-12-02
```

```output
build-logs: 2 failed builds in 2 runs

RUN              TARGET  STEP       DURATION  NAME
20261201_091500  zen4    build      3m06s     hello-2.12.2-GCCcore-15.2.0
20261202_101000  zen4    configure  41s       pv-1.10.3-GCCcore-15.2.0
build-logs: 1 failed build in 1 run

RUN              TARGET  STEP       DURATION  NAME
20261202_101000  zen4    configure  41s       pv-1.10.3-GCCcore-15.2.0
```

Two builds failed in two runs, one while compiling and one in `configure`; with `--since` the list starts at that day.
`eb-keep-logs why RUN` then shows the log line behind one row.

::: spoiler

### By hand

```bash
grep -l '== FAILED' build-logs/*/*/*.stdout.log
```

```output
build-logs/20261201_091500/zen4/hello-2.12.2-GCCcore-15.2.0.stdout.log
build-logs/20261202_101000/zen4/pv-1.10.3-GCCcore-15.2.0.stdout.log
```

That names the logs.
The step is in the `FAILED` line of each, after `in`, and a date filter is a shell pattern on the directory name.

:::

### Who loaded a module?

Lmod can send a record of each `module load` to syslog; [Tracking Module Usage](https://lmod.readthedocs.io/en/latest/300_tracking_module_usage.html) in the Lmod documentation has the setup.
The setup script wrote three such records:

```bash
cd ~/usage-demo
cat moduleUsage.log
```

```output
Dec  1 09:12:44 login1 ModuleUsageTracking: user=bob module=GROMACS/2026.4-foss-2026.1 path=/home/alice/usage-demo/modules/GROMACS/2026.4-foss-2026.1.lua host=login1 time=1796116364.120000
Dec  3 14:02:10 login2 ModuleUsageTracking: user=cara module=GROMACS/2026.4-foss-2026.1 path=/home/alice/usage-demo/modules/GROMACS/2026.4-foss-2026.1.lua host=login2 time=1796306530.500000
Dec  3 14:05:31 login2 ModuleUsageTracking: user=cara module=zlib/1.3.1-GCCcore-15.2.0 path=/home/alice/usage-demo/modules/zlib/1.3.1-GCCcore-15.2.0.lua host=login2 time=1796306731.000000
```

```bash
eb-keep-logs loads --module GROMACS/2026.4-foss-2026.1 moduleUsage.log
eb-keep-logs loads --module hello/2.12.2-GCCcore-15.2.0 moduleUsage.log
```

```output
user=bob host=login1 time=1796116364.120000 path=/home/alice/usage-demo/modules/GROMACS/2026.4-foss-2026.1.lua
user=cara host=login2 time=1796306530.500000 path=/home/alice/usage-demo/modules/GROMACS/2026.4-foss-2026.1.lua
no load of hello/2.12.2-GCCcore-15.2.0
```

Two people loaded GROMACS, from two login nodes, and `time=` is the epoch Lmod wrote.
Nobody loaded `hello`.

::: spoiler

### By hand

```bash
grep -F 'module=GROMACS/2026.4-foss-2026.1 ' moduleUsage.log | awk '{ print $6, $9, $10 }'
```

```output
user=bob host=login1 time=1796116364.120000
user=cara host=login2 time=1796306530.500000
```

The field numbers hold for this syslog prefix and this order of fields.
`eb-keep-logs loads` reads the fields by name, in any order.

:::

### Which installed software has no recorded use?

`usage` compares the directories `NAME/VERSION` of a software tree with the same records.

```bash
eb-keep-logs usage --software software --modules modules moduleUsage.log
eb-keep-logs usage --software software --modules modules --unused moduleUsage.log
```

```output
active GROMACS/2026.4-foss-2026.1 hits=2 last=1796306530.500000
unused hello/2.12.2-GCCcore-15.2.0
active zlib/1.3.1-GCCcore-15.2.0 hits=1 last=1796306731.000000
hello/2.12.2-GCCcore-15.2.0
```

GROMACS has two loads and zlib one, and `hello` has none, so it is the one candidate for `eb-staged-rebuild retire` or `eb-local uninstall`.
A record counts when its `path=` is below the `--modules` directory, so loads of a module of the same name from another tree do not.

::: spoiler

### By hand

```bash
comm -23 <(cd software && ls -d */* | sort) <(grep -o 'module=[^ ]*' moduleUsage.log | cut -d= -f2 | sort -u)
```

```output
hello/2.12.2-GCCcore-15.2.0
```

This compares names alone.
It does not check which tree a load came from, and it does not read XALT records of programs that ran with no module loaded, which `usage` takes in the same files.

:::

### Which directory does a module file point at?

Before a rebuild or a removal you want the install directory a module file names, and to know that an install is there.

```bash
cd ~/modules-demo
cat modules/all/zlib/1.3.1-GCCcore-15.2.0.lua
```

```output
help([[zlib 1.3.1, a compression library]])
whatis("Description: zlib 1.3.1")

local root = "/home/alice/modules-demo/software/zlib/1.3.1-GCCcore-15.2.0"

conflict("zlib")
prepend_path("LD_LIBRARY_PATH", pathJoin(root, "lib"))
prepend_path("CPATH", pathJoin(root, "include"))
setenv("EBROOTZLIB", root)
setenv("EBVERSIONZLIB", "1.3.1")
```

```bash
eb-staged-rebuild resolve modules/all/zlib/1.3.1-GCCcore-15.2.0.lua
```

```output
{
  "complete": true,
  "kind": "file",
  "path": "modules/all/zlib/1.3.1-GCCcore-15.2.0.lua",
  "root": "/home/alice/modules-demo/software/zlib/1.3.1-GCCcore-15.2.0",
  "root_kind": "dir",
  "syntax": "lua"
}
```

`root` is the directory of the `local root` line, `root_kind` says it exists as a directory, and `complete` says it holds an `easybuild/*.eb` file, the mark of a finished EasyBuild install.
For a module file whose directory is gone, `root_kind` is `missing` and the exit status is 1.

::: spoiler

### By hand

```bash
grep -m1 'local root' modules/all/zlib/1.3.1-GCCcore-15.2.0.lua; ls software/zlib/1.3.1-GCCcore-15.2.0/easybuild
```

```output
local root = "/home/alice/modules-demo/software/zlib/1.3.1-GCCcore-15.2.0"
zlib-1.3.1-GCCcore-15.2.0.eb
```

For one Lua module file this is the same answer.
A Tcl module file writes the line as `set root`, and a script over many files wants the JSON.

:::

### Is anything below this directory still in use?

`used` is the question before a removal: which paths below a prefix appear in the records at all.

```bash
cd ~/usage-demo
eb-keep-logs used --prefix "$HOME/usage-demo/modules/zlib" moduleUsage.log
```

```output
path=/home/alice/usage-demo/modules/zlib/1.3.1-GCCcore-15.2.0.lua kind=module-load last=1796306731.000000 count=1
```

One module file below the prefix was loaded once, and `last=` is the time of that load.
With `--require-none` the same hit makes the exit status 2, which is how `eb-local uninstall --usage-log` decides to remove nothing.

::: spoiler

### By hand

In `~/usage-demo`:

```bash
grep -c "path=$HOME/usage-demo/modules/zlib/" moduleUsage.log
```

```output
1
```

That counts Lmod records.
`used` reads XALT run and link records in the same files, for programs and libraries below the prefix.

:::

### Keep a signed record of a module tree, and check it

The `rfc9162` section above shows five `rfc9162-sidecar` commands without output.
Here the same commands, and `verify`, run against a directory of two module files.
They were run with `rfc9162-sidecar` 0.12.0, installed with `cargo install rfc9162-log --version 0.12.0 --locked`, and every output block is what the command printed.
The sidecar is a command that opens one file, `DIR/.sidecar/pack`, and exits; no server runs and no port is open.

Save this script as `setup-provenance-demo.sh` in your home directory and run it once with `bash setup-provenance-demo.sh`:

```bash
#!/bin/bash
# setup-provenance-demo.sh: a directory of two module files to track, an
# Ed25519 key to sign checkpoints with, and the verifier line of that key.
set -euo pipefail
cd ~
mkdir -p provenance-demo/modules
printf 'local root = "/software/2026/GROMACS/2026.4"\n' > provenance-demo/modules/GROMACS-2026.4.lua
printf 'local root = "/software/2026/zlib/1.3.1"\n' > provenance-demo/modules/zlib-1.3.1.lua

# The private key, in the PKCS#8 PEM form that snapshot --key reads.
name=hpc.example.org/stack-2026a
openssl genpkey -algorithm ed25519 -out site-log.pem
chmod 600 site-log.pem

# The verifier line, NAME+KEYID+BASE64 as C2SP signed-note defines it: the
# key id is the first four bytes of SHA-256 over the name, a newline, the
# type byte 01 and the 32-byte public key; the last part is the type byte and
# the public key in base64.
openssl pkey -in site-log.pem -pubout -outform DER | tail -c 32 > site-log.pub.raw
id=$({ printf '%s\n\001' "$name"; cat site-log.pub.raw; } | sha256sum | cut -c1-8)
printf '%s+%s+%s\n' "$name" "$id" "$({ printf '\001'; cat site-log.pub.raw; } | base64 -w0)" > site-log.keyline
```

The script prints nothing.
It leaves the directory to track, the private key `site-log.pem` and the verifier line of that key:

```bash
cd ~
find provenance-demo -type f | sort
cat site-log.keyline
```

```output
provenance-demo/modules/GROMACS-2026.4.lua
provenance-demo/modules/zlib-1.3.1.lua
hpc.example.org/stack-2026a+9a7c6842+AXxxrMah8BHu4knDVZ2Pu27p0806S2BccqW5uU2TinVi
```

The verifier line is public: it is what an auditor needs, and it says nothing about the private key.
Your key differs, so the key id and the base64 part differ, and so does every root hash from here on.

### What is on record, and who signed it?

`init` creates the log beside the directory, `sync` appends one entry for each file that was added, changed or deleted, and `snapshot` signs a checkpoint over everything so far.

```bash
rfc9162-sidecar init --dir provenance-demo
```

```output
sidecar at provenance-demo/.sidecar size 0
```

```bash
rfc9162-sidecar sync --dir provenance-demo --meta release=2026a
```

```output
added modules/GROMACS-2026.4.lua
added modules/zlib-1.3.1.lua
synced: 2 added, 0 changed, 0 deleted, 0 unchanged; entries 0..2; size 2
```

```bash
rfc9162-sidecar snapshot --dir provenance-demo --key site-log.pem --origin hpc.example.org/stack-2026a
```

```output
snapshot hpc.example.org/stack-2026a size 3 root 5a0cea3a2fd93f34caa3853acc4a24bc7e3ba46206d685548fc57f4d36c5ea3a
```

Two entries for two files, and a checkpoint of size 3: the third entry is the index record that `snapshot` appends when it seals the two before it.
The `root` is the one hash that commits to all three.

Now change the tree as a rebuild would: one module file edited, one removed, one added.

```bash
printf 'local root = "/software/2026/GROMACS/2026.4-patched"\n' > provenance-demo/modules/GROMACS-2026.4.lua
rm provenance-demo/modules/zlib-1.3.1.lua
printf 'local root = "/software/2026/hello/2.12.2"\n' > provenance-demo/modules/hello-2.12.2.lua
rfc9162-sidecar sync --dir provenance-demo --meta release=2026b
```

```output
added modules/hello-2.12.2.lua
changed modules/GROMACS-2026.4.lua
deleted modules/zlib-1.3.1.lua
synced: 1 added, 1 changed, 1 deleted, 0 unchanged; entries 3..6; size 6
```

```bash
rfc9162-sidecar snapshot --dir provenance-demo --key site-log.pem --origin hpc.example.org/stack-2026a
```

```output
snapshot hpc.example.org/stack-2026a size 7 root fc5a80ee9ae4d5878238c6727bd3805732405dd6c74c5b3476a1e9d872fab8d1
```

The log grew from 3 to 7 and nothing in it was rewritten: the edit is a new entry at index 3, and the removal is an entry too.

::: spoiler

### By hand

```bash
sha256sum provenance-demo/modules/*.lua
```

```output
e30db252630ba2f515b4341a3de7d4b065a85c16defa1ed9df4f9f405cdfa90d  provenance-demo/modules/GROMACS-2026.4.lua
873df58390663a659f85a94d0f1f75f1503a3eaf4ca247e40573ebbe338e8bfe  provenance-demo/modules/hello-2.12.2.lua
```

That is the state of the tree at one moment.
Keeping the list in a file records what was there, but anyone who can write the file can change a line of it, and nothing in the file shows that.

:::

### Is the checkpoint signed by a key I trust, and is this file in it?

`verify` opens the log, checks the signature of the stored checkpoint against the verifier lines you pass, and with `--path` checks that the latest entry for that path is under the signed root.

```bash
rfc9162-sidecar verify --dir provenance-demo --trusted "$(cat site-log.keyline)" --path modules/GROMACS-2026.4.lua
```

```output
verified checkpoint hpc.example.org/stack-2026a size 7 root fc5a80ee9ae4d5878238c6727bd3805732405dd6c74c5b3476a1e9d872fab8d1 by 1 trusted key(s)
verified inclusion modules/GROMACS-2026.4.lua index 3 op put steps 3
```

The checkpoint of size 7 carries a signature of the trusted key, and the entry at index 3, the edited file, is connected to its root by three hashes.
A checkpoint signed by another key, or a log changed after signing, makes the exit status 1.

::: spoiler

### By hand

The signature is Ed25519 over the checkpoint text, and the inclusion check is three SHA-256 steps from the entry to the root, in the order RFC 9162 gives.
Both can be done with `openssl` and `sha256sum`, but the entry bytes and the three sibling hashes are inside the pack file, which nothing but the library reads.

:::

### Can someone check one file without the log?

`prove` writes one JSON object for one path, and `verify-proof` checks that object anywhere: it needs the JSON file, the verifier line, and with `--blob-file` the file itself.

```bash
rfc9162-sidecar prove --dir provenance-demo --path modules/GROMACS-2026.4.lua > gromacs-proof.json
wc -c gromacs-proof.json
jq -c "keys" gromacs-proof.json
```

```output
955 gromacs-proof.json
["blob","checkpoint","entry","inclusion","index","op","origin","path","root","size"]
```

```bash
rfc9162-sidecar verify-proof --proof gromacs-proof.json --trusted "$(cat site-log.keyline)" --blob-file provenance-demo/modules/GROMACS-2026.4.lua
```

```output
verified proof modules/GROMACS-2026.4.lua index 3 size 7 root fc5a80ee9ae4d5878238c6727bd3805732405dd6c74c5b3476a1e9d872fab8d1 by 1 trusted key(s)
```

Under a kilobyte holds the signed checkpoint, the entry and its inclusion path, and the last command did not open `provenance-demo/.sidecar`.
`--blob-file` adds the check that the file on disk has the SHA-256 the entry recorded, so an edit after the snapshot makes the exit status 1.

::: spoiler

### By hand

```bash
jq -r .blob gromacs-proof.json
sha256sum provenance-demo/modules/GROMACS-2026.4.lua
```

```output
e30db252630ba2f515b4341a3de7d4b065a85c16defa1ed9df4f9f405cdfa90d
e30db252630ba2f515b4341a3de7d4b065a85c16defa1ed9df4f9f405cdfa90d  provenance-demo/modules/GROMACS-2026.4.lua
```

Equal hashes show the file is the one that the JSON object names.
They do not show that the entry is under a signed root; that is the part `verify-proof` adds.

:::

When you are done, remove the private key of this exercise with `rm ~/site-log.pem`.

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-staged-rebuild` command reference](https://stackhands.github.io/eb-staged-rebuild/reference/cli.html)
- [`eb-staged-rebuild`: the checks before publication](https://stackhands.github.io/eb-staged-rebuild/reference/verify.html)
- [`eb-keep-logs` command reference](https://stackhands.github.io/eb-keep-logs/reference/cli.html)
- [`rfc9162-sidecar` reference](https://stackhands.github.io/rfc9162/reference/sidecar.html)

::: keypoints
- Keep downloads private to each run. Share verified inputs by digest and check published events against the history for their release.
- `eb-staged-rebuild run` turns an in-place rebuild into a staged build, a verified stage and a short swap with `rollback`.
  Run `probe` first: the swap is one atomic call on ext4 and XFS, and three renames on the GPFS measured here.
- On CernVM-FS you need none of this; with `--tmp-logdir` on project storage and one build at a time you may not need `eb-keep-logs` either.
- `eb-keep-logs failed` captures ephemeral EasyBuild failure traces before Slurm wipes node-local scratch, and `eb-keep-logs rotate` keeps log trees bounded.
- `rfc9162` writes RFC 9162 Merkle proofs, C2SP `tlog-tiles` and Ed25519 checkpoints to shared storage.
  It needs no server.

:::
