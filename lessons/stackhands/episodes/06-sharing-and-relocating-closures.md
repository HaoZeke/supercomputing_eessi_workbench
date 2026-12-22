---
title: "Sharing and relocating builds with eb-local closure"
teaching: 20
exercises: 15
---

::: questions
- Why does copying an EasyBuild prefix with `tar` or `rsync` break ELF binaries, scripts, and shared group trees?
- How does `eb-local closure` pack, check and move an EESSI overlay with no rebuild?

:::

::: objectives
- Explain why `eb-local closure` inspects Lmod Lua modulefiles, archived `.eb` recipes, and ELF `DT_RUNPATH` entries together.
- Promote a verified personal build into a setgid project directory with `eb-local closure promote`.
- Export, sign, delta-pack, verify, and import a closure archive across accounts or clusters with a strict trust check.
- Choose between `closure exec` (user namespace) and `--mode rebuild` when the destination prefix is longer than the source prefix.

:::

## What you need

- `eb-local` 3.17.2 on `PATH`, on the sending and on the receiving machine ([Setup](../learners/setup.md)).
- A module you built into your own prefix or a project prefix.
  The commands use `my-tool/1.2.3-foss-2026.1` in its place; `eb-local list` prints the names you have.
  The recorded outputs use the GROMACS build of [the GROMACS episode](08-user-request-gromacs-plumed.md); the job script in its Step 4 recreates that build in about 75 minutes on a full node.
- An Ed25519 SSH key to sign with, and an `allowed_signers` file for the receiver.
  This episode shows how to make both.
