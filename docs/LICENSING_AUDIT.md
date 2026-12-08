# HookStorm Preliminary Licensing Audit

**Audit date:** 7 December 2026  
**Repository snapshot:** main at commit bdbc9575615917eb08a9c40e1b64e71fded59f8e  
**Scope:** visible GitHub authorship history, repository contribution policy, tracked files, declared Python dependencies, CI/build tooling, and desktop packaging.  
**Status:** preliminary engineering audit — not a legal opinion, complete software-composition analysis, or proof of exclusive ownership.

## 1. Executive result

The repository history currently shows no external human GitHub contributor in the commit and pull-request metadata reviewed. The Community code is consistently declared under MIT. This is a useful starting point for an open-core product, but it does not yet establish a complete chain of title.

The Python runtime dependencies directly declared in pyproject.toml that were checked have MIT or BSD-family licenses. Two desktop build components need special attention before a proprietary desktop distribution is offered:

- **PySide6 / Qt for Python:** LGPLv3/GPLv3 or Qt commercial licensing. The Windows build currently collects the PySide6 and Shiboken distributions broadly. The exact Qt modules included in the executable and the applicable obligations need a release-specific review.
- **Inno Setup:** the Windows workflow invokes the Inno Setup compiler. Its publisher currently asks commercial users to purchase a license and states that CI use of the compiler counts as use. This should be budgeted and confirmed before commercial installer production.

The dependency review is not complete because the repository has no dependency lockfile, resolved environment manifest, SBOM, or third-party notices inventory. The focused Windows artifact also contains two differently named OpenSSL-style DLL pairs with distinct hashes, while only HookStorm, Click and Pluggy `.dist-info` license metadata directories are present in the ZIP. Their exact provenance/version/license mapping remains open. The transitive dependency graph therefore cannot be certified from pyproject.toml or the bundled ZIP metadata alone.

## 2. GitHub authorship and contribution history

The following counts were collected from the default-branch GitHub API history on the audit date:

| Evidence | Observed result |
|---|---:|
| Commit records reviewed | 470 |
| Commit author blvxx | 469 |
| Commit author dependabot[bot] | 1 |
| Pull requests reviewed | 195 |
| Pull-request author blvxx | 189 |
| Pull-request author dependabot[bot] | 6 |
| Co-authored-by trailers found in reviewed commit messages | 0 |
| Signed-off-by trailers found in reviewed commit messages | 0 |

No other human GitHub login appeared as a commit author or pull-request author in the records reviewed. GitHub's web-flow committer identity appears on merge commits; that is GitHub's merge machinery and does not, by itself, identify another code author.

### What this supports

- The visible default-branch history is strongly consistent with blvxx being the primary human developer.
- The other recorded automation contributor is Dependabot, which submits dependency-update changes.
- The current CONTRIBUTING.md says contributions are provided under MIT.

### What this does not prove

GitHub metadata alone cannot prove that every line was originally written by one person or that no third-party rights attach to any part of the repository. It does not answer whether:

- code, documentation, examples, or assets were copied from external sources;
- any code was created as part of employment, client work, or a contractor arrangement;
- an external contributor supplied code outside GitHub PRs;
- AI-generated output contains protectable third-party material or has copyright status that needs separate assessment in the relevant jurisdiction;
- any separate written agreement assigns or licenses rights to the project owner.

The repository does not currently contain a CLA, copyright-assignment agreement, or DCO policy. Do not treat the product-owner field or GitHub commit author metadata as a substitute for those documents.

## 3. Copyright and contribution notices

The root LICENSE currently contains:

    Copyright (c) 2026 HookStorm Contributors

The authors field in pyproject.toml also says HookStorm Contributors, while the roadmap names blvxx as product owner.

This is not automatically an invalid arrangement, but it is imprecise. Before replacing the generic notice with an individual's name or an entity name:

