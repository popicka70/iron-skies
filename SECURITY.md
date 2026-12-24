# Security Policy
## Supported Versions
Security fixes are applied to the latest release series and the `main` branch. Older releases do not receive backports.
| Version | Supported |
| ------- | --------- |
| `v1.2.x` (latest) | :white_check_mark: |
| `main` (development) | :white_check_mark: |
| `< v1.2.0` | :x: |
## Reporting a Vulnerability
**Please do not report security vulnerabilities through public GitHub issues, discussions, or pull requests.**
Instead, report them privately using one of the following channels:
1. **GitHub Private Vulnerability Reporting (preferred):**
   Open a private advisory at [github.com/popicka70/iron-skies/security/advisories/new](https://github.com/popicka70/iron-skies/security/advisories/new).
2. **Email:**
   Send details to **info@iron-skies.net** with `[SECURITY]` in the subject line.
### What to Include
To help reproduce and resolve the issue quickly, please include:
- **Version / commit:** release tag (e.g. `v1.2.0`) or commit SHA, plus OS and platform (Linux/Windows, client or dedicated server).
- **Affected component:** e.g. multiplayer server/client, installer/asset downloader, OpenTrack UDP listener, replay/preset parser, or SQLite persistence.
- **Reproduction steps:** clear steps, packet/file sample, or proof-of-concept.
- **Impact:** what an attacker could achieve (remote code execution, server crash/DoS, arbitrary file read/write, privilege/admin bypass, etc.).
## Response & Disclosure Process
Iron Skies is maintained as an independent project, and every valid report is taken seriously:
- **Acknowledgement:** within **3–5 business days**.
- **Triage & status update:** within **7 days** with an assessment and expected remediation plan.
- **Coordinated disclosure:** please allow reasonable time to develop, verify, and publish a fix before public disclosure. Credit will be given in the security advisory and release notes unless you prefer to remain anonymous.
## Scope
### In Scope
- **Multiplayer & dedicated server:** ENet/UDP packet handling, server crashes or denial-of-service from malformed traffic, memory/CPU exhaustion, admin/moderation bypasses, authoritative state tampering, and server browser issues.
- **Installers & content tooling:** Windows (`IronSkies-Setup-win-x64.exe`) and Linux (`iron-skies-setup-linux.sh`) installers, `tools/fetch_assets.py`, SHA-256 manifest verification bypasses, path traversal, or command injection.
- **Untrusted file & local network parsers:** OpenTrack UDP head-tracking input, drop-in JSON weather/mission presets, replay files, map editor data, and SQLite world persistence.
- **Build & release pipelines:** supply-chain or workflow vulnerabilities in `.github/workflows/`.
### Out of Scope
- Gameplay bugs, flight-model inaccuracies, rendering glitches, or single-player local modding/cheating (please open a regular [GitHub Issue](https://github.com/popicka70/iron-skies/issues)).
- Vulnerabilities exclusively inside upstream dependencies (Godot Engine, .NET runtime, Jolt Physics, ENet) unless Iron Skies introduces or exposes the flaw—please report those upstream to the respective projects.
- Social engineering, spam, or automated scanner reports without a concrete, reproducible impact.
## Release Verification
Official builds and world `.pck` packs are published exclusively on [GitHub Releases](https://github.com/popicka70/iron-skies/releases) with SHA-256 checksums verified automatically by the Windows/Linux installers and `tools/fetch_assets.py`.
Quick GitHub setup checklist

  

  
In Settings → Code security, enable Private vulnerability reporting so the /security/advisories/new link in the policy works.

  
If you later add a dedicated security@iron-skies.net alias, swap info@iron-skies.net above to use it.

  
If you want me to commit this file to iron-skies on a feature branch (following repo workflow), let me know.
