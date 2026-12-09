from __future__ import annotations

import sys
from importlib import metadata
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parent
LOCK_FILE = ROOT / "requirements-lock.txt"
OUTPUT_FILE = ROOT / "THIRD_PARTY_LICENSES.txt"
LICENSES_DIR = ROOT / "LICENSES"


def _license_files(distribution: metadata.Distribution) -> list[tuple[str, Path]]:
    files = distribution.files
    if files is None:
        raise RuntimeError(f"Distribution {distribution.metadata['Name']} has no file manifest")

    matches: list[tuple[str, Path]] = []
    for item in files:
        relative = PurePosixPath(str(item).replace("\\", "/"))
        parts = [part.lower() for part in relative.parts]
        dist_info_index = next(
            (index for index in range(len(parts) - 1, -1, -1) if parts[index].endswith(".dist-info")),
            None,
        )
        if dist_info_index is None:
            continue

        under_license_directory = "licenses" in parts[dist_info_index + 1 :]
        direct_notice_file = (
            dist_info_index == len(parts) - 2
            and relative.name.lower().startswith(("license", "copying", "notice", "copyright"))
        )
        if not under_license_directory and not direct_notice_file:
            continue

        path = Path(distribution.locate_file(item))
        if path.is_file():
            matches.append((str(relative), path))

    if not matches:
        raise RuntimeError(f"No packaged license files found for {distribution.metadata['Name']}")
    return matches


def _append_file(chunks: list[str], label: str, path: Path) -> None:
    chunks.append(f"\n{'=' * 78}\n{label}\n{'=' * 78}\n\n")
    chunks.append(path.read_text(encoding="utf-8").rstrip())
    chunks.append("\n")


def main() -> None:
    chunks = [
        "THIRD-PARTY LICENSES AND NOTICES\n"
        "Generated from requirements-lock.txt, the build Python runtime, and LICENSES/.\n"
        "See THIRD_PARTY_NOTICES.md for component context and distribution notes.\n"
    ]
    file_count = 0

    for raw_line in LOCK_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, pinned_version = line.partition("==")
        if not separator or not pinned_version:
            raise RuntimeError(f"Expected an exact == pin in requirements-lock.txt: {line}")

        distribution = metadata.distribution(name)
        if distribution.version != pinned_version:
            raise RuntimeError(
                f"{distribution.metadata['Name']} is {distribution.version}; "
                f"requirements-lock.txt pins {pinned_version}"
            )
        for relative, path in _license_files(distribution):
            _append_file(
                chunks,
                f"{distribution.metadata['Name']} {distribution.version} -- {relative}",
                path,
            )
            file_count += 1

    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        raise FileNotFoundError(f"Python runtime license not found: {python_license}")
    _append_file(chunks, f"CPython {sys.version.split()[0]} -- LICENSE.txt", python_license)
    file_count += 1

    for filename in ("GPL-3.0.txt", "LGPL-3.0.txt"):
        path = LICENSES_DIR / filename
        if not path.is_file():
            raise FileNotFoundError(f"Required Qt license text not found: {path}")
        _append_file(chunks, f"Qt-related license text -- LICENSES/{path.name}", path)
        file_count += 1

    OUTPUT_FILE.write_text("\n".join(chunks), encoding="utf-8")
    print(f"Wrote {OUTPUT_FILE.name} ({file_count} license files)")


if __name__ == "__main__":
    main()
