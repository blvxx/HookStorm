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

**Verified Windows artifact from [PR #227](https://github.com/blvxx/HookStorm/pull/227):** the merged PR's latest successful Windows Desktop Build run is [48146784189](https://github.com/blvxx/HookStorm/actions/runs/48146784189), artifact ID `16210165840`. The downloaded archive is 336,752,765 bytes and its SHA-256 was independently recomputed as `a1b7deb52d3ce2bd511447e6fdde823af5d0c4cc87be0326d0e0e44b696ec095`, matching the GitHub artifact digest. The embedded manifest is schema `hookstorm.windows-build-manifest.v1`, app version `0.1.0a5`, source merge ref `refs/pull/227/merge`, source commit `fc1a7a9598ae22318876aa4ac7bc7c2a461910bd`, and workflow run `48146784189`. It records 447 app/installer files with 649,464,044 total uncompressed bytes, 157 PE images with zero parse errors, and 140 distinct direct/delay-import DLL names. This is a verified CI review artifact, not a public release or a complete SBOM.

The manifest lists 35 build-environment distribution records representing 34 unique name/version pairs (the editable HookStorm distribution is recorded twice). These records describe the Windows build environment, not a claim that every listed package ships in the application. Qt package metadata identifies PySide6, PySide6_Addons, PySide6_Essentials, PySide6_Pdf, PySide6_WebEngine and Shiboken6 at versions 6.12.1 / 6.12.1.140 with `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` and a `LicenseRef-Qt-Commercial.txt` metadata pointer. The packaged file inventory includes Qt 6.12.1 Core, Gui, Network, OpenGL, Positioning, PrintSupport, Qml, Quick, SerialPort, Svg, WebChannel and Widgets components, plus QtPdf and QtWebEngine 6.140.0.0 binaries and related plugins/resources. This module inventory is a starting point for component-level mapping; it does not determine the license route for every binary.

The archive's filename-based license/notice scan found three explicit license files: HookStorm, Click and Pluggy. It did not find separately named Qt/PySide6, QtWebEngine/Chromium, OpenSSL or consolidated third-party notice files. This is an evidence gap, not a legal conclusion: check upstream packaging contents, native-binary provenance and the exact LGPL/commercial obligations before distribution. The build-environment package metadata does include Qt's `LicenseRef-Qt-Commercial.txt` pointer and some dependency license-file names, but that metadata is not the same as those texts being present in the shipped archive.

The manifest confirms two OpenSSL file-version families. Python's `_hashlib.pyd` and `_ssl.pyd` directly import `libcrypto-3.dll` / `libssl-3.dll` version 3.0.16.0; a separate `libcrypto-3-x64.dll` / `libssl-3-x64.dll` pair version 3.5.9.0 is also packaged, with the latter importing the former. The PE import table does not identify the upstream wheel/build source for either family or prove all dynamic-load relationships. The common FFmpeg DLL filename scan found no matches, but that does not rule out embedded or statically linked codec/Chromium components.

The manifest also makes the size profile visible: the packaged `Qt6WebEngineCore.dll` is approximately 204 MB, and `qtwebengine_devtools_resources.debug.pak` is approximately 75.8 MB. These are potential packaging-size review targets only; do not remove WebEngine resources or plugins without a clean Windows runtime smoke test.
Current upstream Qt documentation confirms:

- Qt for Python has a Community Edition under LGPLv3/GPLv3 and a separate Commercial Edition; the appropriate distribution route depends on the modules actually shipped and the obligations met.
- Qt identifies specific modules that are GPLv3-only in the open-source distribution. The focused build's filename audit is a targeted guard, not a component-by-component legal determination.
- An LGPL route must satisfy the applicable license conditions for the actual packaged libraries; a commercial Qt route requires an applicable commercial entitlement.

**Required artifact-level work before a proprietary desktop distribution:**

- [x] Inspect the original Windows artifact and record package/module/plugin versions and the broad-collection GPL-only overlaps.
- [x] Replace package-wide Qt collection with the focused hooks in PR #219; the targeted Qt audit, packaged EXE checks and installer compilation passed in the merged Windows workflow.
- [x] Download and hash-verify the PR #227 Windows artifact; record its final-head manifest, file/PE counts, module/import inventory, build-environment package metadata and filename-based license scan.
- [ ] Complete the per-component inventory and license map for every shipped Qt plugin, native DLL, Chromium/FFmpeg/OpenSSL component, Python dependency and installer tool. Preserve PyInstaller warnings and verify each component's origin/version/license independently.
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

## 11. Recheck — 9 December 2026: Windows Qt TLS backend

The Windows Schannel packaging change was merged in [PR #239](https://github.com/blvxx/HookStorm/pull/239), merge commit `2d7ee15680ea47a4f7e5ee3d4a619a483ba9f0ed`. The build removes Qt's optional `qopensslbackend.dll` and the additional Qt OpenSSL DLL pair while retaining `qschannelbackend.dll` and the distinct OpenSSL DLL pair required by CPython's `_ssl` / `_hashlib` extensions. The PR-head CI matrix and Windows Desktop Build passed. The post-merge main-branch CI matrix passed on [run 48194259360](https://github.com/blvxx/HookStorm/actions/runs/48194259360), and main webhook integration passed on [run 48194259310](https://github.com/blvxx/HookStorm/actions/runs/48194259310).

The earlier PR #227 review artifact is historical evidence for that specific build, not the current Windows candidate. The source-candidate inventory was replayed onto the Schannel branch and merged in [PR #242](https://github.com/blvxx/HookStorm/pull/242); the fresh artifact-level results are recorded below.

This packaging change narrows the native TLS bundle and removes the extra Qt OpenSSL component identified in the prior artifact review. It does **not** close Gate 0 and does not establish a compliant distribution route by itself. The following remain open:

- complete component/version/license mapping for every shipped Qt, QtWebEngine/Chromium, Python and native dependency;
- complete provenance and required notices for CPython's retained OpenSSL runtime and every other native DLL;
- a release SBOM (SPDX or CycloneDX) and consolidated `THIRD_PARTY_NOTICES.md` / bundled license texts;
- the applicable Qt LGPL relinking/source-information route or an appropriate Qt Commercial entitlement;
- current Inno Setup commercial-use/CI licensing decision;
- clean-machine install, upgrade, uninstall, startup/shutdown, WebEngine and report-download acceptance.

The Schannel change is engineering evidence for the Windows packaging path, not legal clearance, an SBOM, or a public desktop release. Keep Gate 0 OPEN until all release-specific evidence and decisions are recorded.

## 12. Verified Windows Schannel artifact and native DLL source inventory — 9 December 2026

**Artifact source:** [PR #242](https://github.com/blvxx/HookStorm/pull/242), final PR-head Windows Desktop Build [run 48194873891](https://github.com/blvxx/HookStorm/actions/runs/48194873891), artifact ID `16232447779`, artifact name `HookStorm-Windows-Desktop`.

The artifact was downloaded from GitHub Actions and inspected directly:

- ZIP size: **332,547,783 bytes**.
- ZIP SHA-256: `9fbc9622e75e6a41fa50e11cdfc39a64d2819505494aacb6e4d758fe0fb250f1`.
- Archive entries: **445**.
- Manifest: `hookstorm.windows-build-manifest.v1`, app version `0.1.0a5`, source merge ref `refs/pull/242/merge`, source commit `e66a6bf2c63797171d2a8907e2b773481b047369`, workflow run `48194873891`.
- Native source inventory: `hookstorm.windows-native-source-inventory.v1`, 14 candidate records across the four allowlisted OpenSSL DLL filenames. The inventory stores hashes and sanitized source-root hints rather than absolute runner paths.

**Actual packaged TLS files**

| File | Present in artifact | Version / source evidence |
|---|---:|---|
| `qschannelbackend.dll` | Yes | Qt Schannel backend is included |
| `qopensslbackend.dll` | No | Optional Qt OpenSSL backend is absent |
| `libcrypto-3-x64.dll` | No | The separate Qt/ambient OpenSSL 3.5.9 family is absent |
| `libssl-3-x64.dll` | No | The separate Qt/ambient OpenSSL 3.5.9 family is absent |
| `libcrypto-3.dll` | Yes | PE version 3.0.16.0; SHA-256 exactly matches `python_dlls` / `Python/3.12.10/x64/DLLs` |
| `libssl-3.dll` | Yes | PE version 3.0.16.0; SHA-256 exactly matches `python_dlls` / `Python/3.12.10/x64/DLLs` |

The exact packaged-file digests are:

- `libcrypto-3.dll`: `ccfffddcd3defb8d899026298af9af43bc186130f8483d77e97c93233d5f27d7`.
- `libssl-3.dll`: `007142039f04d04e0ed607bda53de095e5bc6a8a10d26ecedde94ea7d2d7eefe`.

The inventory also found other OpenSSL candidates on the hosted Windows runner, including MySQL Server 8.4, Git, Microsoft Service Fabric, OpenSSL-Win64 and AWS CLI paths. None of those candidates' hashes matched the packaged DLLs in this artifact. In particular, the earlier MySQL Server OpenSSL 3.5.9 pair is no longer present in the Schannel artifact. The new manifest therefore provides positive evidence that this build selected the CPython OpenSSL 3.0.16 pair rather than copying the previously observed ambient MySQL pair.

A filename-based scan of the same ZIP found only three explicit license text files in the application bundle: HookStorm, Click and Pluggy. No separately named Qt/PySide6, QtWebEngine/Chromium, OpenSSL, or consolidated third-party notice files were present. The build-environment distribution inventory includes package metadata and declared license-file paths, but that metadata is not proof that each required text is present in the shipped archive. This is an unresolved distribution-notice gap, not a conclusion that a license has been violated.

**What this resolves — and what it does not**

- [x] Confirm that the optional Qt OpenSSL backend and extra 3.5.9 DLL pair are absent from the Schannel candidate.
- [x] Confirm that Qt Schannel is present in the packaged candidate.
- [x] Match the retained CPython OpenSSL 3.0.16 DLLs to the build runner's CPython DLL directory by exact SHA-256.
- [x] Identify the official CPython 3.12.10 Windows x64 release SBOM: it lists OpenSSL 3.0.16 and the CPython source-dependencies tag/hash; the candidate is consistent with the runner path and embedded version markers.
- [ ] Reproduce the packaged OpenSSL DLL SHA-256 values against the exact official CPython 3.12.10 Windows distribution and verify the actual binary build/package lineage.
- [ ] Include the OpenSSL Apache-2.0 license text and applicable notices in the shipped application/installer, and verify any additional notices required by the selected CPython build.
- [ ] Complete the component/version/license map for all shipped Qt, QtWebEngine/Chromium, Python and native dependencies.
- [ ] Produce a complete release SBOM (SPDX or CycloneDX) and consolidated third-party notices / license texts.
- [ ] Decide and document the compliant Qt LGPL relinking/source-information route or an applicable Qt Commercial entitlement.
- [ ] Re-check Inno Setup commercial-use/CI licensing terms before production installer distribution.
- [ ] Complete clean-machine install, upgrade, uninstall, startup/shutdown, WebEngine and report-download acceptance.

The artifact was built from PR merge-ref commit `e66a6bf2c63797171d2a8907e2b773481b047369`; the final merged `main` commit is `5f0121caf55d35f60f4da8270d831c17c3161160`. The complete Git trees differ because the commercial documentation PR #241 was merged between the older main base and PR #242. However, direct GitHub blob-SHA comparison confirms that these package/build inputs are identical between the PR merge ref and final main: `.github/workflows/windows-desktop.yml`, `scripts/create_windows_build_manifest.py`, `scripts/prepare_windows_tls_bundle.py`, `src/hookstorm/desktop.py`, `pyproject.toml`, `packaging/windows-installer.iss`, and `tests/test_build_manifest.py`. The inspected artifact therefore exercises the same Windows packaging/runtime inputs that are present in final main, even though its Git commit is the PR merge ref rather than the final main SHA.

This remains a CI review artifact, not a public release build. It is not a full SBOM, does not prove all transitive/native dependencies, and is not legal clearance. Gate 0 remains OPEN until the remaining release-specific evidence and decisions are completed.

## 13. Schannel artifact: WebEngine and PDF component inventory — 9 December 2026

A direct second pass over the actual packaged-file list in Windows artifact ID `16232447779` provides a more specific Qt inventory than the build-environment distribution list alone. The detailed path counts, exact filenames, versions and limitations are recorded in [the artifact audit, section 10](WINDOWS_DESKTOP_ARTIFACT_AUDIT_2026-12-08.md#10-schannel-candidate-exact-qt-webengine-and-pdf-bundle-evidence--9-december-2026).

The inspected candidate contains 304 paths under `HookStorm/_internal/PySide6/`, including 13 Python Qt extension modules, 19 `Qt6*.dll` runtime libraries, 35 plugin-tree files, 216 translations and 11 resources. There are 81 paths with `webengine` in the path/name, including the QtWebEngine core/widgets binaries, process executable, resource packs, translations and locale packs. The archive also contains `Qt6Pdf.dll` and `plugins/imageformats/qpdf.dll`; no `QtPdf.pyd` was observed in the 13-extension list.

The build manifest records PySide6 6.12.1, Addons/Essentials 6.12.1, Pdf/WebEngine 6.12.1.140 and Shiboken6 6.12.1. Their package metadata reports `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`; the corresponding installed license metadata path is `LicenseRef-Qt-Commercial.txt`. That pointer is not proof of a commercial Qt entitlement, and build-environment license metadata is not the same thing as license files packaged with the app.

This improves the per-artifact inventory but does not close the license map: the exact Chromium revision and full embedded third-party dependencies, PDF/WebEngine notices, source provenance and redistribution obligations remain unresolved. The artifact still has no complete SBOM/third-party notices package. Gate 0 remains OPEN; no paid or proprietary desktop distribution is authorized by this evidence.

## 14. CPython 3.12.10 / OpenSSL 3.0.16 upstream source-candidate trail — 9 December 2026

The Windows desktop workflow uses `windows-latest` and `actions/setup-python@v7` with `python-version: "3.12"`. The PR #242 build manifest records Python `3.12.10`. In the inspected application ZIP, `libcrypto-3.dll` and `libssl-3.dll` match by exact SHA-256 to candidate files in the runner's `Python/3.12.10/x64/DLLs` directory.

The build manifest's static PE import metadata provides a separate role check: CPython `_ssl.pyd` imports both `libssl-3.dll` and `libcrypto-3.dll`; `_hashlib.pyd` imports `libcrypto-3.dll`; and `libssl-3.dll` imports `libcrypto-3.dll`. The Qt `qschannelbackend.dll` imports `Qt6Core.dll`, `Qt6Network.dll` and Windows security libraries (`crypt32.dll`, `ncrypt.dll`, `secur32.dll`) but does not list a static OpenSSL import. The Qt WebEngine and PDF PE import lists likewise do not list `libssl` or `libcrypto`. These are static import-table observations only; they do not prove the absence of all dynamic loading.

The upstream candidate trail is now documented:

| Evidence | What it establishes | Limit |
|---|---|---|
| [Official Python 3.12.10 release page](https://www.python.org/downloads/release/python-31210/) | CPython 3.12.10 Windows x64 release artifacts exist, including the installer and associated release metadata | Release-page presence alone does not establish that the package's two DLL bytes match those artifacts |
| [Official CPython Windows x64 installer SPDX SBOM](https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe.spdx.json) | Lists CPython 3.12.10 and OpenSSL 3.0.16; the OpenSSL package source points to `https://github.com/python/cpython-source-deps/archive/refs/tags/openssl-3.0.16.tar.gz` with source-archive SHA-256 `6bb739ecddbd2cfb6d255eb5898437a9b5739277dee931338d3275bac5d96ba2` | SPDX `licenseConcluded` for OpenSSL is `NOASSERTION`; this source-archive digest is not a digest of the packaged DLLs |
| [Actions Python build repository](https://github.com/actions/python-versions) | Its Windows build note states that Windows Python versions below 3.16 are downloaded as official Python executables from python.org; Python 3.12.10 falls in that range | This describes the provisioning path, but does not independently reproduce the artifact's DLL hashes from the official installer |
| [OpenSSL 3.0 migration guide](https://docs.openssl.org/3.0/man7/migration_guide/) | States that OpenSSL 3.0 changed to Apache License 2.0 | The exact binary match and the shipped license/notice package remain to be verified |

This trail is consistent with the exact runner candidate hashes and the embedded OpenSSL 3.0.16 version markers from the artifact inspection. It improves provenance confidence but is **not** a bit-for-bit comparison against the official CPython installer or embeddable distribution, and it does not demonstrate that the appropriate OpenSSL license/third-party notices were shipped with HookStorm.

**Remaining acceptance:** download and verify the exact official CPython 3.12.10 x64 distribution; compare the two packaged DLL hashes against the DLLs extracted from that signed distribution; retain the verification output and release-asset digest; include the applicable Apache-2.0 LICENSE and notices; and confirm any CPython build-specific third-party notices. Gate 0 remains OPEN.

## 15. CPython 3.14.11 / OpenSSL 3.5.10 Windows candidate — PR #246, 9 December 2026

The active Windows desktop workflow baseline has been upgraded from the historical CPython 3.12.10 / OpenSSL 3.0.16 candidate in section 14 to an explicitly installed official CPython 3.14.11 Windows x64 distribution.

### Installer and workflow verification

- The workflow downloads `https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe`.
- Before execution, it verifies the installer SHA-256 `6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae`, recorded by the official [CPython 3.14.11 Windows x64 installer SPDX SBOM](https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe.spdx.json).
- The installer SBOM identifies OpenSSL 3.5.10 and the CPython source-dependencies tag `openssl-3.5.10`; the source archive SHA-256 is `e73e3bc2b979da1799ec008945d6b054bbba8540a0998d5ca231b495b66edb00`. This is a source archive digest, not a DLL digest.
- The workflow requires the installed interpreter to report Python `3.14.11`, `ssl.OPENSSL_VERSION` beginning with `OpenSSL 3.5.10`, and a working pip before building.
- [PR #246](https://github.com/blvxx/HookStorm/pull/246) merged into main as `851f5b2dfb3f6b9392f4005a624806f09f163209`. Its standard PR CI matrix passed all 7 jobs; Windows Desktop Build [run 48216988692](https://github.com/blvxx/HookStorm/actions/runs/48216988692) passed all stages.

### Artifact provenance and integrity

| Field | Verified value |
|---|---|
| Artifact | `HookStorm-Windows-Desktop`, ID `16243996488` |
| ZIP size | 335,755,581 bytes |
| ZIP SHA-256 | `9aa35c2c55727c2fe278b8dbac2773a580e462170d1b17cc63f5cc5de1c266b1` |
| Manifest schema | `hookstorm.windows-build-manifest.v1` |
| Application version | `0.1.0a5` |
| Python | CPython `3.14.11` |
| Source ref | `refs/pull/246/merge` |
| Source merge-ref commit | `c9132aa430c4da837b8d2d5ca73e1c12dfdba055` |
| Workflow run | `48216988692` |
| Archive entries | 441: 440 payload records plus the manifest |

Every one of the 440 payload files was checked against its manifest entry: all sizes and SHA-256 values matched; no missing, unmanifested or mismatched payload files were found. The final merged `.github/workflows/windows-desktop.yml` blob is identical to the workflow file used in this artifact build (blob SHA `2e6435a8a7d6d8687aa4746f59966c991dc4827a`). The artifact itself is still a PR merge-ref build, not a workflow run on the final main commit.

### Actual packaged Python and TLS files

| File | Version / file metadata | SHA-256 |
|---|---|---|
| `python314.dll` | PE version `3.14.11150.1013` | `b197419fe856549a3615d2040de386aca089b8c4a76905079dd2fed2bad528b4` |
| `libcrypto-3.dll` | OpenSSL `3.5.10.0` | `2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a` |
| `libssl-3.dll` | OpenSSL `3.5.10.0` | `bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9` |
| `qschannelbackend.dll` | Qt `6.12.1.0` | `f516af5fc205612431183f868734fa063567a7f862a5bc2d8e99b24d0f690680` |

The build manifest's `native_dependency_sources` records exact matches between both packaged OpenSSL DLLs and the newly installed CPython distribution's `python_dlls` search root. The static PE tables show `_ssl.pyd` imports both `libssl-3.dll` and `libcrypto-3.dll`, while `_hashlib.pyd` imports `libcrypto-3.dll`. Qt's Schannel backend is present and `qopensslbackend.dll` is absent.

These facts demonstrate the new CPython/OpenSSL binary selection and integrity within this CI artifact. They do not replace a complete SBOM or a license/notice review.

### Distribution and Gate 0 boundary

The archive contains only two explicit license text files in the application bundle: HookStorm and Pluggy. No consolidated OpenSSL Apache-2.0, Qt/PySide/Shiboken, Qt WebEngine/Chromium, PDF or other third-party notice package is present. The build-environment distribution inventory contains metadata pointers, including `LicenseRef-Qt-Commercial.txt`, but those pointers do not establish an owned Qt Commercial entitlement or that required texts were shipped.

Still open:
- full SPDX/CycloneDX dependency SBOM for the actual app and installer, including Qt, WebEngine/Chromium, PDF, OpenSSL and installer tooling;
- Apache-2.0 OpenSSL license text and applicable notices in the shipped app/installer, plus any CPython build-specific third-party notices;
- selected Qt LGPL-compliant source/relinking/installation path or documented Qt Commercial entitlement, and exact WebEngine/Chromium/PDF notice obligations;
- Inno Setup commercial-use/CI terms;
- clean-profile install, upgrade, uninstall, startup/shutdown, WebEngine and report-download acceptance;
- a Windows build against the final frozen `main` SHA before a desktop release, if the release workflow requires final-main artifact evidence.

**Gate 0 remains OPEN.** PR #246 upgrades the CI-tested Windows runtime baseline. Its artifact is not a public release or legal clearance, and no paid/proprietary desktop distribution is authorized by this section.

## 16. Qt PDF runtime removal and narrower PySide6 dependency set — PR #248, 9 December 2026

The previous CPython 3.14.11 Windows candidate (PR #246, artifact ID `16243996488`) still contained `Qt6Pdf.dll` and `plugins/imageformats/qpdf.dll`, although HookStorm's desktop entrypoint uses Qt Core/Network, Widgets and WebEngine, and does not import the Qt PDF binding. PR [#248](https://github.com/blvxx/HookStorm/pull/248) removed the broad PySide6 metapackage from the optional desktop extra and made the required desktop modules explicit:

- `PySide6_Essentials>=6.8,<7`
- `PySide6_WebEngine>=6.8,<7`

WebEngine resolves its required Addons dependency. The Windows workflow now asserts that Essentials and WebEngine are installed while the broad `PySide6` metapackage and `PySide6_Pdf` are absent. The Qt bundle audit rejects `QtPdf.pyd`, `Qt6Pdf.dll` and `plugins/imageformats/qpdf.dll`, with regression coverage in `tests/test_desktop_bundle.py`.

### CI and artifact provenance

- PR #248 merged into `main` as `6b062c4f4cb01ef5f6690bae7e90d546b0e880fd`.
- Standard PR CI passed all 7 jobs, the local webhook integration passed, and Windows Desktop Build [run 48220275949](https://github.com/blvxx/HookStorm/actions/runs/48220275949) completed successfully.
- Artifact ID: `16244688340`; name: `HookStorm-Windows-Desktop`; ZIP size: **331,551,966 bytes**; SHA-256: `98e0bf49aba439b0bc8651900ed75826357376d64f42245a917a8bd1bc90ec6f`.
- ZIP contains **439 entries**: 438 payload files plus `HookStorm-build-manifest.json`. All 438 payload file sizes and SHA-256 digests were independently verified against the manifest; all matched.
- The manifest source is `refs/pull/248/merge`, merge-ref source commit `53816799a864cb4cf5aa20e73d0ce735d627579a`, workflow run `48220275949`, and build Python is CPython `3.14.11`.
- The archive includes the installer `installer/HookStorm-Setup-0.1.0a5.exe`.

### Actual Qt and TLS inventory

The build-environment distribution list contains only these Qt Python distributions:

| Distribution | Version |
|---|---|
| `PySide6_Essentials` | `6.12.1` |
| `PySide6_Addons` | `6.12.1` |
| `PySide6_WebEngine` | `6.12.1.140` |
| `shiboken6` | `6.12.1` |

Neither the broad `PySide6` metapackage nor `PySide6_Pdf` is present in build-environment metadata. The archive has no `QtPdf.pyd`, `Qt6Pdf.dll`, `qpdf.dll` or `qopensslbackend.dll`. Qt WebEngine runtime files remain present, and `qschannelbackend.dll` remains packaged. CPython's OpenSSL 3.5.10 DLL pair is unchanged and remains tied to the CPython `python_dlls` source inventory by exact hashes (see section 15).

Compared with the preceding CPython 3.14.11 artifact ID `16243996488` (335,755,581 bytes, 441 entries), this artifact is **4,203,615 bytes smaller** and has **two fewer ZIP entries**. This reduction is attributable to removing the PDF package/runtime and associated packaged files; it is not a reduction of the WebEngine runtime.

### What remains open

This is packaging minimization, not legal clearance. The archive still contains only two explicit license text files in the application bundle: HookStorm and Pluggy. The LGPL/GPL/commercial Qt license route, PySide/Shiboken notices, WebEngine/Chromium third-party notices, OpenSSL Apache-2.0 notices, a complete SPDX/CycloneDX SBOM, Inno Setup terms and clean-profile acceptance remain unresolved.

The artifact is a PR merge-ref CI review build, not a public release or a Windows Desktop Build from final main. Direct Git blob comparisons confirm that the relevant Windows build inputs are identical between the inspected PR merge ref and final main:

| File | Blob SHA (same on PR merge ref and final main) |
|---|---|
| `.github/workflows/windows-desktop.yml` | `a40c14c72209180de62d22635c5827ef4574ba71` |
| `pyproject.toml` | `f17854e1388b721b09094b19b0ebcbe92c8f3072` |
| `scripts/audit_windows_qt_bundle.py` | `c9e0aa91c08323b06e439931e61de85b8410ed8b` |
| `tests/test_desktop_bundle.py` | `07970e2c9196c21c1ec90575316a05d3b6e62360` |
| `scripts/create_windows_build_manifest.py` | `527c64d5ab44ec6559cffecbb674ba93cdb539f3` |
| `scripts/prepare_windows_tls_bundle.py` | `660dcb1bbd68f10bbd8fefa148e67e0246c51f97` |
| `src/hookstorm/desktop.py` | `50625b8a565d1691201f10064662e637ec8350ee` |
| `packaging/windows-installer.iss` | `7b09c15af36ebfc2ce67b8e9023a516f48e5bfcf` |

Post-merge main CI for commit `6b062c4` was started in [run 48221225920](https://github.com/blvxx/HookStorm/actions/runs/48221225920); webhook integration passed in [run 48221225965](https://github.com/blvxx/HookStorm/actions/runs/48221225965). Do not mark the main CI baseline complete until all seven jobs pass.

**Gate 0 remains OPEN.** This section records a smaller and independently verified candidate bundle, not approval for paid/proprietary distribution.

## 17. Final-main Windows artifact verified — CPython 3.14.11 / OpenSSL 3.5.10 — 9 December 2026

PR [#250](https://github.com/blvxx/HookStorm/pull/250) added a path-filtered `push` trigger to the Windows Desktop Build workflow, preserving the existing pull-request and manual triggers. This produced the first directly inspected Windows desktop artifact from the final `main` branch after the CPython 3.14.11 and PDF-free Qt changes.

### Exact source and CI evidence

- Final main commit: `1eb7540885b32ee58f905d3233238958f807f30a`.
- Standard main CI: all seven jobs passed on [run 48222257156](https://github.com/blvxx/HookStorm/actions/runs/48222257156).
- Windows Desktop Build: [run 48222257177](https://github.com/blvxx/HookStorm/actions/runs/48222257177), event `push`, completed successfully.
- The artifact manifest explicitly records `source.ref = refs/heads/main`, `source.commit = 1eb7540885b32ee58f905d3233238958f807f30a`, and `workflow_run_id = 48222257177`. This is direct final-main provenance, not a PR merge-ref comparison.

### Artifact integrity and contents

| Field | Verified value |
|---|---|
| Artifact | `HookStorm-Windows-Desktop`, ID `16247096407` |
| ZIP size | 331,476,100 bytes |
| ZIP SHA-256 | `f5bc331048c6b14ae22be65450fa21da8c722af16f23d94b192da7700fc43956` |
| Manifest schema | `hookstorm.windows-build-manifest.v1` |
| Application version | `0.1.0a5` |
| Python | CPython `3.14.11` |
| Archive entries | 439: 438 payload files plus the manifest |

Every payload file was independently verified against its manifest record. All 438 sizes and SHA-256 digests matched; there were no missing, unmanifested or mismatched files.

The installer is included at `installer/HookStorm-Setup-0.1.0a5.exe` (SHA-256 `8e2c2b2ee4b416995a2501c28ac9ea7876196b1b32042cd67122835853fca8a6`).

### Runtime and native TLS

- `python314.dll`: PE version `3.14.11150.1013`, SHA-256 `b197419fe856549a3615d2040de386aca089b8c4a76905079dd2fed2bad528b4`.
- `libcrypto-3.dll`: OpenSSL `3.5.10.0`, SHA-256 `2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a`.
- `libssl-3.dll`: OpenSSL `3.5.10.0`, SHA-256 `bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9`.
- The build manifest matches both OpenSSL DLLs to the new CPython `python_dlls` source inventory by exact SHA-256. Static PE imports show `_ssl.pyd` imports both DLLs and `_hashlib.pyd` imports `libcrypto-3.dll`.
- Qt Schannel is present at `HookStorm/_internal/PySide6/plugins/tls/qschannelbackend.dll` (SHA-256 `f516af5fc205612431183f868734fa063567a7f862a5bc2d8e99b24d0f690680`); `qopensslbackend.dll` is absent.

### Qt package and PDF inventory

The 27 build-environment distributions include only these Qt Python packages: PySide6 Essentials 6.12.1, Addons 6.12.1, WebEngine 6.12.1.140 and Shiboken6 6.12.1. The broad PySide6 metapackage and PySide6_Pdf are absent. The archive has no `QtPdf.pyd`, `Qt6Pdf.dll` or `qpdf.dll`; Qt WebEngine resources/process files remain present.

### Distribution limits

The archive still contains only two explicit license text files in the application bundle: HookStorm and Pluggy. The manifest's installed metadata references such as `LicenseRef-Qt-Commercial.txt` are build-environment metadata, not evidence that the file is shipped or a Qt Commercial entitlement is owned.

This artifact resolves the final-main build-provenance gap and confirms the current packaged-file composition. It does **not** close Gate 0: a complete SPDX/CycloneDX SBOM and third-party notices, OpenSSL Apache-2.0 texts/notices, Qt/PySide/Shiboken license route, WebEngine/Chromium/PDF third-party obligations, Inno Setup production-use decision and clean-profile acceptance remain open. No public release or paid/proprietary distribution is authorized by this artifact.

## 18. Coverage-limited CycloneDX export for Windows artifacts — PR #252 (merged 9 December 2026)

PR [#252](https://github.com/blvxx/HookStorm/pull/252) is merged into `main` as `995142b6434599f9c69982fac55d5f94ca3c1e3f`. The Windows Desktop Build now runs `scripts/create_windows_artifact_sbom.py` after the reproducible build manifest is generated and uploads `HookStorm-build-sbom.cdx.json` alongside the application, installer and manifest.

The exporter converts `hookstorm.windows-build-manifest.v1` into CycloneDX JSON 1.6. It is intentionally **partial**:

- every file recorded in the build manifest is represented as a CycloneDX `file` component with size, path, SHA-256, file kind and available PE metadata;
- Python distributions observed in the build environment are represented as `library` components with PyPI PURLs and the license metadata actually recorded by importlib metadata; these components are explicitly marked `build-environment` scope and are not proof that every distribution is shipped in the application;
- statically recorded PE import edges are added only when a DLL basename resolves to exactly one included artifact file; ambiguous matches and imports absent from the bundle remain visibly unmapped;
- file-level license mapping is marked unresolved unless a supported source is actually available; missing license metadata is never inferred from filenames or package names;
- CycloneDX composition aggregate is `incomplete`, metadata coverage is `partial`, and license coverage is `incomplete`.

### PR artifact generation and independent verification

Windows Desktop Build [run 48225958413](https://github.com/blvxx/HookStorm/actions/runs/48225958413) passed all stages on the final PR head, including the 12 new exporter regression tests, manifest creation, CycloneDX export and artifact upload.

- Artifact ID: `16248450131`, ZIP size: **331,549,339 bytes**, ZIP SHA-256: `e794bcc19242471b00caf0ea2ca3656fa36e464bda7e68bf02d778efbef9702b`.
- The archive contains 440 entries: 438 payload files plus the manifest and CycloneDX file.
- Every one of the 438 payload files was read from the archive and matched its manifest byte size and SHA-256 exactly; no missing or mismatched payloads were found.
- The manifest source is `refs/pull/252/merge`, merge-ref commit `234133fe86cbc92864cedbe125c1c6993de5f991`, workflow run `48225958413`.
- The CycloneDX JSON contains **464 components** (438 file components + 26 unique build-environment distribution components) and **107 static-import relationships**.
- Every file component path and SHA-256 maps to a manifest file; all dependency references resolve; component BOM references are unique; and the embedded manifest SHA-256 matches the actual manifest bytes.

### Final-main artifact independently verified

PR #252's merge at `995142b` triggered the Windows Desktop Build directly from the final main branch. The push run [48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) completed successfully with event `push` and head SHA `995142b6434599f9c69982fac55d5f94ca3c1e3f`.

- Artifact ID: `16293402977`; ZIP size: **331,626,096 bytes**; ZIP SHA-256: `14c1dde336e2ef5397e744fcde54977aada6edd75a955d39446d3588e7ffd515`.
- Manifest records `source.ref = refs/heads/main`, exact commit `995142b6434599f9c69982fac55d5f94ca3c1e3f`, and workflow run `48319244088`.
- The archive contains 438 payload files plus manifest and CycloneDX JSON. All 438 payload files were read and matched manifest byte size and SHA-256 exactly.
- CycloneDX 1.6 contains 464 components (438 file components + 26 build-environment distribution components) and 107 static-import relationships. Every file path/hash maps to the manifest; all dependency references resolve; component BOM references are unique; embedded manifest digest matches the actual manifest bytes.
- CycloneDX composition is `incomplete`; metadata coverage is `partial`; license coverage is `incomplete`. It remains a coverage-limited inventory, not a complete native dependency SBOM or a license opinion.
- Installer is present. CPython 3.14.11/OpenSSL 3.5.10, Qt WebEngine and Schannel remain; the broad PySide6 metapackage/PDF add-on, Qt PDF runtime and Qt OpenSSL backend remain absent.
- The standard post-merge CI run [48319244000](https://github.com/blvxx/HookStorm/actions/runs/48319244000) has six of seven jobs successful, with macOS/Python 3.12 still queued at this documentation snapshot.

### Why this does not pass Gate 0

The exporter does not resolve every native dependency, libraries embedded in WebEngine/Chromium, dynamically loaded plugins, OS-provided libraries, or installer compiler/runtime components. It does not determine the selected Qt LGPL/Commercial distribution route, supply required license texts, generate a consolidated `THIRD_PARTY_NOTICES` package, or establish that a component license permits this specific distribution.

Treat the CycloneDX file as a **coverage-limited artifact inventory**, not a complete SBOM or legal opinion. Gate 0 remains OPEN until the full shipped component map, notices/source/relinking requirements, licensing decisions and clean-profile distribution acceptance are separately completed.


## 18. Qt / PySide / Shiboken component map — PR #254 and final-main artifact — 9 December 2026

[PR #254](https://github.com/blvxx/HookStorm/pull/254) was merged into `main` as `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`. It adds exact installed-distribution file provenance to the Windows manifest and an artifact-derived JSON/Markdown component map. The map is path-exhaustive for files below the packaged `PySide6/` and `shiboken6/` directories present in the manifest.

### PR verification and final-main artifact

- PR CI [run 48329263896](https://github.com/blvxx/HookStorm/actions/runs/48329263896) passed all 7 standard jobs; the PR Windows Desktop Build [run 48329263980](https://github.com/blvxx/HookStorm/actions/runs/48329263980) passed.
- The PR review artifact ID `16298785959` was downloaded and inspected. Its component map contained 308 records (302 PySide6, 6 Shiboken6); all 308 selected paths matched the manifest selection exactly.
- The post-merge Windows Desktop Build [run 48331922519](https://github.com/blvxx/HookStorm/actions/runs/48331922519) completed successfully from `refs/heads/main` at exact commit `47bd1d1cafc0f0b58050b98e358c5949107a5ff1`.
- Final-main artifact ID `16299566966`; ZIP size **331,616,065 bytes**; ZIP SHA-256 `e589c99027d7ec635120204b532dfb0e61c6dfbc451a2f03a9a13788e506ae5e`. It contains 442 ZIP entries.
- Its manifest records the exact main commit, `refs/heads/main`, and workflow run `48331922519`. All 438 payload files were read from the archive and matched the manifest byte size and SHA-256; no missing or mismatched payloads were found.
- The final-main CycloneDX 1.6 file contains 464 components and 107 dependency relationships. It is still explicitly coverage-limited; component/license metadata is incomplete.

### Per-file Qt/PySide/Shiboken map

- The final-main JSON map contains **308 component records**: 302 under `PySide6/` and 6 under `shiboken6/`. These exactly cover the 308 selected package paths in the manifest: no omissions or extra paths.
- **307/308** component files have at least one exact SHA-256 + byte-size match to an installed Python distribution file inventory. The statuses are: 301 with one exact distribution match, 6 with multiple exact distribution matches, and 1 without an exact match.
- The six multiple-match records are retained as ambiguous candidate lists rather than arbitrarily attributing the bytes to one package. The no-match entry is `HookStorm/_internal/PySide6/qt.conf`, a generated/runtime configuration file.
- No absolute runner paths are serialized in the source-distribution records.
- All 308 `file_level_license_status` values remain `unresolved`. The component map reports `license_coverage = incomplete` and `native_dependency_coverage = partial`.
- Static import consumers are candidates from PE import/delay-import tables only. They do not prove dynamic library loads, Qt plugin discovery, system dependencies, or the absence of embedded third-party code.

### Upstream SBOM and license evidence still required

The exact file hash matches tie packaged files to the installed PyPI distributions used by the build. They do not establish upstream wheel provenance or resolve per-file license obligations. The PyPI page for [PySide6 6.12.1](https://pypi.org/project/PySide6/6.12.1/) lists the open-source and commercial licensing alternatives; the [PySide6-Essentials 6.12.1 Windows x86-64 wheel listing](https://pypi.org/project/PySide6-Essentials/6.12.1/) currently labels wheel provenance as "Without provenance".

Qt's [Qt 6.12 SBOM documentation](https://doc.qt.io/qt-6.12/sbom.html) says the Qt Online Installer places version/platform/build-specific SPDX SBOMs in an `sbom/` directory, while Qt source builds can generate SBOMs with `-sbom`; CycloneDX generation is supported from Qt 6.11. The inspected HookStorm final-main artifact contains HookStorm's coverage-limited CycloneDX file, but no Qt upstream SBOM was found in the packaged PySide6/Shiboken files. Do not substitute an SBOM from a different Qt version/build/platform and call it exact.

Required follow-up:
1. Obtain exact version/build/platform-matched Qt SBOMs for the actual PySide6 6.12.1, PySide6 WebEngine 6.12.1.140 and Shiboken6 6.12.1 distributions, or produce equivalent build-matched source-build evidence; reconcile those records with this component map.
2. Resolve license/notices for all shipped Qt/PySide/Shiboken files and Qt WebEngine/Chromium third-party components.
3. Include and verify applicable OpenSSL Apache-2.0 and CPython notices; retain the exact upstream binary lineage evidence.
4. Choose and substantiate either the Qt LGPL-compliant distribution route (including applicable source/relinking/user-replacement requirements and notices) or an appropriate Qt Commercial route. No commercial Qt entitlement is assumed.
5. Confirm the Inno Setup production-use/CI licensing decision and complete clean-profile install, upgrade, uninstall, startup/shutdown and report-download acceptance.

**Gate 0 remains OPEN.** PR #254 completes the component-map implementation and its final-main CI artifact verification, not legal clearance or approval for paid/proprietary distribution.


## 19. Exact PyPI wheel metadata and Qt WebEngine upstream inventory — 9 December 2026

This follow-up checks the PyPI release metadata for the exact Qt for Python distributions observed in the final-main Windows build and records the relevant Qt 6.12 upstream documentation. It adds traceable package-level evidence, not a component-level license determination.

### Exact distributions present in the inspected build environment

The final-main Windows build inventory records these four Qt for Python distributions:

| Distribution | Version in build inventory | PyPI project release page | PyPI license expression |
|---|---:|---|---|
| `PySide6_Essentials` | `6.12.1` | [PySide6-Essentials 6.12.1](https://pypi.org/project/PySide6-Essentials/6.12.1/) | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| `PySide6_Addons` | `6.12.1` | [PySide6-Addons 6.12.1](https://pypi.org/project/PySide6-Addons/6.12.1/) | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| `PySide6_WebEngine` | `6.12.1.140` | [PySide6-WebEngine 6.12.1.140](https://pypi.org/project/PySide6-WebEngine/6.12.1.140/) | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| `shiboken6` | `6.12.1` | [shiboken6 6.12.1](https://pypi.org/project/shiboken6/6.12.1/) | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |

The project metadata identifies Qt Project as the package owner and the Qt for Python team as maintainer/author. The release files for PySide6-Essentials, PySide6-WebEngine and shiboken6 currently show no PyPI provenance attestations; the Addons page's project metadata and license expression were checked separately. Absence of a PyPI provenance attestation means no attestation is displayed by PyPI for the checked release files; it is not evidence that the packages are malicious, nor does it determine their license compliance.

### WebEngine module and third-party scope

The [PySide6-WebEngine 6.12.1.140 project page](https://pypi.org/project/PySide6-WebEngine/6.12.1.140/) identifies the wheel as complementary to PySide6 and lists `QtWebEngineCore`, `QtWebEngineQuick`, `QtWebEngineWidgets` and `QtWebView` modules. The inspected HookStorm final-main archive contains WebEngine core/widget bindings and WebEngine runtime resources/process files. This is a package-level module list, not proof that each listed binding was included in the HookStorm archive.

Qt's [Qt 6.12.1 third-party-code inventory](https://doc.qt.io/qt-6/licenses-used-in-qt.html) has a distinct Qt WebEngine section and states that applications need acknowledge and comply with third-party licenses for components they actually ship. This confirms why the bundled WebEngine/Chromium subtree must be reconciled with module/build-specific supplier evidence and notices. Do not copy the full Qt third-party list indiscriminately and present it as an exact inventory of HookStorm's package.

### What the PyPI expression does and does not settle

The same package-level SPDX expression is displayed for each of the four distributions. It identifies licensing alternatives published in PyPI metadata; it does not select which alternative applies to this HookStorm distribution, enumerate every embedded third-party component, or prove that every collected Qt module is available under LGPL rather than GPL-only terms. Qt's own [Qt 6.12 licensing guide](https://doc.qt.io/qt-6.12/licensing.html) distinguishes the commercial route from LGPLv3/GPLv3 and lists modules that are GPLv3-only in open-source licensing.

Qt's [Qt 6.12 SBOM instructions](https://doc.qt.io/qt-6.12/sbom.html) state that its SBOMs are tailored to platform/build configuration and installed modules; the Qt Online Installer places them in the version-specific `sbom/` directory, while Qt source builds can generate SBOMs using `-sbom`. The current PyPI wheel metadata pages are not themselves a substitute for these build-specific module/plugin/system-library SBOM records.

### Required follow-up remains unchanged

1. Obtain or generate version-, platform-, module- and build-matched Qt SBOM evidence for the actual PySide6 6.12.1 / WebEngine 6.12.1.140 / Shiboken6 6.12.1 files, and reconcile it to the 308-path component map.
2. Resolve the six ambiguous file-to-distribution matches and preserve the generated `qt.conf` as a generated configuration file with its own review, not an invented upstream package attribution.
3. Identify and include the actual license and copyright notices for the Qt and WebEngine/Chromium components that the final bundle ships.
4. Substantiate the distribution route: comply with the applicable LGPL obligations for the exact modules or confirm a valid commercial entitlement. Do not infer this from the wheel's OR expression.
5. Keep OpenSSL/CPython notices, Inno Setup production-use terms and clean-machine lifecycle acceptance as separate Gate 0 items.

**Gate 0 remains OPEN.** This section records package metadata and narrows the upstream request. It is not a legal opinion, proof of exclusive rights, LGPL compliance finding, Qt Commercial entitlement, or authorization to distribute a proprietary/paid desktop binary.
