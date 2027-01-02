# Development

## Prerequisites

Use the Rust version declared in `Cargo.toml`, CPython 3.11 or newer, and the maturin version required by `pyproject.toml`. Free-threaded builds require CPython 3.14 or newer, as required by PyO3; CI checks 3.14t separately. The Rust dependencies must not compile C or C++ sources; a system linker and the normal Rust target libraries are still needed.

Git is a test reference implementation and fixture-creation tool, not a runtime implementation dependency. Tests must create disposable repositories and isolate inherited Git configuration and environment variables.

GitHub CI setup is authorized for this repository, including pushing the committed project and CI fixes to `origin/main`. Package publication, PyPI interaction, and changes to the upstream Gitoxide remote remain outside the task. Use cached dependencies when practical. For tools whose default cache is outside the writable workspace, choose a task-owned cache under `/private/tmp` or the repository.

## Native upstream integration

The manifest uses the crates.io releases `gix 0.92.0`, `gix-archive 0.41.0`,
`gix-reqwest 0.1.0`, and `gix-testtools 0.24.0`. These releases include the
Python binding prerequisites. [Gitoxide PR #3054](https://github.com/GitoxideLabs/gitoxide/pull/3054)

| Crate | Behavior |
| --- | --- |
| `gix-transport` | Per-client reqwest TLS configuration with cached/lazy initialization and redirect policy. |
| `gix-ref` | Preserve raw reflog message bytes. |
| `gix-submodule` | Query submodule configuration using literal byte names. |

Package builds resolve dependencies from crates.io. The source distribution
builds independently of the developer's sibling checkout.

## Develop against a local Gitoxide checkout

Opt in persistently for Python development builds:

```sh
export GIXPYTHON_GITOXIDE_PATH=/Users/byron/dev/github.com/GitoxideLabs/gitoxide.pygix
python3 etc/build.py
PYTHONPATH=python python3 -m unittest discover -s tests
```

This mode needs Cargo 1.97+ for its separate lockfile. Ordinary builds retain the
Rust 1.95 minimum. `--gitoxide-path PATH` overrides the environment selection;
`--packaged` ignores it and builds the pinned release dependencies. The two flags
are mutually exclusive. Invalid checkouts, older Cargo, and failed builds stop
with an error; they never fall back to release dependencies.

The builder patches Gitoxide crates for that command and compiles directly from
the checkout, including uncommitted edits. It seeds `.cache/gitoxide-local/Cargo.lock`
once from the committed lockfile, then lets Cargo update that development copy.
It does not edit `Cargo.toml`, the committed `Cargo.lock`, or `.cargo/config.toml`.
Only `etc/build.py` (and `just` recipes using it) consumes this selection; direct
Cargo lint/test commands and maturin package builds use release dependencies.

Local `gix.__gix_revision__` reports checkout HEAD. Uncommitted changes are included
in the build but do not change that revision string. Every local invocation reads
HEAD again; Cargo tracks the revision environment value to rebuild provenance
when switching checkouts or returning to packaged mode. Packaged builds report
`f0f84c544e12ec22574c86e959ca62af586acf75`, the `gix/v0.92.0` release commit.

Continue using the local switch for upstream development with compatible crate
versions. The local selector derives patch sources from the manifest. macOS
binary wheels and an independently buildable source distribution remain the
release artifacts.

## Validation

See the [local validation record](docs/validation.md) for tested interpreters,
artifacts, feature selections, and the limits of the checks performed.

The local builder uses Cargo and the selected interpreter directly; it does not query a Python package index:

```sh
python3 etc/build.py
PYTHONPATH=python python3 -m unittest discover -s tests
cargo fmt --all -- --check
cargo clippy --locked --all-targets -- -D warnings
cargo test --locked --lib
```

The `justfile` groups common commands under Development, Tests, and Releases,
following Gitoxide. Run `just` to list them. `just build`, `just test`, `just check`,
`just fmt`, `just unit-tests`, and `just helper-tests` cover the usual development
loop. Set `PYTHON` to select an installed interpreter.
`just test-free-threaded /path/to/python3.14t` builds and tests the free-threaded ABI with `PYTHON_GIL=0`.
The package test also verifies importing the extension keeps the GIL disabled.

To reproduce CI's dependency checks locally, install `cargo-deny` and run
`just deny`. It checks packaged dependencies, regardless of the local Gitoxide
selection.

## Try a published release

With uv installed, open an IPython prompt with `gix` already imported and Tab
completion available, or run a Python command:

```sh
just run-release
just run-release 0.1.0
just run-release latest -c 'import gix; print(gix.__version__, gix.build_features())'
just run-release 0.1.0 /path/to/script.py
```

This recipe downloads the latest compatible stable release, or the given version,
into an isolated uv virtualenv. It refreshes release resolution on each invocation,
uses the installed `PYTHON` interpreter, and requires a matching binary wheel;
it does not build sources or install build tools. Python runs in isolated mode
so inherited `PYTHONPATH` and the checkout's extension cannot shadow the release.
Interactive sessions also install IPython into that virtualenv and skip loading
IPython startup files and configuration. Script and `-c` arguments continue to
use ordinary Python without installing IPython.
Pass `latest` before any Python arguments; set `PYTHON` to an installed
free-threaded interpreter to try its wheel. These commands read PyPI when invoked.
Development builds continue using the local selection described above.

## Integration checks

Use [native cached fixtures](docs/testtools.md) through `gix.testtools` when
tests only inspect stable repositories. Python closures can create fixtures
or post-process scripted fixtures; writable helpers provide disposable copies
for mutations. Do not write into shared read-only fixture directories.

Each new binding should have a focused Python integration check against a disposable repository. Verify errors as well as success, both supported hash kinds, and any meaningful reduced feature configuration. Compare with Git when it provides an appropriate reference result.

Threading checks share repository handles between Python threads and verify actual work with the GIL disabled. Lazy-API checks consume only a prefix and confirm that later results have not been eagerly produced. Long-running operations expose pollable `Progress.snapshot()` and `CancellationToken`; they must propagate Python interruption and release resources when stopped.

Reference-update tests retain an old target, change the reference independently, and verify that the stale update fails. Expected targets must never be re-resolved at mutation time. Preserve the engine's documented transaction guarantees; do not claim stronger atomicity.

## API maintenance

Keep native names and semantics. For example, Rust `Repository::commit()` creates a commit; Python must not reuse that name for a revision lookup. Native object-ID arguments may accept `str`/`bytes` revspecs through a shared private converter, without automatic peeling. Expected old targets in reference comparisons remain captured literal values.

Keep Python type information synchronized with bindings. Distinguish byte content from text, missing values from errors, and lazily yielded results from operations that inherently compute complete outcomes. Document compile-time capability choices without claiming that every enabled Rust feature is already bound.

## CI and artifacts

The GitHub workflows run on pushes to `main` and pull requests targeting `main`, with manual dispatch also available. They use pinned actions, minimal token permissions, and checkouts without persisted credentials. A stable `Tests pass` check collects the required CI results.

Routine CI uses one Apple Silicon runner with C and C++ compilation disabled. It rebuilds the stable-ABI wheel from the source archive once, then installs and tests it on CPython 3.11 through 3.14. The same runner tests free-threaded CPython with the GIL disabled and builds and tests both reduced hash configurations in sequence. Linux and Windows also test free-threaded CPython with the GIL disabled. The manually dispatched artifact and release workflows test the complete set of native macOS wheels, including Intel.

Private repositories run zizmor with workflow annotations instead of code-scanning uploads. CodeQL runs only for public repositories; enabling it here while private requires GitHub Advanced Security and an update to its job condition.

The artifact workflow builds macOS 11+ candidates for Apple Silicon and Intel, for both the stable and free-threaded ABIs. It does not upload to PyPI, create a GitHub release, or change package/account settings. Ordinary CPython and free-threaded CPython require their respective ABI configurations. Linux and Windows CI provide portability checks only. They are not supported release platforms. Each release wheel is built from the source archive and tested after installation. See [RELEASING.md](RELEASING.md) for the separate manual publishing workflow and required account setup.


## Feature selections

Gitoxide uses pure Rust Sirocco for object compression and decompression in all
builds, including reduced configurations. Compressed archive formats also use
Rust compression.

`max-pure` is the default aggregate. The independently selectable groups are declared in `Cargo.toml`; dependent features enable their required native capabilities automatically. Parallelism is unconditional. Select at least one of `sha1` and `sha256`. `signing` enables native signing configuration and execution without requiring network support. `http` adds the blocking HTTP transport, and `https` adds the pure Rust TLS provider. The maturin configuration enables `abi3` by default for ordinary CPython. PyO3 ignores that feature on free-threaded interpreters and builds their version-specific ABI instead.

```sh
python3 etc/build.py --no-default-features --features sha1
python3 etc/build.py --no-default-features --features sha256,revision,index
CC=/usr/bin/false CXX=/usr/bin/false CARGO_TARGET_DIR=target/no-c cargo build --locked
```

The last command performs a fresh build with C and C++ compilation disabled; it still uses the system linker. Graviola supports selected x86-64 and AArch64 CPU features; unsupported hardware receives a clear HTTPS configuration error before a provider operation. Builds without HTTPS do not need that provider.

## Local wheels

With maturin installed, these commands create local candidates without a Python index:

```sh
maturin build --locked --release --out dist --interpreter python3
maturin build --locked --release --out dist --interpreter /path/to/python3.14t
maturin sdist --out dist
```

Install a matching wheel into a disposable environment with `uv pip install --no-index --no-deps`, then run the test suite without `PYTHONPATH=python`. Rebuild the wheel from the unpacked sdist to verify its support files and independent dependency resolution. The artifact workflow automates these checks. The stable ABI and free-threaded ABI are separate compatibility contracts; a wheel filename and successful import on one interpreter do not validate another ABI.
