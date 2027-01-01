---
title: "Reference"
---

## Component quick reference

| Tool | Boundary solved | Primary command | Docs |
|---|---|---|---|
| `eb-local` | Deterministic user/project overlays and signed relocatable closures over EESSI | `eb-local --project DIR recipe.eb --robot` / `eb-local closure promote\|export\|import` | <https://stackhands.github.io/eb-local/> |
| `eessi-arch-guard` | Heterogeneous Slurm CPU/GPU EESSI target reload (about 2.1 ms per task for `--shell`; 3.5 ms cold / 0.17 ms warm for the binary alone; exit 78 with `--strict`) | `eessi-arch-guard --shell --strict` (see [status-checked reload](../episodes/03-guarding-heterogeneous-jobs.md)) / `eessi-arch-guard --check-submit --target T` | <https://stackhands.github.io/eessi-arch-guard/> |
| `eb-stack` | Dependency solving, wave sharding, scratch inode admission, RFC 9162 ledger proofs | `eb-stack stack shard --build-list FILE --easyconfigs DIR --inode-quota N --out-dir shards` / `eb-stack stack admit` / `eb-stack ledger prove` | <https://eb-stack.rgoswami.me/> |
| `eb-pipeline` | Declarative site runner, run results that the bundled `eb-junit` turns into JUnit, closure publication, attestations | `eb-pipeline run --site site.toml --list FILE --target T --build-type B` / `eb-pipeline closure publish` | <https://stackhands.github.io/eb-pipeline/> |
| `easybuild-workflow-template` | Content-addressed single-recipe build, smoke test and optional closure export | `pixi run build --dry-run` (`snakemake --configfile config.local.yaml --profile profiles/slurm --dry-run`) | <https://stackhands.github.io/easybuild-workflow-template/> |
| `eb-staged-rebuild` | Parallel staging + atomic `renameat2(RENAME_EXCHANGE)` live swap | `eb-staged-rebuild run --software DIR --modules DIR -- RECIPE.eb` | <https://stackhands.github.io/eb-staged-rebuild/> |
| `eb-keep-logs` | Capture failed `/tmp/eb-*` logs + bounded log-tree rotation | `eb-keep-logs failed STATUS NAME LOGDIR` / `eb-keep-logs rotate ROOT --compress-after DAYS` | <https://stackhands.github.io/eb-keep-logs/> |
| `rfc9162` | RFC 9162 Merkle trees that are appended to and never rewritten, C2SP `tlog-tiles`, Ed25519 checkpoints | `rfc9162-sidecar prove` / `verify-proof` | <https://stackhands.github.io/rfc9162/> |
| `zig-common` | Shared Zig syscalls, checked atomic I/O, and subprocess primitives | Library dependency for Zig tools | <https://stackhands.github.io/zig-common/> |

## Every command, and the episode it belongs to

Each tool does more than one lesson can run.
This table lists every command of every tool, read from the tools' source, with the episode that runs it.
Where the lesson names a command without running it, the episode listed is the one whose problem it extends, and the tool's own reference has the details.
"Runs" means the episode gives the full command as a step to type, most often with its output.
A command an episode names in passing counts as "extends".

### `eb-local` ([reference](https://stackhands.github.io/eb-local/))

