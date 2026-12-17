---
title: Setup
---

You need a terminal on Snellius or the course cluster. Copy `episodes/files/hands-on/` from the [lesson repository](https://github.com/HaoZeke/supercomputing_eessi_workbench/tree/main/lessons/hybrid-jobs/episodes/files/hands-on) to the cluster (the course repository has the course exercises under [course-module-snellius-hybrid-jobs/hands-on](https://github.com/HaoZeke/introduction-to-supercomputing/tree/course/maastricht-20261028/course-module-snellius-hybrid-jobs/hands-on)) and submit from the exercise directory. The scripts compile the `.c` file in the current directory.

::: sites ssh-login
:::

::: sites module-init
:::

The job scripts load `2025` and `foss/2025a`, which provide `gcc` and `mpicc` on the course cluster and on Snellius. To use the Snellius 2026 stack (EESSI 2026.06, with Snellius runtime settings for `OpenMPI/5.0.10-GCC-15.2.0` from a module overlay), submit with `STACK_MODULE=2026 MPI_MODULE=OpenMPI/5.0.10-GCC-15.2.0 sbatch ...`.
