# Envelope Studio — 0.7.2 (development prototype)

A local, native PySide6 envelope editor for Windows. Designed around physical page coordinates rather than browser print scaling. This is a source-code prototype. The user confirmed v0.1 native vector printing, scale, orientation, document saving and Iconify artwork import on Windows; The user also confirmed v0.2 driver margin detection and successful printing of a custom envelope. The user confirmed all 18 v0.3 acceptance checks on Windows, including SVG Repo, GUI editing, dark mode, native printing and PDF dimensions. The user subsequently confirmed all 14 v0.4 acceptance checks on Windows. The user subsequently confirmed all four v0.4.1 window-persistence checks. The user subsequently confirmed all 31 v0.5 composition acceptance checks on Windows. The user also confirmed all ten v0.5.1 pagination acceptance checks. The v0.7 source combines the planned v0.6 appearance and v0.7 workflow releases; new Qt and Windows behavior remains untested in the authoring environment.

## Start on Windows

1. Extract the whole ZIP to a folder. Install a supported 64-bit Python (3.11 or 3.12 recommended) if needed.
2. Double-click `setup.bat` to create a local virtual environment and install PySide6 and the MCP Python SDK from PyPI.
3. Double-click `run.bat` to launch. Or from PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Use `File > Open` to open `examples/Snake Sample.envlp`. The sample and the default addresses are fictional placeholders. Edit them and Save As to make your own reusable base design.

## First: test printing

- `Settings > Envelope size`: defaults to #10, 9.5 × 4.125 inches. The application never deliberately scales a design to fit a different paper size.
- `Settings > Printer profile`: choose the installed printer; set rotation (0/180), X/Y corrections, manual margins, vector or 300/600 DPI raster output, and an optional envelope loading reminder. The printer's reported paper names are listed. Profiles are stored per printer, not per document or paper size in this release. **Read driver margins** copies the minimum margins reported by Qt for the current envelope size into the guide fields. These are estimates, not measured values. File > Print with rendering mode provides one-off Vector / 300 DPI / 600 DPI overrides without changing the profile.
- `File > Print calibration`: use the same tray and media settings as Word, selecting #10 envelope and landscape if necessary. Check the arrow against the flap edge. Measure the three-inch horizontal ruler and one-inch vertical ruler. Check which border lines printed completely, and the positions of the one-inch crosshairs. Calibration borders are always 1/8, 1/4, 3/8 and 1/2 inch from the page edges; changing profile margins only changes the nonprinting editor guides. Use the rotation setting instead of rotating individual objects. If the entire page printed 0.05 inches too far right in output axes, set X correction to -0.05 inches. Then repeat the calibration.
- `File > Export calibration PDF`: creates an uncorrected, physically sized PDF for comparison. Print from a PDF viewer at actual size. `File > Export PDF` similarly exports an uncorrected document independent of printer profile.
- Try printing the snake sample in vector mode, then 300 or 600 DPI raster if the driver truncates vector artwork. The raster mode sends a single pre-rendered image; this is not a guarantee against driver failures.
- Qt requests paper size and orientation, then checks the size returned by the driver before printing. It uses full-page coordinates and does not apply fit-to-page scaling. Hardware clipping remains possible. Driver tray selection and paper handling remain in the native print dialog; Qt cannot guarantee that a printer obeys its reported settings. Margin guides are manually calibrated or estimated from the driver, not automatic physical measurements. Changing printer/media requires rechecking.
- The lower-right postal guide is 4.75 × 0.625 inches; postage guide is illustrative. These guides and selection outlines do not appear in exports. For unusually small media, guides are clipped to the envelope. Check the recipient's facility rules before sending decorated mail.

## Editor and artwork

