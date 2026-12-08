"""Unidades de trabajo SQLite: lectura sin lock escritor; migración explícita."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from repositories.schema import SCHEMA, CAMPAIGNS  # compatibilidad de fixtures históricas
from repositories.migrations import CURRENT_VERSION, migrate


class PlatformRepository:
    def __init__(self, path, *, initialize=True):
        self.path = Path(path)
        if self.path.is_symlink():
            raise ValueError('La base no puede ser un enlace simbólico.')
        if initialize:
            # Compatibilidad para fixtures directas; el producto pasa initialize=False.
            migrate(self.path)
        if not self.path.is_file():
            raise ValueError('Base sin inicializar. Ejecuta python app.py --migrate.')
        with self.read() as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != CURRENT_VERSION:
                raise ValueError('Base pendiente de migración. Ejecuta python app.py --migrate.')

    @contextmanager
    def transaction(self, *, write=True):
        target = str(self.path) if write else self.path.resolve().as_uri() + '?mode=ro'
        db = sqlite3.connect(target, timeout=15, uri=not write)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        if not write:
            db.execute('PRAGMA query_only=ON')
        try:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def read(self):
        return self.transaction(write=False)
