"""Local-only library organization, separate from source/licensing metadata."""
from contextlib import closing
import json
import sqlite3
import time
from pathlib import Path


def tags_from_text(text):
    return sorted({t.strip() for t in text.split(',') if t.strip()}, key=str.casefold)


class LibraryIndex:
    def __init__(self, path):
        self.legacy_path = Path(path)
        self.path = self.legacy_path.with_suffix('.sqlite3')
        self.load_error = None
        self._initialize()

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def _initialize(self):
        try:
            with closing(self._connect()) as db:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    db.execute(
                        'CREATE TABLE IF NOT EXISTS library_index '
                        '(name TEXT PRIMARY KEY, metadata TEXT NOT NULL)')
                    db.execute(
                        'CREATE TABLE IF NOT EXISTS library_state '
                        '(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
                    migrated = db.execute(
                        "SELECT 1 FROM library_state WHERE key = 'legacy_json_imported'"
                    ).fetchone()
                    if migrated is None:
                        try:
                            data = json.loads(self.legacy_path.read_text(encoding='utf-8'))
                        except FileNotFoundError:
                            data = {}
                        except (OSError, ValueError) as exc:
                            raise OSError(
                                f'Could not import legacy artwork organization at '
                                f'{self.legacy_path}: {exc}') from exc
                        if not isinstance(data, dict):
                            raise ValueError(f'Expected a JSON object in {self.legacy_path}.')
                        for name, metadata in data.items():
                            db.execute(
                                'INSERT OR IGNORE INTO library_index (name, metadata) VALUES (?, ?)',
                                (name, json.dumps(metadata)))
                        db.execute(
                            "INSERT INTO library_state (key, value) VALUES ('legacy_json_imported', '1')"
                        )
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.load_error = exc

    def get(self, path):
        if self.load_error:
            return {}
        with closing(self._connect()) as db:
            row = db.execute(
                'SELECT metadata FROM library_index WHERE name = ?',
                (Path(path).name,)).fetchone()
        if row is None:
            return {}
        metadata = json.loads(row[0])
        return metadata if isinstance(metadata, dict) else {}

    def update(self, path, **changes):
        if self.load_error:
            raise OSError(
                f'Cannot save artwork organization because the index could not be read: '
                f'{self.load_error}') from self.load_error
        key = Path(path).name
        try:
            with closing(self._connect()) as db:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    row = db.execute(
                        'SELECT metadata FROM library_index WHERE name = ?', (key,)).fetchone()
                    current = json.loads(row[0]) if row else {}
                    if not isinstance(current, dict):
                        current = {}
                    metadata = {**current, **changes}
                    db.execute(
                        'INSERT INTO library_index (name, metadata) VALUES (?, ?) '
                        'ON CONFLICT(name) DO UPDATE SET metadata = excluded.metadata',
                        (key, json.dumps(metadata)))
        except sqlite3.Error as exc:
            raise OSError(f'Cannot save artwork organization at {self.path}: {exc}') from exc

    def used(self, path):
        self.update(path, last_used=time.time())

    def filtered(self, entries, query='', category='', favorites=False, sort='name', tag=''):
        rows = []
        for path, meta in entries:
            info = self.get(path)
            name = str(meta.get('name', path.stem))
            cat = info.get('category', '')
            tags = info.get('tags', [])
            if favorites and not info.get('favorite'):
                continue
            if category and cat != category:
                continue
            if tag and not any(t.casefold() == tag.casefold() for t in tags):
                continue
            if query.casefold() not in ' '.join(
                    [name, str(meta.get('collection', '')), cat, *tags]).casefold():
                continue
            rows.append((path, meta, info))
        rows.sort(key=lambda row: (row[1].get('name', row[0].stem).casefold(), row[0].name))
        if sort == 'recent':
            rows.sort(key=lambda row: row[2].get('last_used', 0), reverse=True)
        if sort == 'favorites':
            rows.sort(key=lambda row: bool(row[2].get('favorite')), reverse=True)
        return rows
