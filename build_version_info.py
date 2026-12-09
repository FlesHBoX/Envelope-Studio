"""Generate PyInstaller's Windows version resource from VERSION."""
import argparse
from pathlib import Path
import re


VERSION_PATTERN = re.compile(
    r'(?P<major>\d+)\.(?P<minor>\d+)\.(?P<patch>\d+)'
    r'(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?')


def version_resource(version):
    match = VERSION_PATTERN.fullmatch(version)
    if not match:
        raise ValueError(f'Unsupported application version: {version!r}')
    numbers = tuple(int(match[name]) for name in ('major', 'minor', 'patch')) + (0,)
    if any(number > 65535 for number in numbers):
        raise ValueError('Windows file version components must not exceed 65535.')

    return f"""VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={numbers!r},
    prodvers={numbers!r},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
    ),
  kids=[
    StringFileInfo(
      [
      StringTable(
        '040904B0',
        [StringStruct('FileDescription', 'Envelope Studio envelope editor'),
        StringStruct('FileVersion', {version!r}),
        StringStruct('InternalName', 'EnvelopeStudio'),
        StringStruct('OriginalFilename', 'EnvelopeStudio.exe'),
        StringStruct('ProductName', 'Envelope Studio'),
        StringStruct('ProductVersion', {version!r})])
      ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    version = (Path(__file__).resolve().parent / 'VERSION').read_text(encoding='utf-8').strip()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(version_resource(version), encoding='utf-8')


if __name__ == '__main__':
    main()
