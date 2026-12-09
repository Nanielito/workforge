---
name: verify-workforge-release
description: Verify an exact published WorkForge version, its expected changes, matching GitHub and PyPI artifacts, and an isolated CLI smoke check.
---

# Verify a published WorkForge release

1. Use the requested `X.Y.Z` and corresponding `vX.Y.Z` tag. Check the tag's commit in `nanielito/workforge`, the GitHub Release for that exact tag, and the exact PyPI release at `https://pypi.org/pypi/workforge/X.Y.Z/json`. Reuse supplied evidence when it identifies the same version. Check expected changes in the tagged tree or commit history. For a skill, inspect `skills/<name>/SKILL.md` at that tag and verify the promised behavior.
2. Compare the attached GitHub wheel and source distribution with the PyPI files by filename and SHA-256. Use published digests when available or hash the exact downloaded files in a temporary directory. Use uploaded GitHub release assets for the comparison. Label unequal hashes as a mismatch, an absent counterpart as missing, and an inaccessible digest or file as unavailable. Inspect the source archive's member names for unexpected files, real `.env` files, or generated workspace output. Report suspect paths without opening credentials.
3. Follow the [release smoke checks](https://github.com/Nanielito/workforge/blob/main/docs/distribution.md#verify-the-release). In a clean temporary environment, install `workforge==X.Y.Z` from PyPI, verify its installed package metadata, run `workforge --help`, then run `workforge preview <requirements.md> --workspace <workspace>` against a credential-free example from the tag. Keep the package, example and any output in the temporary environment. If a check cannot run, report what prevented it.
4. Report the tag and commit, expected changes, each artifact result, and smoke-check results with links or commands. Distinguish confirmed absence, unavailable evidence, and failed checks. Keep publication and existing installations unchanged.
