# Release process

On a `v*` tag push, GitHub Actions checks that the tag matches `VERSION`, creates `.venv`, installs the exact dependency lock, runs the test suite, builds the onedir app and Inno Setup installer, creates a ZIP and SHA-256 checksums, and opens a **draft** GitHub release. The draft must be reviewed and published manually. Manually dispatching the workflow runs the same test and build steps and uploads the artifacts without creating a release.

## Before tagging

1. Review the changes, update `CHANGELOG.md`, confirm the version in `VERSION`, and update `requirements-lock.txt` from a clean Windows x64 Python 3.14.6 environment if dependencies change. If the bundled Qt/PySide versions change, update the source archive URLs and upstream SHA-256 pins in `.github/workflows/release.yml` and the archive list in `LIBRARY_REPLACEMENT.md`.
2. Install the locked build dependencies and run the complete test suite:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
   $env:QT_QPA_PLATFORM = 'offscreen'
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   ```

3. On Windows, run `build.bat` and `build-installer.bat`. Install and launch the app from the installer, then verify upgrade/uninstall behavior and file associations.
4. Review `LICENSE`, `THIRD_PARTY_NOTICES.md`, and `LIBRARY_REPLACEMENT.md`. Confirm the generated onedir folder and installer contain `LICENSE`, `THIRD_PARTY_NOTICES.md`, `THIRD_PARTY_LICENSES.txt`, and `LIBRARY_REPLACEMENT.md`. Recheck the actual Qt modules in the build and confirm the five matching Qt/PySide source archives are downloaded and verified against Qt's published hashes. The release must include those archives and a `SHA256SUMS.txt` entry for each before publication. The notices are not a compliance certification.
5. Perform the manual acceptance checks below. A passing automated suite does not verify physical printer behavior or every Windows shell integration.
6. Commit the reviewed changes. Create a tag that exactly matches `VERSION`, prefixed with `v`, then push it:

   ```powershell
   git tag -a v0.9.0-rc.1 -m "Envelope Studio v0.9.0-rc.1"
   git push origin main --follow-tags
   ```

   Replace the example version with the value in `VERSION`.

## Manual acceptance checks

- Open and save a copy of an existing document and template; confirm dimensions, artwork, groups, and appearance settings survive a reopen.
- Print the calibration page and a sample envelope using the intended printer, tray, and media. Check physical scale, rotation, offsets, and clipping.
- Export a PDF and confirm its page size and output at actual size. Test batch PDF and print with two same-size documents; confirm order and reject mixed page sizes.
- Import artwork, exercise online search/preview/download, and confirm license/source details are retained.
- Test `.envlp` and `.envlpt` open associations, Explorer **Print**, and **Send to > Envelope Studio - Print** for one and multiple files.
- Install the generated installer as a standard user, launch the app, and verify uninstall leaves documents and local user data intact.

## Review and publish

1. Wait for the tag workflow to finish. A test failure or build error prevents release assets from being attached.
2. Review the generated draft, release notes, ZIP, installer, five corresponding-source archives, and `SHA256SUMS.txt`. Confirm the archive names and hashes match `LIBRARY_REPLACEMENT.md`. Test the downloaded application artifacts on a clean Windows account or machine.
3. Publish the draft as a prerelease for `-rc`/other prerelease tags. Publish a stable tag as a normal release.
4. Keep the tag immutable. For a correction, increment the version, update `VERSION`, and publish a new tag.

The workflow targets Windows x64 and Python 3.14.6. It creates release artifacts but does not sign the executable or installer.
