from pathlib import Path
import sqlite3
import tempfile
import os
import sys

ROOT = Path(__file__).resolve().parents[1]
DATABASE_DIR = ROOT / "database"
SCHEMA_FILE = DATABASE_DIR / "schema.sql"
DB_FILE = DATABASE_DIR / "matriz_dgaam.db"


def inicializar():
    DATABASE_DIR.mkdir(parents=True, exist_ok=True)

    if DB_FILE.exists():
        print("La base de datos ya existe.")
        print(f"No se modificó: {DB_FILE}")
        return 0

    if not SCHEMA_FILE.is_file():
        print(f"ERROR: No se encontró el esquema: {SCHEMA_FILE}")
        return 1

    esquema = SCHEMA_FILE.read_text(encoding="utf-8-sig").strip()

    if not esquema:
        print("ERROR: El archivo schema.sql está vacío.")
        return 1

    temporal = None

    try:
        with tempfile.NamedTemporaryFile(
            prefix="matriz_inicial_",
            suffix=".db",
            dir=DATABASE_DIR,
            delete=False
        ) as archivo:
            temporal = Path(archivo.name)

        conexion = sqlite3.connect(temporal)

        try:
            conexion.execute("PRAGMA foreign_keys = ON")
            conexion.executescript(esquema)

            resultado = conexion.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            if resultado != "ok":
                raise RuntimeError(
                    f"Error de integridad SQLite: {resultado}"
                )

            tablas = conexion.execute("""
                SELECT COUNT(*)
                FROM sqlite_master
                WHERE type = 'table'
                  AND name NOT LIKE 'sqlite_%'
            """).fetchone()[0]

            indices = conexion.execute("""
                SELECT COUNT(*)
                FROM sqlite_master
                WHERE type = 'index'
                  AND name NOT LIKE 'sqlite_%'
            """).fetchone()[0]

        finally:
            conexion.close()

        if DB_FILE.exists():
            raise RuntimeError(
                "La base de datos apareció durante la inicialización. "
                "No se reemplazó."
            )

        os.replace(temporal, DB_FILE)

        print("BASE DE DATOS INICIALIZADA")
        print(f"Archivo: {DB_FILE}")
        print(f"Tablas: {tablas}")
        print(f"Índices: {indices}")
        print("Integridad SQLite: OK")
        print("La base se creó sin importar registros operativos.")

        return 0

    except Exception as error:
        print(f"ERROR: {error}")
        return 1

    finally:
        if temporal and temporal.exists():
            temporal.unlink()


if __name__ == "__main__":
    sys.exit(inicializar())