1. confirm who owns or is authorized to license the code and assets;
2. check for work created under employment, client, or contractor terms;
3. review third-party and AI-assisted source provenance;
4. decide whether the existing HookStorm Contributors notice should remain or be changed based on evidence;
5. preserve the MIT notice on all already-published releases and distributed copies.

**No copyright notice, license, author metadata, or release metadata was changed during this audit.**

## 4. Declared dependency and tooling inventory

The table below reflects the dependency declarations and build workflows in the repository at the audit snapshot. It records upstream license information checked for the named projects; it is not a resolved transitive SBOM.

| Component | Where it is declared or used | Upstream license information checked | Preliminary note |
|---|---|---|---|
| HTTPX | Runtime dependency | BSD-family | Preserve upstream notices when redistributing |
| HTTPcore | Runtime dependency | BSD 3-Clause | Preserve upstream notices |
| PyYAML | Runtime dependency | MIT | Preserve upstream copyright and license notice |
| idna | Runtime dependency | BSD 3-Clause | Preserve upstream notices |
| pytest | Development / test extra | MIT | Development dependency |
| Ruff | Development extra / CI lint | MIT | Development dependency |
| build | Development extra / package build | MIT | Build tool |
| MCP Python SDK (mcp[cli]) | Optional MCP extra | MIT | Optional feature dependency |
| setuptools | PEP 517 build-system requirement | MIT | Build dependency |
| wheel | PEP 517 build-system requirement | MIT | Build dependency |
| PySide6 / Shiboken6 | Optional desktop extra and Windows bundle | LGPLv3/GPLv3 or Qt commercial licensing | **High-priority desktop distribution review** |
| PyInstaller | Windows desktop build workflow | GPL-2.0-or-later with bootloader exception; some files Apache-2.0 | Its bootloader exception permits bundling commercial applications, subject to all bundled dependency licenses; modifications to PyInstaller itself remain under its applicable license |
| Inno Setup | Windows installer compiler in CI | Inno Setup's own license and commercial-use policy | **Check commercial-use terms and CI compiler licensing before paid installer releases** |
| GitHub Actions: checkout, setup-python, upload-artifact, download-artifact | CI / release workflows | MIT for the checked upstream action repositories | Workflow references are pinned to full commit SHAs |
| Dependabot | Weekly pip and GitHub Actions update checks | GitHub service | Configuration is present; it is not a runtime dependency |

### Qt / PySide6 — desktop release gate

The project declares PySide6 >=6.8,<7 as an optional desktop dependency. The original v0.1.0a5 review artifact was built with package-wide `--collect-all PySide6 --collect-all shiboken6`, which copied many unrelated bindings/plugins and known GPL-only Qt 6.12 components. The artifact-derived evidence is recorded in [WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md).

PR #219 is now merged in main as `9cdb327cf27a8c219aa492ddd54c58c9094a0d18`. The focused implementation uses import-driven Qt collection plus HookStorm-only QtQml/QtGui hooks. The detailed artifact scan from run [48116223934](https://github.com/blvxx/HookStorm/actions/runs/48116223934) measured a reduction from 4,111 to 447 entries and from 61 Python modules / 152 Qt DLLs to 13 modules / 19 Qt DLLs; the QML tree was absent and the targeted Qt 6.12 GPL-only filename audit reported zero matches. The rebased PR build [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361) also passed the same targeted Qt audit, packaged executable checks, installer compilation and artifact upload. This is a merged packaging improvement, not a public desktop release or legal clearance.

Qt for Python is offered under LGPLv3/GPLv3 and Qt commercial licensing. Some Qt modules are GPL-only for open-source distributions. Qt's own guidance explains that LGPL use can allow an application to remain proprietary only if the LGPL obligations are met; these include providing the corresponding source for the LGPL libraries and preserving the user's rights to replace/relink the libraries. The precise obligations depend on the exact modules and how the application is packaged.

