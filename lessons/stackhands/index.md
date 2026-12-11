---
site: sandpaper::sandpaper_site
---

Stock EasyBuild compiles one easyconfig into a module file.
Stock EESSI serves one software stack over CVMFS that no user can write to.
Stock Slurm exports login-node environment variables into batch jobs.
Real HPC sites and research groups hit operational failures at the boundaries between all three: mismatched CPU targets on heterogeneous partitions, live rebuilds clobbering running jobs, scratch inode exhaustion during parallel builds, lost failure logs in `/tmp`, drifting personal prefixes that cannot be relocated cleanly, and unauthenticated build histories.

This lesson walks through the nine composable tools in [stackhands](https://github.com/stackhands), one focused binary or crate per boundary, and shows when stock EasyBuild or EESSI alone is enough and when each `stackhands` component pays for itself.

::: prereq

- [ ] A terminal with EESSI 2026.06 mounted.
  Episodes 2 to 9 and 11 run jobs on a Slurm cluster.
  Episode 10 needs a Linux machine and no cluster
- [ ] Familiarity with loading modules (`module avail`, `module load`, `module purge`) from [Software from EESSI](https://supersurf.rgoswami.me/eessi/)
- [ ] Basic Slurm submission (`sbatch`, `srun`, `sacct`) from [HPC Fundamentals](https://supersurf.rgoswami.me/fundamentals/), for Episodes 2 to 9 and 11

:::