- A receiver with the same EESSI version and the same [CPU target](../learners/reference.md#glossary).
  `eb-local closure plan` prints both for your module.
- No file from a repository.
  Every file this episode names is written by a command, or by you in one line.

## The stock ways to share a build, and when they are right

Three things work without any of this episode:

- **Build it in the shared place.** If the group has an existing setgid project directory, install there from the start inside a Slurm job (`eb-local --project DIR` with `--constraint=scratch-node` on Snellius, or `EESSI_PROJECT_INSTALL=DIR` with EESSI-extend).
  Nothing ever moves.
  This is enough for most groups.
- **Rebuild from the recipe.** Send the [easyconfig](../learners/reference.md#glossary) and its patches.
  The receiver runs the same build on their cluster.
  It costs their compute time and gives them binaries for their CPU, which a copied build cannot.
- **Get it into EESSI.** If the package is redistributable and others would use it, a pull request to EESSI puts it on every site at once.

A [closure](../learners/reference.md#glossary) is for what is left: a build that took hours and exists already, a receiver with the same EESSI version and CPU target, and a reason not to rebuild (no allocation, no network, an audit that wants the same bytes).

## Why plain `tar` or `rsync` breaks EasyBuild overlays

An `eb-local` installation layered over EESSI splits cleanly into two parts: the immutable base stack in `/cvmfs/software.eessi.io` (compilers, MPI, compatibility layer, standard libraries) and the small top slice built into your personal or project prefix.
Moving that top slice with plain `tar`, `cp`, or `rsync` fails in five predictable ways:

1. **Hardcoded build prefixes:** ELF binaries (`DT_RUNPATH`, `PT_INTERP`), wrapper scripts, `.pc` files, and Lua modulefiles embed the original build prefix.
   Copying them to a new path leaves broken library lookups.
2. **Tail-merged `.dynstr` corruption:** Naive byte-for-byte string replacement inside ELF files can corrupt shared suffix strings in `.dynstr` when NUL padding overwrites another symbol's name.
3. **Stale Python bytecode:** `.pyc` files serialize full paths inside marshalled `co_filename` objects; stale `__pycache__` entries keep pointing at the old directory.
4. **Partial visibility mid-copy:** Copying modulefiles before software trees (or aborting halfway) exposes broken modules to live Slurm jobs reading the destination prefix.
5. **Unverified provenance and leaked secrets:** Build logs can carry tokens or URL credentials, and shared packages may carry vendor licence restrictions that must never leave a site tree.

## Choosing the right sharing workflow

| Situation | Recommended workflow |
|---|---|
| Colleagues on the same cluster building together from the start | Install directly into an existing setgid project tree with `eb-local --project DIR` inside a Slurm job (`--constraint=scratch-node` on Snellius) |
| Moving a verified personal build into a group tree on the same cluster | `eb-local closure promote MODULE --project /project/team/eb-overlay` |
| Moving a build to another cluster or air-gapped node (shorter or equal prefix) | `closure export --sign` -> `closure verify` -> `closure import` |
| Updating a destination that already has shared dependencies | `closure have` on destination -> `closure export --have` -> `closure import` |
| Destination prefix is longer than `source_prefix` and binaries embed it | `closure exec ARCHIVE -- CMD` (userns mount) or `--include-sources` + `import --mode rebuild` |

## Step 1: Plan the closure before packing anything

`eb-local closure plan` resolves the local dependency subgraph across three graphs at once: Lmod Lua `depends_on`/`load` declarations, archived `easybuild/*.eb` `toolchain`/`dependencies` metadata, and ELF `DT_RUNPATH`/`DT_RPATH`/`DT_NEEDED` headers (optionally consulting `eb-stack stack order --installed` when available).
Base modules from `/cvmfs/software.eessi.io` are recorded in `eessi_base_refs` and are never duplicated into the archive.

``` bash
# Inspect transitive local modules, EESSI base references, and relocation warnings
eb-local closure plan my-tool/1.2.3-foss-2026.1
eb-local closure plan my-tool/1.2.3-foss-2026.1 --json
```

Review the plan output for `external_deps`, `host_warnings`, and any restricted packages before promoting or exporting.

Run on a real build, the GROMACS variant from [the GROMACS episode](08-user-request-gromacs-plumed.md):

```bash
eb-local --project /project/mygroup/eb-overlay closure plan GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
```

```output
closure plan for /project/mygroup/eb-overlay
  modules to bundle: 1 (delta skipped: 0, base EESSI refs: 6, external: 0, host warnings: 0, missing: 0)
  + GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native [2026.06/x86_64/amd/zen2] 126729835B 756 files elf=15 bin_refs=yes
  ~ foss/2026.1 [2026.06/x86_64/amd/zen2] (base EESSI)
  ~ Python/3.14.2-GCCcore-15.2.0 [2026.06/x86_64/amd/zen2] (base EESSI)
  ~ SciPy-bundle/2026.05-gfbf-2026.1 [2026.06/x86_64/amd/zen2] (base EESSI)
  ~ networkx/3.6.1-gfbf-2026.1 [2026.06/x86_64/amd/zen2] (base EESSI)
  ~ mpi4py/4.1.2-gompi-2026.1 [2026.06/x86_64/amd/zen2] (base EESSI)
  ~ PLUMED/2.10.0-foss-2026.1 [2026.06/x86_64/amd/zen2] (base EESSI)
```

One module goes into the archive (`+`).
The six it depends on stay in EESSI (`~`): the receiver has them already, at the same path, which is why the payload is 127 MB uncompressed (52 MB compressed) of GROMACS and not a [toolchain](../learners/reference.md#glossary).
`bin_refs=yes` says 15 ELF files embed the install prefix; that decides how an import to a different path can proceed.

::: spoiler

### By hand

`plan` reads three graphs, and each has a stock reader:

```bash
m=GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native
module load "$m"
module show "$m" 2>&1 | grep -E 'depends_on|load\('              # what the module file loads
grep -A12 '^dependencies' "$EBROOTGROMACS"/easybuild/*.eb         # what the recipe declared
find "$EBROOTGROMACS" -type f -exec sh -c \
    'readelf -d "$1" 2>/dev/null | grep -E "RUNPATH|RPATH|NEEDED"' _ {} \; | sort | uniq -c
grep -rIl /project/mygroup/eb-overlay "$EBROOTGROMACS" | wc -l    # text files that embed the prefix
```

Then sort what they print.
Step 8 of [episode 12](12-user-request-lammps.md) runs these readers on a small module and shows what each prints.
A dependency whose path starts with `/cvmfs/software.eessi.io` stays behind.
One under your prefix goes into the archive, and its own dependencies need the same four commands.
The `+` and `~` lines above are that sorting, done for every module at once.

:::

## Step 2: Promote into a shared project tree on the same cluster

When you have tested a build in your personal prefix (`~/eessi`) and want your group to load it from `/project/mygroup/eb-overlay`, run `closure promote`:

``` bash
# Preview the promotion plan without touching the destination
eb-local closure promote my-tool/1.2.3-foss-2026.1 \
  --project /project/mygroup/eb-overlay \
  --dry-run

# Execute the group-locked, ELF-verified promotion
eb-local closure promote my-tool/1.2.3-foss-2026.1 \
  --project /project/mygroup/eb-overlay
```

`closure promote` (`--to DIR` is an alias for `--project DIR`):

- Acquires a group-aware `flock` lock (`GroupLock` from `zig-common`) and refuses world-writable project directories with exit code `2`.
- Stages onto the destination filesystem, rewrites prefixes using `zig-common`'s ELF-aware relocator (inspecting `.dynamic` and `SHT_DYNSYM` offsets and dropping stale `__pycache__` bytecode), and checks every relocated ELF binary with `elfcheck`.
- Commits software directories before modulefiles with group-readable/writable permissions (using atomic `renameat2(RENAME_EXCHANGE)` where supported, or three journalled renames on GPFS, when replacing an existing module with `--force`).
- Invalidates stale Lmod spider caches and writes a receipt under `/project/mygroup/eb-overlay/.eb-local/closures/<closure_id>.json`.

::: spoiler

### By hand

```bash
t=versions/2026.06/software/linux/x86_64/amd/zen2
src=$HOME/eessi/$t
dst=/project/mygroup/eb-overlay/$t
umask 002
mkdir -p "$dst/software/my-tool" "$dst/modules/all/my-tool"

# software first
cp -a "$src/software/my-tool/1.2.3-foss-2026.1" "$dst/software/my-tool/"
chmod -R g+rX "$dst/software/my-tool/1.2.3-foss-2026.1"
grep -rIl "$HOME/eessi" "$dst/software/my-tool/1.2.3-foss-2026.1" \
    | xargs -r sed -i "s#$HOME/eessi#/project/mygroup/eb-overlay#g"
find "$dst/software/my-tool/1.2.3-foss-2026.1" -name __pycache__ -prune -exec rm -rf {} +
#   and for every ELF file: patchelf --force-rpath --set-rpath with the new prefix

# module file last
sed "s#$HOME/eessi#/project/mygroup/eb-overlay#g" "$src/modules/all/my-tool/1.2.3-foss-2026.1.lua" \
    > "$dst/modules/all/my-tool/1.2.3-foss-2026.1.lua"
```

That is the copy, the rewrite and the ordering from the list above, without the checks around them.
Step 8 of [episode 12](12-user-request-lammps.md) runs this rewrite on an unpacked archive, with the output of each command.
There `sed -i` first fails in a directory without write permission, and `patchelf --set-rpath` without `--force-rpath` turns an `RPATH` into a `RUNPATH`.
`patchelf` grows the file when the new path is longer; the fixed slot is a limit of `closure import`, not of `patchelf`.
No lock stops a colleague who promotes at the same moment.
Nothing checks afterwards that each relocated binary finds its libraries.
With `--force` on an existing module, the hand copy overwrites files under running jobs where the tool exchanges two directories.
And Lmod's spider cache still describes the tree as it was, so `module spider` does not show the new module until the cache is rebuilt.

:::

## Step 3: Export, sign, and transfer across clusters

To hand the same build to another account, another cluster with matching [EESSI generation](../learners/reference.md#glossary) and CPU microarchitecture, or an air-gapped node, export an archive and sign it with an Ed25519 SSH key:

``` bash
# Export PAX tar + zstd and write detached SSHSIG signature
eb-local closure export my-tool/1.2.3-foss-2026.1 \
  -o my-tool-1.2.3.tar.zst \
  --sign ~/.ssh/id_ed25519
```

Key properties of the archive:

- Entry 0 is `closure-manifest.json`, carrying the content-addressed `closure_id` (`sha256:...`), target CPU/EESSI metadata, per-module `tree_sha256` [digests](../learners/reference.md#glossary), and prefix-offset checks.
- Setuid, setgid, and sticky mode bits are stripped from archive entries.
- Build logs are omitted by default; passing `--include-logs` automatically redacts tokens, URL credentials, and PEM private keys before hashing.
- Signing writes `my-tool-1.2.3.tar.zst.sig` in OpenSSH `SSHSIG` v1 format under namespace `eb-local-closure-v1`.

The next commands name a key file, `key`, and an `allowed_signers` file.
Both are yours to make.
The key is an ordinary OpenSSH key pair, and `allowed_signers` is the file format that `ssh-keygen -Y verify` reads: one line per signer, with a name you choose, the key type and the public key.

```bash
ssh-keygen -t ed25519 -N '' -C lesson -f key
printf 'lesson %s\n' "$(cut -d' ' -f1,2 key.pub)" > allowed_signers
```

`ssh-keygen` writes `key` and `key.pub` and prints the key's fingerprint.
`allowed_signers` then has one line: the word `lesson`, `ssh-ed25519`, and the long base64 string from `key.pub`.
For real use, sign with your own `~/.ssh/id_ed25519`, write your mail address in place of `lesson`, and send `allowed_signers` to the receiver by another channel than the archive.

On the GROMACS build, with a signing key made for this episode:

```bash
eb-local --project /project/mygroup/eb-overlay closure export GROMACS/2026.4-foss-2026.1-PLUMED-2.10.0-native -o gmx-plumed.tar.zst --sign key
ls -l gmx-plumed.tar.zst gmx-plumed.tar.zst.sig
eb-local closure verify gmx-plumed.tar.zst --sig gmx-plumed.tar.zst.sig --allowed-signers allowed_signers
```

```output
exported closure d05de7e208dac4ae -> gmx-plumed.tar.zst (1 modules, 811 entries, 51817061 bytes, sha256=1458e9ec98d0b547181a60ac29d45a93aecc121475ae9dc108956368634cda99)
-rw-r--r-- 1 you you 51817061 Dec 10 15:55 gmx-plumed.tar.zst
-rw-r--r-- 1 you you      314 Dec 10 15:55 gmx-plumed.tar.zst.sig
OK: gmx-plumed.tar.zst closure_id=d05de7e208dac4ae modules=1 entries=811 expect=none sig=lesson ledger=none
```

That output is from a release before 3.15.0.
From release 3.15.0 the `OK` line also says what binds `closure-manifest.json` of the archive: it ends with `manifest=expect`, `manifest=signature`, `manifest=ledger` or `manifest=unbound`.
`--expect sha256:ID` with a `closure_id` covers the payload entries and not `closure-manifest.json`; `--expect` with the SHA-256 of the archive file, or a signature of an allowed signer as here, covers both.

The export took 5.5 seconds and the verification 10.3.
One byte changed in a copy of the archive, and the same `verify` command:

```output
eb-local: closure: verify: FAILED for bad.tar.zst (ManifestDigestMismatch)
```

with exit status 1.
The word in parentheses depends on which byte changed: on the small archive of [episode 12](12-user-request-lammps.md) the same test gives `DecompressionFailed` for one byte and `BadSignature` for another.

`closure-manifest.json` is the first entry of the archive, and `closure verify` checks every other entry against it.
Step 8 of [episode 12](12-user-request-lammps.md) prints the first lines of one.
`created_at` is in it, so two exports of the same module have the same `closure_id` and different archive checksums.
Its fields, from the schema in the `eb-local` reference (`docs/orgmode/reference/json/closure-manifest.schema.json`):

| Field | Contents |
|---|---|
| `closure_id` | the SHA-256 over the table of entries: kinds, modes, sizes, paths and digests |
| `source_prefix` | the prefix the modules were installed under, which an import rewrites |
| `modules` | one object per bundled module: `name`, `version`, `target`, `eessi_version`, `tree_sha256`, `file_count`, `size_bytes`, `elf_files`, `has_binary_prefix_refs` |
| `eessi_base_refs` | the EESSI modules the bundle depends on and leaves out |
| `delta_required` | modules left out by `--have`, which the receiver has to hold already |
| `external_deps`, `host_warnings` | paths outside the prefix and outside EESSI that a binary names |
| `entries` | every file of the archive with its digest |
| `created_at`, `tool_version`, `format`, `include_sources`, `include_logs`, `grant` | how and when the archive was made |

::: spoiler

### By hand

Packing and checking by hand is four commands, and they are fine as far as they go.
Step 8 of [episode 12](12-user-request-lammps.md) runs them, with a damaged copy and an unknown signer as well, and shows the output:

```bash
cd /project/mygroup/eb-overlay
tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - versions | zstd -19 -o ~/gmx-plumed.tar.zst
(cd ~ && sha256sum gmx-plumed.tar.zst > gmx-plumed.tar.zst.sha256)
ssh-keygen -Y sign -f ~/.ssh/id_ed25519 -n eb-local-closure-v1 ~/gmx-plumed.tar.zst
# receiver:
ssh-keygen -Y verify -f allowed_signers -I alice@example.org -n eb-local-closure-v1 \
    -s gmx-plumed.tar.zst.sig < gmx-plumed.tar.zst
```

`-n` is the signature namespace, and it has to be the same on both sides.
`eb-local-closure-v1` is the one `closure export --sign` writes and `closure verify` checks, over the bytes of the archive file.
With it, the `ssh-keygen -Y verify` line above also checks a `.sig` that `eb-local` wrote.
A signature made with another namespace, such as `-n file`, fails `closure verify`.

The archive is then authentic and intact.
It is still an archive of paths that exist on your cluster and nowhere else.
The receiver has to rewrite the prefix in every modulefile, script, `.pc` file and `.pyc` cache, run `patchelf --force-rpath --set-rpath` on every ELF file, and check that every library each binary needs resolves at the new place.
They also get all of your prefix, including modules they already have and any build log with a token in it.
`closure export` and `closure import` are that list, with the refusal when a path does not fit.

:::

### Send deltas when the receiver already has dependencies

If the destination prefix already has shared dependencies installed, do not send them again:

``` bash
# On the destination host: export deterministic module inventory
eb-local --project /projects/dest/eb-overlay closure have -o dest-have.json

# On the source host: omit modules whose tree_sha256 already matches
eb-local closure export my-tool/1.2.3-foss-2026.1 \
  --have dest-have.json \
  -o my-tool-delta.tar.zst \
  --sign ~/.ssh/id_ed25519
```

During import, `eb-local` checks every omitted prerequisite in `delta_required` against the destination prefix and refuses with exit code `2` before modifying anything if a prerequisite is missing or mismatched.

`dest-have.json` is the inventory that `closure have -o` writes: a JSON object with `schema_version`, `kind`, `prefix` and `entries`, one entry per installed module with the digest of its tree.
Step 8 of [episode 12](12-user-request-lammps.md) runs `closure have` on two prefixes.
There the digests of a module and of its imported copy differ, and `--have` sends the module again; one cause is the build log, which the default export leaves out.

::: spoiler

### By hand

```bash
# destination: the modules that are there
ls -d /projects/dest/eb-overlay/versions/2026.06/software/linux/x86_64/amd/zen2/modules/all/*/* > dest-modules.txt
# source: read the list, and tar the software directories and module files it does not name
```

A name in that list says a module of that name exists on the other side.
It does not say the build is the same one.
`closure have` records a SHA-256 digest of each module's tree, and `export --have` leaves a module out when the digest matches.
To get as far by hand, both sides agree on one recipe, such as `cd DIR && find . -type f -exec sha256sum {} + | sort -k2 | sha256sum`, and compare the results for each module.
The `cd` matters: with `find DIR`, the list holds the full path of each file, and two trees with the same files under different prefixes get different digests.
Step 8 of [episode 12](12-user-request-lammps.md) runs the recipe on both sides.

:::

## Step 4: Verify and import with a mandatory trust check

On the destination machine, `closure verify` checks archive digests, `SSHSIG` signatures, and optional `eb-stack` RFC 9162 Merkle [inclusion proofs](../learners/reference.md#glossary) in pure Zig (no external `ssh-keygen` or `zstd` binaries needed):

``` bash
eb-local closure verify my-tool-1.2.3.tar.zst \
  --sig my-tool-1.2.3.tar.zst.sig \
  --allowed-signers /etc/eb-local/allowed_signers \
  --ledger-proof my-tool-1.2.3.tar.zst.ledger-proof.json \
  --ledger-pubkey /etc/eb-local/ledger.pub.pem
```

The verify command names four files beside the archive:

| File | Who writes it |
|---|---|
| `my-tool-1.2.3.tar.zst.sig` | `closure export --sign`, on the sending side |
| `/etc/eb-local/allowed_signers` | the receiving site: the `allowed_signers` lines of every signer it trusts, in one file |
| `my-tool-1.2.3.tar.zst.ledger-proof.json` | `eb-stack ledger prove`, or `eb-pipeline closure publish`, on the sending side |
| `/etc/eb-local/ledger.pub.pem` | the keeper of the ledger: the public half of its signing key, in PEM form |

The two `/etc/eb-local` paths are a convention that each site sets up.
Any readable path works, and the settings `closure.allowed_signers` and `closure.ledger_pubkeys` in the configuration file name them once for every command.

`closure import` **refuses unverified imports** with exit code `2`.
You must supply either a pinned content digest (`--expect sha256:<id>`), a verified signer (`--allowed-signers`), or a verified RFC 9162 [ledger](../learners/reference.md#glossary) proof (`--ledger-proof` + `--ledger-pubkey`):

``` bash
# Signed import into a shared destination prefix
eb-local --project /projects/dest/eb-overlay closure import my-tool-1.2.3.tar.zst \
  --sig my-tool-1.2.3.tar.zst.sig \
  --allowed-signers /etc/eb-local/allowed_signers

# Unsigned archive import requires pinning the expected closure_id explicitly
eb-local --project /projects/dest/eb-overlay closure import my-tool-1.2.3.tar.zst \
  --expect sha256:<closure_id>

# Inspect recorded receipts and re-verify installed modules + ELF binaries on disk
eb-local --project /projects/dest/eb-overlay closure list
eb-local --project /projects/dest/eb-overlay closure verify --installed
```

An import with nothing to check the archive against stops before it unpacks anything.
On the GROMACS archive from Step 3:

```bash
eb-local closure import gmx-plumed.tar.zst --dest /project/othergroup/eb-overlay
```

```output
eb-local: closure: import: refusing unverified archive; pass --expect sha256:d05de7e208dac4ae20d5d8581d5cbf12588aba3fae81168cc0476efcdc610a6b or configure --allowed-signers / --ledger-pubkey
```

The exit status is 2.
The message carries the full `closure_id`, so the sender can confirm it over another channel and the receiver can pass it to `--expect`.

Importing the same `closure_id` a second time is idempotent and skips already-installed modules cleanly.

::: spoiler

### By hand

With the archive, checksum file and signature from the By hand block of Step 3:

```bash
sha256sum --check gmx-plumed.tar.zst.sha256
ssh-keygen -Y verify -f allowed_signers -I alice@example.org -n eb-local-closure-v1 \
    -s gmx-plumed.tar.zst.sig < gmx-plumed.tar.zst
mkdir -p /project/othergroup/eb-overlay
zstd -dc gmx-plumed.tar.zst | tar -x --no-same-owner -C /project/othergroup/eb-overlay
# then the prefix rewrite from the By hand block of Step 2: software, then module files
```

By hand the trust check is a habit: `tar -x` unpacks an archive nobody checked as readily as a signed one.
`closure import` exits 2 unless `--expect`, a trusted signer or a ledger proof vouches for the archive.
A second hand import also unpacks again, over modules that may be in use.
Step 8 of [episode 12](12-user-request-lammps.md) runs the hand import with its output, the prefix rewrite included: there the second `tar -x` fails on the directories without write permission and puts back the module file with the old prefix.

:::

For automated CI publication, `eb-pipeline closure publish --site site.toml --out ...` wraps `eb-local closure export` and, when `[closure]` sets `ledger_log`/`ledger_key`/`ledger_head`, records an `action = "closure"` leaf in the site's `eb-stack` RFC 9162 ledger and writes the detached `.ledger-proof.json` packet for `eb-pipeline closure verify` or `eb-local closure verify`.

## Longer destination prefixes and licence boundaries

ELF binaries allocate fixed-length byte slots for `DT_RUNPATH` and `PT_INTERP`.
Binary relocation succeeds whenever the destination prefix is shorter than or equal to `source_prefix`, and, when the destination path is longer and the archive has ELF files that embed the prefix, refuses with exit code `2` (or rebuilds from source, if the archive carries sources and `eb` is on `PATH`).
Two clean escape hatches cover longer paths:

1. **Run directly from the archive at its original prefix** inside an unprivileged Linux user and mount namespace:

``` bash
eb-local closure exec \
  --sig my-tool-1.2.3.tar.zst.sig \
  --allowed-signers /etc/eb-local/allowed_signers \
  my-tool-1.2.3.tar.zst -- my-tool --version
```

Options for `closure exec` must come before `ARCHIVE`; everything after the archive is the command.

::: spoiler

### By hand

`closure exec` extracts the archive into a temporary directory and runs the command in a user and mount namespace of its own, with that directory mounted without write access at the original prefix.
With a hand-made archive packed as in Step 3 (containing `versions/`), here `my-tool-1.2.3.tar.zst` from `/home/u1/eessi`:

```bash
d=$(mktemp -d)
zstd -dc my-tool-1.2.3.tar.zst | tar -x -C "$d"
bin=/home/u1/eessi/versions/2026.06/software/linux/x86_64/amd/zen2/software/my-tool/1.2.3-foss-2026.1/bin
unshare --user --map-root-user --mount sh -c \
    'mount --bind "$1" /home/u1/eessi && shift && exec "$@"' _ "$d" "$bin/my-tool" --version
```

This needs a kernel and a site that let an unprivileged user create a user namespace, and it needs the directory `/home/u1/eessi` to exist on the receiving machine as a mount point.
Where it does not exist, the mount point has to be made inside a new root assembled from bind mounts, which is a script of its own.
No module was loaded, so the command is named by its full path.
Inside the namespace your user id reads as 0, and files of your other groups read as owned by nobody.
Under `closure exec` itself, `id -u` prints your own number.
Step 8 of [episode 12](12-user-request-lammps.md) runs both forms with LAMMPS and shows that the first mounts the archive without write access and the second with it.

:::

2. **Rebuild into the longer prefix from bundled sources:** export with `--include-sources` and import with `eb-local closure import my-tool-1.2.3.tar.zst --mode rebuild ...`.

### Restricted and licensed software

Packages listed in `closure.restricted_packages` (a site-file setting), or whose archived easyconfig sets `license_file`, `manual_download`, or `download_instructions`, are refused on `promote`.
For `export` and no other subcommand, a valid, non-expired grant signed by an allowed signer under namespace `eb-local-closure-grant-v1` (`--grant grant.json`) permits an exception.
Licensed site software stays in the site pipeline (e.g., Jenkins with UNIX licence groups) rather than personal or portable closure archives.

`grant.json` is a JSON file with `kind: "closure-grant"` and a signature under the namespace `eb-local-closure-grant-v1`.
The site that restricts the package issues it.
This lesson has no copy of one.

## Exit-code contract

| Exit code | Meaning |
|---|---|
| `0` | Success |
| `1` | Verification, I/O, ELF, signature, or RFC 9162 ledger check failed |
| `2` | Refused before modifying state (missing trust check, restricted package without grant, longer destination prefix, collision without `--force`, missing delta prerequisite, or unsafe project directory permissions) |

:::: challenge
## Diagnose a broken `rsync` transfer

A postdoc built `MyApp/2.0-GCC-15.2.0` into `/home/alice/eessi` on a `zen4` node, ran `rsync -a /home/alice/eessi/ /project/team/eessi/`, and told the lab to `module use /project/team/eessi/...`.
Colleagues see `libmyapp.so: cannot open shared object file` and intermittently missing modules while Alice updates builds.
Name three failures in the `rsync` approach and write the single `eb-local` command that replaces it safely.

::: solution
## Solution

1. **Hardcoded `DT_RUNPATH` and module paths:** binaries and Lua modulefiles still point inside `/home/alice/eessi`, which colleagues cannot read or which drifts when Alice rebuilds.
2. **No atomic staging or ordering:** `rsync` can expose new modulefiles before their backing software directories finish copying, and offers no group lock (`GroupLock`) against concurrent writers.
3. **No verification or receipt:** neither ELF integrity nor restricted-package policy is checked.

Replace the `rsync` with:

``` bash
eb-local closure promote MyApp/2.0-GCC-15.2.0 --project /project/team/eessi
```

:::

::::

:::: challenge
## Handle a longer destination path on a collaborator's cluster

You exported `my-tool-1.2.3.tar.zst` from `/home/u1/eessi` (14 bytes).
Your collaborator tries `eb-local closure import my-tool-1.2.3.tar.zst --dest /shared/projects/department/team42/software/eessi --expect sha256:...` and `eb-local` exits with code `2` before modifying disk.
Why did it refuse, and what are the two supported ways to run or install `my-tool` on the collaborator's cluster?

::: solution
## Solution

The archive has ELF files that embed the source prefix.
The destination prefix (`/shared/projects/department/team42/software/eessi`) is longer than `source_prefix` (`/home/u1/eessi`), so the ELF `DT_RUNPATH` / `PT_INTERP` byte slots cannot take the new path, and `eb-local` refused.

Two supported options:
1. Run unmodified from the archive at `/home/u1/eessi` inside an unprivileged user and mount namespace: `eb-local closure exec --expect sha256:... my-tool-1.2.3.tar.zst -- my-tool --version`.
2. Re-export with `--include-sources` on the source machine and rebuild into the longer path with `eb-local closure import --mode rebuild`.

:::

::::

## Reference

- [The command map](../learners/reference.md): every command of every tool, and the episode that runs it
- [`eb-local closure` archive and command reference](https://stackhands.github.io/eb-local/reference/closure.html)
- [`eb-local` command reference](https://stackhands.github.io/eb-local/reference/cli.html)
- [`eb-pipeline` command reference](https://stackhands.github.io/eb-pipeline/reference/cli.html)
- [`eb-stack` command reference](https://eb-stack.rgoswami.me/reference/cli.html)

::: keypoints
- Plain `tar` or `rsync` breaks ELF `DT_RUNPATH` entries, risks `.dynstr` corruption and stale `.pyc` bytecode, and exposes half-copied modules.
- `eb-local closure promote --project DIR` moves a verified personal build into a setgid project tree with `GroupLock`, ELF-aware relocation, atomic staging, and a receipt.
- `closure export --sign`, `closure have` / `--have`, `closure verify`, and `closure import` enforce a mandatory trust check (`--expect`, `SSHSIG`, or `eb-stack` RFC 9162 proof) and support post-import `verify --installed`.
- A longer destination prefix is refused with exit 2.
  Use `closure exec` (user namespace) or `--include-sources` with `--mode rebuild` instead.
  Licensed packages need a signed grant; without one they stay in the site pipeline.

:::
