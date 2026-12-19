# Security Policy

Security fixes for [HaoZeke/supercomputing_eessi_workbench](https://github.com/HaoZeke/supercomputing_eessi_workbench) follow coordinated vulnerability disclosure.

## Supported versions

Security fixes apply to the latest tagged release (`vX.Y.Z`) on `main`.

## Trust boundaries

- The published site is static lesson HTML. Lesson examples are training material, not credentials and not a production scheduler configuration.
- GitHub Actions tokens, deploy tokens, and cache credentials stay in repository secrets. Do not commit them.
- Treat release tags and the pinned workbench image tag as part of the supply-chain surface.

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Email the maintainer privately at [rgoswami@ieee.org](mailto:rgoswami@ieee.org) with the affected version/tag or commit SHA, a minimal reproducer, and the observed impact. Do not include credentials or private site configuration.

## Response targets

- **Acknowledgment:** within 2 business days
- **Initial triage and severity assessment:** within 5 business days
- **Critical / High vulnerabilities:** patched, tagged (`security(...)`), and documented in `CHANGELOG.md` as a top priority
- **Medium / Low vulnerabilities:** scheduled into the next maintenance release and documented in `CHANGELOG.md`

## Safe harbor

Good-faith security research that avoids degrading service availability or exfiltrating user data will not face legal action.