- Select the address blocks or any artwork on the canvas, or via the object list. Drag to move, edit exact positions and sizes in inches on the right, rotate, flip, duplicate, reorder or delete. Lock movement to avoid accidentally dragging an address. Locking does not prevent editing properties, and locked objects must be unlocked before deletion. Delete removes a selected unlocked object when the canvas or layer list has focus; Ctrl+D duplicates it. Text entry controls retain native editing shortcuts. See the v0.3 editing controls below.
- The native font-family dropdown previews installed font families. Text uses the selected installed font and is clipped to its object box; enlarge the box if address lines are cut off. Art is contained within its box and keeps its own proportions; the aspect-ratio checkbox links width/height edits.
- Import SVG, PNG or JPEG artwork from disk. Imported files are copied into the local library and embedded in the current design. Static SVG only: recognized legacy W3C SVG 1.x DTD declarations are removed without fetching them; custom DTDs/entities, external references, processing instructions, embedded raster images and active SVG features are rejected. Simple static CSS is accepted, although Qt support varies. QtSvg does not implement every SVG feature.
- `Artwork Library > Online`: choose SVG Repo (default) or Iconify. SVG Repo uses the public Streamable HTTP MCP service, with style filters and up to 24 results per page. Scroll near the bottom for automatic loading, or click Load more. Further results append without clearing previous results, and overlapping asset IDs are suppressed. A failed continuation can be retried manually; changing the search fields requires a new search before continuing. Search one or two words (2–20 characters). Iconify retains its original 64-result search; style filters are disabled for it. Both local and online libraries use thumbnail grids with adjustable tile size. Online thumbnails progressively load in a single background worker, with selected results prioritized; SVG Repo preview URLs are preferred, and if missing, the verified SVG is retrieved instead. Iconify uses its SVG for the thumbnail. Session caches are bounded (32 MiB thumbnail bytes and 64 MiB original SVG bytes); only Download & add permanently stores artwork and embeds it in the design. Retry preview is available; the browser fallback opens SVG Repo's public search page. A new search discards queued previews from the previous search (the current request may finish). Search and explicit downloads are separate from thumbnail prefetch. Requests send search terms and artwork identifiers, not document content. The live MCP response format has not been exercised here; the provider is experimental.
- License details (including source and author when supplied) are stored in local JSON sidecars and embedded in documents. Icon sets have different licenses; check requirements, especially if redistributing assets or documents. This is not a blanket grant of unrestricted rights. The source link is available on each online result. The SVG sample is original placeholder artwork.
- Library storage uses Qt's AppLocalDataLocation (normally under your Windows local AppData directory), rather than Program Files, to remain writable without administrator privileges. Use **Open library folder** to inspect or back up the cache. Designs embed assets, so the library can be moved or deleted without breaking existing files.

## Build and file association

`build.bat` installs PyInstaller into the existing venv and builds a standalone folder at `dist\EnvelopeStudio`. Keep all files in that folder together. To register `.envlp` for the current user after building, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\register-filetype.ps1
```

The script registers a ProgID and Open With entry. If Windows requires you to choose the default, right-click a `.envlp` file, select Open with, choose EnvelopeStudio.exe, and select Always. No admin access should be needed. If you move the build, re-register the new path using `-Exe`. The installer and application icons are included; see the current build instructions below. The EXE and file association have not been built/tested here.

## Source structure

```
main.py                       Qt entry point, accepts file path argument
envelope_studio/
  model.py                    Versioned ZIP + JSON format, physical-point geometry
  artwork.py                  SVG Repo and Iconify providers, local library, session cache, SVG validation
  render.py                   Shared drawing, calibration, print, PDF, profile
  window.py                   Qt editor, artwork panels, document and print UI
  editing.py                  Clipboard payload, snapshot and handle geometry
  history.py                  QUndoStack transaction commands
  appearance.py               Persistent light/dark/system palettes
  recent.py                   Recent-file and folder helpers
  composition.py              Group geometry, alignment, distribution, snapping
