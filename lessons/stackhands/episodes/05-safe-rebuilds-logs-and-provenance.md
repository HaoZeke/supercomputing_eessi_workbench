---
title: "Live rebuilds, durable logs, and cryptographic provenance"
teaching: 25
exercises: 15
---

::: questions
- Why can `eb --rebuild` crash active jobs on a shared filesystem, and how does `eb-staged-rebuild` avoid that window?
- How do `eb-keep-logs` and `rfc9162` preserve failure diagnostics and tamper-evident stack history offline?
:::

::: objectives
- Stage a rebuild into a parallel tree, swap it in atomically with `eb-staged-rebuild run` (`renameat2(RENAME_EXCHANGE)`), and undo it with `eb-staged-rebuild rollback`.
- Capture failed EasyBuild logs with `eb-keep-logs failed` and rotate pipeline log trees with `eb-keep-logs rotate`.
- Generate and offline-verify a standalone RFC 9162 inclusion proof with `rfc9162-sidecar`.
:::

## Atomic live rebuilds with `eb-staged-rebuild`

When a security patch or compiler bug requires rebuilding a deployed module (`OpenMPI`, `Python`, `GROMACS`), running `eb --rebuild` or `eb --force` directly against the production prefix removes files while compute nodes still have those binaries and `.so` libraries mapped into memory. Running jobs fail with `SIGBUS`, `FileNotFoundError`, or inconsistent ABI mixes between old and new files.

