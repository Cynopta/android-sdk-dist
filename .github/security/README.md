# Release scanning

Run `python3 .github/security/scan.py history` in a full clone. This runs Gitleaks
on Git patches across refs and inspects the tracked checkout, including binary
strings. Historical binary replacements need a separate artifact scan.

Before pushing a release branch or tag, run
`python3 .github/security/scan.py files cynopta-sdk-release.aar`. JitPack repeats
the check before Maven publication. A public Git push already exposes its files.

The scanner needs Python 3.9+, curl and access to GitHub releases. For offline
use, set `GITLEAKS_ARCHIVE` to the matching release tarball. The same SHA-256
check applies. Run `python3 .github/security/test_scan.py` to test the scanner.

Consumers pin this file by commit and SHA-256. Update both pins after reviewing
changes. The required check name is `Gitleaks`.

## Require the check

`required-check.json` is the proposed GitHub organization branch ruleset.
Merging this file does not change settings. Apply it once, after every listed
repository has a passing Gitleaks workflow on its default branch and automated
publishers have switched to checking their exact commit on a staging branch.

From the repository root, an organization owner can create the reviewed rule
with `gh api --method POST orgs/Cynopta/rulesets --input .github/security/required-check.json`.
Check each default branch for the required Gitleaks check from GitHub Actions.
New SDK repositories need the workflow first, then inclusion in the ruleset.
GitHub secret scanning and push protection are separate organization settings.
