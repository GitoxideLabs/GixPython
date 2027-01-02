---
name: gixpython-release-full-auto
description: Use issue-full-auto to update GixPython to the latest stable published gix crate once a compatible gix-testtools release is available, prepare the local release commit, and hand off publishing instructions. Use for GixPython releases driven by a Gitoxide dependency update.
---

# GixPython Release Full Auto

## Run `issue-full-auto` locally

Read [agents.md](../../../agents.md), [DEVELOPMENT.md](../../../DEVELOPMENT.md), and [RELEASING.md](../../../RELEASING.md). Load and invoke the installed `$issue-full-auto` skill with the user's request and the release requirements below as its plain-text report. Use its starting-worktree safeguards, local fix and validation workflow, Codex-authored commits, and one review per commit. Use its Tix instructions only in a Tix-managed checkout where they preserve this repository's published history.

This release workflow replaces the parent's issue lookup, GitHub authentication and push preflight, PR, CI follow-up, and completion steps. Confirm the checkout targets `GitoxideLabs/GixPython`. Use existing tests and the compatibility checks below for dependency-only changes. Use the parent's test-first approach for behavior fixes that need a new regression. End the run at reviewed local commits and the maintainer handoff. Leave tagging, pushing, GitHub Actions dispatch, and publication to the maintainer.

## Resolve the release inputs

- Check fresh crates.io metadata for the highest stable, non-yanked `gix` release. Use published crate manifests and source to find a `gix-testtools` release that works with it. Resolve the actual versions together in Cargo and inspect the dependency graph, including the matching `gix-archive`, transport, and tempfile crates where applicable.
- Check native fixture signal handling in both the packaged build and the supported local-checkout mode. `cargo tree --locked -i gix-tempfile@VERSION` shows which crates use each registry. The `fixture-tempfile` alias and second `Mode::None` registration in `src/testtools.rs` were added for separate native signal registries. The new pair must preserve Python's signal handlers through shared native setup or an upstream API. Remove the redundant alias and setup if present. Judge other duplicate versions by their effects on compatibility and builds.
- Keep Cargo resolution probes disposable. If fresh registry metadata is unavailable, stop and report that the latest release could not be verified. If no published fixture crate works with the newest `gix` without a dependency patch, vendoring, a Git pin, duplicate signal setup, or reduced fixture coverage, stop before editing release files and report the candidate versions and what needs to change upstream.

## Update and validate the bindings

- Read the changes since the locked `gix` version. Update the necessary crates and lockfile entries, preserving unrelated pins and the command-local Gitoxide development mode. Release dependencies must resolve from crates.io with the pure Rust feature set. Adapt to native API changes with the smallest coherent diff, preserving Python behavior where possible. Add a focused regression for newly observed behavior that existing tests miss.
- Set packaged `gix.__gix_revision__` in `build.rs` to the published crate's source revision from `.cargo_vcs_info.json`, or confirm it against the upstream release tag. Update the upstream integration, API coverage, and validation records as applicable. If the minimum Rust version changes, align `Cargo.toml`, the explicit CI toolchain, and the release documentation.
- Run the focused checks first, including the fixture and Python signal-handler tests. Validate the locked packaged extension with C and C++ compilation disabled. Use `etc/build.py --packaged` for Python builds, then run the integration suite. Exercise ordinary `abi3`, free-threaded CPython with `PYTHON_GIL=0`, the shared-repository threading tests, and the reduced feature selections in [CI](../../../.github/workflows/ci.yml). Run Rust formatting, Clippy, unit, helper, and dependency policy checks. Record the checks run, including any unavailable interpreter, hardware, or toolchain.
- Commit the dependency update with its binding changes, tests, and docs using the parent's local commit and review steps. Keep each commit buildable on its own. Address substantive findings with follow-up commits and rerun affected checks. Report unavailable review tooling.

## Prepare the GixPython release

- Determine the GixPython version from the user's request or the changes since the most recent GixPython release tag and the repository's version history. Check that the version has no existing release tag. If the dependencies are current and that release is already prepared, verify it and hand off the existing commit.
- Align the package version in `Cargo.toml`, its root entry in `Cargo.lock`, and `tests/test_package.py`. Cargo supplies Python's version. Add the dated section in `CHANGELOG.md`, retain `Unreleased`, and update the release guide, implementation status, and local validation record.
- Run `just helper-tests` and `python3 etc/check_release.py --tag v<VERSION>`. Where local tooling permits, build the macOS candidates from the source archive and test the installed wheels offline. Validate the complete set with `python3 etc/check_release.py --tag v<VERSION> --dist <release-dir>` when it contains the four wheels and the source archive. Record any matrix checks still due on native CI. Address reproducible in-scope failures before treating the release as prepared.
- Commit the version and release notes as ``Prepare `GixPython VERSION` for release``, with validation in the body. Verify and review this commit using the same procedure as the dependency update. Preserve existing tags and published history.

## Hand off to the maintainer

Report the release commit, selected crate versions, local validation, and remaining checks. Give the following sequence with the tested ref, actual version, and tag filled in. Use the `gh workflow run`, `git tag`, and `git push` commands in [RELEASING.md](../../../RELEASING.md#prepare-and-inspect).

1. Confirm the changelog date, land the release commit, and wait for CI. Run `release.yml` on the branch containing that commit with `publish=false`.
2. Inspect the tested source archive and the four wheels for Apple Silicon and Intel, each with ordinary and free-threaded CPython.
3. Create and push the annotated version tag on the tested commit. Run `release.yml` from that tag with `publish=true`. Inspect the tagged run's artifacts before approving the `pypi` environment for Trusted Publishing.
4. Verify installation from PyPI on both architectures and interpreter kinds, including import with the GIL disabled on free-threaded CPython.
