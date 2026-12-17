#!/bin/bash
#SBATCH -J dot-hybrid          # Job name
#SBATCH -o dot-hybrid-%j.out   # Output log file (%j will be replaced with job ID)
#SBATCH -e dot-hybrid-%j.err   # Error log file (%j will be replaced with job ID)
#SBATCH --partition=rome       # Partition name
#SBATCH --nodes=1              # Number of nodes
#SBATCH --ntasks=128           # Total number of tasks (parallel processes)
#SBATCH --cpus-per-task=1      # Number of OpenMP threads per MPI task
#SBATCH --time=01:00:00        # Time limit (hh:mm:ss)

set -euo pipefail

# Check if the N parameter was provided
if [ -z "${1-}" ]; then
    echo "Usage: sbatch submit-dot-hybrid.sh <N>"
    exit 1
fi

# Load the 2025 stack (course cluster, and the main supported Snellius stack).
# Snellius 2026: STACK_MODULE=2026 MPI_MODULE=OpenMPI/5.0.10-GCC-15.2.0 sbatch ...
module purge
module load "${STACK_MODULE:-2025}"
module load "${MPI_MODULE:-foss/2025a}"

# Compile the program
mpicc -O2 -fopenmp dot-hybrid.c -o dot-hybrid.out -lm

# One OpenMP thread per allocated core. Pass the core count to srun explicitly:
# some Slurm releases from 22.05 on do not hand --cpus-per-task from sbatch to srun.
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK

# Execute the program with N passed as an argument
N=$1                           # Set the vector size from the first command line argument
srun --cpus-per-task="$SLURM_CPUS_PER_TASK" ./dot-hybrid.out "$N"