[`eb-staged-rebuild`](https://stackhands.github.io/eb-staged-rebuild/) eliminates that window:

1. **Stage:** Compile the replacement module into a sibling staging prefix on the same filesystem so all files finish writing and pass verification off the live path.
2. **Swap:** Exchange the staged directory and the live directory with one atomic Linux `renameat2(RENAME_EXCHANGE)` syscall. New processes see the complete replacement immediately; existing processes keep valid open file descriptors on the retired tree.
3. **Rollback or retire:** Because the previous directory stays intact as the retired sibling until `eb-staged-rebuild gc` prunes it after the grace period, rolling back a broken update is another single atomic exchange (`eb-staged-rebuild rollback`).

| Operation | Stock `eb --rebuild` / `--force` | `eb-staged-rebuild` |
| --- | --- | --- |
| Live prefix state during compile | Partially deleted / half-written | Untouched; compile runs in a sibling staging directory |
| Cutover mechanism | Non-atomic file overwrite | Single atomic `renameat2(RENAME_EXCHANGE)` |
| Rollback after regression | Recompile old recipe from scratch | One atomic swap back to retired sibling (`eb-staged-rebuild rollback`) |
| Provenance record | None | Optional `--ledger-config` appends every swap, retirement, and rollback to the site's `eb-stack` ledger |

``` bash
# Stage, verify, and atomically swap a rebuilt installation
eb-staged-rebuild run \
  --software /software/2025/software \
  --modules /software/2025/modules \
  --state-root /software/2025/.eb-staged-rebuild \
  --ledger-config /software/2025/.ledger/config.json \
  --verify \
  --require-exchange \
  -- GROMACS-2024.3-foss-2024a.eb --rebuild
```

## Never lose a failure trace with `eb-keep-logs`

EasyBuild writes temporary build logs into `/tmp/eb-*` by default. Inside a Slurm job, node-local `/tmp` or `$TMPDIR` vanishes seconds after a failed build exits, leaving an operator with only a truncated Slurm stdout line and no CMake/Meson/configure trace.

[`eb-keep-logs`](https://stackhands.github.io/eb-keep-logs/) inspects a failed EasyBuild invocation right after `eb` exits, copies the EasyBuild session log, failing command stdout/stderr, and Meson `testlog.txt` next to persistent storage (with `0600` permissions listed in `.licensed-logs`), and rotates pipeline log trees safely under a file lock:

``` bash
# Capture full logs out of ephemeral TMPDIR immediately after a non-zero eb exit
# eb-keep-logs expects run directories named YYYYMMDD_HHMMSS
logdir=/project/stack-logs/$(date +%Y%m%d_%H%M%S)
mkdir -p "$logdir"
rc=0
eb GROMACS-2024.3-foss-2024a.eb --tmp-logdir "$TMPDIR/eb-logs" \
  > "$logdir/GROMACS-2024.3-foss-2024a.stdout.log" 2>&1 || rc=$?
eb-keep-logs failed "$rc" GROMACS-2024.3-foss-2024a \
  "$logdir" "$TMPDIR/eb-logs"

# Compress logs older than 7 days and delete whole runs older than 30 days
eb-keep-logs rotate /project/stack-logs --compress-after 7 --delete-after 30
```

## Tamper-evident offline provenance with `rfc9162`

After a stack is built and swapped into production, audits and reproducibility reviews ask two hard questions: *what exact recipe, patch, and binary digest was live at date T*, and *did anyone edit or delete prior history afterward*?

Flat JSONL logs can be truncated silently; Git repositories multiply inodes and require full history clones; hosted transparency servers (Trillian, Rekor) require running a networked database daemon unavailable on air-gapped HPC login nodes.

[`rfc9162`](https://stackhands.github.io/rfc9162/) solves this directly on plain POSIX storage with zero external daemon. Its three Rust crates (`rfc9162`, `rfc9162-tiles`, `rfc9162-log`) and `rfc9162-sidecar` binary store an RFC 9162 Merkle tree in the C2SP `tlog-tiles` layout inside one append-only `PackStore` file, sign checkpoints as Ed25519 C2SP signed notes, and export self-contained offline inclusion proofs:

``` bash
# Initialize and sync a software-stack metadata directory into DIR/.sidecar/pack
rfc9162-sidecar init --dir /software/2025/provenance
rfc9162-sidecar sync --dir /software/2025/provenance --meta release=2026a
rfc9162-sidecar snapshot \
  --dir /software/2025/provenance \
  --key /secure/keys/site-log.pem \
  --origin hpc.example.org/stack-2026a

# Export a standalone JSON inclusion proof for one deployed module spec
rfc9162-sidecar prove \
  --dir /software/2025/provenance \
  --path modules/GROMACS-2024.3.lua > gromacs-proof.json

# Verify offline on any compute node or auditor laptop without opening the log
rfc9162-sidecar verify-proof \
  --proof gromacs-proof.json \
  --trusted "$SITE_VERIFIER_LINE" \
  --blob-file /software/2025/provenance/modules/GROMACS-2024.3.lua
```

`$SITE_VERIFIER_LINE` is the site's published trust line for its Ed25519 checkpoint key, in `name+keyid+base64` form (the same value an `eb-pipeline` site file lists under `[attest] trusted`). Distribute it out of band, never alongside the proof it verifies.

Because `prove` embeds the signed checkpoint note, exact entry bytes, hex inclusion path, and blob SHA-256 digest, `verify-proof` continues verifying offline even after later snapshots advance the log. The next episode ([Sharing and relocating builds with eb-local closure](06-sharing-and-relocating-closures.html)) combines these same `zig-common` swap primitives and `eb-stack` RFC 9162 inclusion proofs to move verified user and project builds across prefixes and clusters.

:::: challenge
## Trace an end-to-end production incident

A site operator needs to patch an OpenSSL vulnerability inside an active 2025 stack during business hours, preserve full diagnostic logs if any downstream build fails on compute nodes, and hand an auditor an offline-verifiable cryptographic proof of the replaced build afterward. Which three `stackhands` tools combine for this workflow, and in what order do they act?

::: solution
## Solution

1. `eb-staged-rebuild run` compiles the replacement into a sibling directory and cuts over atomically via `renameat2(RENAME_EXCHANGE)` so active jobs do not crash, recording the swap in the ledger.
2. `eb-keep-logs failed` runs immediately after any non-zero build exit so ephemeral `/tmp/eb-*` traces, Meson testlogs, and command stderr are copied to persistent storage before Slurm cleans `$TMPDIR`.
3. `rfc9162` (`rfc9162-sidecar snapshot` + `prove`) signs the append-only Merkle checkpoint and produces a standalone JSON proof the auditor checks offline with `verify-proof`.
:::
::::

::: keypoints
- `eb-staged-rebuild run` turns risky in-place rebuilds into staged compiles plus atomic `renameat2(RENAME_EXCHANGE)` swaps with instant `rollback`.
- `eb-keep-logs failed` captures ephemeral EasyBuild failure traces before Slurm wipes node-local scratch, and `eb-keep-logs rotate` keeps log trees bounded.
- `rfc9162` brings RFC 9162 Merkle proofs, C2SP `tlog-tiles`, and Ed25519 checkpoints to shared HPC storage with zero server daemon.
:::
