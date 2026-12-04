import csv, json, hashlib, sqlite3
from pathlib import Path
from datetime import datetime

root = Path.cwd()
db_path = root / "database" / "matriz_dgaam.db"
dir_sheets = root / "datos" / "sincronizacion_google_sheets"
propuesta = dir_sheets / "propuesta_carga_sheets_20261130_192316.csv"

if not db_path.exists() or not propuesta.exists():
    raise SystemExit("ERROR: falta la base de datos o la propuesta original.")

with propuesta.open("r", encoding="utf-8-sig", newline="") as f:
    filas = list(csv.DictReader(f))
    encabezados = list(filas[0].keys()) if filas else []

if not encabezados:
    raise SystemExit("ERROR: propuesta vacía.")

def campo(r, nombre):
    return str(r.get(nombre) or "").strip()

# Correspondencia confirmada para el desistimiento RD 1195.
asignaciones = {
    "00020797": ("JOSÉ ROJAS ARANYA", "20616607228"),
    "00020796": ("EDWIN CUNO QUIÑONES", "20605050370"),
}

con = sqlite3.connect(db_path, timeout=30)
con.row_factory = sqlite3.Row
insertados = []
marca = datetime.now().astimezone().isoformat(timespec="seconds")

campos = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]

try:
    con.execute("PRAGMA busy_timeout=30000")
    con.execute("BEGIN IMMEDIATE")

    max_num = 0
    for x in con.execute("SELECT numero FROM registros"):
        try:
            max_num = max(max_num, int(str(x["numero"]).strip()))
        except (ValueError, TypeError):
            pass

    for vuf, (administrado, ruc) in asignaciones.items():
        coincidencias = [
            r for r in filas
            if campo(r, "hoja") == "2do 3O/S"
            and campo(r, "fila") == "262"
            and campo(r, "vuf_normalizado") == vuf
            and campo(r, "tipo_documento").upper() == "RD"
        ]

        if len(coincidencias) != 1:
            raise RuntimeError(
                f"No se encontró exactamente una unidad de origen para VUF {vuf}."
            )

        origen = coincidencias[0]
        doc = "01195-2026-MINEM/DGAAM"
        expediente = "4430960"

        previo = con.execute("""
            SELECT id FROM auditoria_carga_sheets
            WHERE hoja='2do 3O/S' AND fila=262
              AND vuf_normalizado=? AND tipo_documento='RD'
              AND numero_documento=?
        """, (vuf, doc)).fetchone()

        if previo:
            insertados.append((vuf, previo["id"], "YA REGISTRADO"))
            continue

        max_num += 1
        valores = {
            "numero": str(max_num),
            "tipo_documento": "RD",
            "numero_resolucion_directoral": doc,
            "fecha_emision": "",
            "numero_informe": "",
            "fecha_informe": "",
            "expediente": expediente,
            "fecha_ingreso": "",
            "solicitud_numero": vuf,
            "administrado": administrado,
            "ruc": ruc,
            "instrumento_ambiental": "",
            "actividad": "",
            "codigo_actividad": "",
            "distrito": "",
            "provincia": "",
            "departamento": "",
            "decision_administrativa": ""
        }

        huella = hashlib.sha256(
            "\x1f".join(valores[c] for c in campos).encode("utf-8")
        ).hexdigest()

        existe = con.execute(
            "SELECT id FROM registros WHERE huella=?", (huella,)
        ).fetchone()

        if existe:
            raise RuntimeError(
                f"Huella ya existe para VUF {vuf}, pero no hay auditoría de origen. "
                "Se detuvo para evitar duplicar o vincular incorrectamente."
            )

        columnas = campos + [
            "numero_documento", "huella", "fecha_creacion", "fecha_actualizacion"
        ]
        datos = [valores[c] for c in campos] + [doc, huella, marca, marca]

        cur = con.execute(
            "INSERT INTO registros (" +
            ", ".join(f'"{c}"' for c in columnas) +
            ") VALUES (" + ", ".join("?" for _ in columnas) + ")",
            datos
        )
        registro_id = cur.lastrowid

        datos_origen = dict(origen)
        datos_origen["correccion_confirmada"] = {
            "motivo": "Desistimiento: dos registros independientes",
            "administrado_asignado": administrado,
            "ruc_asignado": ruc,
            "vuf": vuf
        }

        con.execute("""
            INSERT INTO auditoria_carga_sheets (
                registro_id, hoja, fila, vuf_normalizado,
                tipo_documento, numero_documento, eventos,
                fecha_carga, datos_origen_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            registro_id, "2do 3O/S", 262, vuf, "RD", doc,
            campo(origen, "eventos"), marca,
            json.dumps(datos_origen, ensure_ascii=False)
        ))

        insertados.append((vuf, registro_id, "INSERTADO"))

    # Los dos MEMO pendientes se marcan como excluidos en la propuesta.
    for r in filas:
        if (
            (campo(r, "hoja") == "2do 3O/S" and campo(r, "fila") == "297")
            or (campo(r, "hoja") == "MABEL" and campo(r, "fila") == "523")
        ):
            r["accion_carga"] = "EXCLUIR"
            r["detalle"] = "MEMO excluido por criterio del usuario: no incorporar memorandos"

    # Actualizar estado de las dos unidades de la fila 262.
    for r in filas:
        vuf = campo(r, "vuf_normalizado")
        if campo(r, "hoja") == "2do 3O/S" and campo(r, "fila") == "262":
            for v, registro_id, estado in insertados:
                if v == vuf:
                    r["accion_carga"] = estado
                    r["registro_id"] = str(registro_id)
                    r["detalle"] = (
                        "Desistimiento: registro independiente con administrado y RUC asignados"
                    )

    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("Falló la verificación de integridad de SQLite.")

    con.commit()

except Exception:
    con.rollback()
    raise
finally:
    con.close()

salida = dir_sheets / (
    "propuesta_carga_sheets_actualizada_" +
    datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
)

with salida.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=encabezados)
    w.writeheader()
    w.writerows(filas)

con = sqlite3.connect(db_path)
total = con.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
auditoria = con.execute("SELECT COUNT(*) FROM auditoria_carga_sheets").fetchone()[0]

memos_cargados = con.execute("""
    SELECT a.hoja, a.fila, a.tipo_documento, a.numero_documento,
           r.id, r.fecha_creacion
    FROM auditoria_carga_sheets a
    JOIN registros r ON r.id = a.registro_id
    WHERE UPPER(a.tipo_documento) LIKE '%MEMO%'
    ORDER BY a.fila
""").fetchall()
con.close()

print("\n===== CORRECCIÓN COMPLETADA =====")
for vuf, registro_id, estado in insertados:
    print(f"VUF {vuf} | registro {registro_id} | {estado}")
print("Total actual en SQLite:", total)
print("Orígenes en auditoría:", auditoria)
print("MEMO pendientes 297 y 523: EXCLUIDOS")
print("Integridad SQLite: OK")
print("Propuesta actualizada:", salida)

print("\n===== CONTROL DE MEMOS YA CARGADOS ANTERIORMENTE =====")
if memos_cargados:
    for m in memos_cargados:
        print(dict(m))
else:
    print("No hay MEMO registrados en la auditoría de esta carga.")
