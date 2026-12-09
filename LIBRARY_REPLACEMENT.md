# Qt and PySide library source and replacement information

Envelope Studio 0.9.0-rc.1 is built with Qt 6.12.1, PySide6 6.12.1, and Shiboken6 6.12.1. The application uses Qt/PySide under the GNU Lesser General Public License version 3. This document identifies the matching upstream source and explains how to replace the separately distributed libraries in the Windows onedir installation.

## Corresponding source

Each published GitHub release includes the following exact-version source archives as separate assets, alongside the installer and application ZIP. The release's `SHA256SUMS.txt` covers every source archive. The release workflow checks each downloaded archive against its SHA-256 value published by Qt before attaching it, so source availability does not depend only on a future link to Qt's site.

| Component | Release asset | Compressed size | Official Qt source |
| --- | --- | ---: | --- |
| Qt Base 6.12.1 | `qtbase-everywhere-src-6.12.1.tar.xz` | 49 MB | [Direct archive](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/qtbase-everywhere-src-6.12.1.tar.xz) |
| Qt SVG 6.12.1 | `qtsvg-everywhere-src-6.12.1.tar.xz` | 2.2 MB | [Direct archive](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/qtsvg-everywhere-src-6.12.1.tar.xz) |
| Qt Image Formats 6.12.1 | `qtimageformats-everywhere-src-6.12.1.tar.xz` | 1.8 MB | [Direct archive](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/qtimageformats-everywhere-src-6.12.1.tar.xz) |
| Qt Translations 6.12.1 | `qttranslations-everywhere-src-6.12.1.tar.xz` | 1.7 MB | [Direct archive](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/qttranslations-everywhere-src-6.12.1.tar.xz) |
| PySide6 and Shiboken6 6.12.1 | `pyside-setup-everywhere-src-6.12.1.tar.xz` | 17 MB | [Direct archive](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/pyside-setup-everywhere-src-6.12.1.tar.xz) |

The five source archives total approximately 72 MB compressed. The upstream directories are [Qt 6.12.1 submodules](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/) and [PySide6 6.12.1 sources](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/).

Qt Base provides the Core, Gui, Network, OpenGL, PrintSupport, and Widgets libraries and their Qt platform plugins. Qt SVG provides the Svg library and SVG plugins; Qt Image Formats provides the additional image-format plugins; Qt Translations provides the packaged `.qm` translation files. The PySide source project also contains Shiboken. These source archives correspond to the modules and plugins used in the onedir package; unused PDF, QML, Quick, and Virtual Keyboard components are excluded.

The onedir package contains `THIRD_PARTY_NOTICES.md` and `THIRD_PARTY_LICENSES.txt` beside the executable (under `_internal` in the current PyInstaller layout). See those notices for Qt/PySide license texts and third-party attributions. Qt's [LGPL licensing information](https://doc.qt.io/qt-6.12/lgpl.html) and its [open-source obligations guidance](https://www.qt.io/development/open-source-lgpl-obligations) describe the applicable terms and source obligations.

## Replacing the installed libraries

The installer does not bundle Qt into the application executable. Qt DLLs, Qt plugins, and the Python binding modules are separate files under the installation's `_internal` directory. This allows a user to replace compatible library files without modifying the application executable.

1. Download the source archives and `SHA256SUMS.txt` from the same published GitHub release as the installed application, then verify the archive hashes. The official Qt locations above are alternative download locations.
2. Close Envelope Studio and make a backup of the installation folder. Do not edit or remove files under the user's application-data directory.
3. Build modified versions for Windows x64 that match the release's Qt/PySide/Shiboken versions, ABI, compiler/runtime configuration, and the names of the distributed files. Preserve the licenses and notices for any changes and any additional components.
4. Replace the corresponding files in `_internal\PySide6` and `_internal\shiboken6` with the compatible rebuilt libraries and binding modules. Keep the existing directory structure and filenames; do not replace unrelated application files.
5. Launch `EnvelopeStudio.exe` from that installation. In **Help > About**, confirm the reported Qt version. Exercise artwork import/rendering, document open/save, printing, and PDF export to check that the replacement libraries work with the application.
6. To confirm which files Windows loaded, inspect the running `EnvelopeStudio.exe` modules with a DLL inspection tool and verify their paths point into the installation's `_internal` directory. Restore the backup if startup or these checks fail.

Modified libraries must remain interface-compatible with the application and with each other. The version display and runtime checks do not certify that a modified library build is correct or that all license obligations are met. Review the LGPLv3 and all applicable third-party terms when redistributing modified or unmodified builds. This document is technical information, not legal advice or a compliance certification.
