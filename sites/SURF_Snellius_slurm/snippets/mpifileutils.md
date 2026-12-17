EESSI does not provide mpiFileUtils. Load your project's full mpiFileUtils module name (under `LMOD_EXACT_MATCH=yes`), or build it with `eb-local/3.15.1` inside a Slurm job (`--constraint=scratch-node` and an existing setgid `--project` directory). Save `dcp.slurm` in a scratch directory:

```bash
#!/bin/bash
#SBATCH --job-name=dcp
#SBATCH --partition=rome
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=16
#SBATCH --time=01:00:00
#SBATCH --output=dcp-%j.out
set -eu
module load 2026
# Load your project's full mpiFileUtils module name (or activate your eb-local overlay)
SRC=/scratch-shared/$USER/run
DST=/scratch-shared/$USER/run-copy
srun dwalk -v "$SRC"
srun dcp -p "$SRC" "$DST"
```

Submit with:

```bash
sbatch dcp.slurm
```

`dwalk` counts files. `dcp -p` keeps permissions, group, and timestamps. `dsync` makes the destination match. `drm --dryrun` lists a delete. `dtar -c` writes a pax archive.
