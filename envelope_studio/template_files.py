"""Import an external template without modifying its source or overwriting a local template."""
from pathlib import Path
import shutil
from .model import Document

def import_template(source, folder):
    source, folder = Path(source), Path(folder)
    Document.load(source)  # reject invalid documents before copying
    folder.mkdir(parents=True, exist_ok=True)
    if source.parent.resolve() == folder.resolve() and source.suffix.lower()=='.envlpt':
        return source
    n=1
    while True:
        target=folder/(source.stem+('' if n==1 else f' ({n})')+'.envlpt')
        try:
            dest=target.open('xb')
        except FileExistsError:
            n+=1;continue
        try:
            with dest, source.open('rb') as src:shutil.copyfileobj(src,dest)
        except Exception:
            target.unlink(missing_ok=True);raise
        return target
