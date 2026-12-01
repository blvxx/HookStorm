# Publishing HookStorm to PyPI

HookStorm has published GitHub alpha pre-releases through **0.1.0a2**. The matching wheel and source archive are attached to the GitHub Releases. **PyPI publication has not been enabled.** The current package version is recorded in `pyproject.toml` and `src/hookstorm/__init__.py`; never reuse an old release tag for a new build.

## One-time account setup

Before the first PyPI upload:

1. Confirm that the `hookstorm` project name is available and that the intended PyPI account will own it. A pending publisher does not reserve a project name.
2. Sign in to PyPI and add a pending Trusted Publisher with:
   - PyPI project name: `hookstorm`
   - Owner: `blvxx`
   - Repository: `HookStorm`
   - Workflow filename: `release.yml`
   - Environment: `pypi`
3. In GitHub repository settings, create the `pypi` environment and configure appropriate deployment protection / required reviewers.
4. Verify that the publisher owner, repository, workflow filename, and environment match exactly.

Do not store a long-lived PyPI API token in GitHub secrets. The release workflow uses GitHub Actions OIDC and gives `id-token: write` only to the publishing job.

## Release procedure

1. Merge the reviewed release-scope changes into `main`.
2. Confirm the full CI matrix and webhook integration workflow pass on the exact intended release commit.
3. Confirm `pyproject.toml`, `src/hookstorm/__init__.py`, and the changelog all contain the same version.
4. Confirm the scaffolded workflow install pin matches the reviewed HookStorm commit.
5. Create an annotated tag `v<version>` on that reviewed `main` commit. The tag must match the package version exactly (for example, version `0.1.0a3` requires tag `v0.1.0a3`).
6. Create a GitHub Release from that tag, mark it as a pre-release while the package remains alpha, and include the matching changelog notes.
7. Publish the GitHub Release. This triggers `.github/workflows/release.yml`.

Before publishing, use **Actions → Release → Run workflow** on the reviewed branch to exercise the build-only checks. Manual dispatch validates and attaches distributions to an existing GitHub Release; it does not publish to PyPI.

The release workflow verifies that the tag points to a commit reachable from `main`, that the tag matches the project version, and that the GitHub pre-release flag agrees with the PEP 440 version. It then runs lint and tests, builds the wheel and source distribution, validates them with Twine, and smoke-tests clean installations. A separate least-privilege job attaches those exact validated artifacts to the GitHub Release.

## Enable PyPI publication only after ownership is verified

The PyPI job is disabled by default. It runs only for a published GitHub Release when the repository Actions variable `PUBLISH_TO_PYPI` is exactly `true`.

Set that variable only after:
- the `hookstorm` project name and ownership are confirmed;
- the Trusted Publisher is configured and verified;
- the `pypi` GitHub environment exists with suitable protection;
- the exact release commit and artifacts have passed all gates.

If these prerequisites are not ready, leave the variable unset or set it to `false`. GitHub Release assets can be published without enabling PyPI.

## Post-publication verification

In a fresh virtual environment, install the exact version that was published and verify:

~~~bash
python -m pip install --pre --upgrade hookstorm
hookstorm --version
python -m pip show hookstorm
~~~

Also verify the PyPI project page, wheel and source archive, provenance / attestations, release notes, and installation instructions.

## Official references

- [Create a new PyPI project with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
- [Configure a Trusted Publisher for an existing project](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)
- [Publish with a Trusted Publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/)
- [PyPA GitHub Action for PyPI publishing](https://github.com/pypa/gh-action-pypi-publish)
