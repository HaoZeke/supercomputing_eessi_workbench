---
title: "Setup"
---

You need a shell on a machine with EESSI 2026.06 mounted (Episode 12 uses EESSI 2025.06; see [Course Setup](https://supersurf.rgoswami.me/setup.html) and [Software from EESSI](https://supersurf.rgoswami.me/eessi/)).
Episode 10 needs a Linux machine and no cluster; episodes 2 to 9, 11, and 12 run jobs on a Slurm cluster.
The outputs shown in the episodes were recorded on such a cluster in December 2026.
Some were recorded with releases older than the ones in the table below; an output that prints a version shows the release it came from.
User names, job numbers and site paths are replaced by placeholders; nothing else is edited.

## Get the tools

Each tool is one static binary with a published checksum.
A site may already provide them as modules; check first:

```bash
module avail eb-local eessi-arch-guard eb-keep-logs eb-staged-rebuild eb-stack eb-pipeline
```

Snellius sets `LMOD_EXACT_MATCH=yes`, so load modules by full name: `module load 2026`, then `module load eb-local/3.15.1`. Builds still run inside a Slurm job.

To install into your own `~/.local/bin`, download a release binary and compare it with the release's `SHA256SUMS`:

```bash
v=3.15.1
base=https://github.com/stackhands/eb-local/releases/download/v$v
curl -sSfLO "$base/eb-local-$v-x86_64-linux-musl"
curl -sSfLO "$base/SHA256SUMS"
sha256sum --check --ignore-missing SHA256SUMS
mkdir -p ~/.local/bin
install -m 755 "eb-local-$v-x86_64-linux-musl" ~/.local/bin/eb-local
eb-local --version
```

```output
eb-local-3.15.1-x86_64-linux-musl: OK
eb-local 3.15.1 (x86_64-linux-musl, safe, zig 0.17.1, bbdf946)
```

The checksum shows that the download is the file in the release.
To check where a release came from, ask the GitHub CLI for its attestation:

```bash
gh attestation verify "eb-local-$v-x86_64-linux-musl" --repo stackhands/eb-local
```

A pass shows that a workflow of that repository built the file.
The attestation of this file names the `release` workflow at the tag `v3.15.1`.
The command exits with status 0 on a pass, as it did for this file, and with another status otherwise.
For another tool, name its file and its repository, `stackhands/TOOL`.

The four single-binary Zig tools (`eb-local`, `eessi-arch-guard`, `eb-keep-logs`, `eb-staged-rebuild`) publish a bare binary and `SHA256SUMS`.
The multi-command tools (`eb-stack`, `eb-pipeline`) publish an archive and `sha256.sum`:

```bash
base=https://github.com/stackhands/eb-stack/releases/download/v0.17.1
curl -sSfLO "$base/eb_stack-x86_64-unknown-linux-musl.tar.xz"
curl -sSfLO "$base/sha256.sum"
sha256sum --check --ignore-missing sha256.sum
tar -xJf eb_stack-x86_64-unknown-linux-musl.tar.xz
mkdir -p ~/.local/bin
install -m 755 eb_stack-x86_64-unknown-linux-musl/eb-stack ~/.local/bin/
```

The same steps install the other tools.
Change the name and the version in the two download lines:

| Tool | Release | File to download | Checksum file |
|---|---|---|---|
| `eb-local` | 3.17.2 | `eb-local-3.17.2-x86_64-linux-musl` | `SHA256SUMS` |
| `eessi-arch-guard` | 0.7.1 | `eessi-arch-guard-0.7.1-x86_64-linux-musl` | `SHA256SUMS` |
| `eb-keep-logs` | 0.7.1 | `eb-keep-logs-0.7.1-x86_64-linux-musl` | `SHA256SUMS` |
| `eb-staged-rebuild` | 3.6.1 | `eb-staged-rebuild-3.6.1-x86_64-linux-musl` | `SHA256SUMS` |
| `eb-stack` | 0.17.1 | `eb_stack-x86_64-unknown-linux-musl.tar.xz` | `sha256.sum` |
| `eb-pipeline` | 0.12.1 | `eb-pipeline-x86_64-unknown-linux-musl.tar.xz` | `sha256.sum` |

Each file is at `https://github.com/stackhands/TOOL/releases/download/vRELEASE/FILE`.
On an Arm machine, replace `x86_64` with `aarch64`.
`tar -tJf` on an archive lists the programs in it before you unpack.

The [easybuild-workflow-template](https://github.com/stackhands/easybuild-workflow-template) repository does this for five of the tools with one command, `pixi run tools`.
It reads the releases and their SHA-256 values from `tools.yaml`, installs into `.tools/bin` in the checkout, and stops when a download does not match.
`eb-pipeline` is not in that file.
[From scratch](../episodes/07-from-scratch-eon.md) uses the template.

```yaml
# The stackhands tools a run uses, by release asset and SHA-256. The tools
# rule installs them into .tools/bin (or WORKFLOW_TOOLS) on the machine
# that runs Snakemake, which needs the network; jobs only read them.
base: https://github.com/stackhands
tools:
  - {tool: eb-local, arch: x86_64, asset: eb-local/releases/download/v3.17.2/eb-local-3.17.2-x86_64-linux-musl, sha256: fe021bf72abedc545eb328f1b13411deb8a11c07938d28c276068226b8714abf}
  - {tool: eb-local, arch: aarch64, asset: eb-local/releases/download/v3.17.2/eb-local-3.17.2-aarch64-linux-musl, sha256: 86bb312a2a2d2f60ecdc01df41a00f209382e8a84b3f1f44c7660acb8ec19ed3}
  - {tool: eessi-arch-guard, arch: x86_64, asset: eessi-arch-guard/releases/download/v0.7.1/eessi-arch-guard-0.7.1-x86_64-linux-musl, sha256: 5164dbcc441dec8a73c801574de44969468d0dd08b7a355522360fc50965d200}
  - {tool: eessi-arch-guard, arch: aarch64, asset: eessi-arch-guard/releases/download/v0.7.1/eessi-arch-guard-0.7.1-aarch64-linux-musl, sha256: 77ede8707cec8d000b40f06ecf46bbb55236f242cf099d1569da1f437d4bff4a}
  - {tool: eb-keep-logs, arch: x86_64, asset: eb-keep-logs/releases/download/v0.7.1/eb-keep-logs-0.7.1-x86_64-linux-musl, sha256: d9def053575a8a8378862637eba3ffcfbb43632efe8e9c00129144377aa6d9c1}
  - {tool: eb-keep-logs, arch: aarch64, asset: eb-keep-logs/releases/download/v0.7.1/eb-keep-logs-0.7.1-aarch64-linux-musl, sha256: 55c62049259736e06e0712504d0fbedf9dc28877f945e114cc2170c74726224e}
  - {tool: eb-staged-rebuild, arch: x86_64, asset: eb-staged-rebuild/releases/download/v3.6.1/eb-staged-rebuild-3.6.1-x86_64-linux-musl, sha256: 31b12aa5900a1282900145500cfdf84de9ff787dd66cdac6a1d4dfc5060eebbc}
  - {tool: eb-staged-rebuild, arch: aarch64, asset: eb-staged-rebuild/releases/download/v3.6.1/eb-staged-rebuild-3.6.1-aarch64-linux-musl, sha256: 1744736185d658bdcbcb8a8c251738a076cc3654f8fbab298058eddaa7e9debf}
  - {tool: eb-stack, arch: x86_64, asset: eb-stack/releases/download/v0.17.1/eb_stack-x86_64-unknown-linux-musl.tar.xz, sha256: 4387cf12afd5329f700349c13683bd44cb4c5ceb7c84e486ec24bec29df03115}
  - {tool: eb-stack, arch: aarch64, asset: eb-stack/releases/download/v0.17.1/eb_stack-aarch64-unknown-linux-musl.tar.xz, sha256: 8cbd15d8fab698379c6142a479107c235739ac5fe98de59b094006b9caca3070}
```

Source: [`tools.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/tools.yaml) in `easybuild-workflow-template`.
The template pins its own releases of each tool; they match the current releases in the next table.

| Component | Current release | Language | Documentation |
|---|---|---|---|
| `eb-local` | 3.17.2 | Zig | <https://stackhands.github.io/eb-local/> |
| `eessi-arch-guard` | 0.7.1 | Zig | <https://stackhands.github.io/eessi-arch-guard/> |
| `eb-staged-rebuild` | 3.6.1 | Zig | <https://stackhands.github.io/eb-staged-rebuild/> |
| `eb-keep-logs` | 0.7.1 | Zig | <https://stackhands.github.io/eb-keep-logs/> |
| `zig-common` | 0.22.2 (a library, nothing to install) | Zig | <https://stackhands.github.io/zig-common/> |
| `eb-stack` | 0.17.1 | Rust | <https://eb-stack.rgoswami.me/> |
| `eb-pipeline` | 0.12.1 | Zig | <https://stackhands.github.io/eb-pipeline/> |
| `rfc9162` (`rfc9162-sidecar`) | 0.14.4 | Rust | <https://stackhands.github.io/rfc9162/> |
| `easybuild-workflow-template` | 0.2.1 | Snakemake + Pixi | <https://stackhands.github.io/easybuild-workflow-template/> |

## A different EESSI version

`eb-local` loads `EESSI/2026.06` and `EESSI-extend/2026.06-easybuild` unless told otherwise.
On Snellius, the 2026 stack is EESSI 2026.06 selected via `module load 2026` (which also applies Snellius runtime overlays such as for `OpenMPI/5.0.10-GCC-15.2.0`), and users install software with `eb-local/3.15.1` inside a Slurm job using `--constraint=scratch-node` and an existing setgid `--project` directory.
To work on an older stack, name both modules before initialising EESSI, in interactive shells and in every batch script:

```bash
export EESSI_VERSION=2025.06
export EB_LOCAL_STACK_MODULE=EESSI/2025.06 EB_LOCAL_STACK_EXTEND=EESSI-extend/2025.06-easybuild
```

`eb-local config --check` shows the two values and that they came from the environment.

To try the standalone provenance CLI immediately with Cargo (Rust >= 1.85):

``` bash
cargo install rfc9162-log --version 0.14.4 --locked
rfc9162-sidecar --help || true
```

To inspect the Snakemake workflow template without building anything on a cluster:

``` bash
git clone https://github.com/stackhands/easybuild-workflow-template.git
cd easybuild-workflow-template
pixi install --locked
cp config.yaml config.local.yaml
# Edit target and other site settings in config.local.yaml first.
pixi run build --dry-run
```

`pixi run build` is the task `build = "snakemake --configfile config.local.yaml --profile profiles/slurm"` in the template's `pixi.toml`, so this line is that `snakemake` command with `--dry-run` after it: Snakemake prints the jobs it would run and starts none.

The clone has these files at its top level (documentation, licence and CI files are left out of the listing):

```text
.
|-- README.md
|-- Snakefile
|-- config.yaml
|-- examples/
|-- maintain.smk
|-- pixi.lock
|-- pixi.toml
|-- profiles/
|-- recipes/
|-- scripts/
|-- sources/
|-- stack.smk
|-- stacks/
|-- tools.smk
`-- tools.yaml
```

`config.yaml` is the file you copy and edit.
The first four keys are the site values: set `target` to the `EESSI_SOFTWARE_SUBDIR` of the nodes you build for and `install_root` to a directory you own.
Leave `eb_local_version` as it is; it has to match the release in `tools.yaml`.
The keys from `recipe` to `expected_output` describe the bundled example package and stay as they are for a first run:

```yaml
# Copy this file to config.local.yaml and set the site-specific values.
# The EESSI CPU target to build for, such as x86_64/amd/zen2: eb-local
# builds natively on a node of that target and behind a CPU mask elsewhere.
target: ""
eb_local_version: "3.17.2"
install_root: "~/eessi-workflow-installs"
threads: 2

recipe: recipes/workflow-hello-1.0.eb
source_dir: sources
sources:
  - sources/workflow-hello-1.0.tar.gz
# For a recipe that fetches its own checksummed sources, use sources: [].
# Directories of further recipes (dependencies EESSI lacks). Each .eb and
# .patch below them is hashed into the prefix and passed to EasyBuild's robot.
robot_paths: []
# Extra EasyBuild options appended to the build command.
eb_options: []
# A file naming packages whose own code selects wider instructions at run
# time, one `PACKAGE feature[,feature...]  # reason` per line. eb-local adds
# them to the list its instruction audit allows (eb-local --audit-allow).
audit_allow: ""
module: workflow-hello/1.0
smoke_command: [workflow-hello]
expected_output: Hello from the owned prefix
```

Source: [`config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/config.yaml) in `easybuild-workflow-template`, lines 1-25.

::: spoiler

### config.yaml

```yaml
# Copy this file to config.local.yaml and set the site-specific values.
# The EESSI CPU target to build for, such as x86_64/amd/zen2: eb-local
# builds natively on a node of that target and behind a CPU mask elsewhere.
target: ""
eb_local_version: "3.17.2"
install_root: "~/eessi-workflow-installs"
threads: 2

recipe: recipes/workflow-hello-1.0.eb
source_dir: sources
sources:
  - sources/workflow-hello-1.0.tar.gz
# For a recipe that fetches its own checksummed sources, use sources: [].
# Directories of further recipes (dependencies EESSI lacks). Each .eb and
# .patch below them is hashed into the prefix and passed to EasyBuild's robot.
robot_paths: []
# Extra EasyBuild options appended to the build command.
eb_options: []
# A file naming packages whose own code selects wider instructions at run
# time, one `PACKAGE feature[,feature...]  # reason` per line. eb-local adds
# them to the list its instruction audit allows (eb-local --audit-allow).
audit_allow: ""
module: workflow-hello/1.0
smoke_command: [workflow-hello]
expected_output: Hello from the owned prefix

# Build on a machine without Slurm (eb-local --workstation).
workstation: false
# Used with `--profile profiles/submit`, where Snakemake calls sbatch itself.
# slurm:
#   partition: ""       # required by most sites
#   account: ""
#   runtime: 120        # minutes
#   cpus_per_task: 0    # defaults to `threads`
#   mem_mb: 0           # memory per job; or mem_mb_per_cpu, not both
#   mem_mb_per_cpu: 0   # sites that allocate memory per core
#   constraint: ""      # e.g. the feature that marks nodes with a local disk
#   extra: ""           # further sbatch options

# Optional settings for `snakemake export_closure` (excluded from prefix identity hash):
# closure_output: ""    # defaults to .work/<identity>/closure.tar.zst
# closure_sign_key: ""  # optional OpenSSH private key passed to `eb-local closure export --sign`

# Optional settings for `snakemake ledger`: record the exported closure in an
# append-only signed log (RFC 9162) and write an inclusion proof beside it.
# ledger:
#   log: ""         # JSON Lines log, e.g. /project/stack/ledger/2026.06.jsonl
#   key: ""         # Ed25519 PKCS#8 PEM signing key, kept outside the log's directory
#   public_key: ""  # the matching public key, given to receivers
#   actor: ""       # who publishes, e.g. a team or site name
#   stack: "2026.06" # the stack the record names; the EESSI version by default

# Optional settings for `snakemake publish`: put the verified build into a
# shared project tree with `eb-local closure publish`. The first publication
# copies it there; a later one rebuilds beside the live tree with
# eb-staged-rebuild and exchanges the directories atomically.
# publish:
#   project: ""        # EESSI_PROJECT_INSTALL of the shared tree
#   ledger_config: ""  # optional eb-staged-rebuild --ledger-config JSON
```

Source: [`config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/config.yaml) in `easybuild-workflow-template`.

:::

`profiles/slurm/config.yaml` is the Snakemake profile that `pixi run build` names:

```yaml
# Snakemake profile for shared HPC filesystems and Slurm allocations.
# Usage, inside an allocation or on a workstation:
#   pixi run build [targets...]
#   sbatch --partition=P --cpus-per-task=N --time=T --wrap "pixi run build"
rerun-incomplete: true
printshellcmds: true
keep-going: false
latency-wait: 60
# The cores this process may use: the allocation, or the machine.
cores: all
```

Source: [`profiles/slurm/config.yaml`](https://github.com/stackhands/easybuild-workflow-template/blob/main/profiles/slurm/config.yaml) in `easybuild-workflow-template`.
