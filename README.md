# Envelope Studio

**Version 0.9.0-rc.1** — a native Windows envelope editor built with Python and PySide6. Layout uses physical page coordinates so designs can be printed at their intended size without browser print scaling.

This is a release candidate. Printer drivers, media handling, and Windows installation behavior vary; verify output on your printer before mailing an envelope.

## Install and run from source

Use 64-bit Python 3.10 or later (Python 3.14.6 is used for release builds).

1. Run `setup.bat` to create `.venv` and install the application dependencies.
2. Run `run.bat`, or launch `main.py` from that environment.
3. Open `examples/Snake Sample.envlp` to explore a sample design. Its addresses are fictional.

PowerShell equivalent:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Editing and artwork

- Add and edit return and recipient addresses, text, and artwork. Set object positions and sizes in inches; move, rotate, flip, resize, group, align, distribute, lock, reorder, and undo changes.
- Import SVG, PNG, and JPEG files from disk, including multiple files or drag-and-drop. Artwork is kept in the per-user library and embedded in each saved design.
- The artwork library supports categories, tags, favorites, and sorting. Online search is available through SVG Repo and Iconify; internet access is required.
- Artwork organization is stored in a local SQLite database. Existing `library-index.json` metadata is imported on first launch; the original JSON file is left unchanged as a backup.
- SVG Repo search uses the MCP SDK. Search terms and artwork identifiers are sent to the selected provider; envelope contents are not. Online artwork can have different license terms. Review the source and license before using or redistributing it.
- SVG input is restricted to static, self-contained artwork. External references, active content, and embedded images are rejected. Some SVG features may still render differently because Qt does not implement every SVG feature.
- Artwork appearance controls include color and tonal changes. Changes are per object and preserve the original artwork.

## Documents, templates, and privacy

- `.envlp` files store design data and embedded artwork in a versioned ZIP/JSON format. `.envlpt` files are templates. This version reads document formats 1–3; older releases may not read documents saved with newer format features.
- Designs, artwork, printer profiles, and library organization stay on the local computer unless you choose to share or export them. Documents can contain personal addresses; take care when copying, exporting, or sharing them.
- Printer profiles and application preferences are stored in the user's local settings. The artwork cache and templates are stored under the user's local application data directory.

## Printing and PDF export

- Choose the envelope dimensions and printer/media settings explicitly. The application does not fit a design to another page size.
- Use **File > Print calibration** to check scale, rotation, offsets, and clipping. Driver-reported margins are estimates, not physical measurements. Tray selection and paper feeding remain printer-driver responsibilities.
- PDF exports use the document's physical page size and do not apply printer profile corrections. Print PDFs at actual size.
- Batch print and batch PDF export require all selected documents to have identical page dimensions. Check ordering, media, and a small test batch before a larger print job.

## Tests

With dependencies installed:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite includes core document, artwork, geometry, workflow, and Qt integration tests. Physical printer output and Windows shell behavior still require manual verification; see [RELEASING.md](RELEASING.md).

## Build on Windows

`build.bat` creates a standalone onedir application at `dist\EnvelopeStudio`. It installs the pinned release-build dependencies from `requirements-lock.txt`; the lock targets Windows x64 with Python 3.14.6.

The build derives the executable's Windows product name, description, and version metadata from `VERSION`. The installer uses `APP_VERSION` when provided and otherwise reads `VERSION`, so `installer.iss` can be compiled directly in Inno Setup 6 as well as through `build-installer.bat`.

To create the per-user installer, install Inno Setup 6 and run `build-installer.bat`. The installer registers `.envlp` and `.envlpt` file types as Open With options and does not require administrator privileges. Uninstalling the application does not delete user documents or application data.

For version history, see [CHANGELOG.md](CHANGELOG.md). For the tag-based GitHub release process, draft workflow, manual checks, and asset verification, see [RELEASING.md](RELEASING.md).

## License

Envelope Studio's source code is licensed under the MIT License; see [LICENSE](LICENSE). Third-party software distributed with the application has separate terms. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the `THIRD_PARTY_LICENSES.txt` included in the release build. Qt/PySide source and library replacement details are documented in [LIBRARY_REPLACEMENT.md](LIBRARY_REPLACEMENT.md). Artwork licenses remain asset-specific.