| Command | What it does | Episode |
|---|---|---|
| `eb-local RECIPE.eb` | Build and install with EasyBuild on top of EESSI, in a Slurm job or in local storage on a machine without Slurm | runs: [2](../episodes/02-user-builds-with-eb-local.md), [7](../episodes/07-from-scratch-eon.md), [8](../episodes/08-user-request-gromacs-plumed.md), [12](../episodes/12-user-request-lammps.md) |
| `eb-local --explain RECIPE.eb` | Print the build as shell lines and run nothing | runs: [2](../episodes/02-user-builds-with-eb-local.md), [8](../episodes/08-user-request-gromacs-plumed.md), [12](../episodes/12-user-request-lammps.md), [9](../episodes/09-building-for-another-cpu.md) |
| `eb-local --cpu-target T --mask R RECIPE.eb` | Build for another CPU by a CPUID mask, a KVM guest or emulation, then audit the result | runs: [9](../episodes/09-building-for-another-cpu.md) |
| `eb-local audit-isa DIR --target T` | Report instructions in an installed tree that the target CPU lacks | runs: [9](../episodes/09-building-for-another-cpu.md) |
| `eb-local --variant perf|debug RECIPE.eb` | Build the same easyconfig with frame pointers and symbols, or unoptimised, as a `-perf` or `-debug` module | extends [2](../episodes/02-user-builds-with-eb-local.md) |
| `--project DIR`, `--profile NAME`, `--config FILE`, `--workstation` | Choose the install tree, a named profile, a site file, or local storage | runs (`--project`, `--workstation`): [2](../episodes/02-user-builds-with-eb-local.md), [6](../episodes/06-sharing-and-relocating-closures.md), [8](../episodes/08-user-request-gromacs-plumed.md), [11](../episodes/11-fix-a-base-module-and-give-it-back.md), [12](../episodes/12-user-request-lammps.md) |
| `eb-local eb [eb options]` | Load EESSI-extend and run `eb` itself, with the configured prefix and no Slurm job | extends [2](../episodes/02-user-builds-with-eb-local.md) |
| `eb-local env` | Print the shell lines that load EESSI and your modules, for a job script | runs: [8](../episodes/08-user-request-gromacs-plumed.md), [10](../episodes/10-on-your-own-machine.md), [11](../episodes/11-fix-a-base-module-and-give-it-back.md), [12](../episodes/12-user-request-lammps.md) |
| `eb-local dev [MODULE...]` | Print environment lines plus a build environment for compiling by hand against the stack | runs: [10](../episodes/10-on-your-own-machine.md); extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-local leave` | Print the lines that undo `dev --replace` | extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-local rpath-wrappers` | Write compiler wrappers that add run paths, and print the `PATH` lines | extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-local check` | Audit a binary or module for its loader, run paths and libraries | runs: [8](../episodes/08-user-request-gromacs-plumed.md), [12](../episodes/12-user-request-lammps.md), [10](../episodes/10-on-your-own-machine.md) |
| `eb-local doctor [--cpu-target T]` | Report what would stop a build here | runs: [2](../episodes/02-user-builds-with-eb-local.md), [9](../episodes/09-building-for-another-cpu.md) |
| `eb-local config --check / --env / --get KEY` | Print each setting and where it came from | runs: [2](../episodes/02-user-builds-with-eb-local.md) |
| `eb-local profiles` | List the profiles defined in the site file and your user config | runs: [2](../episodes/02-user-builds-with-eb-local.md) |
| `eb-local list [--missing]` | Show your modules per CPU target, and which targets lack one | runs (`list`): [2](../episodes/02-user-builds-with-eb-local.md), [8](../episodes/08-user-request-gromacs-plumed.md), [12](../episodes/12-user-request-lammps.md) |
| `eb-local providers` | Print every provider of a module across the layers on `MODULEPATH`, with the active one and each forwarder marked | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local consumers` | Print the installed trees that bind to a module, grouped by what a change of provider means for them; a forwarded name ends with a coverage line | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local adopt / takeover / giveback` | Make a base module a forwarder, build a fix into a hidden generation and swap the link, and point the link at the base tree again, each through `eb-staged-rebuild` | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local rebind` | Rewrite the trees of your prefix that recorded the base directory of a forwarded module, so that they name the forwarder | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local forward-map` | Print or write the loader hook and its table, which send a load from the base directory of a forwarded module to the forwarder | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local forward-exec` | Run a command in a user and mount namespace where the target of each forwarder is bound over the base directory | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-local submit` | One batch job per configured node type (deprecated; the lesson writes the job script instead) | extends [2](../episodes/02-user-builds-with-eb-local.md) |
| `eb-local clean` | Remove old logs, sources and workspaces | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-local uninstall / restore` | Move an install to a trash directory and back | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-local lmod-cache` | Write or refresh the Lmod spider cache of an install tree | extends [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-local modulerc` | Write a `.modulerc.lua` with defaults, aliases and hidden modules | extends [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-local overlay materialize|bump|plan` | Apply a recipe overlay; `bump` and `plan` call `eb-stack` | extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-local site list|show|install|check` | Print or install a site file from a template | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-local mirror plan|sync|missing|exec` | Copy the part of EESSI a build needs, and run with that copy where CernVM-FS is absent | extends [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-local closure plan|have|export|verify|import|promote|list|exec` | Pack modules and their software into a signed archive and bring it up elsewhere | runs: [2](../episodes/02-user-builds-with-eb-local.md), [6](../episodes/06-sharing-and-relocating-closures.md), [7](../episodes/07-from-scratch-eon.md), [12](../episodes/12-user-request-lammps.md) |
| `eb-local closure sign / view` | Sign an existing archive; `view` is another name for `exec` and runs a command from an archive | extends [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-local closure publish` | Promote a module into a project tree, or rebuild it there beside the live tree with `eb-staged-rebuild`; the workflow template's `publish` rule runs it | runs: [7](../episodes/07-from-scratch-eon.md) |

### `eessi-arch-guard` ([reference](https://stackhands.github.io/eessi-arch-guard/))

| Command | What it does | Episode |
|---|---|---|
| `eessi-arch-guard`, as the Slurm `TaskProlog` | Compare the loaded EESSI target with the node's and print the lines that fix it | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `eessi-arch-guard --shell --strict` | The same as `export` and `unset` lines for a batch script; `--strict` exits 78 on a failed decision | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md), [7](../episodes/07-from-scratch-eon.md) |
| `eessi-arch-guard --dry-run --json` | Show the decision without changing anything | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `eessi-arch-guard --check-submit --target T` | Before `sbatch`: check the loaded modules against the target the job will get | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `--chain PATH`, `--timeout SEC`, `--syslog TARGET` | Run an existing prolog first; bound the decision; send decisions to syslog | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `eessi-arch-guard --check-mount` | Check the CernVM-FS mount and the order of `MODULEPATH` | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `eessi-arch-guard --check-revision --stat FILE` | Read the CernVM-FS client revision and compare it with a minimum | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |

### `eb-stack` ([reference](https://eb-stack.rgoswami.me/))

<!-- vale proselint.Uncomparables = NO -->

<!-- vale rgoswami.ReviewRegister = NO -->

| Command | What it does | Episode |
|---|---|---|
| `eb-stack package plan / bump` | Solve a package from an upstream recipe into easyconfigs; retarget an easyconfig to a toolchain or version | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack package inspect / latest` | Parse an upstream recipe into a manifest; report the newest upstream release | extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack recipe check` | Validate metadata, checksums, easyblock and dependencies of an easyconfig | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack recipe lint / format` | Style and review findings; wrap long lines | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack recipe easyblock / templates / hierarchy` | Print the easyblock, template constants or toolchain hierarchy a recipe resolves to | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack stack order` | Order the builds for a set of roots, less what is installed | runs: [7](../episodes/07-from-scratch-eon.md); extends [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-stack stack shard` | Split a build list into shards under an inode cap | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack schedule / next / fill` | Compare a shard plan with a pulled one; hand a worker its next task; hand a node the tasks that fit its free cores, each with a core count | runs (`schedule`, `fill`): [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack admit` | Admit or refuse one job under the scratch inode quota (exit 78 on refusal) | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack solve / sbom / easystack` | Solve a stack into a lock; write CycloneDX or an easystack from it | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack gap / buildenv / provided / shadow` | What a site layer lacks, duplicates or shadows relative to its base | runs (`gap`, `buildenv`, `provided`, `shadow`): [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack capacity / footprints / oom` | Read scheduler capacity; record inode footprints; plan around memory limits | runs (`footprints`, `oom`): [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack stack batch / sections / from-commit / generation / arch / files / cuda-cc / known-failures / bot-classify` | Checks and plans for pull requests to a software layer | runs (`batch`, `sections`, `from-commit`, `generation`, `arch`, `files`, `cuda-cc`, `known-failures`, `bot-classify`): [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack ledger prove` | Export a standalone inclusion proof for one record | extends [4](../episodes/04-planning-and-pipelining-a-stack.md), [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-stack ledger append / head / find / show / verify / tiles` | Write to and read the signed ledger | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-stack ledger show --provider`, `ledger verify --links` | What provided a module at a time, from the `forward` records; check that every link names an earlier record of the same module and target | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-stack ledger backfill / anchor / verify-anchors / project / ingest-bot / move` | Ledger maintenance and imports | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-stack ledger ingest-closure` | Record a closure archive in the ledger from the receipt that `eb-local closure export --json` prints, and write its inclusion proof | extends [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-stack target list / doctor` | Resolve build targets from layered files and probe one | extends [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack campaign run / status / finding claim / finding resolve` | Run a persisted build campaign and track its findings | extends [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-stack rebuild-set / component-reach / easyblock-reach / pr-overlap` | What must rebuild after a change, and what a component or advisory reaches; `--bindings` joins in what installed files bind to | runs (`rebuild-set`): [5](../episodes/05-safe-rebuilds-logs-and-provenance.md); extends [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-stack stack inventory` and `eb-stack where` | Write a signed inventory of one module tree; ask from any login node which node types have a module | runs: [3](../episodes/03-guarding-heterogeneous-jobs.md) |
| `eb-stack repro summary` | Scoreboard over reproduction cases | extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-stack mcp` | Serve the same operations to an agent over the Model Context Protocol | extends [4](../episodes/04-planning-and-pipelining-a-stack.md) |

<!-- vale proselint.Uncomparables = YES -->

<!-- vale rgoswami.ReviewRegister = YES -->

### `eb-pipeline` ([reference](https://stackhands.github.io/eb-pipeline/))

| Command | What it does | Episode |
|---|---|---|
| `eb-pipeline check / plan / run / verify` | Validate the site file, compute the phases, execute them, and check the recorded inputs against the ledger | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-pipeline closure publish / verify` | Export, sign and record a closure; check one | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md); extends [6](../episodes/06-sharing-and-relocating-closures.md) |
| `eb-junit` | Companion program: JUnit XML from result files | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-pipeline init / schema / explain / targets` | Start a site file from a template and inspect how it resolves | runs (`init`, `explain`, `targets`): [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-pipeline status / metrics` | The last runs from `summary.json`; Prometheus text from a result | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-pipeline watch` | Rebuild installs that a new EESSI version affects | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-pipeline audit` | Rebuild lists from findings or from an advisory | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |

### `eb-staged-rebuild` ([reference](https://stackhands.github.io/eb-staged-rebuild/))

| Command | What it does | Episode |
|---|---|---|
| `eb-staged-rebuild probe` | Report the sandbox, directory exchange and EasyBuild support of this machine and file system | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild run` | Build into a new generation and swap it in for the live directory | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild rollback` | Swap the previous generation back, or undo a forward | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md), [7](../episodes/07-from-scratch-eon.md), [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-staged-rebuild gc` | Remove the replaced trees whose grace period is over | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild resume` | Continue a run after a failed build or a crash | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild status / list / verify` | Print run journals; list installs and generations; check a built stage | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild retire` | Move a module file out of the tree, with a reason and a ledger record | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-staged-rebuild forward` | Make an install path a link to the base stack's tree, give it back, or retarget it; `--check`, `--list`, `--users` and `--print-rpath-filter` read the records | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-staged-rebuild abi` | Compare the exported interface of two provider trees, or of two library files, before a switch | runs: [11](../episodes/11-fix-a-base-module-and-give-it-back.md) |
| `eb-staged-rebuild resolve` | Name the install root a module file points at | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |

### `eb-keep-logs` ([reference](https://stackhands.github.io/eb-keep-logs/))

| Command | What it does | Episode |
|---|---|---|
| `eb-keep-logs failed` | After a failed `eb`: keep the session log and the failing command's output | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md); extends [7](../episodes/07-from-scratch-eon.md) |
| `eb-keep-logs run` | Run a command with its output on the terminal and in the log directory, and keep its logs as `failed` does when it fails | runs: [7](../episodes/07-from-scratch-eon.md); extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-keep-logs rotate` | Compress old run directories and remove older ones | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-keep-logs why` | Say why the builds of a run failed, with the log line that shows it | runs: [7](../episodes/07-from-scratch-eon.md) |
| `eb-keep-logs history / failures` | Outcomes of one package run by run; failed builds across runs | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-keep-logs pending` | What an `eb` dry run still has to build | runs: [4](../episodes/04-planning-and-pipelining-a-stack.md) |
| `eb-keep-logs loads / runs / used / usage` | Who loaded a module or ran a program, from Lmod and XALT records; installed software against use | runs (`loads`, `used`, `usage`): [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-keep-logs lifecycle` | Plan keep, warn, forbid and remove from a usage report and a policy | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `eb-keep-logs test-bundle / test-compare` | Evidence bundles for a flaky test, and their differences | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |

### `rfc9162-sidecar` ([reference](https://stackhands.github.io/rfc9162/))

<!-- vale rgoswami.ReviewRegister = NO -->

| Command | What it does | Episode |
|---|---|---|
| `rfc9162-sidecar init / sync / snapshot` | Create the log beside a directory, record its changes, sign a checkpoint | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `rfc9162-sidecar prove / verify-proof` | Export an inclusion proof for one path and check it offline | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `rfc9162-sidecar verify` | Check the stored checkpoint, and one path's inclusion | runs: [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `rfc9162-sidecar history / tree / diff / blob` | Changes to one path; the tree at a size; changes between two sizes; a stored file's bytes | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |
| `rfc9162-sidecar include` | Record another log's checkpoint in this one | extends [5](../episodes/05-safe-rebuilds-logs-and-provenance.md) |

<!-- vale rgoswami.ReviewRegister = YES -->

## Glossary

Each episode links a term here at its first use.
The definitions follow the tools' reference pages and the [EasyBuild documentation](https://docs.easybuild.io/terminology/).

easyconfig  
: A text file in Python syntax, named `NAME-VERSION-TOOLCHAIN.eb`, that tells EasyBuild what to install: sources, checksums, toolchain, dependencies and build options.
The lesson also calls it a recipe.

easyblock  
: The Python module in EasyBuild that carries out the build and install steps for an easyconfig.
A generic easyblock such as `ConfigureMake`, `CMakeNinja` or `MesonNinja` serves many packages, and a package with unusual steps, such as GROMACS, has an easyblock of its own.

toolchain  
: A named set of compilers, with or without MPI and numerical libraries, that an easyconfig is built with.
`GCCcore/15.2.0` is a compiler alone, and `foss/2026.1` adds Open MPI (`OpenMPI/5.0.10-GCC-15.2.0` in EESSI 2026.06, with Snellius runtime settings applied by a module overlay under `module load 2026`), FlexiBLAS, FFTW and ScaLAPACK.

robot path  
: The directories in which `eb --robot` looks for the easyconfigs of dependencies.
`--robot=DIR` puts `DIR` in front of the easyconfigs that EasyBuild has, and `eb-stack` takes the same kind of directory as `--easyconfigs`.

RPATH and RUNPATH  
: Two entries in an ELF binary, `DT_RPATH` and `DT_RUNPATH`, that list the directories where the loader looks for the binary's libraries.
The loader reads `DT_RPATH` before `LD_LIBRARY_PATH` and `DT_RUNPATH` after it, and EESSI builds with RPATH, so a variable in the shell cannot swap a library.

sanity check  
: The EasyBuild step after installation that looks for the files and directories in `sanity_check_paths` and runs the commands in `sanity_check_commands`.
A build whose sanity check fails is reported as failed and gets no module.

forwarder  
: In `eb-staged-rebuild`, a local stand-in for a module of the base stack: `software/NAME/VERSION` as a symbolic link to the base tree, and a copy of the base module file pointing at the local path.
Software built against it records the local path, so a later local rebuild of that module reaches it without a rebuild of its own.

take over and give back  
: Two retargets of a forwarder's link.
A take over points the link at a tree built locally, a hidden generation beside it, and a give back points it at the base tree again.
Neither rebuilds a consumer.

soname  
: The name a shared library carries in its `DT_SONAME` entry, such as `libgsl.so.28`.
A program records the sonames it needs, and the loader looks for a file of that name in each run-path directory.

loader hook  
: In `eb-local`, an rtld-audit library, `libeb-local-forward.so`, that a process loads through `LD_AUDIT`.
In such a process a load from the base directory of a forwarded module goes to the forwarder.

package config  
: A TOML file that a person writes for `eb-stack package plan`, passed with `--package-config`.
It records what a foreign recipe cannot carry: names that differ between ecosystems, the easyblock, build options, extra requirements, sanity checks and profiles.

stack file  
: The TOML file passed to `eb-stack package plan` as `--stack-policy`, such as `stacks/foss-2026.1.toml`.
It names the toolchain of the stack and the pins that choose between versions of a dependency.

digest  
: The SHA-256 hash of some bytes, written as 64 hexadecimal digits.
The input hashes of `eb-stack stack order --hashes-out` cover an easyconfig and the digests of everything it needs, and a closure's `tree_sha256` covers one module's installed tree.

ledger  
: An append-only log with one record per line. A signed checkpoint commits to the size and root of the RFC 9162 Merkle tree.
When configured, `eb-staged-rebuild`, `eb-pipeline` and the workflow template can contribute records.
See [source recovery and release history](../episodes/05-safe-rebuilds-logs-and-provenance.md#the-download-link-has-gone) for the difference between a builder's receipt and a published event.

<!-- vale rgoswami.ReviewRegister = NO -->

inclusion proof  
: The hashes on the path from one ledger entry to the root of the Merkle tree, with the signed head of the log.
With the log's public key it shows that the entry is in the log, and the receiver needs no copy of the log.

<!-- vale rgoswami.ReviewRegister = YES -->

generation  
: A toolchain generation, such as `2025b` or `2026.1`; EESSI 2026.06 carries 2026.1.
`eb-staged-rebuild` uses the same word for the trees one installation path has held, one per published run.

CPU target  
: EESSI's name for a CPU type, such as `x86_64/amd/zen2`, which is the value of `EESSI_SOFTWARE_SUBDIR` and a directory level in every install path.
Software built for one target can use instructions that a CPU of another target lacks.

atomic directory exchange (`renameat2`)  
: A Linux syscall with `RENAME_EXCHANGE` that swaps two existing directory paths in one kernel operation without leaving an absent path window.

C2SP `tlog-tiles`  
: Standard static-file layout for RFC 9162 Merkle trees (256-hash tiles and 256-entry bundles) readable without a transparency server daemon.

exit 78 (`EX_CONFIG`)  
: Standard sysexits configuration failure code emitted by `eessi-arch-guard --strict` when a target architecture cannot be initialized safely.

inode budget  
: Explicit upper bound on concurrent scratch filesystem inodes enforced by `eb-stack` before admitting parallel unpack/compile waves.

`PackStore`  
: Single file store in `rfc9162-tiles`, appended to and never rewritten, holding all tiles, manifests, and checkpoints with constant inode usage.

overlay prefix  
: A user- or project-owned EasyBuild tree layered on top of `/cvmfs/software.eessi.io` so local builds reuse shared compilers and MPI modules.

closure (`eb-local closure`)  
: The self-contained local EasyBuild subgraph (software trees, Lmod Lua modulefiles, and `closure-manifest.json`) layered above immutable `/cvmfs/software.eessi.io` base references, identified by a content-addressed `closure_id` (`sha256:...`).

delta closure (`--have`)  
: A closure archive generated with `closure have` + `closure export --have` that omits modules whose `tree_sha256` already exists on the destination prefix and validates `delta_required` prerequisites before import.

closure receipt  
: A JSON record written under `<prefix>/.eb-local/closures/<closure_id>.json` after `closure promote` or `closure import`.
A second import of the same closure reads it and changes nothing, and `closure verify --installed` checks the install against it.

`SSHSIG` (`eb-local-closure-v1`)  
: OpenSSH Ed25519 detached signature format verified in pure Zig by `eb-local closure verify` and `closure import` against an `allowed_signers` file.
