---
title: "A user request: GROMACS with PLUMED"
teaching: 30
exercises: 20
---

::: questions
- A user asks for a variant of a package the stack already has. What do you run, in what order?
- How do you know the result is what was asked for, and hand it over?
:::

::: objectives
- Derive a variant easyconfig from the recipe of an installed module.
- Build it into a project prefix with `eb-local` in one job, and read the four lines that say what happened.
- Check the result the way the user will use it, and without any stackhands tool on `PATH`.
- Pack the build, verify it, and import it somewhere else.
- Do each step by hand, and count what the hand version leaves to you.
:::

The eOn episode followed a package nobody had packaged. This one is the common case at a service desk. The stack has GROMACS 2026.4 and PLUMED 2.10.0 as separate modules. A user wants GROMACS that can run PLUMED. Under a "two versions per package" policy a variant with a plugin counts as its own package, so it is not going into the central stack this week. The user has a project directory.

Everything below was run on a production cluster on 10 December 2026. Paths, user names and job numbers are replaced; outputs are otherwise as printed.

## Step 1: is it already there?

```bash
module load EESSI/2026.06
module avail GROMACS PLUMED
```

```output
GROMACS/2026.4-foss-2026.1    PLUMED/2.10.0-foss-2026.1
```

Both exist, and they share a toolchain. Does this GROMACS already talk to PLUMED? PLUMED's own patch list answers for the patch route:

```bash
module load PLUMED/2.10.0-foss-2026.1
plumed-patch -l
```

```output
PLUMED patching tool

Available MD engines:
  gromacs-2022.5
  gromacs-2023.5
  gromacs-2024.3
  gromacs-2025.0
  namd-2.12
  ...
```

PLUMED 2.10 has no patch for GROMACS 2026. It does not need one: since 2025 GROMACS carries its own PLUMED interface and loads the PLUMED kernel at run time. EasyBuild's GROMACS easyblock switches it on with `plumed = 'native'`, and upstream has a recipe that does so for 2025.2 (`GROMACS-2025.2-foss-2025a-PLUMED-2.9.4-native.eb`). So the job is a four-line variant of a recipe the site already trusts.

## Step 2: write the variant

Every installed module keeps the recipe it was built from, under `easybuild/` in its install directory. Start from that, not from a search result:

```bash
src=$EBROOTGROMACS/easybuild
mkdir gmx-plumed && cd gmx-plumed
cp "$src"/*.patch .
cp "$src"/GROMACS-2026.4-foss-2026.1.eb GROMACS-2026.4-foss-2026.1-PLUMED-2.10.0-native.eb
```

Then make the edit. The whole difference:

```diff
 name = 'GROMACS'
 version = '2026.4'
+local_plumedver = '2.10.0'
+plumed = 'native'
+versionsuffix = f'-PLUMED-{local_plumedver}-{plumed}'

 dependencies = [
     ('Python', '3.14.2'),
     ('SciPy-bundle', '2026.05'),
     ('networkx', '3.6.1'),
     ('mpi4py', '4.1.2'),
-    ('HDF5', '2.1.1'),
+    ('PLUMED', local_plumedver),
 ]
```

The version suffix gives the module its own name, so it sits beside the stock GROMACS and never shadows it. The recipe and its three patches are now in one directory, which is all the robot needs.

This step is the same with or without stackhands. Writing the recipe is the judgement; no tool does it for you.

@@REST@@
