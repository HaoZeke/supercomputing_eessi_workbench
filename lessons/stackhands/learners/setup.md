---
title: "Setup"
---

This lesson assumes you already have a working EESSI 2025.06 shell on a cluster or in the EESSI client container (see [Course Setup](https://supersurf.rgoswami.me/setup.html) and [Software from EESSI](https://supersurf.rgoswami.me/eessi/)).

## Pin EESSI 2025.06 for `eb-local`

Current `eb-local` releases load `EESSI/2026.06` and `EESSI-extend/2026.06-easybuild` unless told otherwise. This course uses 2025.06, so export the version and both module names before initialising EESSI, in interactive shells and in every batch script:

``` bash
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
source /cvmfs/software.eessi.io/versions/${EESSI_VERSION}/init/lmod/bash
```

## Install the `stackhands` tools you need

Each component is distributed independently so you can install only the tools matching your role:

| Component | Language | Documentation & installation |
| --- | --- | --- |
| `eb-local` | Zig | <https://stackhands.github.io/eb-local/> |
| `eessi-arch-guard` | Zig | <https://stackhands.github.io/eessi-arch-guard/> |
| `eb-staged-rebuild` | Zig | <https://stackhands.github.io/eb-staged-rebuild/> |
| `eb-keep-logs` | Zig | <https://stackhands.github.io/eb-keep-logs/> |
| `zig-common` | Zig library | <https://stackhands.github.io/zig-common/> |
| `eb-stack` | Rust | <https://eb-stack.rgoswami.me/> |
| `eb-pipeline` | Rust | <https://stackhands.github.io/eb-pipeline/> |
| `rfc9162` (`rfc9162-sidecar`) | Rust | <https://stackhands.github.io/rfc9162/> |
| `easybuild-workflow-template` | Snakemake + Pixi | <https://stackhands.github.io/easybuild-workflow-template/> |

To try the standalone provenance CLI immediately with Cargo (Rust >= 1.85), using the course version pin:

``` bash
cargo install rfc9162-log --version 0.11.0 --locked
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
