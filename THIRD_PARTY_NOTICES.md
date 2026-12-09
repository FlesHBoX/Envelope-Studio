# Third-party notices

Envelope Studio's own source code is licensed under the MIT License in [LICENSE](LICENSE). That license does not replace the licenses of bundled Python, Qt, or other third-party components, or the asset-specific terms for artwork.

The release build places `THIRD_PARTY_LICENSES.txt` in the packaged application folder. In the current PyInstaller layout it is under `dist\EnvelopeStudio\_internal`. It contains license and notice files collected from every distribution pinned in `requirements-lock.txt`, the Python runtime used for the build, and the LGPLv3/GPLv3 license texts in `LICENSES/`. The package list below records the versions and license metadata used for this release. The lock includes both application and build dependencies; not every listed package is necessarily present in the frozen application.

## Python runtime

The Windows release is built with CPython 3.14.6. Its `LICENSE.txt`, including the Python Software Foundation license and notices/terms for bundled components and Microsoft-distributed code, is included in `THIRD_PARTY_LICENSES.txt`.

## Locked Python distributions

The following versions are pinned in `requirements-lock.txt`. License expressions are taken from the installed distribution metadata or, for PyInstaller hooks, its included license file.

| Distribution | Version | Declared license |
| --- | ---: | --- |
| altgraph | 0.17.5 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| idna | 3.21 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| mcp | 1.30.0 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pefile | 2024.8.26 | MIT |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| pyinstaller | 6.22.3 | GPL-2.0-or-later with bootloader exception; runtime hooks are Apache-2.0 |
| pyinstaller-hooks-contrib | 2026.11 | GPL-2.0-or-later for standard hooks; Apache-2.0 for runtime hooks |
| PyJWT | 2.15.1 | MIT |
| PySide6_Addons | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial terms also available |
| PySide6_Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial terms also available |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pywin32 | 312 | PSF |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| setuptools | 84.2.1 | MIT |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; commercial terms also available |
| sse-starlette | 3.7.1 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uvicorn | 0.56.0 | BSD-3-Clause |

PyInstaller's bootloader exception permits the bootloader to be embedded in and distributed with other programs. The full PyInstaller and hook license texts are in `THIRD_PARTY_LICENSES.txt`.

## Qt and PySide

The current onedir build includes Qt/PySide libraries and plugins as separate files. The build excludes unused Qt PDF, Qt Virtual Keyboard, Qt QML, and Qt Quick components; the release installer also removes those exact files from the application installation directory when upgrading from a build that included them. The components retained in the current build include Qt Core, Gui, Network, OpenGL, PrintSupport, Svg, Widgets, image-format plugins, and Qt translations.

The five matching Qt 6.12.1 and PySide6/Shiboken6 source archives are published as separate assets with each GitHub release. The workflow verifies each archive against Qt's published SHA-256 before publication; `SHA256SUMS.txt` includes hashes for all source and application assets. See [LIBRARY_REPLACEMENT.md](LIBRARY_REPLACEMENT.md) for the source archive list, component mapping, and replacement instructions.

PySide6 and shiboken6 identify LGPLv3/GPL alternatives in their package metadata and also reference Qt commercial terms. The Qt module-specific terms matter:

- [Qt Licensing](https://doc.qt.io/qt-6/licensing.html) describes Qt's LGPL/GPL/commercial options, third-party code, and SBOMs.
- The versioned [Qt 6.12.1 third-party attribution list](https://doc.qt.io/qt-6.12/licenses-used-in-qt.html) identifies notices for the actual modules shipped. Relevant examples include FreeType, HarfBuzz, libjpeg-turbo, and libpng in Qt Gui; libtiff and libwebp in Qt Image Formats; and the Public Suffix List/libpsl in Qt Network. Review the complete component list and source notices for the shipped build.
- The full LGPLv3 and GPLv3 texts are included in `THIRD_PARTY_LICENSES.txt`. Consult the license and attribution files in the corresponding source archives published with the release for source-level details.

**Distribution review required:** bundling Qt in an onedir layout does not by itself establish license compliance. Review the LGPLv3 obligations for the exact Qt/PySide components distributed, including source access, replacement/relinking, and any installation information that applies. The corresponding source archives are made available with the published release rather than relying exclusively on third-party hosting. See [LIBRARY_REPLACEMENT.md](LIBRARY_REPLACEMENT.md) for the source list and replacement process. This notice is not legal advice or a compliance certification.

## Artwork

Artwork imported or downloaded by users may carry separate licenses. The source and license information for downloaded artwork should be reviewed before redistribution; Envelope Studio's MIT license does not grant rights to that artwork.
