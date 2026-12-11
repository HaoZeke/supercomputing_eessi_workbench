---
title: "Learner profiles"
---

## Maya

Maya is a research software engineer supporting two research groups across a heterogeneous cluster with AMD `zen2` login nodes, `zen4` CPU partitions, and GPU nodes. Maya already loads EESSI modules and compiles occasional easyconfigs, but hits recurring outages whenever an `sbatch` inherits login-node architecture variables, a rebuild overwrites a running binary, or a large easystack runs out of scratch inodes halfway through a weekend build.

Maya needs the operational boundaries spelled out: `eb-local` for group overlays, `eessi-arch-guard` to stop silent CPU mismatches, `eb-stack` and `eb-pipeline` to pace large build waves, `eb-staged-rebuild` for atomic live swaps, `eb-keep-logs` for persistent diagnostics, and `rfc9162` for offline-verifiable build provenance.