The focused candidate contains two OpenSSL version families: strings in `libcrypto-3-x64.dll` identify 3.5.9 (with a matching 3.5.9 build-path marker in `libssl-3-x64.dll`), while `libcrypto-3.dll` identifies 3.0.16. Their exact package provenance, loading relationship and license/notice mapping remain open. Only HookStorm, Click and Pluggy `.dist-info` license metadata directories were found in the ZIP; no PySide6/Shiboken6/Qt distribution license metadata was present. A filename scan did not find common FFmpeg DLL names, but it does not rule out statically linked or embedded third-party code. See the exact observations in [WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md).

Before distributing a proprietary HookStorm desktop binary:

1. inspect the actual PyInstaller bundle and identify every Qt/PySide/Shiboken module and plugin included;
2. avoid collecting GPL-only Qt modules unless the application is intentionally distributed under compatible GPL terms or a commercial Qt license covers the relevant modules;
3. determine whether the chosen LGPL route satisfies the replacement/relinking, notice, source availability, and reverse-engineering requirements for the actual Windows package;
4. include required third-party license texts and notices in the installer/application;
5. obtain qualified legal review of the final bundled artifact, or use the appropriate Qt commercial distribution and license.

Do not assume that the MIT license on HookStorm automatically applies to PySide6, Qt, or Shiboken.

### PyInstaller

The PyInstaller license documentation describes GPL 2.0 with a bootloader exception and Apache-licensed files. The exception permits the compiled bootloader to be embedded in and distributed with a commercial application without imposing PyInstaller's GPL on the application merely because it was bundled. That does not remove obligations from other libraries included in the executable. Do not modify PyInstaller's own GPL-covered source unless the distribution consequences have been reviewed.

### Inno Setup

The Windows workflow invokes the Inno Setup compiler in CI to produce HookStorm-Setup installers. The current Inno Setup publisher asks commercial users to purchase a license. Its purchase FAQ says the request is not strictly mandatory, defines commercial users using a revenue threshold, and says compiler use in CI is still considered use; it recommends at least a single-user license for such CI use.

This is a vendor commercial-use policy rather than an MIT/BSD dependency. Record it in the commercial launch budget and re-check the publisher's current terms before commercial distribution.

## 5. Reproducibility and SBOM gaps

The repository tree reviewed contains:

- no uv.lock, poetry.lock, Pipfile.lock, or equivalent resolved dependency lockfile;
- no requirements*.txt lock export;
- no SPDX or CycloneDX SBOM, or other machine-readable dependency inventory;
- no root THIRD_PARTY_NOTICES.md or consolidated notices directory.

The project specifies version ranges in pyproject.toml and the workflows install packages from those ranges. Dependabot is configured for weekly pip and GitHub Actions updates. The CI and release workflows pin GitHub Actions references to full commit SHAs, which is a positive supply-chain practice.

Without a locked resolution, the exact transitive dependencies installed in each environment can vary over time. The inventory above therefore covers declared direct dependencies and selected build tools only; it is not a complete audit of every transitive package or binary bundled by PyInstaller.

## 6. Tracked assets and repository scan

The recursive Git tree snapshot contained 166 entries and one standalone vector graphic, docs/webhook-test-lifecycle.svg. No tracked font files, video files, executable binaries, or vendored dependency directory appeared in that snapshot.

This is a useful repository-level signal, not proof that all text, diagrams, examples, or generated content are original. The origin of the SVG and any copied snippets/examples should be confirmed by the project owner before claiming exclusive rights.

## 7. Recommended actions before proprietary distribution

