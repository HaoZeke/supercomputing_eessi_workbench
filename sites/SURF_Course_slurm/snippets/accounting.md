The course cluster has no project budget and no `accinfo`. `sacct` still reports core-seconds in `CPUTimeRAW`.

```bash
sacct -j JOBID --format=JobID,Elapsed,AllocCPUS,CPUTimeRAW
```
