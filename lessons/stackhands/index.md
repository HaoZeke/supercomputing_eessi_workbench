---
site: sandpaper::sandpaper_site
---

Stock EasyBuild compiles one easyconfig into a module file.
Stock EESSI serves one software stack over CVMFS that no user can write to.
Stock Slurm exports login-node environment variables into batch jobs.
Where the three meet, sites hit six failures: a job loads builds for the wrong CPU, a rebuild breaks running jobs, a parallel build runs out of scratch inodes, failure logs vanish with `/tmp`, a personal prefix cannot move, and nobody can show who built what.

The lesson covers the nine tools in [stackhands](https://github.com/stackhands), one binary or crate per failure.
Each episode starts with the stock way and says when that is enough.

::: prereq

- [ ] A terminal with EESSI 2026.06 mounted.
  Episodes 2 to 9 and 11 run jobs on a Slurm cluster.
  Episode 10 needs a Linux machine and no cluster
- [ ] Familiarity with loading modules (`module avail`, `module load`, `module purge`) from [Software from EESSI](https://supersurf.rgoswami.me/eessi/)
- [ ] Basic Slurm submission (`sbatch`, `srun`, `sacct`) from [HPC Fundamentals](https://supersurf.rgoswami.me/fundamentals/), for Episodes 2 to 9 and 11

:::
