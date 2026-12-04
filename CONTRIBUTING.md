# Contributing to fastmc-geant4

Questions, bug reports and suggestions are welcome as GitHub issues.

## Changes

- One branch per piece of work, then a pull request against `main`. `main` is protected:
  nothing is pushed to it directly, and a pull request is merged only when its checks pass.
  The branch is deleted when the pull request is merged (automatic on GitHub).
- Keep a pull request to one subject. Describe what changes and how it was tested.
- Every implementation step ends with an automated test; a new feature comes with its test.
- Each weight factor is stored separately in the output, so it can be checked on its own.
  Keep it that way.

## Checks on every pull request

| Check | What it runs |
| --- | --- |
| `docs` | `mkdocs build --strict` and a scan of the docs for secrets |
| `python` | `pytest tests/python` (no Geant4 needed) |
| `build-quick` | build with Geant4 from conda-forge and `ctest -L quick`, in parallel (about 3 minutes); passes at once when only documentation changed |

The whole suite runs every night and on demand (workflow `full`, Actions > full > Run workflow).

Locally:

```bash
conda env create -f environment.yml
conda activate fastmc
cmake -S . -B build -G Ninja && cmake --build build
ctest --test-dir build -L quick -j 4 --output-on-failure   # the quick tests, as in CI
ctest --test-dir build -j 4 --output-on-failure          # all tests (about 20 minutes with -j 4)
pytest tests/python
mkdocs build --strict
```

Run the full suite when the kernel or the physics in C++ changes.

## Releases

Version numbers follow semantic versioning. A release is a GitHub release with a tag `vX.Y.Z`;
Zenodo archives it and gives it a DOI. Before a release: update `CHANGELOG.md`, the version in
`CMakeLists.txt` and `CITATION.cff`.

## Licence

By contributing you agree that your contribution is distributed under the BSD 3-Clause
License of this repository.
