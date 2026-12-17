#!/bin/bash
#SBATCH -J dot                 # Job name
#SBATCH -o dot-%j.out          # Output log file (%j will be replaced with job ID)
#SBATCH -e dot-%j.err          # Error log file (%j will be replaced with job ID)
#SBATCH --partition=rome       # Partition name
#SBATCH --nodes=1              # Number of nodes
#SBATCH --ntasks=1             # Total number of tasks (parallel processes)
#SBATCH --ntasks-per-node=1    # Number of tasks per node
#SBATCH --cpus-per-task=16     # Number of CPU cores per task
#SBATCH --time=01:00:00        # Time limit (hh:mm:ss)

set -euo pipefail

# Check if the N parameter was provided
if [ -z "${1-}" ]; then
    echo "Usage: sbatch submit-dot.sh <N>"
    exit 1
fi

# Load the 2025 stack (course cluster, and the main supported Snellius stack).
# Snellius 2026: STACK_MODULE=2026 MPI_MODULE=OpenMPI/5.0.10-GCC-15.2.0 sbatch ...
module purge
module load "${STACK_MODULE:-2025}"
module load "${MPI_MODULE:-foss/2025a}"

# Compile the program
gcc -O2 dot.c -o dot.out -lm

# Execute the program with N passed as an argument
N=$1                           # Set the vector size from the first command line argument
srun ./dot.out "$N"            # Run the executable
