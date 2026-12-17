```bash
module load 2026
module load {{remote.modules.python}}
```

`module load 2026` selects the 2026 software stack (EESSI 2026.06) on Snellius. In the EESSI client container, which has no site module named `2026`, source the init script instead:

```bash
source /cvmfs/software.eessi.io/versions/2025.06/init/lmod/bash
```
