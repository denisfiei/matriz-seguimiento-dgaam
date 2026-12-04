import sqlite3
import csv
import re
import shutil
from pathlib import Path
from collections import defaultdict
from datetime import datetime

base = Path.cwd()
db_path = base / "database" / "matriz_dgaam.db"
csv_path = base / "datos" / "procesados" / "matriz_final_consolidada.csv"

marca = datetime.now().strftime("%Y%m%d_%H%M%S")
db_backup = db_path.with_name(f"matriz_dgaam_antes_unificar_{marca}.db")
csv_backup = csv_path.with_name(f"matriz_final_antes_unificar_{marca}.csv")
auditoria = base / "datos" / "procesados" / f"auditoria_unificacion_{marca}.csv"

def normalizar_informe(valor):
    valor = str(valor or "").strip().upper()
    valor = re.sub(r"\s*[-/]\s*20\d{2}$", "", valor)
    digitos = re.sub(r"\D", "", valor)
    return digitos.lstrip("0") or digitos

def prioridad(fila):
    informe = str(fila.get("numero_informe", "") or "").strip()
    if re.search(r"[-/]\\s*2026$", informe):
        return (0, -len(informe))
    if re.search(r"[-/]\\s*20\d{2}$", informe):
        return (1, -len(informe))
    return (2, -len(informe))

def clave(fila, campos):
    informe = normalizar_informe(fila.get("numero_informe", ""))
    return tuple(str(fila.get(c, "") or "").strip() for c in campos) + (informe,)

if not db_path.exists() or not csv_path.exists():
    raise SystemExit("No se encontró la base de datos o el CSV consolidado.")

# Copias de seguridad
db = sqlite3.connect(db_path)
backup = sqlite3.connect(db_backup)
db.backup(backup)
backup.close()
db.close()
shutil.copy2(csv_path, csv_backup)

print("COPIA DE SEGURIDAD BD:", db_backup)
print("COPIA DE SEGURIDAD CSV:", csv_backup)

# Campos oficiales de la matriz
campos = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]
campos_clave = [c for c in campos if c not in ("numero", "numero_informe")]

eventos = []

# Consolidar base SQLite
db = sqlite3.connect(db_path)
db.row_factory = sqlite3.Row
db.execute("PRAGMA busy_timeout=30000")

columnas = [r["name"] for r in db.execute("PRAGMA table_info(registros)")]
faltantes = [c for c in campos if c not in columnas]
if faltantes:
    raise SystemExit(f"Faltan columnas en SQLite: {faltantes}")

filas_db = db.execute(
    "SELECT id, " + ", ".join(f'"{c}"' for c in campos) +
    " FROM registros"
).fetchall()

grupos_db = defaultdict(list)
for fila in filas_db:
    datos = dict(fila)
    if normalizar_informe(datos["numero_informe"]):
        grupos_db[clave(datos, campos_clave)].append(datos)

eliminar_ids = []
for grupo in grupos_db.values():
    if len(grupo) <= 1:
        continue
    elegido = sorted(grupo, key=lambda f: (prioridad(f), f["id"]))[0]
    for fila in grupo:
        accion = "CONSERVAR" if fila["id"] == elegido["id"] else "CONSOLIDAR"
        if accion == "CONSOLIDAR":
            eliminar_ids.append(fila["id"])
        eventos.append({
            "origen": "BASE_DATOS",
            "accion": accion,
            "id": fila["id"],
            "id_conservado": elegido["id"],
            **{c: fila[c] for c in campos}
        })

db.execute("BEGIN")
try:
    db.executemany(
        "DELETE FROM registros WHERE id = ?",
        [(identificador,) for identificador in eliminar_ids]
    )
    db.commit()
except Exception:
    db.rollback()
    db.close()
    raise

total_db = db.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
db.close()

# Consolidar CSV fuente
with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
    lector = csv.DictReader(f)
    encabezados = lector.fieldnames
    filas_csv = list(lector)

if not encabezados or any(c not in encabezados for c in campos):
    raise SystemExit("El CSV no contiene los 18 campos esperados.")

grupos_csv = defaultdict(list)
for indice, fila in enumerate(filas_csv):
    if normalizar_informe(fila.get("numero_informe", "")):
        grupos_csv[clave(fila, campos_clave)].append((indice, fila))

descartar = set()
for grupo in grupos_csv.values():
    if len(grupo) <= 1:
        continue
    elegido = sorted(
        grupo,
        key=lambda par: (prioridad(par[1]), par[0])
    )[0]
    for indice, fila in grupo:
        accion = "CONSERVAR" if indice == elegido[0] else "CONSOLIDAR"
        if accion == "CONSOLIDAR":
            descartar.add(indice)
        eventos.append({
            "origen": "CSV",
            "accion": accion,
            "id": "",
            "id_conservado": "",
            **{c: fila.get(c, "") for c in campos}
        })

filas_finales = [
    fila for indice, fila in enumerate(filas_csv)
    if indice not in descartar
]

temporal = csv_path.with_suffix(".tmp")
with temporal.open("w", encoding="utf-8-sig", newline="") as f:
    escritor = csv.DictWriter(f, fieldnames=encabezados)
    escritor.writeheader()
    escritor.writerows(filas_finales)
temporal.replace(csv_path)

# Auditoría de filas conservadas y consolidadas
with auditoria.open("w", encoding="utf-8-sig", newline="") as f:
    columnas_auditoria = ["origen", "accion", "id", "id_conservado"] + campos
    escritor = csv.DictWriter(f, fieldnames=columnas_auditoria)
    escritor.writeheader()
    escritor.writerows(eventos)

print()
print("CONSOLIDACIÓN TERMINADA")
print("Grupos duplicados en BD:", sum(1 for g in grupos_db.values() if len(g) > 1))
print("Filas retiradas de BD:", len(eliminar_ids))
print("Registros actuales en BD:", total_db)
print("Grupos duplicados en CSV:", sum(1 for g in grupos_csv.values() if len(g) > 1))
print("Filas retiradas del CSV:", len(descartar))
print("Filas actuales en CSV:", len(filas_finales))
print("AUDITORÍA:", auditoria)
print("Los números de la columna N.º se conservan por ahora; pueden quedar saltos.")