| Priority | Action | Why |
|---|---|---|
| P0 | Confirm code and asset provenance, including employment/client/contractor obligations and AI-assisted source | Git history does not prove legal ownership |
| P0 | Complete the component-level PySide6/Qt/native dependency map and choose an LGPL-compliant or commercial Qt distribution path | Focused collection is merged, but licensing and notice obligations remain unresolved |
| P0 | Review the current Inno Setup commercial-use policy and license CI use when the product becomes commercial | The workflow runs the compiler |
| P1 | Generate a resolved lock/export for core, MCP, and desktop environments | Makes the dependency set auditable and reproducible |
| P1 | Generate a CycloneDX or SPDX SBOM for release artifacts | Captures direct and transitive packages with versions and license metadata |
| P1 | Add THIRD_PARTY_NOTICES.md and include required license texts in desktop/package distributions | Makes redistribution notices explicit |
| P1 | Review all PyInstaller-collected files and bundled native libraries | A Python package manifest does not describe the complete desktop bundle |
| P2 | Decide whether to adopt a CLA for future contributions intended for dual licensing | Current MIT contribution terms do not grant an unrecorded proprietary relicensing right |
| P2 | Check HookStorm name/logo/domain availability and define a brand-use policy | Copyright license and trademark/brand rights are separate |

## 8. Current audit status

| Area | Result |
|---|---|
| Public Community license | MIT confirmed in LICENSE, pyproject.toml, and README |
| Visible GitHub authorship | No external human author found in the records reviewed; legal chain of title remains unconfirmed |
| Contribution/relicensing terms | MIT contribution statement present; no CLA/DCO policy found |
| Direct Python dependency licenses | Preliminary review completed for declared direct dependencies and selected tools |
| Transitive Python dependencies | Not complete — no locked resolution or SBOM |
| Desktop Qt bundle | Focused import-driven packaging merged in PR #219; targeted Qt 6.12 GPL-only filename audit and packaged runtime smoke checks pass. Full component/license map, LGPL compliance route, third-party notices and clean-machine lifecycle checks remain open |
| PyInstaller | Bootloader exception reviewed; bundled dependency licenses remain applicable |
| Inno Setup | Commercial-use policy identified; purchase/CI status not confirmed |
| Brand/trademark | Not searched or legally cleared |
| Copyright notice | Left unchanged pending rights-owner confirmation |

**Overall conclusion:** the MIT Community model is workable as a product direction, but the repository is not yet ready to claim that all rights and redistribution obligations for a proprietary desktop/Enterprise distribution have been cleared. Keep MIT for the existing public Community code, complete the P0 checks, and produce a release-specific SBOM/notices package before offering a paid binary.

## 9. Sources

### Repository evidence

