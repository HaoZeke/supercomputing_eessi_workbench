# Learner profiles

Four people these lessons are for. The exercises assume a terminal and a text editor. They do not assume a previous batch job.

## Noor

Noor writes Python on a laptop and has just been told the data set is on Snellius. Noor can use a terminal and has not seen a module or a queue. Noor needs the fundamentals lesson and the EESSI lesson before any of the later material makes sense. The win for Noor is one `sbatch` that runs, and a clear rule about which directory the result goes to.

## Idris

Idris has logged in before and has a directory of scripts in `/home`. Jobs sit in the queue, or they die at the start when the modules load in a different order than last time. Idris needs the scheduler episode, `module purge` before `module load`, and the file system table. The array is the part Idris came to see.

## Sam

Sam already submits jobs and is now generating thousands of one-second tasks. The queue time is longer than the work. Sam can skim fundamentals. The outputs are many small files, so Sam should still do the file system lesson. The afternoon goes to QCG-PilotJob, then to the table that compares it with the other three tools. The performance lesson is there so Sam can say whether more cores helped, with a number.

## Maya

Maya is a research software engineer for groups that use mixed CPU and GPU partitions. Maya already loads EESSI modules and builds the odd easyconfig. The jobs that break are the ones where Slurm passes on the login node's CPU target, a copied build keeps `DT_RUNPATH` pointing at the old directory, a rebuild in place breaks a running job, or an easystack wave runs out of scratch inodes. Maya can start at Part IV, where each of those has an episode and a `stackhands` tool.
