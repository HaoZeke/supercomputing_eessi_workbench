# Supercomputing with EESSI & stackhands

Eight Carpentries Workbench lessons in this repository, published as one site at <https://supersurf.rgoswami.me/>. A lesson lives in `lessons/<slug>/` and is served at `https://supersurf.rgoswami.me/<slug>/`.

The four-hour Introduction to HPC route is Part I. Parts II and III cover filesystems, data movement, many-task workflows, hybrid MPI/OpenMP jobs, and performance. Part IV (`lessons/stackhands/`, served at `/stackhands/`) shows where stock EasyBuild and EESSI stop, and how the nine [stackhands](https://github.com/stackhands) tools handle each case (`eb-local`, `eessi-arch-guard`, `eb-stack`, `eb-pipeline`, `easybuild-workflow-template`, `eb-staged-rebuild`, `eb-keep-logs`, `rfc9162`, and `zig-common`).

The landing page, the setup page, the commands page, and the instructor page are rendered from `schedule.yaml` and `site_src/` by `tooling/schedule.py`. The published class uses one course-cluster path and starts with Open OnDemand. Alternative site configurations remain in `sites/`; select them explicitly with `SUPERSURF_SITES`.

```sh
pixi run site
pixi run check-site
```

That builds every lesson and writes the combined site to `site/docs/`, including the CNAME `supersurf.rgoswami.me`.

The lesson pages and the course index share one 1200 by 630 pixel preview.
After changing the drawing, run
`rsvg-convert site_assets/preview.svg -o site_assets/assets/preview.png`
and commit both files.

The course text is [sara-nl/introduction-to-supercomputing](https://github.com/sara-nl/introduction-to-supercomputing) and the fork [HaoZeke/introduction-to-supercomputing](https://github.com/HaoZeke/introduction-to-supercomputing). Fundamentals vendors [hpc-intro](https://github.com/carpentries-incubator/hpc-intro) at `7081080674aceeb0a4bc57b9348da22d876af802` (CC-BY 4.0, The Carpentries). How a module is built is [What EasyBuild is doing](https://hpceb.rgoswami.me/).

The one-day lesson that used to sit at the repository root has been replaced by this course. Old episode URLs redirect from the landing-page build.
