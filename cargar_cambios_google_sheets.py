import csv
import hashlib
import json
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "database" / "matriz_dgaam.db"
DIR = ROOT / "datos" / "sincronizacion_google_sheets"
BACKUP_DIR = ROOT / "database" / "backups_sheets"

CAMPOS = [
    "numero", "tipo_documento", "numero_resolucion_directoral",
    "fecha_emision", "numero_informe", "fecha_informe",
    "expediente", "fecha_ingreso", "solicitud_numero",
    "administrado", "ruc", "instrumento_ambiental",
    "actividad", "codigo_actividad", "distrito",
    "provincia", "departamento", "decision_administrativa"
]


def limpio(v):
    s = str(v or "").replace("\u00a0", " ").strip()
    return "" if s.upper() in ("--", "-", "N/A", "NA", "NONE") else s


def normal(v):
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())


def anio(exp):
    m = re.search(r"I\s*-\s*\d+\s*-\s*(\d{4})", str(exp or ""), re.I)
    return m.group(1) if m else "2026"


def numero_rd(numero, exp):
    n = limpio(numero)
    if not n or "MINEM" in n.upper():
        return n
    return f"{n.zfill(5)}-{anio(exp)}-MINEM/DGAAM"


def numero_informe(numero, exp):
    n = limpio(numero)
    if not n or "MINEM" in n.upper():
        return n
    a = anio(exp)
    return f"{n.zfill(5)}-{a}-{a}/MINEM-DGAAM-DEAM-DGAM"


def crear_respaldo():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = BACKUP_DIR / f"matriz_dgaam_antes_sheets_{marca}.db"
    origen = sqlite3.connect(DB, timeout=30)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()
    return destino


