# Average algorithm

Compute the average of one column in several CSV files. Aggregate the results in one output CSV file `result.csv`.

## Usage

Prepare input data from the tarball:

```shell
./prepare_input.sh
```

Submit the array job and watch the outputs appear in the submission folder:

```shell
sbatch array_job.sh
```

Aggregate all results into one file using the job ID printed by `sbatch`:

```shell
./aggregate.sh <job_id>
```

Check how much time the job took and how many SBUs were spent.

## Data source
https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily
