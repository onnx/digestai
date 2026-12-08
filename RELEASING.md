<!-- Copyright (c) ONNX Project Contributors -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# Releasing DigestAI

## One-time PyPI setup

Track account ownership and publishing access in [issue #30](https://github.com/onnx/digestai/issues/30).
An authorized PyPI maintainer must configure the project (or a pending publisher)
with these GitHub Trusted Publisher values:

- Owner: `onnx`
- Repository: `digestai`
- Workflow filename: `release.yml`
- Environment: `pypi`

Create the GitHub `pypi` environment with the desired release reviewers and tag
restrictions. Once access is verified, set the repository Actions variable
`PYPI_PUBLISH_ENABLED` to `true`. No stored PyPI API token is required.
Until then, release builds and GitHub downloads work, and PyPI publishing is skipped.

## Prepare and verify a release

Develop and prepare candidates on `main`; a separate release branch is not needed.
Tags use `vX.Y.ZrcN` for candidates and `vX.Y.Z` for final releases. A candidate
version is a distinct package version: never reuse or move a published tag.

1. Merge the release fixes and require successful CI, including the installed-wheel
   and Windows executable checks.
2. Choose an unused version, update `project.version` in `pyproject.toml`, refresh
   `pixi.lock` with `pixi lock`, and update the release badge and `CHANGELOG.md`.
   Include supported Python versions and user-visible changes in the notes.
3. Merge those changes to `main` and create a matching `v<version>` tag at the
   tested `main` commit, such as `v1.3.0rc1` for a candidate.
   The release workflow rejects a tag that does not match the package version.
4. Run **Release artifacts** manually for that tag for a rehearsal. This builds,
   tests, and uploads workflow artifacts without creating a release or publishing
   to PyPI. Inspect the wheel, sdist, and Windows ZIP; manually exercise the GUI
   with a representative model, dynamic inputs, and a multi-model folder.
5. To publish a candidate, mark its GitHub Release as a prerelease. When PyPI
   publishing is enabled, publishing a prerelease also uploads that candidate to
   PyPI. Alternatively, use the manual rehearsal without publishing.
6. Merge candidate fixes into `main`, increment the candidate version and repeat.
   Once ready, merge the final version (without `rcN`) to `main`, create its
   matching tag, and publish a GitHub Release with the prepared release notes.
   This triggers fresh builds and tests, attaches the Python distributions,
   `digestai-windows-x64.zip`, and `SHA256SUMS.txt`, then publishes to PyPI if enabled.
   Approve the `pypi` environment job if environment protection requires it.
7. Confirm the release downloads work. If PyPI is enabled, install the exact new
   version into a clean environment with `python -m pip install digestai==<version>`
   and launch `digest`.

Python wheels are built from the sdist and tested outside the checkout. GUI tests
use a deterministic similarity fixture; manually check real similarity analysis
as well. The Windows smoke test verifies startup, not every GUI interaction.

## Retry and recovery

Inspect failed Actions logs before retrying. GitHub assets are replaced on a rerun;
PyPI does not allow replacing an uploaded version. If PyPI upload succeeded, rerun
only failed jobs rather than the successful publishing job. Ship a new version to
correct published package contents. Do not move a released version tag.
