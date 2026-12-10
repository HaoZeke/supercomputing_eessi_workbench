---
title: "Reference"
---

## Component quick reference

| Tool | Boundary solved | Primary command | Docs |
| --- | --- | --- | --- |
| `eb-local` | Deterministic user/project overlays and signed relocatable closures over EESSI | `eb-local --project DIR recipe.eb --robot` / `eb-local closure promote\|export\|import` | <https://stackhands.github.io/eb-local/> |
| `eessi-arch-guard` | Heterogeneous Slurm CPU/GPU EESSI target reload (3.5 ms / 0.17 ms; exit 78 with `--strict`) | `eessi-arch-guard --shell --strict` (see [status-checked reload](../episodes/03-guarding-heterogeneous-jobs.md)) / `eessi-arch-guard --check-submit --partition NAME` | <https://stackhands.github.io/eessi-arch-guard/> |
| `eb-stack` | Dependency solving, wave sharding, scratch inode admission, RFC 9162 ledger proofs | `eb-stack stack shard --build-list FILE --easyconfigs DIR --inode-quota N --out-dir shards` / `eb-stack stack admit` / `eb-stack ledger prove` | <https://eb-stack.rgoswami.me/> |
| `eb-pipeline` | Declarative site runner, run results that the bundled `eb-junit` turns into JUnit, closure publication, attestations | `eb-pipeline run --site site.toml --list FILE --target T --build-type B` / `eb-pipeline closure publish` | <https://stackhands.github.io/eb-pipeline/> |
| `easybuild-workflow-template` | Content-addressed single-recipe build, smoke test and optional closure export | `pixi run snakemake --profile profiles/slurm --configfile config.local.yaml --dry-run` | <https://stackhands.github.io/easybuild-workflow-template/> |
| `eb-staged-rebuild` | Parallel staging + atomic `renameat2(RENAME_EXCHANGE)` live swap | `eb-staged-rebuild run --software DIR --modules DIR -- RECIPE.eb` | <https://stackhands.github.io/eb-staged-rebuild/> |
| `eb-keep-logs` | Capture failed `/tmp/eb-*` logs + bounded log-tree rotation | `eb-keep-logs failed STATUS NAME LOGDIR` / `eb-keep-logs rotate ROOT --compress-after DAYS` | <https://stackhands.github.io/eb-keep-logs/> |
| `rfc9162` | Append-only RFC 9162 Merkle trees, C2SP `tlog-tiles`, Ed25519 checkpoints | `rfc9162-sidecar prove` / `verify-proof` | <https://stackhands.github.io/rfc9162/> |
| `zig-common` | Shared Zig syscalls, checked atomic I/O, and subprocess primitives | Library dependency for Zig tools | <https://stackhands.github.io/zig-common/> |

## Glossary

atomic directory exchange (`renameat2`)
: A Linux syscall with `RENAME_EXCHANGE` that swaps two existing directory paths in one kernel operation without leaving an absent path window.

C2SP `tlog-tiles`
: Standard static-file layout for RFC 9162 Merkle trees (256-hash tiles and 256-entry bundles) readable without a transparency server daemon.

exit 78 (`EX_CONFIG`)
: Standard sysexits configuration failure code emitted by `eessi-arch-guard --strict` when a target architecture cannot be initialized safely.

inode budget
: Explicit upper bound on concurrent scratch filesystem inodes enforced by `eb-stack` before admitting parallel unpack/compile waves.

`PackStore`
: Single append-only file store in `rfc9162-tiles` holding all tiles, manifests, and checkpoints with constant inode usage.

overlay prefix
: A user- or project-owned EasyBuild tree layered on top of `/cvmfs/software.eessi.io` so local builds reuse shared compilers and MPI modules.

closure (`eb-local closure`)
: The self-contained local EasyBuild subgraph (software trees, Lmod Lua modulefiles, and `closure-manifest.json`) layered above immutable `/cvmfs/software.eessi.io` base references, identified by a content-addressed `closure_id` (`sha256:...`).

delta closure (`--have`)
: A closure archive generated with `closure have` + `closure export --have` that omits modules whose `tree_sha256` already exists on the destination prefix and validates `delta_required` prerequisites before import.

closure receipt
: A JSON record written under `<prefix>/.eb-local/closures/<closure_id>.json` after `closure promote` or `closure import`, enabling idempotent re-imports and post-install integrity checks with `closure verify --installed`.

`SSHSIG` (`eb-local-closure-v1`)
: OpenSSH Ed25519 detached signature format verified in pure Zig by `eb-local closure verify` and `closure import` against an `allowed_signers` file.
