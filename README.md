# Envelope Studio — 0.1.0 (development starter)

A local, native PySide6 envelope editor for Windows. Designed around physical page coordinates rather than browser print scaling. This is a source-code prototype, not a tested Windows release.

## Start on Windows

1. Extract the whole ZIP to a folder. Install a supported 64-bit Python (3.11 or 3.12 recommended) if needed.
2. Double-click `setup.bat` to create a local virtual environment and install PySide6 from PyPI.
3. Double-click `run.bat` to launch. Or from PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Use `File > Open` to open `examples/Snake Sample.envlp`. The sample and the default addresses are fictional placeholders. Edit them and Save As to make your own reusable base design.

## First: test printing

- `Settings > Envelope size`: defaults to #10, 9.5 × 4.125 inches. The application never deliberately scales a design to fit a different paper size.
- `Settings > Printer profile`: choose the installed printer; set rotation (0/180), X/Y corrections, manual margins, vector or 300/600 DPI raster output, and an optional envelope loading reminder. The printer's reported paper names are listed. Profiles are stored per printer, not per document or paper size in this release.
- `File > Print calibration`: use the same tray and media settings as Word, selecting #10 envelope and landscape if necessary. Check the arrow against the flap edge. Measure the three-inch horizontal ruler and one-inch vertical ruler. Check which border lines printed completely, and the positions of the one-inch crosshairs. Use the rotation setting instead of rotating individual objects. If the entire page printed 0.05 inches too far right in output axes, set X correction to -0.05 inches. Then repeat the calibration.
- `File > Export calibration PDF`: creates an uncorrected, physically sized PDF for comparison. Print from a PDF viewer at actual size. `File > Export PDF` similarly exports an uncorrected document independent of printer profile.
- Try printing the snake sample in vector mode, then 300 or 600 DPI raster if the driver truncates vector artwork. The raster mode sends a single pre-rendered image; this is not a guarantee against driver failures.
- Qt requests paper size and orientation, then checks the size returned by the driver before printing. It uses full-page coordinates and does not apply fit-to-page scaling. Hardware clipping remains possible. Driver tray selection and paper handling remain in the native print dialog; Qt cannot guarantee that a printer obeys its reported settings. Margin guides are manually calibrated, not automatic measurements. Changing printer/media requires rechecking.
- The lower-right postal guide is 4.75 × 0.625 inches; postage guide is illustrative. These guides and selection outlines do not appear in exports. For unusually small media, guides are clipped to the envelope. Check the recipient's facility rules before sending decorated mail.

## Editor and artwork

- Select the address blocks or any artwork on the canvas, or via the object list. Drag to move, edit exact positions and sizes in inches on the right, rotate, flip, duplicate, reorder or delete. Lock movement to avoid accidentally dragging an address. Locking does not prevent editing properties, and locked objects must be unlocked before deletion.
- Text uses the selected installed font and is clipped to its object box; enlarge the box if address lines are cut off. Art is contained within its box and keeps its own proportions; the aspect-ratio checkbox links width/height edits.
- Import SVG, PNG or JPEG artwork from disk. Imported files are copied into the local library and embedded in the current design. Static SVG only: external references, CSS style elements, embedded raster images and active SVG features are rejected. QtSvg does not implement every SVG feature.
- `Artwork Library > Online`: search Iconify for `snake`, `cat`, `flower`, etc. Click a result to see the set's license and source link, then Preview or Download & add. The latter saves the SVG into the local library and adds an independent copy to the current design. The Local tab lists saved artwork, available offline. Online results are the first 64 API results (filtered to those with license metadata). Preview requests download temporary data; only Download & add persists it. Search is asynchronous within the app; it sends search terms and selected artwork identifiers, not document content.
- License details (including source and author when supplied) are stored in local JSON sidecars and embedded in documents. Icon sets have different licenses; check requirements, especially if redistributing assets or documents. This is not a blanket grant of unrestricted rights. The source link is available on each online result. The SVG sample is original placeholder artwork.
- Library storage uses Qt's AppLocalDataLocation (normally under your Windows local AppData directory), rather than Program Files, to remain writable without administrator privileges. Use **Open library folder** to inspect or back up the cache. Designs embed assets, so the library can be moved or deleted without breaking existing files.

## Build and file association

`build.bat` installs PyInstaller into the existing venv and builds a standalone folder at `dist\EnvelopeStudio`. Keep all files in that folder together. To register `.envlp` for the current user after building, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\register-filetype.ps1
```

The script registers a ProgID and Open With entry. If Windows requires you to choose the default, right-click a `.envlp` file, select Open with, choose EnvelopeStudio.exe, and select Always. No admin access should be needed. If you move the build, re-register the new path using `-Exe`. No full installer or custom application icon is included yet. The EXE and file association have not been built/tested here.

## Source structure

```
main.py                       Qt entry point, accepts file path argument
envelope_studio/
  model.py                    Versioned ZIP + JSON format, physical-point geometry
  artwork.py                  Iconify provider, local library, SVG validation
  render.py                   Shared drawing, calibration, print, PDF, profile
  window.py                   Qt editor, artwork panels, document and print UI
examples/Snake Sample.envlp   Self-contained test design
tests/test_core.py            Standard-library model and artwork tests
```

Run the core tests using `python -m unittest discover -s tests -v`. No Qt is required for these tests. All Python source compiled and all five core tests passed in the authoring environment, including roundtrip storage, cache, mock provider, SVG validation and version handling. PySide6 was not installed and pip network access was unavailable, so no GUI, live API, PDF output, printer, EXE or Windows registry behavior was exercised. Use the first-run and calibration procedures as acceptance tests. Please report errors with tracebacks (launch via `run.bat` or console).

Next iterations: direct resize/rotation handles, canvas file drops, undo/redo, live printer preview, multiple profiles per printer/media, automatic margin reporting, batch printing, recent files, richer art thumbnails, tags/favorites, additional providers, app icon and installer. Openclipart is a candidate, but its documented API requires credentials; no integration has been added. No source scraping is performed.

## Reference documentation

- https://iconify.design/docs/api/search.html
- https://iconify.design/docs/api/queries.html
- https://openclipart.org/api/tutorial
- https://doc.qt.io/qtforpython-6/PySide6/QtPrintSupport/QPrinter.html
- https://doc.qt.io/qtforpython-6/PySide6/QtGui/QPageLayout.html
