import sqlite3
import csv
import hashlib
import shutil
from pathlib import Path
from datetime import datetime

base = Path.cwd()
db_path = base / "database" / "matriz_dgaam.db"
csv_path = base / "datos" / "procesados" / "matriz_final_consolidada.csv"

campos = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]

marca = datetime.now().strftime("%Y%m%d_%H%M%S")
backup_db = db_path.with_name(f"matriz_dgaam_antes_renumerar_{marca}.db")
backup_csv = csv_path.with_name(f"matriz_final_antes_renumerar_{marca}.csv")

# Leer CSV
with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
    lector = csv.DictReader(f)
    encabezados = lector.fieldnames
    filas_csv = list(lector)

if not encabezados or any(c not in encabezados for c in campos):
    raise SystemExit("ERROR: el CSV no contiene los 18 campos.")

# Leer base
db = sqlite3.connect(db_path)
db.row_factory = sqlite3.Row
filas_db = db.execute(
    "SELECT id, " + ", ".join(f'"{c}"' for c in campos) +
    " FROM registros ORDER BY id"
).fetchall()

if len(filas_db) != len(filas_csv):
    db.close()
    raise SystemExit(
        f"ERROR: cantidades distintas. BD={len(filas_db)}, CSV={len(filas_csv)}"
    )

# Verificar correspondencia de los otros 17 campos
for i, (bd, csv_fila) in enumerate(zip(filas_db, filas_csv), start=1):
    for campo in campos[1:]:
        valor_bd = str(bd[campo] or "").strip()
        valor_csv = str(csv_fila.get(campo) or "").strip()
        if valor_bd != valor_csv:
            db.close()
            raise SystemExit(
                f"ERROR: diferencia en fila {i}, campo {campo}. "
                "No se modificó ningún archivo."
            )

# Preparar nueva numeración y huellas
actualizaciones = []
for numero, fila in enumerate(filas_db, start=1):
    valores = [str(numero)] + [
        str(fila[c] or "").strip() for c in campos[1:]
    ]
    huella = hashlib.sha256(
        "\x1f".join(valores).encode("utf-8")
    ).hexdigest()
    actualizaciones.append((numero, huella, fila["id"]))

if len({x[1] for x in actualizaciones}) != len(actualizaciones):
    db.close()
    raise SystemExit("ERROR: se producirían huellas repetidas. No se modificó nada.")

# Crear respaldos
db_backup = sqlite3.connect(backup_db)
db.backup(db_backup)
db_backup.close()
shutil.copy2(csv_path, backup_csv)

# Actualizar BD con huellas temporales para evitar conflictos UNIQUE
try:
    db.execute("BEGIN")
    for numero, huella, ident in actualizaciones:
        temporal = hashlib.sha256(
            f"TEMP-{marca}-{ident}".encode("utf-8")
        ).hexdigest()
        db.execute(
            "UPDATE registros SET huella=? WHERE id=?",
            (temporal, ident)
        )

    for numero, huella, ident in actualizaciones:
        db.execute(
            "UPDATE registros SET numero=?, huella=? WHERE id=?",
            (str(numero), huella, ident)
        )
    db.commit()
except Exception:
    db.rollback()
    db.close()
    raise
db.close()

# Actualizar CSV
for numero, fila in enumerate(filas_csv, start=1):
    fila["numero"] = str(numero)

temporal_csv = csv_path.with_suffix(".tmp")
with temporal_csv.open("w", encoding="utf-8-sig", newline="") as f:
    escritor = csv.DictWriter(f, fieldnames=encabezados)
    escritor.writeheader()
    escritor.writerows(filas_csv)
temporal_csv.replace(csv_path)

print("RENUMERACIÓN COMPLETADA")
print("Registros:", len(filas_csv))
print("Numeración: 1 a", len(filas_csv))
print("BD y CSV verificados en los otros 17 campos.")
print("Huella SHA-256 recalculada.")
print("Respaldo BD:", backup_db)
print("Respaldo CSV:", backup_csv)