examples/Snake Sample.envlp   Self-contained test design
tests/test_core.py            Standard-library model and artwork tests
tests/test_editing.py         Pure geometry, clipboard and thumbnail provider tests
tests/test_qt.py              Optional Qt integration smoke tests
tests/test_recent.py          Recent-file, paste-placement and cursor-direction tests
tests/test_composition.py     Groups, transforms, alignment, snapping, clipboard and format tests
tests/test_pagination.py      Provider pagination, metadata, duplicate suppression and session tests
```

Run tests with `python -m unittest discover -s tests -v` (or use the venv Python on Windows). For v0.5.1, all 33 standard-library tests pass; nine Qt integration smoke tests are skipped when PySide6 is absent. All source files compile. The print renderer is unchanged byte-for-byte from the user-tested v0.4.1 release. Native printing was confirmed by the user for v0.5; the new pagination GUI still needs Windows acceptance testing. No new dependencies.

## 0.5.1 — online artwork pagination

- SVG Repo: fetch additional pages when scrolling within one viewport of the bottom, with a short debounce. A Load more / Retry page button is available even if the first page does not fill the viewport. Results append, preserving selection and scroll position. A fresh search clears results and queued previews, not the bounded session caches.
- The first request is unchanged. Further requests inspect the MCP search tool input schema for `page`, `offset` or `cursor`. Explicit continuation metadata is preferred; a full 24-result page is treated as potentially having more results otherwise. Empty or wholly duplicate pages stop pagination. If the live schema differs, the application reports an error without losing earlier results; the existing browser fallback remains available.
- Iconify remains single-page. No document format, print renderer or dependency changes. Live MCP requests and Qt integration tests could not be executed in the authoring environment.

## 0.5.0 — composition

- **Selection:** click an object; Shift/Ctrl-click toggles additional objects. Drag empty canvas space to select intersecting object boxes; Shift/Ctrl-drag adds to the existing selection. Escape clears the selection or cancels an active drag. Ctrl+A selects all when canvas/object list has focus. The object list supports extended selection. Single-object properties are disabled when more than one object is selected.
- **Transforms:** drag a multi-selection or group to move it; arrow keys nudge all selected objects at the existing increments. Multi-selection handles resize uniformly about the opposite corner (including text font sizes) or rotate about the selection's bounding-box center. Group scaling is always proportional to avoid shear on rotated objects. Shift snaps rotation to 15 degrees. Single-object handles retain the previous aspect-ratio and text-box behavior.
- **Groups:** Arrange > Group (Ctrl+G) / Ungroup (Ctrl+Shift+G). Clicking any member selects the entire group. Groups are flat; grouping existing groups merges their members rather than creating nested groups. Layer stacking order is preserved. Arrange > Lock/Unlock selection acts on all selected members; a selection containing a locked object cannot be moved, transformed, cut, deleted, aligned or distributed. Select only unlocked objects to move them. Copy and duplicate are permitted and make unlocked copies. Grouped objects must be ungrouped to edit individual properties.
- **Arrange:** Align selection aligns each independent object/group by its transformed bounding-box edges or centers. Align to page positions the entire selection as one unit relative to the physical page. Distribution requires at least three independent objects/groups, preserves the first and last unit on the chosen axis and creates equal gaps between their transformed bounding boxes. If there is insufficient space, the gap can be negative (overlap). Internal group spacing is preserved.
- **Snap:** use the Snap checkbox above the canvas, or Arrange > Grid and snapping to configure object, page and printer-margin edges/centers plus optional grid snapping. The default is off to preserve the previous drag behavior. Snap applies to mouse movement, not resize, rotation or keyboard nudging. Hold Alt while dragging to bypass. Snap lines and the configurable grid are editor-only; they are never printed. Settings persist locally.
- **Clipboard/history:** all selected objects and embedded assets can be copied, cut, pasted or duplicated together. A single offset preserves relative placement and new group IDs prevent the copies from joining original groups. Ctrl+Shift+V pastes in place. Composition changes are undoable as single transactions; selection itself is not an undo step.
- **Artwork import:** drop SVG/PNG/JPEG files from Windows Explorer directly on the canvas, or select multiple files in the Import dialog. Files are validated and copied to the local artwork library. Dropped artwork is centered near the pointer with a small cascade for multiple files. Import is one document undo step; the saved artwork stays in the library. Internal artwork thumbnail dragging is not included yet.
- **Templates:** File > Save as template writes a self-contained `.envlpt` file (default location: AppLocalDataLocation/templates). File > New from template opens a new unsaved document, preserving addresses, locks, artwork and groups without changing the template. Saving a template does not mark the original design as saved. The template folder is local and private by default; files are portable and can be backed up. Existing `.envlp` documents may also be used as a template.
- **Compatibility:** v0.5 opens all previous version-1 files. Ungrouped designs still save in version 1 with no new fields. Grouped designs use version 2, containing a group ID on members; older releases cannot open version 2. Ungroup and save a separate copy to share with older versions. No changes to physical dimensions, rendering, printer profiles or existing local artwork.
- **Deferred:** SVG appearance/color editing remains planned for v0.6, nested groups, graphical template browsing and resize snapping are not implemented in this release.

## 0.4.1 — window layout persistence

- Saves the main window size, position, maximized/fullscreen state and the three panel widths in QSettings on successful close. On launch, restores geometry and splitter state using Qt's native methods. Qt adjusts off-screen window geometry when monitor arrangements change; the default layout is retained if no usable settings exist.
- No dependency, document format or print-rendering changes. Two optional Qt tests cover layout restoration and cancelled close. The 21 existing core tests pass; six Qt tests are skipped in the authoring environment because PySide6 is unavailable.

## 0.4.0 refinements

- Both artwork grids now assign a placeholder icon and an explicit item size before insertion, with a relayout when thumbnails arrive or sizes change. This addresses a reported first-load clipping bug; Windows visual verification is still needed.
- Transform handles use directional resize cursors and a custom circular-arrow rotation cursor. Qt's hover processing runs before the explicit handle cursor is set.
- Paste retains the source position if no object starts there. When a position is occupied, normal paste tries a 0.1-inch diagonal cascade (reversing direction near the page boundary). Ctrl+Shift+V / Edit > Paste in place overrides this. Selection and a status message confirm the new object. The operation remains undoable.
- File > Recent files lists the 12 most recently opened or saved envelopes, with duplicate suppression and paths in tooltips. Missing files can be removed individually; Clear recent files clears the list but leaves files on disk. New/Open/Save remember the last successful design folder; PDF export remembers a separate folder. These preferences stay in local Qt settings.
- Calibration adds a 3/4-inch comb on each edge for envelopes at least 3 x 2.5 inches, marked every 1/16 inch with labels at 1/4, 1/2 and 3/4. Measure the center ruler and the physical distances to each one-inch crosshair first. If crosshairs measure correctly but outer borders are absent, clipping is likely. If a pair of opposite crosshairs are displaced in opposite directions relative to the nearest edge, investigate registration/offset. Compare a native calibration print with the exported PDF printed at actual size using the same media/tray settings. No automatic scaling or offset correction was added. Reported driver margins need not match real hardware margins.

## 0.3.0 editing and appearance

- Select one unlocked object on the canvas. Drag a square corner handle to resize about its opposite corner; drag the circular handle to rotate about its center. Hold Shift while rotating to snap to 15-degree increments. Hold Shift while resizing to keep proportions; artwork also respects the existing Keep aspect ratio checkbox. Text resizing changes the text box, not font size. Escape cancels an active handle gesture. Locked objects have no transform handles.
- Canvas and layer list: Ctrl+C copy, Ctrl+X cut, Ctrl+V paste, Ctrl+D duplicate, Delete remove, Ctrl+Z undo, Ctrl+Y or Ctrl+Shift+Z redo. Object clipboard actions operate on one selected object and embed asset bytes and license metadata so artwork can be pasted between documents or windows. As of v0.4, paste preserves source coordinates if available, otherwise cascades by 0.1 inch to avoid exact coincident positions. Ctrl+Shift+V explicitly pastes in place. Plain text from the OS clipboard can also be pasted as a text object. Text-entry fields keep their native editing shortcuts; menu Edit > Undo/Redo operates on the document. Clipboard actions can contain private addresses, so consider OS clipboard history before copying sensitive text.
- Canvas arrow keys nudge selected unlocked objects by 0.01 inch; Shift+arrow moves by 0.1 inch. Related nudges or text edits merge into a single undo command within 750 ms. Document history supports 100 commands and tracks the saved state. Dragging, resizing, rotation, text/property changes, locking, ordering, page size and object additions/deletions are undoable. History is session-only and resets on New/Open; it does not undo persistent artwork library downloads or printer/application settings.
- Settings > Appearance > Follow system / Light / Dark persists the choice. Follow system uses Qt's reported OS color scheme. The Fusion widget style uses explicit palettes for predictable rendering; the envelope and thumbnails stay white. Native Windows dialogs and title bars are OS-controlled and may look different.
- The artwork browser progressively fills the grid without clicking each result. The local/online grids share the thumbnail size setting. A selected result being fetched cannot be added until its request completes. A failed thumbnail can be retried or the original explicitly downloaded. Closing while a network request is active cancels queued previews and asks you to close again after the current request finishes.
- Calibration profile margins are guides, not print offsets. v0.4 adds edge comb rulers; native print transformations and PDF dimensions are unchanged.

Future iterations: non-destructive artwork recoloring/grayscale/outline transforms, canvas file drops, multiple-object clipboard selection, richer thumbnail browsing/pagination, tags/favorites, live printer preview, per-media profiles, batch printing, installer and app icon. No source scraping is performed.

## Git and privacy

The expanded .gitignore excludes personal .envlp documents (except the included sample), PDFs, environments and build output. Review git status before committing; existing tracked files are not retroactively ignored. The application's artwork library and printer profiles remain in AppData/settings, outside the source tree. Do not commit real addresses or third-party artwork unless you intend to publish them and comply with applicable licenses.

## 0.2.0 changes (previous release)

- SVG Repo preferred provider, Iconify retained, style filters, browser fallback and credits.
- Automatic selected-artwork previews, session cache, visited-result thumbnails.
- Safe legacy SVG DTD handling, font dropdown, Delete and Ctrl+D.
- One-off raster print modes and driver minimum-margin estimates; unchanged default native print flow.
- Expanded gitignore, existing version-1 documents retained.

## Reference documentation

- https://iconify.design/docs/api/search.html
- https://iconify.design/docs/api/queries.html
- https://openclipart.org/api/tutorial
- https://doc.qt.io/qtforpython-6/PySide6/QtPrintSupport/QPrinter.html
- https://doc.qt.io/qtforpython-6/PySide6/QtGui/QPageLayout.html

- https://www.svgrepo.com/mcp/
- https://www.svgrepo.com/.well-known/skills/svgrepo/SKILL.md
- https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QFontComboBox.html

## v0.6 / v0.7: artwork appearance and workflow

- Select a single artwork object, then click **Artwork appearance…** below the properties panel. A modal editor shows a live white-paper preview. Change the rendering mode (original, grayscale, black/white threshold), brightness, contrast, or object opacity. Click OK to commit one undoable edit; Cancel discards it; Reset restores the original. These settings are per object, not global library edits.
- SVGs also expose discovered explicit paint colors from SVG attributes, inline styles, and simple style-sheet declarations (including gradient stop colors). Replace individual colors with the color picker, or optionally override fills, strokes, SVG-unit stroke widths, and fill/stroke opacities. The experimental Outline only preset removes fills and adds black strokes. It is not silhouette tracing, path editing, or geometry cleanup: overlapping shapes may expose internal outlines. Complex CSS, inherited implicit colors, gradients, and special values such as currentColor are not fully editable via the color list. Original bytes and source/license metadata are retained.
- Pure SVG color replacements/paint overrides use Qt's SVG renderer and remain vector where supported. Global grayscale, threshold, brightness and contrast rasterize the artwork object at up to 600 DPI (bounded to 4096 pixels per side and about 8 million pixels); the alpha channel is retained. Threshold applies to color before compositing onto the envelope, so partially transparent antialiased edges may remain gray. Unedited artwork and address text keep their original rendering path. Object opacity is applied during composition. Edits follow copy/paste, duplication, grouping, history, PDF and printing.
- Documents containing appearance edits use format version 3; otherwise existing versions 1 and 2 are retained. v0.7 loads versions 1–3. Earlier releases cannot open version 3 documents. Clearing all appearance edits permits saving again in the earlier format (subject to groups). Back up personal documents before updating.
- The local artwork tab has category and favorites filters, name/recent/favorites sorting, and tag/category editing. The filter searches names, collections, categories and tags. Favorites and last-used timestamps are stored in `library-index.json` in the existing per-user application data directory, separately from source metadata; recent means most recently inserted into an envelope, not downloaded or viewed.
- **File > New from template…** now opens a local template gallery with thumbnails, rename/delete commands (delete requires confirmation), and the ability to browse for files elsewhere. Existing templates are not changed by opening them. The gallery manages the default local templates directory; external templates can be opened via Browse elsewhere. Template preview generation is synchronous and may be slower for many complex files.
- **File > Batch envelopes…** selects saved `.envlp` files, supports reorder/remove, and produces one envelope per row (repeat a file for multiple copies). All must have identical physical dimensions. Print uses a single native job, one copy, simplex and first-page-first; the existing printer profile applies. Batch PDF export uses the original page size without printer corrections. Verify PDF output and test with two envelopes before committing to a larger job. Physical feeding/driver behavior and multipage printing have not been tested here.
- New original application/document icons are in `resources/`. No new Python dependencies. Run `build.bat` to create the PyInstaller onedir package, then optionally install Inno Setup 6 and run `build-installer.bat` (or open `installer.iss` and compile). The installer is per-user and registers `.envlp`/`.envlpt` as Open With options without forcibly changing the user's default. Windows may require selecting Envelope Studio as the default app manually. Uninstall does not delete the user's external designs or AppData artwork/settings. Installer source only: Windows executable and installer have not been built or tested here.

### v0.7 acceptance testing

1. Open existing v0.5.1 designs; verify layout, pagination, printing and PDF.
2. Add a multicolor SVG, replace one explicit color, change brightness/contrast, choose grayscale and threshold, test opacity, and try outline only. Cancel an edit, commit an edit, undo/redo, duplicate, and reset independently. Save/reopen and copy between documents; verify that the source library art remains unchanged.
3. Favorite/tag/categorize artwork, filter and sort by recently used, restart and verify persistence. Re-download an artwork and verify organization is retained.
4. Save a template, view preview, create a new document, rename and delete a disposable template. Browse for an external template.
5. Add two same-size saved designs to a batch, reorder them, export a PDF, confirm both pages have the right size and order. Then try native batch print on two envelopes; mixed sizes must be rejected. Verify regular single-document print remains unchanged.
6. Optionally build the executable and installer on Windows; confirm icons and associations. Existing local configuration should persist.

Automated tests: 39 core tests pass, including the prior 33; 12 Qt integration tests skipped in the authoring environment because PySide6 is not installed. Run `python -m unittest discover -s tests -v` from the project's activated environment to exercise them locally. The new runtime features, PyInstaller build and Inno Setup build are not verified here.

## v0.7.1 — workflow refinements

- Explorer Print: register the packaged executable using the installer association task or `register-filetype.ps1`. With Envelope Studio selected as the default `.envlp` application, right-click a single document and choose **Print** (Windows 11 may place it under **Show more options**). The canonical shell verb invokes `EnvelopeStudio.exe --print "%1"`. It opens the native print dialog without constructing the main window, uses the selected printer's saved profile and existing output verification, and exits on completion or cancellation. It prints the saved file on disk, not unsaved editor changes. For source testing: `.venv\Scripts\python.exe main.py --print "path\to\design.envlp"`. Multi-file printing remains in the batch dialog.
- Local library: dedicated All tags selector matches complete tags case-insensitively. Text search still matches partial names, categories and tags. Sorting and Favorites only persist across sessions; category and tag filters start at All.
- External templates: choose Yes to copy to the local gallery, No to use once, or Cancel to return to the gallery. Name collisions receive a numbered suffix without overwriting existing files. The original source is unchanged; a selected `.envlp` is copied with the `.envlpt` extension.
- Settings → Envelope size: 21 standard landscape presets, plus Custom. Metric presets are stored at their exact converted dimensions; displayed inches are rounded to three decimals. Changing size preserves object coordinates and dimensions; inspect the layout, and check printer media support before printing. No change to the document schema or print renderer.
- Sources for media dimensions: Microsoft Win32 Paper Sizes (https://learn.microsoft.com/en-us/windows/win32/intl/paper-sizes); North American announcement and catalog dimensions (https://envelopelogic.com/envelope-sizes).
- Tests: 42 non-Qt tests passed in the authoring environment; Qt tests and actual Windows shell registration/installer remain unverified there. Run `python -m unittest discover -s tests -v` from the project directory.


## v0.7.2 — appearance controls, tag completion and Explorer batch printing

- Artwork appearance: horizontal sliders and numeric inputs are synchronized for brightness, contrast, threshold, object opacity, fill/stroke opacity and stroke width. Optional overrides enable both controls only while checked. Preview continues to use the existing debounce; Apply and Cancel semantics are unchanged.
- Organize artwork: case-insensitive popup autocomplete from existing local categories and tags. The comma-separated tag field completes the final tag after the last comma without replacing the earlier entries. Type a comma to start another tag. New categories/tags are still permitted; existing capitalization is reused and duplicate case variants are collapsed when saving.
- The single-file Explorer Print verb remains registered with MultiSelectModel=Single. A static verb does not reliably pass a full selection in one invocation. Instead, the installer association task and registration script create a **Send to > Envelope Studio - Print** shortcut. Select one or more saved `.envlp` files (not templates or folders); a single file goes directly to the native print dialog, multiple files open the existing batch dialog prepopulated with the paths. Review/reorder the list, then Print or Export batch PDF. No editor opens. This approach avoids multiple independent print jobs; Windows command-line length limits still apply. This is a separate menu entry, not a replacement for the ordinary Print verb.
- Test from source, without installing anything: `.venv\Scripts\python.exe main.py --print "C:\path\one.envlp" "C:\path\two.envlp"` (or provide just one filename). Cancel before printing if testing dialog routing only.
- No new Python dependencies, document format changes or print renderer changes.

### Build the Windows installer

1. Install **Inno Setup 6** from https://jrsoftware.org/inno-setup/downloads (or `winget install --id JRSoftware.InnoSetup -e -s winget -i`). The compiler is `ISCC.exe`. If installed in a custom folder, add its folder to PATH before running the build script.
2. From the source directory, run `build.bat`. It installs PyInstaller in the existing venv, then builds `dist\EnvelopeStudio\EnvelopeStudio.exe` and its required companion files. Test that executable before continuing.
3. Run `build-installer.bat`. It looks for Inno Setup 6 in standard system/per-user locations or PATH, then compiles `installer.iss` into `dist\EnvelopeStudio-0.7.2-Setup.exe`. Alternatively open `installer.iss` in Inno Setup and Compile.
4. Run the installer, select the file association task, and choose Envelope Studio as the default app for `.envlp` and `.envlpt` if Windows asks. Check ordinary single-file Print and the multi-file Send to shortcut (Windows 11 may put these under Show more options). Your designs and local AppData library are not bundled into the installer. Keep the onedir build together. The installer is unsigned; Windows reputation warnings may appear. No code signing is included.

Qt/Windows integration and installer compilation remain untested in the authoring environment. Run `.venv\Scripts\python.exe -m unittest discover -s tests -v` locally.
