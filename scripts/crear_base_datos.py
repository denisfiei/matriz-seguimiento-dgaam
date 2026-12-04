import csv
import sqlite3
import hashlib
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
CSV = BASE / "datos" / "procesados" / "matriz_final_consolidada.csv"
DB = BASE / "database" / "matriz_dgaam.db"

CAMPOS = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]

CAMPOS_HUELLA = CAMPOS.copy()
CAMPOS.append("numero_documento")

DB.parent.mkdir(parents=True, exist_ok=True)

conexion = sqlite3.connect(DB, timeout=30)
conexion.execute("PRAGMA journal_mode=WAL")
conexion.execute("PRAGMA foreign_keys=ON")
conexion.execute("PRAGMA busy_timeout=30000")

columnas = ", ".join(f'"{c}" TEXT NOT NULL DEFAULT \'\' ' for c in CAMPOS)

conexion.execute(f"""
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    {columnas},
    huella TEXT NOT NULL UNIQUE,
    fecha_creacion TEXT NOT NULL,
    fecha_actualizacion TEXT NOT NULL
)
""")

columnas_actuales = {
    fila[1] for fila in conexion.execute("PRAGMA table_info(registros)")
}
if "numero_documento" not in columnas_actuales:
    conexion.execute("""
        ALTER TABLE registros
        ADD COLUMN numero_documento TEXT NOT NULL DEFAULT ''
    """)

conexion.execute("""
CREATE INDEX IF NOT EXISTS idx_registros_solicitud
ON registros(solicitud_numero)
""")
conexion.execute("""
CREATE INDEX IF NOT EXISTS idx_registros_expediente
ON registros(expediente)
""")
conexion.execute("""
CREATE INDEX IF NOT EXISTS idx_registros_departamento
ON registros(departamento)
""")
conexion.execute("""
CREATE INDEX IF NOT EXISTS idx_registros_tipo
ON registros(tipo_documento)
""")

ahora = datetime.now().isoformat(timespec="seconds")
insertados = 0

with CSV.open("r", encoding="utf-8-sig", newline="") as archivo:
    lector = csv.DictReader(archivo)

    if not lector.fieldnames or not set(CAMPOS).issubset(lector.fieldnames):
        raise ValueError("El CSV no contiene todos los campos esperados, incluido numero_documento.")

    sql = f"""
    INSERT OR IGNORE INTO registros (
        {", ".join(f'"{c}"' for c in CAMPOS)},
        huella, fecha_creacion, fecha_actualizacion
    ) VALUES ({", ".join(["?"] * (len(CAMPOS) + 3))})
    """

    for fila in lector:
        valores = [str(fila.get(c) or "").strip() for c in CAMPOS]
        valores_huella = [str(fila.get(c) or "").strip() for c in CAMPOS_HUELLA]
        huella = hashlib.sha256(
            "\x1f".join(valores_huella).encode("utf-8")
        ).hexdigest()

        cursor = conexion.execute(
            sql, valores + [huella, ahora, ahora]
        )
        insertados += cursor.rowcount

conexion.commit()

total = conexion.execute(
    "SELECT COUNT(*) FROM registros"
).fetchone()[0]

solicitudes = conexion.execute(
    "SELECT COUNT(DISTINCT solicitud_numero) FROM registros "
    "WHERE solicitud_numero <> ''"
).fetchone()[0]

print("\nBASE DE DATOS CREADA")
print("Archivo:", DB)
print("Registros insertados en esta carga:", insertados)
print("Total almacenado:", total)
print("Solicitudes únicas:", solicitudes)
print("Tamaño:", round(DB.stat().st_size / 1024 / 1024, 2), "MB")

conexion.close()