def ultimo_reporte():
    reportes = sorted(DIR.glob("reporte_clasificacion_*.csv"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    if not reportes:
        raise RuntimeError("No se encontró reporte_clasificacion_*.csv")
    return reportes[0]


def main():
    if not DB.exists():
        raise SystemExit(f"ERROR: no existe la base: {DB}")
    DIR.mkdir(parents=True, exist_ok=True)
    reporte = ultimo_reporte()
    with reporte.open(encoding="utf-8-sig", newline="") as f:
        filas = list(csv.DictReader(f))

    # Solo se cargan NUEVO con un único VUF o sin VUF explícito.
    # Los casos ambiguos quedan en revisión; nunca se inventa la relación.
    nuevos = [
        r for r in filas
        if r.get("clasificacion") == "NUEVO"
        and str(r.get("tipo_documento") or "").replace("\u00a0", " ").strip().upper() in {"RD", "AD"}
    ]
    revisar = [r for r in filas if r.get("clasificacion") == "REVISAR"]
    excluir = [r for r in filas if r.get("clasificacion") in ("EXCLUIR", "EXCLUIR_MEMO")]
    if not nuevos:
        print("No hay registros NUEVO para insertar. SQLite no fue modificada.")
        return

    marca = datetime.now().astimezone().isoformat(timespec="seconds")
    propuestas = []
    backup = None
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row

    try:
        con.execute("PRAGMA busy_timeout=30000")

        # Crear y verificar el respaldo antes de iniciar la transaccion.
        backup = crear_respaldo()
        verificacion = sqlite3.connect(
            backup.resolve().as_uri() + "?mode=ro",
            uri=True
        )
        try:
            integridad_backup = verificacion.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]
        finally:
            verificacion.close()

        if integridad_backup != "ok":
            raise RuntimeError(
                "El respaldo no supero integrity_check: "
                + str(integridad_backup)
            )

        print("Respaldo verificado:", backup)
        print("Integridad del respaldo:", integridad_backup)

        con.execute("BEGIN IMMEDIATE")

        # Confirmar que la estructura esperada está presente antes de escribir.
        columnas_db = {x["name"] for x in con.execute("PRAGMA table_info(registros)")}
        requeridas = set(CAMPOS) | {"numero_documento", "huella", "fecha_creacion", "fecha_actualizacion"}
        faltantes = requeridas - columnas_db
        if faltantes:
            raise RuntimeError("Faltan columnas en registros: " + ", ".join(sorted(faltantes)))

        con.execute("""
            CREATE TABLE IF NOT EXISTS auditoria_carga_sheets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                registro_id INTEGER NOT NULL,
                hoja TEXT NOT NULL,
                fila INTEGER NOT NULL,
                vuf_normalizado TEXT NOT NULL DEFAULT '',
                tipo_documento TEXT NOT NULL DEFAULT '',
                numero_documento TEXT NOT NULL DEFAULT '',
                eventos TEXT NOT NULL DEFAULT '',
                fecha_carga TEXT NOT NULL,
                datos_origen_json TEXT NOT NULL,
                UNIQUE(hoja, fila, vuf_normalizado, tipo_documento, numero_documento)
            )
        """)


        max_num = 0
        for x in con.execute("SELECT numero FROM registros"):
            try:
                max_num = max(max_num, int(str(x["numero"]).strip()))
            except (ValueError, TypeError):
                pass

        insertados = 0
        vinculados = 0
        ya_cargados = 0
        pendientes = 0

        for r in nuevos:
            hoja = limpio(r.get("hoja"))
            fila = int(r.get("fila") or 0)
            tipo = limpio(r.get("tipo_documento")).upper()

            # Segunda barrera: nunca insertar ni auditar tipos distintos de RD/AD.
            if tipo not in {"RD", "AD"}:
                propuestas.append({
                    **r,
                    "accion_carga": "IGNORADO_TIPO_NO_PERMITIDO",
                    "registro_id": "",
                    "detalle": "Solo se permite cargar tipo documental RD o AD"
                })
                continue

            num_raw = limpio(r.get("numero_documento"))
            exp = limpio(r.get("expediente"))
            vuf = limpio(r.get("vuf_normalizado"))
            admin = limpio(r.get("administrado"))
            ruc = limpio(r.get("ruc"))
            decision = limpio(
                r.get("decision_administrativa") or r.get("tipo_actuacion")
            )
            if normal(tipo).startswith("MEMO"):
                propuestas.append({**r, "accion_carga": "EXCLUIR_MEMO",
                                   "registro_id": "", "detalle": "Memo excluido"})
                continue
            if not hoja or fila < 2 or not tipo or not num_raw:
                propuestas.append({**r, "accion_carga": "REVISAR",
                                   "registro_id": "", "detalle": "Faltan datos mínimos de origen"})
                pendientes += 1
                continue
            if "|" in vuf:
                propuestas.append({**r, "accion_carga": "REVISAR",
                                   "registro_id": "", "detalle": "Más de un VUF sin asociación individual inequívoca"})
                pendientes += 1
                continue
            if vuf and vuf.isdigit():
                vuf = vuf.zfill(8)

            es_rd = normal(tipo) == "RD"
            doc_formateado = numero_rd(num_raw, exp) if es_rd else ""
            inf_formateado = numero_informe(r.get("numero_informe"), exp) if es_rd else ""
            numero_documento = doc_formateado if es_rd else num_raw

            previo = con.execute("""
                SELECT registro_id FROM auditoria_carga_sheets
                WHERE hoja=? AND fila=? AND vuf_normalizado=?
                  AND tipo_documento=? AND numero_documento=?
            """, (hoja, fila, vuf, tipo, numero_documento)).fetchone()
            if previo:
                ya_cargados += 1
                propuestas.append({**r, "accion_carga": "YA_CARGADO",
                                   "registro_id": previo["registro_id"],
                                   "detalle": "Origen ya auditado; no se duplicó"})
                continue

            # Protección adicional: si el mismo documento ya existe, no crear
            # una segunda actuación por falta de VUF; se vincula solo si identidad
            # y expediente son compatibles. Si no, queda en revisión.
            # Un documento puede corresponder a varios VUF.
            # Vincular solo ante coincidencia inequivoca.
            insertar_nuevo = False

            if es_rd:
                existente = con.execute("""
                    SELECT id, solicitud_numero, expediente, administrado,
                           ruc, numero_informe
                    FROM registros
                    WHERE tipo_documento=? AND
                      (numero_documento=? OR numero_resolucion_directoral=?)
                """, (tipo, numero_documento, numero_documento)).fetchall()
            else:
                existente = con.execute("""
                    SELECT id, solicitud_numero, expediente, administrado,
                           ruc, numero_informe
                    FROM registros
                    WHERE tipo_documento=? AND numero_documento=?
                """, (tipo, num_raw)).fetchall()

            if not existente:
                insertar_nuevo = True
            else:
                compatibles = []
                conflictos_informe = []
                vufs_distintos = bool(vuf)

                inf_match = re.search(r"\d+", limpio(r.get("numero_informe")))
                inf_entrada = str(int(inf_match.group())) if inf_match else ""

                for ex in existente:
                    vuf_db = limpio(ex["solicitud_numero"])
                    if vuf_db.isdigit():
                        vuf_db = vuf_db.zfill(8)

                    if not vuf_db or not vuf or vuf == vuf_db:
                        vufs_distintos = False

                    inf_db_match = re.search(
                        r"\d+", limpio(ex["numero_informe"])
                    )
                    inf_db = (
                        str(int(inf_db_match.group()))
                        if inf_db_match else ""
                    )

                    if inf_entrada and inf_db and inf_entrada != inf_db:
                        conflictos_informe.append(ex["id"])
                        continue

                    mismo_exp = (
                        not exp or not ex["expediente"]
                        or normal(limpio(ex["expediente"])) == normal(exp)
                    )
                    mismo_vuf = bool(vuf and vuf_db and vuf == vuf_db)
                    mismo_ruc = (
                        not ruc or not ex["ruc"]
                        or re.sub(r"\D", "", limpio(ex["ruc"]))
                        == re.sub(r"\D", "", ruc)
                    )

                    if mismo_vuf and mismo_exp and mismo_ruc:
                        compatibles.append(ex)

                if conflictos_informe:
                    propuestas.append({
                        **r,
                        "accion_carga": "REVISAR",
                        "registro_id": "|".join(
                            str(x) for x in conflictos_informe
                        ),
                        "detalle": "Conflicto en el numero de informe"
                    })
                    pendientes += 1
                    continue

                if len(compatibles) == 1:
                    registro_id = compatibles[0]["id"]
                    vinculados += 1
                    accion = "VINCULADO"

                elif len(compatibles) > 1:
                    propuestas.append({
                        **r,
                        "accion_carga": "REVISAR",
                        "registro_id": "|".join(
                            str(x["id"]) for x in compatibles
                        ),
                        "detalle": "Varias asociaciones compatibles"
                    })
                    pendientes += 1
                    continue

                elif vufs_distintos:
                    insertar_nuevo = True

                else:
                    propuestas.append({
                        **r,
                        "accion_carga": "REVISAR",
                        "registro_id": "|".join(
                            str(x["id"]) for x in existente
                        ),
                        "detalle": "No se pudo demostrar una asociacion VUF independiente"
                    })
                    pendientes += 1
                    continue
            if insertar_nuevo:
                max_num += 1
                valores = {
                    "numero": str(max_num),
                    "tipo_documento": tipo,
                    "numero_resolucion_directoral": doc_formateado,
                    "fecha_emision": "",
                    "numero_informe": inf_formateado,
                    "fecha_informe": "",
                    "expediente": exp,
                    "fecha_ingreso": "",
                    "solicitud_numero": vuf,
                    "administrado": admin,
                    "ruc": ruc,
                    "instrumento_ambiental": "",
                    "actividad": "",
                    "codigo_actividad": "",
                    "distrito": "",
                    "provincia": "",
                    "departamento": "",
                    "decision_administrativa": decision
                }
                huella = hashlib.sha256(
                    "\x1f".join(valores[c] for c in CAMPOS).encode("utf-8")
                ).hexdigest()
                columnas = CAMPOS + ["numero_documento", "huella",
                                     "fecha_creacion", "fecha_actualizacion"]
                datos = [valores[c] for c in CAMPOS] + [
                    numero_documento, huella, marca, marca
                ]
                sql = ("INSERT INTO registros (" +
                       ", ".join(f'"{c}"' for c in columnas) +
                       ") VALUES (" + ", ".join("?" for _ in columnas) + ")")
                cur = con.execute(sql, datos)
                registro_id = cur.lastrowid
                insertados += 1
                accion = "INSERTADO"

            con.execute("""
                INSERT INTO auditoria_carga_sheets (
                    registro_id, hoja, fila, vuf_normalizado, tipo_documento,
                    numero_documento, eventos, fecha_carga, datos_origen_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (registro_id, hoja, fila, vuf, tipo, numero_documento,
                  limpio(r.get("eventos")), marca,
                  json.dumps(dict(r), ensure_ascii=False)))
            propuestas.append({**r, "accion_carga": accion,
                               "registro_id": registro_id,
                               "detalle": "Procesado con trazabilidad de origen"})

        for r in revisar:
            propuestas.append({**r, "accion_carga": "REVISAR",
                               "registro_id": "", "detalle": limpio(r.get("motivo"))})
        for r in excluir:
            propuestas.append({**r, "accion_carga": r.get("clasificacion", "EXCLUIR"),
                               "registro_id": "", "detalle": limpio(r.get("motivo"))})

        integridad = con.execute("PRAGMA integrity_check").fetchone()[0]
        if integridad != "ok":
            raise RuntimeError("Falló PRAGMA integrity_check: " + str(integridad))
        con.commit()

    except Exception:
        con.rollback()
        con.close()
        if backup and backup.exists():
            # El respaldo se conserva incluso si se revierte la transacción.
            pass
        raise
    else:
        con.close()

    marca_salida = datetime.now().strftime("%Y%m%d_%H%M%S")
    salida = DIR / f"resultado_carga_sheets_{marca_salida}.csv"
    columnas_salida = list(dict.fromkeys(k for p in propuestas for k in p.keys()))
    with salida.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columnas_salida)
        w.writeheader()
        w.writerows(propuestas)

    con = sqlite3.connect(DB)
    total = con.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
    auditoria = con.execute("SELECT COUNT(*) FROM auditoria_carga_sheets").fetchone()[0]
    con.close()

    print("\n===== CARGA TERMINADA =====")
    print("Reporte procesado:", reporte.name)
    print("Insertados:", insertados)
    print("Vinculados:", vinculados)
    print("Ya auditados:", ya_cargados)
    print("Pendientes de revisión:", pendientes + len(revisar))
    print("Excluidos:", len(excluir))
    print("Total registros SQLite:", total)
    print("Auditoría Sheets:", auditoria)
    print("Respaldo creado:", backup)
    print("Resultado:", salida)
    print("Integridad SQLite: OK")


if __name__ == "__main__":
    main()
