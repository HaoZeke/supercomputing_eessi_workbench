# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/).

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
