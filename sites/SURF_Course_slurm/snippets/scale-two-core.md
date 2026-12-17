On a two-core node, pass the smaller request on the command line. Do not edit the script.

```bash
sbatch --partition=rome --cpus-per-task=2 pi.sh
sbatch --partition=rome --array=0-99%10 array_job.sh
QCG_MAX_INPUTS=100 sbatch --partition=rome --ntasks=2 qcg_job.sh
iend=8 wdir=TMPDIR sbatch --partition=rome run.sh
```

Check the core count with `sinfo` first.
