# Windows desktop artifact inventory — 8 December 2026

**Purpose:** record what the current PyInstaller Windows artifact actually distributes, so the Qt/PySide licensing and packaging gate is based on observed files rather than only `pyproject.toml`.

**Result:** artifact inspection completed; Gate 0 remains open. This inventory is not legal advice and does not establish which license option was selected for every Qt or third-party component.

## 1. Artifact provenance

| Field | Observed value |
|---|---|
| GitHub Actions workflow | [Windows Desktop Build](../.github/workflows/windows-desktop.yml) |
| Workflow run | [47964408288](https://github.com/blvxx/HookStorm/actions/runs/47964408288) |
| Source branch / commit | `investigation/confirmed-facts-provenance-20261208` / `4290ee915ee77d57cd97e19fd110f85dbc1c5fa0` |
| Package version embedded in app | `0.1.0a5` |
| Artifact name / ID | `HookStorm-Windows-Desktop` / `16124924622` |
| Artifact SHA-256 | `d2d9c0d1532d43a26adeacc00be410a8ec0f61c61607c0e5014f96181e02be06` |
| ZIP size | 461,528,784 bytes (about 440 MiB) |
| ZIP entries | 4,111 |
| Installer | `installer/HookStorm-Setup-0.1.0a5.exe` — 183,572,501 bytes |
| Main executable | `HookStorm/HookStorm.exe` — 8,405,196 bytes |

The artifact was a CI review build, not a public desktop release. Its contents can expire under GitHub Actions artifact retention.

## 2. Build and runtime import boundary

The workflow uses:

```powershell
python -m PyInstaller --noconfirm --clean --windowed --onedir --name HookStorm --collect-all PySide6 --collect-all shiboken6 --collect-all hookstorm packaging/desktop_entry.py
```

The desktop entry point imports these Qt APIs directly:

- `PySide6.QtCore`
- `PySide6.QtWebEngineCore`
- `PySide6.QtWebEngineWidgets`
- `PySide6.QtWidgets`

That import list is not the same as the distributable inventory. The broad `--collect-all PySide6` rule copies substantially more Qt modules and plugins than the four direct import namespaces.

## 3. Observed PySide / Qt inventory

The archive contains these package metadata versions:

| Distribution | Version | Metadata license expression |
|---|---:|---|
| PySide6_Addons | 6.12.1 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| PySide6_Essentials | 6.12.1 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| PySide6_Pdf | 6.12.1.140 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| PySide6_WebEngine | 6.12.1.140 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| shiboken6 | 6.12.1 | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |

Observed counts in `HookStorm/_internal`:

- 61 Qt Python extension modules (`.pyd` files).
- 152 Qt runtime DLLs matching `Qt6*.dll`.
- 76 DLLs under `PySide6/plugins/`, spread across 25 plugin categories.
- 104 DLLs under `PySide6/qml/`.
- Additional Qt WebEngine resources, locale packs, tools, helper processes, and platform libraries.

The 61 Python extension module names are:

```text
Qt3DAnimation, Qt3DCore, Qt3DExtras, Qt3DInput, Qt3DLogic, Qt3DRender,
QtAxContainer, QtBluetooth, QtCanvasPainter, QtCharts, QtConcurrent,
QtCore, QtDataVisualization, QtDBus, QtDesigner, QtGraphs, QtGraphsWidgets,
QtGui, QtHelp, QtHttpServer, QtLabsStyleKit, QtLocation, QtMultimedia,
QtMultimediaWidgets, QtNetwork, QtNetworkAuth, QtNfc, QtOpenGL,
QtOpenGLWidgets, QtPdf, QtPdfWidgets, QtPositioning, QtPrintSupport,
QtQml, QtQmlFeatures, QtQuick, QtQuick3D, QtQuickControls2, QtQuickTest,
QtQuickWidgets, QtRemoteObjects, QtScxml, QtSensors, QtSerialBus,
QtSerialPort, QtSpatialAudio, QtSql, QtStateMachine, QtSvg, QtSvgWidgets,
QtTest, QtTextToSpeech, QtUiTools, QtWebChannel, QtWebEngineCore,
QtWebEngineQuick, QtWebEngineWidgets, QtWebSockets, QtWebView, QtWidgets,
QtXml
```

### 3.1 GPL-only module overlap in the observed archive

The current Qt 6.12 licensing page identifies a set of modules that are GPLv3-only in the open-source distribution. The following entries from that list are present in this artifact:

| Qt module named by Qt | Observed artifact evidence |
|---|---|
| Qt Canvas Painter | `QtCanvasPainter.pyd`, `Qt6CanvasPainter.dll` |
| Qt Graphs | `QtGraphs.pyd`, `QtGraphsWidgets.pyd`, `Qt6Graphs.dll`, `Qt6GraphsWidgets.dll` |
| Qt HTTP Server | `QtHttpServer.pyd`, `Qt6HttpServer.dll` |
| Qt Lottie Animation | `Qt6Lottie.dll`, `plugins/vectorimageformats/qlottievectorimage.dll` |
| Qt Network Authorization | `QtNetworkAuth.pyd`, `Qt6NetworkAuth.dll` |
| Qt QML Compiler | `Qt6QmlCompiler.dll` |
| Qt Quick 3D | `QtQuick3D.pyd` and `Qt6Quick3D*.dll` runtime libraries |
| Qt Quick 3D Physics | `Qt6Quick3DPhysics.dll` |
| Qt Quick Timeline | `Qt6QuickTimeline.dll` |
| Qt Virtual Keyboard | `Qt6VirtualKeyboard.dll`, `Qt6VirtualKeyboardQml.dll`, `plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll` |

This establishes that GPL-listed components are **packaged** by the current broad collection rule. It does not establish that HookStorm imports or executes each component at runtime. Packaging an unused binary still requires a distribution-license review; do not assume that unused files can be ignored.

The following other modules from the Qt 6.12 GPL-only list were not observed by filename in this artifact: Qt CoAP, Qt GRPC, Qt MQTT, and Qt Wayland Compositor. This is a package-file observation, not a guarantee about future builds.

## 4. Plugin inventory

The 76 DLLs below the regular Qt plugin directory are distributed in these categories:

| Category | DLL count |
|---|---:|
| assetimporters | 1 |
| canbus | 6 |
| designer | 4 |
| generic | 1 |
| geometryloaders | 2 |
| geoservices | 2 |
| iconengines | 1 |
| imageformats | 10 |
| multimedia | 2 |
| networkinformation | 1 |
| platforminputcontexts | 1 |
| platforms | 4 |
| position | 3 |
| qmltooling | 13 |
| renderers | 2 |
| renderplugins | 1 |
| sceneparsers | 3 |
| scxmldatamodel | 1 |
| sensors | 2 |
| sqldrivers | 6 |
| styles | 1 |
| texttospeech | 3 |
| tls | 3 |
| vectorimageformats | 1 |
| webview | 2 |
| **Total** | **76** |

The QML subtree contains another 104 DLLs, including Quick 3D, WebEngine, virtual keyboard, and other QML extension plugins. The next packaging review must identify the minimal runtime plugin set rather than carrying every installed QML plugin by default.

## 5. Other material native components observed

- `Qt6WebEngineCore.dll` — 204,218,168 bytes.
- Qt WebEngine resource packs — about 101 MiB total under `PySide6/resources/`.
- Qt locale and translation assets — about 59 MiB under `PySide6/translations/`.
- `QtWebEngineProcess.exe` — helper process included.
- FFmpeg-related files include `avcodec-63.dll`, `avformat-63.dll`, `avutil-61.dll`, `swresample-7.dll`, `swscale-10.dll`, and the Qt FFmpeg multimedia plugin.
- The archive also contains developer-oriented Qt tools such as Assistant, Designer, Linguist and QML tools; their inclusion is not shown to be required by the HookStorm desktop runtime.

Qt's own guidance notes that Qt WebEngine/Chromium and FFmpeg contain separate third-party licensing obligations, including LGPLv2.1-covered components in relevant distributions. They need a release-specific review even if a commercial Qt package is later selected.

## 6. License and notices evidence in this artifact

The Qt package metadata contains the dual-license expression shown above. Five Qt/Shiboken distributions include a `LicenseRef-Qt-Commercial.txt` pointer explaining that commercial licensees must follow their written agreement. The presence of that text is **not proof** that HookStorm has a valid commercial Qt license.

The archive's distribution metadata includes license files for HookStorm, Click and Pluggy, plus the five Qt commercial-license reference files. No full LGPL/GPL license text was found among the packaged `dist-info/licenses` files inspected. Therefore, the artifact is not yet demonstrated to contain the license copy, source availability information, relinking/replacement instructions, and third-party notices that would be needed for an LGPL route.

The workflow installs the desktop extra with ordinary `pip install -e ".[desktop]"`; it does not show the use of Qt's Commercial Edition package source or a Qt commercial license entitlement.

## 7. Gate 0 decision and next actions

**Gate status: OPEN.** The artifact inventory is now evidenced, but neither an LGPL-compliant distribution path nor a commercial Qt license has been approved. No paid/proprietary desktop binary should be published from this workflow in its current state.

| Priority | Remaining action |
|---|---|
| P0 | Decide the intended license route for the desktop binary: GPL-compatible open-source distribution, LGPL-compliant distribution, or the appropriate Qt Commercial Edition. Obtain qualified legal review where needed. |
| P0 | Build a focused PyInstaller configuration that collects only the required Qt bindings, Qt runtime DLLs, WebEngine resources, and plugins. Confirm no GPL-only Qt modules remain unless the selected license route allows them. |
| P0 | Rebuild and compare the artifact; run packaged executable, WebEngine, report-download, clean-install, upgrade, and uninstall smoke tests on a clean Windows profile. |
| P1 | Produce a per-component dependency/SBOM inventory for Qt, Chromium, FFmpeg, OpenSSL, image codecs, Python packages, and installer tooling. |
| P1 | Add the full license texts, third-party notices, source/relinking instructions, and any installation information required by the chosen license route. |
| P1 | Re-check the Inno Setup terms and the actual number of concurrent CI compiler users before production installer distribution. |

This audit records packaged files and upstream documentation. It does not determine legal compatibility for the entire HookStorm work or substitute for legal advice.

## 8. Focused Windows desktop packaging merged — 8 December 2026

PR #219 is merged into `main` as commit `9cdb327cf27a8c219aa492ddd54c58c9094a0d18`. The Windows build uses import-driven Qt collection and two HookStorm-only PyInstaller hooks instead of package-wide `--collect-all PySide6` / `--collect-all shiboken6`. The QtQml hook preserves Qt dependency analysis but omits the unused full QML import tree; the QtGui hook omits the unused virtual-keyboard platform input plugin. The built-in QtWebEngine hook remains enabled.

| Field | Observed value |
|---|---|
| PR | [#219 — merged](https://github.com/blvxx/HookStorm/pull/219) |
| Merge commit | `9cdb327cf27a8c219aa492ddd54c58c9094a0d18` |
| Re-based PR source commit | `d16161a920baaaa80b69a29bb1baf880609b8d83` |
| Windows workflow run | [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361) |
| CI workflow run | [48131800376](https://github.com/blvxx/HookStorm/actions/runs/48131800376) |
| Artifact ID | `16198659549` |
| Artifact SHA-256 | `aea4ff41232d4141fe12f77b716e956fb0d7e74bb6724682552538c634386ef8` |
| ZIP size | 336,731,571 bytes (about 321 MiB) |
| Embedded package version | `0.1.0a5` |
| Main executable | `HookStorm.exe` — 8,290,227 bytes |
| Installer | `HookStorm-Setup-0.1.0a5.exe` — 136,832,842 bytes |

### 8.1 Before / after inventory

| Inventory item | Original broad-collection artifact | Focused candidate |
|---|---:|---:|
| ZIP size | 461,528,784 bytes | 336,736,246 bytes |
| Archive entries | 4,111 | 447 |
| Qt Python extension modules (`.pyd`) | 61 | 13 |
| Qt runtime DLLs (`Qt6*.dll`) | 152 | 19 |
| Regular Qt plugin DLLs | 76 | 36 |
| QML plugin DLLs | 104 | 0 |
| Files under the QML import tree | 2,630 | 0 |
| Matches in the targeted Qt 6.12 GPL-only filename audit | Multiple | 0 |

The detailed file-count inventory above was measured on the first focused artifact from run [48116223934](https://github.com/blvxx/HookStorm/actions/runs/48116223934): it was about 27% smaller by ZIP size and had no QML import tree or known Qt 6.12 GPL-only filename matches. PR #219 was then re-based without changing its five packaging/test files; the final pre-merge run [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361) rebuilt the bundle, passed the same Qt filename audit, packaged-executable smoke checks and installer compilation, and uploaded the artifact identified above.

### 8.2 Runtime and workflow validation

The Windows workflow run [48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361) completed all of the following successfully on the re-based PR source commit:

- desktop lifecycle and package smoke tests;
- PyInstaller onedir build using the focused hooks;
- targeted audit for known Qt 6.12 GPL-only components;
- packaged executable `--version` check;
- packaged desktop `--smoke-test`;
- Inno Setup per-user installer compilation;
- upload of the Windows desktop application and installer as a CI artifact.

This is **CI-verified packaging evidence for the implementation now merged in main**, not a public desktop release or a complete license clearance. The artifact is retained by GitHub Actions for a limited period and is not a permanent public installer.

### 8.3 Additional native-library and license-metadata observations

A second scan of the final focused ZIP found the following items:

| Item | Observed evidence | What remains unknown |
|---|---|---|
| OpenSSL native libraries | `libcrypto-3-x64.dll` (6,946,448 bytes; embedded string/build path identifies OpenSSL 3.5.9; SHA-256 `d51f2b081e5ac0f94c2bf15650a6b55cf48da1de8c313c9f90003d9ed08ccc9e`) and `libssl-3-x64.dll` (1,296,520 bytes; same 3.5.9 build-path marker; SHA-256 `a2cb46897a5365a740c8f898bf1b9119ba23f01807ad0ba1efb69a9997b43ba0`); plus `libcrypto-3.dll` (5,231,472 bytes; embedded string identifies OpenSSL 3.0.16; SHA-256 `ccfffddcd3defb8d899026298af9af43bc186130f8483d77e97c93233d5f27d7`) and `libssl-3.dll` (794,992 bytes; SHA-256 `007142039f04d04e0ed607bda53de095e5bc6a8a10d26ecedde94ea7d2d7eefe`). | Two distinct OpenSSL version families are present (3.5.9 and 3.0.16). The strings establish version markers in the two `libcrypto` DLLs and a matching build-path marker in the `-x64` `libssl` DLL; exact package provenance, loading relationship and license/notice obligations still need verification. |
| Packaged Python distribution metadata | Only three `.dist-info` metadata/license directories were found: HookStorm 0.1.0a5, Click 8.5.1 and Pluggy 1.7.0. | No PySide6, Shiboken6, Qt or OpenSSL `.dist-info` metadata/license directory was present in the inspected archive. Upstream license and notice obligations must be resolved from the actual dependency/build inventory, not inferred from the absence of metadata. |
| FFmpeg-named DLLs | No files matching the common `avcodec`, `avformat`, `avutil`, `swresample` or `swscale` DLL names were found in this focused ZIP scan. | This filename check alone does not establish whether codecs or FFmpeg-derived code are embedded in other binaries or WebEngine resources. |

These observations make the packaging smaller, but also show why archive contents and PyPI metadata alone are not a complete SBOM or a complete license-notice package.

### 8.4 Remaining licensing and distribution work

The focused candidate materially reduces unnecessary Qt modules and removes the known GPL-only filename matches checked by this script. It does not settle the full Qt or native dependency license position. Still required:

- map every remaining PySide6/Shiboken/Qt module, plugin, DLL and data file to an exact component/version/license;
- review Qt WebEngine, Chromium, FFmpeg, OpenSSL, image codecs and other native dependencies, including their separate notices/redistribution terms;
- select and validate an LGPL-compliant distribution route or an applicable Qt Commercial Edition route, including the required license copies, source availability, replacement/relinking and installation information;
- produce a complete resolved dependency inventory/SBOM and consolidated third-party notices;
- review Inno Setup commercial-use/CI terms;
- test install, upgrade, uninstall, report downloads and WebEngine behavior on a clean Windows profile after the packaging change is merged.

**Gate 0 remains OPEN.** PR #219 is merged and the focused packaging is now part of main, but it does not make the desktop distribution legally cleared or authorize paid/proprietary distribution.

## 9. References

- [Qt 6.12 licensing and GPL-only module list](https://doc.qt.io/qt-6.12/licensing.html)
- [Qt for Python commercial-use guidance](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt LGPL/GPL obligations](https://www.qt.io/development/open-source-lgpl-obligations)
- [Qt Open Source Licensing FAQ — LGPL and third-party components](https://www.qt.io/faq/qt-open-source-licensing)
- [Original broad-collection Windows desktop workflow run 47964408288](https://github.com/blvxx/HookStorm/actions/runs/47964408288)
- [Initial focused inventory Windows workflow run 48116223934](https://github.com/blvxx/HookStorm/actions/runs/48116223934)
- [Re-based merged-PR Windows workflow run 48131800361](https://github.com/blvxx/HookStorm/actions/runs/48131800361)
- [Focused packaging PR #219](https://github.com/blvxx/HookStorm/pull/219)
- [Windows desktop workflow](../.github/workflows/windows-desktop.yml)
- [Desktop entry point](../src/hookstorm/desktop.py)

- [Qt 6.12 licensing and GPL-only module list](https://doc.qt.io/qt-6/licensing.html)
- [Qt for Python commercial-use guidance](https://doc.qt.io/qtforpython-6/commercial/index.html)
- [Qt LGPL/GPL obligations](https://www.qt.io/development/open-source-lgpl-obligations)
- [Qt Open Source Licensing FAQ — LGPL and third-party components](https://www.qt.io/faq/qt-open-source-licensing)
- [Windows desktop artifact run 47964408288](https://github.com/blvxx/HookStorm/actions/runs/47964408288)
- [Windows desktop workflow](../.github/workflows/windows-desktop.yml)
- [Desktop entry point](../src/hookstorm/desktop.py)


## 10. Schannel candidate: exact Qt WebEngine and PDF bundle evidence — 9 December 2026

A second pass over the inspected PR #242 artifact `16232447779` used the manifest's actual packaged-file paths, not only the installed build-environment distribution list. The ZIP is the same 332,547,783-byte artifact with SHA-256 `9fbc9622e75e6a41fa50e11cdfc39a64d2819505494aacb6e4d758fe0fb250f1`, built from `refs/pull/242/merge` at `e66a6bf2c63797171d2a8907e2b773481b047369`.

### Observed packaged files

| Scope | Measured result |
|---|---:|
| Files below `HookStorm/_internal/PySide6/` | 304 |
| PySide Qt Python extension modules (`.pyd`) | 13 |
| Qt runtime DLLs named `Qt6*.dll` | 19 |
| Files under the Qt plugin tree | 35 |
| Translation files under the PySide6 tree | 216 |
| Files under the Qt resources directory | 11 |
| Packaged paths containing `webengine` | 81 |

The 19 Qt runtime DLL names in the candidate are: `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Network.dll`, `Qt6OpenGL.dll`, `Qt6Pdf.dll`, `Qt6Positioning.dll`, `Qt6PrintSupport.dll`, `Qt6Qml.dll`, `Qt6QmlMeta.dll`, `Qt6QmlModels.dll`, `Qt6QmlWorkerScript.dll`, `Qt6Quick.dll`, `Qt6QuickWidgets.dll`, `Qt6SerialPort.dll`, `Qt6Svg.dll`, `Qt6WebChannel.dll`, `Qt6WebEngineCore.dll`, `Qt6WebEngineWidgets.dll`, and `Qt6Widgets.dll`.

The WebEngine paths include `Qt6WebEngineCore.dll`, `Qt6WebEngineWidgets.dll`, `QtWebEngineCore.pyd`, `QtWebEngineWidgets.pyd`, `QtWebEngineProcess.exe`, WebEngine resource `.pak` files, DevTools resources, QtWebEngine translations and locale packs. The inventory counts 81 matching paths; this count is a path classification, not a component count or an independent Chromium SBOM. The inspected PE file version for `Qt6WebEngineCore.dll` and `Qt6WebEngineWidgets.dll` is `6.140.0.0`; the artifact does not, by itself, establish the exact Chromium revision or the complete embedded third-party dependency set.

Two PDF-related runtime files are also present: `Qt6Pdf.dll` and `plugins/imageformats/qpdf.dll`. The PE file version observed for `Qt6Pdf.dll` is `6.140.0.0`. No `QtPdf.pyd` file appeared in the 13-module extension list; therefore this evidence supports the presence of the Qt PDF runtime/plugin files, not a claim that HookStorm exposes or uses the Python PDF binding.

### Static PE import relationships observed in the build manifest

The manifest's PE import lists also clarify the intended split between CPython's OpenSSL runtime and Qt's Schannel backend:

| Packaged PE file | Relevant static imports recorded |
|---|---|
| `HookStorm/_internal/_ssl.pyd` | `libssl-3.dll`, `libcrypto-3.dll`, `python312.dll` |
| `HookStorm/_internal/_hashlib.pyd` | `libcrypto-3.dll`, `python312.dll` |
| `HookStorm/_internal/libssl-3.dll` | `libcrypto-3.dll` |
| `HookStorm/_internal/PySide6/plugins/tls/qschannelbackend.dll` | `Qt6Core.dll`, `Qt6Network.dll`, Windows security libraries including `crypt32.dll`, `ncrypt.dll`, `secur32.dll`; no static `libssl` or `libcrypto` import |
| `HookStorm/_internal/PySide6/Qt6WebEngineCore.dll` | Qt runtime modules and Windows system libraries; no static `libssl` or `libcrypto` import in the recorded PE table |
| `HookStorm/_internal/PySide6/Qt6Pdf.dll` | Qt runtime modules and Windows system libraries; no static `libssl` or `libcrypto` import in the recorded PE table |

This supports the conclusion that the retained OpenSSL DLL pair is directly used by CPython's `_ssl` / `_hashlib` extension modules, while Qt's selected TLS plugin is the Schannel backend. It is an import-table observation, not a complete runtime dependency graph: explicit `LoadLibrary` calls, plugins, embedded code and other dynamic-loading paths may not appear in PE import tables.

### Build-environment Qt package metadata

The manifest's build-environment inventory records these installed distributions:

| Distribution | Version | Metadata `License-Expression` |
|---|---|---|
| `PySide6` | `6.12.1` | `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` |
| `PySide6_Addons` | `6.12.1` | same |
| `PySide6_Essentials` | `6.12.1` | same |
| `PySide6_Pdf` | `6.12.1.140` | same |
| `PySide6_WebEngine` | `6.12.1.140` | same |
| `shiboken6` | `6.12.1` | same |

For these distributions, the manifest records an installed build-environment license-file path named `LicenseRef-Qt-Commercial.txt`. This is a package metadata pointer/reference file, **not evidence that HookStorm owns a Qt Commercial entitlement**. The build-environment license-file paths must not be confused with license texts shipped in the application folder. The previously recorded archive scan found only HookStorm, Click and Pluggy license text files in the application bundle and no PySide6/Shiboken6/Qt/QtWebEngine/OpenSSL consolidated license-notice package.

### Consequence for Gate 0

This pass narrows the actual component inventory and makes two points explicit:

- Qt WebEngine and Qt PDF runtime files are present in this exact Schannel artifact and must be included in the eventual per-component license/notice review. Removing the optional Qt OpenSSL TLS plugin did not remove WebEngine or PDF runtime files.
- The focused list of 13 bindings and 19 Qt DLLs does not establish that the overall proprietary redistribution path is approved. Qt package metadata carries LGPL/GPL alternatives; WebEngine/Chromium and PDF-related third-party notices still need exact upstream-version mapping, applicable source/notice and relinking analysis, plus the chosen Qt LGPL or Commercial distribution route.

**Not established by this pass:** a complete Qt/PySide/Shiboken/Chromium/PDF dependency graph; exact Chromium revision; full upstream source provenance for every native file; inclusion of all required notices/source/relinking information in the installer; or a valid Qt Commercial license. Gate 0 remains OPEN. This remains a PR merge-ref CI review artifact, not a public release or a complete SBOM.

## 11. Current Windows candidate — CPython 3.14.11 / OpenSSL 3.5.10 (PR #246)

The previous sections describe the PR #242 artifact built on CPython 3.12.10 / OpenSSL 3.0.16. That runtime is now historical: PR [#246](https://github.com/blvxx/HookStorm/pull/246) merged the Windows workflow change to install official CPython 3.14.11 and verify its OpenSSL 3.5.10 runtime.

### Build and manifest

- Windows Desktop Build [run 48216988692](https://github.com/blvxx/HookStorm/actions/runs/48216988692) completed successfully.
- Artifact ID `16243996488`, size 335,755,581 bytes, SHA-256 `9aa35c2c55727c2fe278b8dbac2773a580e462170d1b17cc63f5cc5de1c266b1`.
- 441 archive entries: 440 payload files plus `HookStorm-build-manifest.json`. All 440 payload sizes and SHA-256 digests were independently checked against the manifest; all matched.
- Manifest source is `refs/pull/246/merge`, merge-ref commit `c9132aa430c4da837b8d2d5ca73e1c12dfdba055`, workflow run `48216988692`.
- Manifest build environment records CPython `3.14.11` on 64-bit Windows.

### Runtime files

| File | PE version | SHA-256 |
|---|---|---|
| `python314.dll` | `3.14.11150.1013` | `b197419fe856549a3615d2040de386aca089b8c4a76905079dd2fed2bad528b4` |
| `libcrypto-3.dll` | `3.5.10.0` | `2e9c9fc7863e9eeb8bc5a75b6e149425fe89e55bd6215928daeedba495baa01a` |
| `libssl-3.dll` | `3.5.10.0` | `bb341d208efc9bd568ee39200c7fe590057a4ffc08f1553978e11cd740e0caa9` |
| `qschannelbackend.dll` | `6.12.1.0` | `f516af5fc205612431183f868734fa063567a7f862a5bc2d8e99b24d0f690680` |

The manifest maps the packaged `libssl-3.dll` and `libcrypto-3.dll` to exact hash-matching candidates from the CPython `python_dlls` search root. Qt Schannel is present; `qopensslbackend.dll` is absent. Static import tables show the CPython `_ssl.pyd` / `_hashlib.pyd` relationship to the OpenSSL DLLs.

### Gate 0 limit

The archive contains only two explicit license texts (HookStorm and Pluggy). The full dependency SBOM and third-party notices, OpenSSL Apache-2.0 notices, Qt/PySide/Shiboken/WebEngine/Chromium/PDF license mapping, Qt LGPL-vs-Commercial distribution decision, Inno Setup terms and clean-profile acceptance remain open. This is a verified CI review artifact, not a public desktop release or legal clearance.

PR #246 is merged as `851f5b2dfb3f6b9392f4005a624806f09f163209`. The artifact was built from the PR merge ref; the checked-in Windows workflow file has the same blob SHA in the final main branch, but this should not be described as a Windows workflow run on the final main commit.

## 12. Current CPython 3.14.11 candidate after unused Qt PDF removal — PR #248

PR [#248](https://github.com/blvxx/HookStorm/pull/248) narrows the optional desktop extra to PySide6 Essentials and WebEngine instead of the broad PySide6 metapackage. This removes the PDF add-on that was being packaged despite no Qt PDF import in the HookStorm desktop entrypoint.

### Verified result

- Merge commit: `6b062c4f4cb01ef5f6690bae7e90d546b0e880fd`.
- Standard PR CI: 7/7 jobs passed; local webhook integration passed; Windows Desktop Build [run 48220275949](https://github.com/blvxx/HookStorm/actions/runs/48220275949) passed all steps.
- Artifact ID `16244688340`, ZIP size 331,551,966 bytes, SHA-256 `98e0bf49aba439b0bc8651900ed75826357376d64f42245a917a8bd1bc90ec6f`.
- 439 ZIP entries: 438 payload records and the manifest; every payload size and SHA-256 matches its manifest record.
- Installer is present at `installer/HookStorm-Setup-0.1.0a5.exe`.
- Manifest records CPython 3.14.11 and source `refs/pull/248/merge` / commit `53816799a864cb4cf5aa20e73d0ce735d627579a`.

### Qt dependency set and excluded PDF files

Build-environment metadata records only PySide6_Essentials 6.12.1, PySide6_Addons 6.12.1, PySide6_WebEngine 6.12.1.140 and Shiboken6 6.12.1. The broad PySide6 metapackage and PySide6_Pdf are absent. The archive does not contain `QtPdf.pyd`, `Qt6Pdf.dll` or `plugins/imageformats/qpdf.dll`.

The package still contains the Qt WebEngine runtime, Qt Schannel and CPython OpenSSL 3.5.10 runtime. The optional Qt OpenSSL backend remains absent. This is a package-scope result, not a complete native dependency map.

### Before / after delta

| Measure | PR #246 artifact | PR #248 artifact |
|---|---:|---:|
| ZIP size | 335,755,581 bytes | 331,551,966 bytes |
| ZIP entries | 441 | 439 |
| Manifest payload records | 440 | 438 |
| Separate PDF package | Present | Absent |
| `Qt6Pdf.dll` | Present | Absent |
| `qpdf.dll` | Present | Absent |

ZIP size reduction: 4,203,615 bytes. This compares two CI review artifacts built with the same CPython 3.14.11 baseline and is not a reproducible-build benchmark.

The new artifact is built from the PR merge ref, not a workflow run on final main. The relevant Windows workflow, pyproject, Qt audit, desktop source, build manifest, TLS preparation script, tests and installer files were blob-compared and were identical between the artifact source tree and final main.

**Gate 0 remains OPEN.** This optimization does not resolve Qt LGPL-vs-Commercial, WebEngine/Chromium notices, OpenSSL notices, the complete SBOM or Inno Setup rights. Only HookStorm and Pluggy license texts were found in the app bundle; no public installer or legal clearance is established.

## 13. Final-main Windows build artifact — 9 December 2026

After PR [#250](https://github.com/blvxx/HookStorm/pull/250) added a relevant-path `push` trigger, GitHub Actions built the Windows desktop application directly from the final `main` commit rather than a PR merge ref.

| Field | Verified value |
|---|---|
| Main SHA | `1eb7540885b32ee58f905d3233238958f807f30a` |
| Event / workflow | `push` / Windows Desktop Build |
| Workflow run | [48222257177](https://github.com/blvxx/HookStorm/actions/runs/48222257177) |
| Standard main CI | [48222257156](https://github.com/blvxx/HookStorm/actions/runs/48222257156), all 7 jobs passed |
| Artifact ID | `16247096407` |
| ZIP size | 331,476,100 bytes |
| ZIP SHA-256 | `f5bc331048c6b14ae22be65450fa21da8c722af16f23d94b192da7700fc43956` |
| Archive entries | 439: 438 payload files plus manifest |
| Manifest source | `refs/heads/main` / `1eb7540885b32ee58f905d3233238958f807f30a` |

All 438 payload sizes and SHA-256 values match their manifest records; there are no missing, unmanifested or mismatched files. The manifest records CPython 3.14.11 / Windows AMD64. The final installer is present at `installer/HookStorm-Setup-0.1.0a5.exe`, SHA-256 `8e2c2b2ee4b416995a2501c28ac9ea7876196b1b32042cd67122835853fca8a6`.

The actual bundle is consistent with the previously reviewed PDF-free dependency set: Essentials/Addons/WebEngine/Shiboken only; no broad PySide6 meta-package or PySide6_Pdf; no `QtPdf.pyd`, `Qt6Pdf.dll`, `qpdf.dll` or `qopensslbackend.dll`; Qt WebEngine and Schannel remain. CPython OpenSSL 3.5.10 DLLs are matched by exact hash to the installed Python DLL source inventory and are statically imported by CPython's `_ssl.pyd` / `_hashlib.pyd`.

This is stronger release engineering evidence because the manifest source is the final main SHA. It remains a CI artifact, not a public release or legal clearance. The archive has only HookStorm and Pluggy license texts; all Gate 0 third-party notices and Qt/Chromium/OpenSSL license-route questions remain open.

## 14. Coverage-limited CycloneDX SBOM — PR #252

PR [#252](https://github.com/blvxx/HookStorm/pull/252) merged as `995142b6434599f9c69982fac55d5f94ca3c1e3f`. The Windows workflow now emits `HookStorm-build-sbom.cdx.json` after the reproducible build manifest.

The inspected PR artifact came from Windows Desktop Build [run 48225958413](https://github.com/blvxx/HookStorm/actions/runs/48225958413), artifact ID `16248450131`, ZIP size 331,549,339 bytes, SHA-256 `e794bcc19242471b00caf0ea2ca3656fa36e464bda7e68bf02d778efbef9702b`. The ZIP contains 438 manifest payloads, the manifest and the CycloneDX JSON; all 438 payload bytes match the manifest size/hash records.

The SBOM declares CycloneDX 1.6, 464 components (438 files, 26 build-environment Python distributions), 107 static-import relationships and an `incomplete` composition. All file records map to the manifest; dependency references resolve; component references are unique; the embedded manifest digest matches the actual manifest. This is coverage-limited evidence, not a complete native dependency graph or legal clearance.

The artifact manifest is from PR merge ref `refs/pull/252/merge`, not final main. The push-triggered post-merge Windows Desktop Build [run 48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) is still in progress at the time of this audit update; verify the final-main artifact and embedded source SHA after it uploads. Gate 0 remains OPEN.

## 15. Final-main CycloneDX Windows artifact — PR #252 push build

The new SBOM exporter was exercised by a push build from exact final main commit `995142b6434599f9c69982fac55d5f94ca3c1e3f`, not only a pull request merge ref.

| Field | Verified value |
|---|---|
| Workflow | Windows Desktop Build, event `push` |
| Main SHA | `995142b6434599f9c69982fac55d5f94ca3c1e3f` |
| Workflow run | [48319244088](https://github.com/blvxx/HookStorm/actions/runs/48319244088) |
| Artifact ID | `16293402977` |
| ZIP size | 331,626,096 bytes |
| ZIP SHA-256 | `14c1dde336e2ef5397e744fcde54977aada6edd75a955d39446d3588e7ffd515` |
| Archive entries | 440: 438 payload files, manifest and CycloneDX JSON |
| Manifest source | `refs/heads/main` / exact `995142b` SHA |

All 438 payload files were read from the archive and matched manifest size and SHA-256 records exactly. The manifest records CPython 3.14.11 and the push workflow run. The archive contains the per-user installer and `HookStorm-build-sbom.cdx.json`.

The final-main CycloneDX JSON declares version 1.6, with 464 components (438 file records and 26 unique build-environment distributions) and 107 static-import relationships. Every file component path/hash maps to a manifest file; dependency references resolve; component BOM references are unique; the embedded manifest SHA-256 matches the exact manifest bytes. Coverage is `partial`, license coverage `incomplete`, and composition aggregate `incomplete`.

Qt Essentials/Addons/WebEngine/Shiboken remain; PDF runtime and optional Qt OpenSSL backend remain absent; Qt WebEngine and Schannel remain present. This closes the final-main SBOM provenance gap, but it does not close Gate 0: the SBOM is not a complete native dependency graph or legal opinion, and only HookStorm and Pluggy license texts were found in the app bundle. Third-party notices, Qt licensing route, WebEngine/Chromium obligations, OpenSSL notices, Inno Setup production-use decision and clean-profile acceptance remain open.

