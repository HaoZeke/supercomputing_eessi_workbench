---
site: sandpaper::sandpaper_site
---

Stock EasyBuild compiles one easyconfig into a module file.
Stock EESSI serves one software stack over CVMFS that no user can write to.
Stock Slurm exports login-node environment variables into batch jobs.
Where the three meet, sites hit recurring failures (ten in Episode 1): a job loads builds for the wrong CPU, a rebuild breaks running jobs, a parallel build runs out of scratch inodes, failure logs vanish with `/tmp`, a personal prefix cannot move, and nobody can show who built what.

The lesson covers the nine repositories in [stackhands](https://github.com/stackhands): six command-line tools, the shared Zig library `zig-common`, the `rfc9162` provenance crate, and the Snakemake + Pixi template `easybuild-workflow-template`.
Each episode starts with the stock way and says when that is enough.

::: prereq

- [ ] A terminal with EESSI 2026.06 mounted (Episode 12 uses EESSI 2025.06).
  Episodes 2 to 9, 11, and 12 run jobs on a Slurm cluster.
  Episode 10 needs a Linux machine and no cluster.
- [ ] Familiarity with loading modules (`module avail`, `module load`, `module purge`) from [Software from EESSI](https://supersurf.rgoswami.me/eessi/)
- [ ] Basic Slurm submission (`sbatch`, `srun`, `sacct`) from [HPC Fundamentals](https://supersurf.rgoswami.me/fundamentals/), for Episodes 2 to 9, 11, and 12

:::
