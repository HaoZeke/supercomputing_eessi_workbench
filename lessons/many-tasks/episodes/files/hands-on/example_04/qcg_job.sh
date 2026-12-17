#!/bin/bash
#SBATCH --nodes=1
#SBATCH --ntasks=16
#SBATCH --time=00:20:00
#SBATCH --partition=rome

# QCG-PilotJob comes from the course CernVM-FS repository.
_course_restore_nounset=0
case $- in *u*) _course_restore_nounset=1; set +u ;; esac
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
if [ "$_course_restore_nounset" = 1 ]; then set -u; fi
unset _course_restore_nounset
module use /cvmfs/course.surf-src.cvmfs/eessi/versions/2025.06/software/linux/x86_64/amd/zen2/modules/all
module load QCG-PilotJob/0.14.1-GCCcore-14.2.0

echo $TMPDIR

# copy input data and scripts to working directory
cp -r $SLURM_SUBMIT_DIR/. $TMPDIR/
cd $TMPDIR

# execute jobs
# python3 qcg_job_v0.py
python3 qcg_job_v1.py
# python3 qcg_job_v2.py
# python3 qcg_job_v3.py
# python3 qcg_job_v4.py

# copy result back to submission directory
mkdir -p $SLURM_SUBMIT_DIR/results
cp result.csv  $SLURM_SUBMIT_DIR/results/

# archive the logdata for the reference
tar -c --exclude="input" --exclude="results" . > $SLURM_SUBMIT_DIR/results/log.${SLURM_JOB_ID}.tar
gzip $SLURM_SUBMIT_DIR/results/log.${SLURM_JOB_ID}.tar



