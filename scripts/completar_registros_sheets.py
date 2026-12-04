import csv
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "database" / "matriz_dgaam.db"
RECIBIDOS = ROOT / "datos" / "recibidos"
DIR = ROOT / "datos" / "sincronizacion_google_sheets"
BACKUPS = ROOT / "database" / "backups_sheets"

def limpiar(v):
    s = str(v or "").replace("\u00a0", " ").strip()
    return "" if s.upper() in ("-", "--", "---", "N/A", "NA", "NONE") else s

def fecha(v):
    s = limpiar(v)
    if not s:
        return ""
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%d/%m/%Y")
        except ValueError:
            pass
    return ""

def ultimo(patron, carpeta):
    archivos = list(carpeta.glob(patron))
    if not archivos:
        raise RuntimeError(f"No se encontró {patron}")
    return max(archivos, key=lambda p: p.stat().st_mtime)

def main():
    reporte = ultimo("reporte_clasificacion_*.csv", DIR)
    fuente = ultimo("fuente_google_sheets_*.json", RECIBIDOS)

    datos = json.loads(fuente.read_text(encoding="utf-8"))
    if not datos.get("ok"):
        raise RuntimeError("La descarga de Google Sheets no está confirmada.")

    origen = {}
    for hoja, info in datos["hojas"].items():
        encabezados = [str(x).strip() for x in info["encabezados"]]
        for f in info["filas"]:
            valores = f.get("valores", [])
            origen[(hoja, str(f["fila"]))] = {
                encabezados[i]: valores[i] if i < len(valores) else ""
                for i in range(len(encabezados))
            }

    with reporte.open(encoding="utf-8-sig", newline="") as f:
        filas = [
            r for r in csv.DictReader(f)
            if r.get("clasificacion") == "COMPLETAR"
            and str(r.get("tipo_documento") or "").replace("\u00a0", " ").strip().upper() in {"RD", "AD"}
        ]

    # PREVIA_CAMBIOS_REALES: evitar respaldos si no existen actualizaciones.
    candidatos = 0
    con_previo = sqlite3.connect(
        f"file:{DB.resolve().as_posix()}?mode=ro", uri=True, timeout=30
    )
    con_previo.row_factory = sqlite3.Row
    try:
        for r in filas:
            hoja = limpiar(r["hoja"])
            fila = limpiar(r["fila"])
            valores = origen.get((hoja, fila))
            if not valores:
                continue

            ids = [x.strip() for x in r["ids_sqlite"].split("|") if x.strip()]
            if len(ids) != 1:
                continue

            reg = con_previo.execute(
                "SELECT * FROM registros WHERE id=?", (int(ids[0]),)
            ).fetchone()
            if not reg:
                continue

            # Protecci?n adicional: comprobar el tipo real almacenado en SQLite.
            if str(reg["tipo_documento"] or "").replace("\u00a0", " ").strip().upper() not in {"RD", "AD"}:
                continue

            propuestas = {
                "administrado": limpiar(valores.get("NOMBRE")),
                "ruc": re.sub(r"\D", "", limpiar(valores.get("RUC"))),
                "decision_administrativa": limpiar(valores.get("TIPO")),
                "fecha_emision": fecha(valores.get("Fecha"))
            }

            if any(
                not limpiar(reg[campo]) and nuevo
                for campo, nuevo in propuestas.items()
            ):
                candidatos += 1
    finally:
        con_previo.close()

    if candidatos == 0:
        print("No hay campos vacíos con información verificable.")
        print("No se creó respaldo ni se modificó SQLite.")
        return
    BACKUPS.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = BACKUPS / f"matriz_dgaam_antes_completar_{marca}.db"

    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")
    copia = sqlite3.connect(backup)
    try:
        con.backup(copia)
    finally:
        copia.close()

    ver = sqlite3.connect(f"file:{backup.resolve().as_posix()}?mode=ro", uri=True)
    try:
        if ver.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("El respaldo no superó integrity_check.")
    finally:
        ver.close()

    print("Respaldo verificado:", backup)

    actualizados = 0
    campos_actualizados = 0
    sin_cambios = 0
    sin_origen = 0
    auditoria = []

    try:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN IMMEDIATE")

        con.execute("""
            CREATE TABLE IF NOT EXISTS auditoria_completar_sheets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                registro_id INTEGER NOT NULL,
                hoja TEXT NOT NULL,
                fila INTEGER NOT NULL,
                fecha_actualizacion TEXT NOT NULL,
                cambios_json TEXT NOT NULL,
                datos_origen_json TEXT NOT NULL
            )
        """)

        for r in filas:
            hoja = limpiar(r["hoja"])
            fila = limpiar(r["fila"])
            valores = origen.get((hoja, fila))

            if not valores:
                sin_origen += 1
                continue

            ids = [x.strip() for x in r["ids_sqlite"].split("|") if x.strip()]
            if len(ids) != 1:
                sin_origen += 1
                continue

            reg = con.execute(
                "SELECT * FROM registros WHERE id=?", (int(ids[0]),)
            ).fetchone()

            if not reg:
                sin_origen += 1
                continue

            # Validaci?n final inmediatamente antes de evaluar y actualizar.
            if str(reg["tipo_documento"] or "").replace("\u00a0", " ").strip().upper() not in {"RD", "AD"}:
                sin_origen += 1
                continue

            propuestas = {
                "administrado": limpiar(valores.get("NOMBRE")),
                "ruc": re.sub(r"\D", "", limpiar(valores.get("RUC"))),
                "decision_administrativa": limpiar(valores.get("TIPO")),
                "fecha_emision": fecha(valores.get("Fecha"))
            }

            cambios = {}
            for campo, nuevo in propuestas.items():
                anterior = limpiar(reg[campo])
                if not anterior and nuevo:
                    cambios[campo] = {
                        "antes": reg[campo] or "",
                        "despues": nuevo
                    }

            if not cambios:
                sin_cambios += 1
                continue

            asignaciones = ", ".join(f'"{c}"=?' for c in cambios)
            parametros = [v["despues"] for v in cambios.values()]
            parametros.extend([datetime.now().isoformat(timespec="seconds"), reg["id"]])

            con.execute(
                f"""UPDATE registros
                    SET {asignaciones}, fecha_actualizacion=?
                    WHERE id=?""",
                parametros
            )

            auditoria.append((
                reg["id"], hoja, int(fila),
                datetime.now().isoformat(timespec="seconds"),
                json.dumps(cambios, ensure_ascii=False),
                json.dumps(valores, ensure_ascii=False)
            ))

            actualizados += 1
            campos_actualizados += len(cambios)

        con.executemany("""
            INSERT INTO auditoria_completar_sheets (
                registro_id, hoja, fila, fecha_actualizacion,
                cambios_json, datos_origen_json
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, auditoria)

        integridad = con.execute("PRAGMA integrity_check").fetchone()[0]
        if integridad != "ok":
            raise RuntimeError("Falló integridad SQLite: " + str(integridad))

        con.commit()

    except Exception:
        con.rollback()
        con.close()
        raise
    else:
        con.close()

    salida = DIR / f"resultado_completar_sheets_{marca}.csv"
    with salida.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["registro_id", "hoja", "fila", "cambios_json"])
        for a in auditoria:
            w.writerow([a[0], a[1], a[2], a[4]])

    print("\n===== COMPLETADO DE REGISTROS =====")
    print("Filas clasificadas COMPLETAR:", len(filas))
    print("Registros actualizados:", actualizados)
    print("Campos completados:", campos_actualizados)
    print("Sin campos vacíos aprovechables:", sin_cambios)
    print("Sin origen o asociación única:", sin_origen)
    print("Auditorías registradas:", len(auditoria))
    print("Respaldo:", backup)
    print("Resultado:", salida)
    print("Integridad SQLite:", integridad)

if __name__ == "__main__":
    main()