- [Commit history](https://github.com/blvxx/HookStorm/commits/main/)
- [Pull request history](https://github.com/blvxx/HookStorm/pulls?q=is%3Apr)
- [LICENSE](../LICENSE)
- [CONTRIBUTING.md](../CONTRIBUTING.md)
- [pyproject.toml](../pyproject.toml)
- [Dependabot configuration](../.github/dependabot.yml)
- [CI workflow](../.github/workflows/ci.yml)
- [Windows desktop build workflow](../.github/workflows/windows-desktop.yml)
- [Focused Qt artifact comparison and CI evidence](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md#8-focused-desktop-packaging-candidate--8-december-2026)
- [Artifact-derived Windows bundle inventory](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md)

### Upstream dependency and tooling licenses

- [HTTPX license and dependencies](https://github.com/encode/httpx)
- [HTTPcore license](https://github.com/encode/httpcore/blob/master/LICENSE.md)
- [PyYAML license](https://github.com/yaml/pyyaml/blob/main/LICENSE)
- [idna package license metadata](https://pypi.org/project/idna/)
- [pytest license](https://github.com/pytest-dev/pytest/blob/main/LICENSE)
- [Ruff license](https://github.com/astral-sh/ruff)
- [build project license metadata](https://github.com/pypa/build/blob/main/pyproject.toml)
- [MCP Python SDK license](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE)
- [setuptools license](https://github.com/pypa/setuptools/blob/main/LICENSE)
- [wheel license](https://github.com/pypa/wheel/blob/main/LICENSE.txt)
- [Qt for Python license overview](https://doc.qt.io/qtforpython-6/)
- [Qt commercial use](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt licensing obligations](https://www.qt.io/development/open-source-lgpl-obligations)
- [PyInstaller license and bootloader exception](https://www.pyinstaller.org/en/stable/license.html)
- [Inno Setup purchase and commercial-use guidance](https://jrsoftware.org/inno-setup/purchase)
- [GitHub Actions checkout license](https://github.com/actions/checkout/blob/main/LICENSE)
- [GitHub Actions setup-python license](https://github.com/actions/setup-python/blob/main/LICENSE)
- [GitHub Actions upload-artifact license](https://github.com/actions/upload-artifact/blob/main/LICENSE)
- [GitHub Actions download-artifact license](https://github.com/actions/download-artifact/blob/main/LICENSE)

---

This audit should be refreshed when dependency ranges, packaging strategy, PySide6 modules, build tooling, or the contributor policy changes.


## 10. Repository-specific recheck — 8 December 2026

This update checks the current Windows desktop build workflow against the current upstream Qt and Inno Setup guidance. It narrows the audit findings; it does **not** close Gate 0 or constitute legal advice.

### Windows desktop / PySide6 bundle

The current [Windows desktop workflow](../.github/workflows/windows-desktop.yml) installs the optional desktop extra and uses import-driven Qt collection with HookStorm-only QtQml and QtGui hooks:

~~~powershell
python -m PyInstaller --noconfirm --clean --windowed --onedir --name HookStorm --additional-hooks-dir packaging/pyinstaller-hooks --collect-all hookstorm packaging/desktop_entry.py
~~~

The focused packaging implementation was merged in [PR #219](https://github.com/blvxx/HookStorm/pull/219). It keeps the standard QtWebEngine hook, omits the unused full QML import tree and the unused virtual-keyboard plugin, and has passed the targeted Qt 6.12 GPL-only filename audit plus packaged executable smoke tests and installer compilation. The original-to-focused artifact comparison is recorded in [WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md).

**Build evidence preview from [PR #227](https://github.com/blvxx/HookStorm/pull/227):** an earlier Windows workflow revision successfully generated the proposed manifest in run [48142376017](https://github.com/blvxx/HookStorm/actions/runs/48142376017), artifact ID `16206407107` (artifact SHA-256 `39ad2ec1265d9c8e348b1d27cd5ff77fd1bad998ec13afd7b79cfb4c3c73d1a8`). The manifest identifies schema `hookstorm.windows-build-manifest.v1`, source merge ref `refs/pull/227/merge`, and the 0.1.0a5 app version. It contains 447 records for app/installer files with relative path, size and SHA-256; 157 PE images parsed with zero parse errors; and 137 distinct direct imported DLL names. Build environment: Windows Server 2025 runner, Python 3.12.10, AMD64. This is a reproducible file/build-environment inventory, **not** an SPDX/CycloneDX SBOM, a complete transitive dependency map or a license opinion. The latest PR head is still undergoing final CI and Windows build checks, so the preview must not be mistaken for final merged-release evidence.

The build-environment metadata contains 35 distribution records (including two entries for editable HookStorm 0.1.0a5; these are environment metadata records, not 35 packages asserted to ship in the runtime). It records PySide6, Addons and Essentials 6.12.1; PySide6_Pdf and PySide6_WebEngine 6.12.1.140; and Shiboken6 6.12.1. These Qt distributions report `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` and declare only a `LicenseRef-Qt-Commercial.txt` pointer in their package metadata. PyInstaller 6.22.3 metadata describes GPLv2-or-later with the PyInstaller exception for non-free program distribution. `pyinstaller-hooks-contrib` 2026.11 has both Apache and GPLv2 license classifiers, a declared `LICENSE` file, but no SPDX `License-Expression` or simple `License` field. These package metadata fields help locate review targets but do not establish which exact portions are compiled or shipped under which license.

The PE import map confirms two OpenSSL version families and their direct native link relationships: `libcrypto-3-x64.dll` / `libssl-3-x64.dll` report file version 3.5.9.0, with `libssl-3-x64.dll` importing `libcrypto-3-x64.dll`; `libcrypto-3.dll` / `libssl-3.dll` report 3.0.16.0, with Python's `_hashlib.pyd` and `_ssl.pyd` importing `libcrypto-3.dll`, and `_ssl.pyd` importing `libssl-3.dll`. The PE import table does not by itself identify the upstream wheel/build source or settle notices/license obligations for these libraries. The common FFmpeg DLL filename scan found no matches, but that does not rule out embedded or statically linked codec/Chromium components.

Current upstream Qt documentation confirms:

- Qt for Python has a Community Edition under LGPLv3/GPLv3 and a separate Commercial Edition; the appropriate distribution route depends on the modules actually shipped and the obligations met.
- Qt identifies specific modules that are GPLv3-only in the open-source distribution. The focused build's filename audit is a targeted guard, not a component-by-component legal determination.
- An LGPL route must satisfy the applicable license conditions for the actual packaged libraries; a commercial Qt route requires an applicable commercial entitlement.

**Required artifact-level work before a proprietary desktop distribution:**

- [x] Inspect the original Windows artifact and record package/module/plugin versions and the broad-collection GPL-only overlaps.
- [x] Replace package-wide Qt collection with the focused hooks in PR #219; the targeted Qt audit, packaged EXE checks and installer compilation passed in the merged Windows workflow.
- [ ] Complete the per-component inventory and license map for every remaining Qt plugin, native DLL, Chromium/FFmpeg/OpenSSL component, Python dependency and installer tool. Use the final-head manifest from PR #227 after its Windows workflow passes; preserve PyInstaller warnings and verify each component's origin/version/license independently.
- [ ] Re-run clean-machine installation, upgrade/uninstall, report-download, startup/shutdown and WebEngine checks without relying on a globally installed Python.
- [ ] Prepare the exact license texts, notices, source/relinking and installation information required by the chosen license route.
- [ ] If the required LGPL conditions cannot be met for the shipped binary, evaluate an appropriate commercial Qt for Python license before distribution.

The broad-collection problem has been materially reduced. The remaining issues are component-level license provenance, the exact Qt/OpenSSL/Chromium distribution route, consolidated notices and clean-machine lifecycle acceptance—not a proven license violation. Do not change the Community license or remove the desktop feature merely to avoid this investigation.

### Inno Setup / Windows CI

The current Windows desktop workflow invokes the Inno Setup compiler (ISCC.exe) in GitHub Actions for the installer artifact.

The current official Inno Setup commercial licensing FAQ states:

- It defines a commercial user as a for-profit organization, or an individual/freelancer using it for for-profit work, with annual revenue exceeding USD 5,000 (or equivalent); donations for open-source/freeware work count toward that threshold.
- It requests commercial users to purchase a license, while also saying purchase is not strictly required.
- It says a license can be purchased later when the installer is actually ready for production use.
- Running the compiler from CI counts as use; concurrently invokable CI machines count as separate users, with at least a single-user license expected. Deploying an already-built installer does not count as using the compiler.

**Required decision before a commercial installer release:**

- [ ] Re-check the vendor terms at the time of release and determine whether HookStorm's actual revenue/use meets the vendor's definition of a commercial user.
- [ ] Count the number of CI machines that may invoke the compiler concurrently and decide whether to purchase the corresponding license(s).
- [ ] Record the decision and any license evidence in the release checklist; do not assume that an open-source repository automatically makes the build use non-commercial.

The current information does not require buying a license immediately just to continue development; the vendor says purchase can wait until production-ready installer distribution. It does mean that the build workflow must be budgeted and reviewed before commercial release.

### References checked on 8 December 2026

- [Qt for Python — Commercial Use](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt 6.12 — Licensing and GPL-only module list](https://doc.qt.io/qt-6/licensing.html)
- [Inno Setup — Commercial Licenses and FAQ](https://jrsoftware.org/inno-setup/purchase)
- [HookStorm Windows desktop workflow](../.github/workflows/windows-desktop.yml)
- [HookStorm desktop entry point](../src/hookstorm/desktop.py)

### 9 December 2026 — native OpenSSL source candidates matched by SHA-256

The manifest extension in PR #234 produced a Windows artifact with a source-candidate inventory. The archive was downloaded independently and its SHA-256 matched the GitHub artifact digest.

- Workflow run [48164643839](https://github.com/blvxx/HookStorm/actions/runs/48164643839), artifact ID \`16219562544\`.
- Artifact ZIP size: 336,754,003 bytes.
- Artifact SHA-256: \`ee158fd5ba2b24366d9c1ba0086982270d3e3596ded17885bac04e89bb0c9f7a\`.
- Manifest source merge commit: \`e334bcbdb563130a37ddd3c01e0c99b43092c86f\`, app version \`0.1.0a5\`, CPython 3.12.10, Windows AMD64.

**Exact source-to-artifact byte matches recorded by the manifest**

| Packaged DLL | PE version | Candidate root hint | SHA-256 |
| --- | --- | --- | --- |
| \`libcrypto-3-x64.dll\` | 3.5.9.0 | \`Program Files/MySQL/MySQL Server 8.4/bin\` | \`d51f2b081e5ac0f94c2bf15650a6b55cf48da1de8c313c9f90003d9ed08ccc9e\` |
| \`libssl-3-x64.dll\` | 3.5.9.0 | \`Program Files/MySQL/MySQL Server 8.4/bin\` | \`a2cb46897a5365a740c8f898bf1b9119ba23f01807ad0ba1efb69a9997b43ba0\` |
| \`libcrypto-3.dll\` | 3.0.16.0 | \`Python/3.12.10/x64/DLLs\` | \`ccfffddcd3defb8d899026298af9af43bc186130f8483d77e97c93233d5f27d7\` |
| \`libssl-3.dll\` | 3.0.16.0 | \`Python/3.12.10/x64/DLLs\` | \`007142039f04d04e0ed607bda53de095e5bc6a8a10d26ecedde94ea7d2d7eefe\` |

The file hashes match the packaged files exactly. This establishes that the 3.0.16 pair came from the CPython DLL directory and the 3.5.9 pair came from the MySQL Server 8.4 \`bin\` directory on the hosted Windows runner. The 3.5.9 pair is therefore **not** from the PySide6 wheel directory. The inventory also found other OpenSSL candidates from Git, Microsoft Service Fabric, OpenSSL-Win64 and AWS CLI directories, with different versions or hashes; those candidates did not match packaged files.

**Engineering consequence**

The current Windows candidate has an implicit dependency on a third-party MySQL Server installation in the CI runner. This is an environment-provenance and reproducibility issue. It does not by itself establish a license violation or settle the exact upstream build terms of the copied DLLs.

Before any desktop distribution:
- Make OpenSSL selection explicit and reproducible; do not allow an unrelated MySQL installation or ambient PATH order to choose native runtime files.
- Rebuild after the selection policy is fixed. Confirm the packaged Python OpenSSL pair remains intentional and verify Qt TLS/WebEngine behavior on a clean Windows profile.
- Identify the approved source/build and exact license text/notices for every OpenSSL file that remains in the artifact.

The manifest is still an evidence inventory, not a complete SPDX/CycloneDX SBOM or a legal opinion. Gate 0 remains OPEN. This finding does not authorize removal of TLS plugins or loss of supported desktop behavior without an explicit runtime test.
