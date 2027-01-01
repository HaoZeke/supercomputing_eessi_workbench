# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

- - -
## [v0.7.0](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/v0.6.0..v0.7.0) - 2027-01-01
#### Features
- The site publishes its content policy, preloads fonts and advertises its Markdown guides and discovery endpoints.

#### Documentation
- The Stackhands exercise asks which attempt failed when a warning appears twice. The instructor notes trace the answer through the event, the run receipt and the release history.

#### Bug Fixes
- Each exercise has a single link target in both the learner and instructor editions.
- Pages that offer Markdown send `Vary: Accept` so caches can distinguish the two representations.

- - -
## [v0.6.0](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/v0.5.3..v0.6.0) - 2026-12-31
#### Features
- (**edge**) emit `_routes.json`, harden `_headers` (HSTS preload, COOP, CORP, No-Vary-Search, Content-Signal), and OpenPGP-sign `security.txt` - ([ef0fd3d](https://github.com/HaoZeke/supercomputing_eessi_workbench/commit/ef0fd3d)) - [@HaoZeke](https://github.com/HaoZeke)

- - -
## [v0.4.0](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/7256801984529315511e2aa8e2c2034f8710dc1b..v0.4.0) - 2026-12-31
#### Features
- (**seo**) add AI discovery files, RFC 8288 headers, and SciMap links - ([7256801](https://github.com/HaoZeke/supercomputing_eessi_workbench/commit/7256801984529315511e2aa8e2c2034f8710dc1b)) - [@HaoZeke](https://github.com/HaoZeke)

- - -

## [v0.3.0](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/v0.2.4..v0.3.0) - 2026-12-30
#### Features
- The footer of each page has a small button that turns the count of visits off in that browser and on again.

- - -
## [v0.2.4](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/v0.2.3..v0.2.4) - 2026-12-30
#### Documentation
- The Stackhands lesson shows how to recover a missing input, check two files of the same size and follow a release through promotion.
- The instructor notes distinguish the archive digest, the build receipt and proof of publication.
- The scheduling examples show that both programs use stack fill by default.

- - -
## [v0.2.3](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/v0.2.2..v0.2.3) - 2026-12-26
#### Bug Fixes
- The home page and all eight lessons share a 1200 by 630 pixel preview when linked.
- The lesson build reads accented names in a C locale.
- The command checks cover stack schedule, next and fill.
#### Documentation
- The Stackhands exercises include measured stack sizes, command output and timings for the programs that call stack fill.

- - -
## [v0.2.2](https://github.com/HaoZeke/supercomputing_eessi_workbench/compare/193c12ae332798d4f284c5e1984a59a158505b7e..v0.2.2) - 2026-12-19
#### Bug Fixes
- (**site**) enable Antics client error tracking - ([193c12a](https://github.com/HaoZeke/supercomputing_eessi_workbench/commit/193c12ae332798d4f284c5e1984a59a158505b7e)) - [@HaoZeke](https://github.com/HaoZeke)
#### Documentation
- (**changelog**) add cog section separator - ([0cd6c2d](https://github.com/HaoZeke/supercomputing_eessi_workbench/commit/0cd6c2dac5600c30442025b2336a004d4cb8cb30)) - [@HaoZeke](https://github.com/HaoZeke)

- - -


## [0.2.1] - 2026-12-19

### Security
- Declare explicit least-privilege `permissions` across all 12 GitHub Actions workflows and pin action SHAs (`0760056`).
- Pin the Carpentries workbench container image to `v0.2.9` in `.devcontainer/Dockerfile` and `.github/workflows/docker_build_deploy.yaml`.
- Add `SECURITY.md`, `.editorconfig`, and `cog.toml` for `ttech-standards --strict` compliance.

### Fixed
- Supply `"ORCID iD"` alt text for the Varnish-injected ORCID badge via `scripts/add-alt-html.py` and run it during `tooling/assemble-site.sh`.
- Update `lessons/stackhands/` setup and episode tool tables to the published Stackhands releases (`c566169`).

## [0.2.0] - 2026-12-17

### Added
- Full workshop site and lesson palette themed in Atkinson Hyperlegible.
- Stackhands tooling guides covering `eb-pipeline`, `eb-stack`, `eb-staged-rebuild`, and `zig-common` workflows and per-filesystem Linux kernel primitives.
- Snellius 2026 software stack lesson notes and public URL citations across lessons.

### Fixed
- Keep machine commit hooks off throwaway lesson copies during site builds (`cee9fb5`).

## [0.1.0] - 2026-04-06

### Added
- Initial Carpentries lesson release for Supercomputing with EESSI.
