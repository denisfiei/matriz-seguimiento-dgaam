import sqlite3, csv
from pathlib import Path
from datetime import datetime

db_path = Path("database/matriz_dgaam.db")
carpeta = Path("datos/sincronizacion_google_sheets")
propuesta = carpeta / "propuesta_carga_sheets_actualizada_20261130_192842.csv"

objetivos = [
    ("2do 3O/S", 138, 22179, "MEMO"),
    ("2do 3O/S", 230, 22180, "MEMO"),
    ("2do 3O/S", 287, 22236, "MEMO"),
]

con = sqlite3.connect(db_path, timeout=30)
con.execute("PRAGMA busy_timeout=30000")

try:
    con.execute("BEGIN IMMEDIATE")

    for hoja, fila, registro_id, tipo in objetivos:
        auditorias = con.execute("""
            SELECT id FROM auditoria_carga_sheets
            WHERE hoja=? AND fila=? AND registro_id=? AND tipo_documento=?
        """, (hoja, fila, registro_id, tipo)).fetchall()

        registro = con.execute("""
            SELECT id, tipo_documento FROM registros WHERE id=?
        """, (registro_id,)).fetchone()

        referencias = con.execute("""
            SELECT COUNT(*) FROM auditoria_carga_sheets
            WHERE registro_id=?
        """, (registro_id,)).fetchone()[0]

        if len(auditorias) != 1:
            raise RuntimeError(
                f"Control fallido: auditoría no única para registro {registro_id}."
            )
        if not registro or registro[1].strip().upper() != "MEMO":
            raise RuntimeError(
                f"Control fallido: el registro {registro_id} no es un MEMO."
            )
        if referencias != 1:
            raise RuntimeError(
                f"Control fallido: registro {registro_id} tiene "
                f"{referencias} referencias de auditoría."
            )

    for hoja, fila, registro_id, tipo in objetivos:
        con.execute("""
            DELETE FROM auditoria_carga_sheets
            WHERE hoja=? AND fila=? AND registro_id=? AND tipo_documento=?
        """, (hoja, fila, registro_id, tipo))

        con.execute("""
            DELETE FROM registros WHERE id=? AND tipo_documento=?
        """, (registro_id, tipo))

        if con.execute("SELECT changes()").fetchone()[0] != 1:
            raise RuntimeError(f"No se pudo retirar el registro {registro_id}.")

    if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise RuntimeError("Falló la integridad de SQLite.")

    con.commit()

except Exception:
    con.rollback()
    raise
finally:
    con.close()

# Actualizar la propuesta para reflejar que los tres MEMO fueron excluidos.
if propuesta.exists():
    with propuesta.open("r", encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        encabezados = lector.fieldnames
        filas = list(lector)

    for r in filas:
        if (
            r.get("hoja") == "2do 3O/S"
            and str(r.get("fila")) in {"138", "230", "287"}
        ):
            r["accion_carga"] = "EXCLUIR"
            r["registro_id"] = ""
            r["detalle"] = "MEMO excluido por criterio del usuario"

    salida = carpeta / (
        "propuesta_carga_sheets_sin_memos_" +
        datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
    )
    with salida.open("w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=encabezados)
        escritor.writeheader()
        escritor.writerows(filas)
else:
    salida = None

con = sqlite3.connect(db_path)
total = con.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
auditoria = con.execute("SELECT COUNT(*) FROM auditoria_carga_sheets").fetchone()[0]
memos = con.execute("""
    SELECT COUNT(*) FROM auditoria_carga_sheets
    WHERE UPPER(tipo_documento) LIKE '%MEMO%'
""").fetchone()[0]
con.close()

print("\n===== EXCLUSIÓN DE MEMOS COMPLETADA =====")
print("Registros retirados: 3")
print("IDs retirados: 22179, 22180, 22236")
print("Total SQLite:", total)
print("Auditoría restante:", auditoria)
print("MEMO restantes en auditoría:", memos)
print("Integridad SQLite: OK")
print("Propuesta actualizada:", salida)
