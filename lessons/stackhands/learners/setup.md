---
title: "Setup"
---

You need a shell on a machine with EESSI 2026.06 mounted (see [Course Setup](https://supersurf.rgoswami.me/setup.html) and [Software from EESSI](https://supersurf.rgoswami.me/eessi/)). Episode 10 needs a Linux machine and no cluster; episodes 2 to 9 run jobs on a Slurm cluster. The outputs shown in the episodes were recorded on such a cluster in December 2026, with the tool versions in the table below. User names, job numbers and site paths are replaced by placeholders; nothing else is edited.

## Get the tools

Each tool is one static binary with a published checksum. A site may already provide them as modules; check first:

```bash
module avail eb-local eessi-arch-guard eb-keep-logs eb-staged-rebuild eb-stack
```

To install into your own `~/.local/bin`, download a release binary and compare it with the release's `SHA256SUMS`:

```bash
v=3.8.2
base=https://github.com/stackhands/eb-local/releases/download/v$v
curl -sSfLO "$base/eb-local-$v-x86_64-linux-musl"
curl -sSfLO "$base/SHA256SUMS"
sha256sum --check --ignore-missing SHA256SUMS
install -m 755 "eb-local-$v-x86_64-linux-musl" ~/.local/bin/eb-local
eb-local --version
```

```output
eb-local-3.8.2-x86_64-linux-musl: OK
eb-local 3.8.2 (x86_64-linux-musl, safe, zig 0.17.1, 1fe41c0)
```

The four Zig tools (`eb-local`, `eessi-arch-guard`, `eb-keep-logs`, `eb-staged-rebuild`) publish a bare binary and `SHA256SUMS`. The two Rust tools publish an archive and `sha256.sum`:

```bash
base=https://github.com/stackhands/eb-stack/releases/download/v0.11.1
curl -sSfLO "$base/eb_stack-x86_64-unknown-linux-musl.tar.xz"
curl -sSfLO "$base/sha256.sum"
sha256sum --check --ignore-missing sha256.sum
tar -xJf eb_stack-x86_64-unknown-linux-musl.tar.xz
install -m 755 eb_stack-x86_64-unknown-linux-musl/eb-stack ~/.local/bin/
```

The [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) repository has `scripts/batteries.sh`, which does this for all six command-line tools at pinned versions with the checksums committed in the script. [From scratch](../episodes/07-from-scratch-eon.md) uses it.

| Component | Version used here | Language | Documentation |
|---|---|---|---|
| `eb-local` | 3.8.2 | Zig | <https://stackhands.github.io/eb-local/> |
| `eessi-arch-guard` | 0.5.0 | Zig | <https://stackhands.github.io/eessi-arch-guard/> |
| `eb-staged-rebuild` | 3.1.1 | Zig | <https://stackhands.github.io/eb-staged-rebuild/> |
| `eb-keep-logs` | 0.4.1 | Zig | <https://stackhands.github.io/eb-keep-logs/> |
| `zig-common` | library | Zig | <https://stackhands.github.io/zig-common/> |
| `eb-stack` | 0.11.1 | Rust | <https://eb-stack.rgoswami.me/> |
| `eb-pipeline` | 0.7.1 | Rust | <https://stackhands.github.io/eb-pipeline/> |
| `rfc9162` (`rfc9162-sidecar`) | 0.12.0 | Rust | <https://stackhands.github.io/rfc9162/> |
| `easybuild-workflow-template` | 0.1.0 | Snakemake + Pixi | <https://stackhands.github.io/easybuild-workflow-template/> |

## A different EESSI version

`eb-local` loads `EESSI/2026.06` and `EESSI-extend/2026.06-easybuild` unless told otherwise. To work on an older stack, name both modules before initialising EESSI, in interactive shells and in every batch script:

```bash
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
```

`eb-local config --check` shows the two values and that they came from the environment.

To try the standalone provenance CLI immediately with Cargo (Rust >= 1.85):

``` bash
cargo install rfc9162-log --version 0.12.0 --locked
rfc9162-sidecar --help || true
```

To inspect the Snakemake workflow template without building anything on a cluster:

``` bash
git clone https://github.com/stackhands/easybuild-workflow-template.git
cd easybuild-workflow-template
pixi install --locked
cp config.yaml config.local.yaml
# Edit target and other site settings in config.local.yaml first.
pixi run snakemake --profile profiles/slurm --configfile config.local.yaml --dry-run
```
