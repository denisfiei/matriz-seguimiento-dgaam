from pathlib import Path
from datetime import datetime
import sqlite3
import csv

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "database" / "matriz_dgaam.db"

con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row

try:
    row = con.execute("""
        SELECT id, solicitud_numero, administrado, decision_administrativa
        FROM registros
        WHERE id = 558
    """).fetchone()

    if not row:
        raise SystemExit("No existe el registro ID 558.")

    if str(row["solicitud_numero"]).strip() != "00030416":
        raise SystemExit("El VUF del registro 558 no coincide. No se modificó nada.")

    if row["decision_administrativa"] != "DESAPROBADO":
        raise SystemExit(
            f"Decisión inesperada: {row['decision_administrativa']}. "
            "No se modificó nada."
        )

    ahora = datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta = BASE / "respaldos" / f"antes_corregir_decision_vuf_00030416_{ahora}"
    carpeta.mkdir(parents=True, exist_ok=True)
    respaldo = carpeta / "matriz_dgaam_antes.db"

    copia = sqlite3.connect(respaldo)
    con.backup(copia)
    copia.close()

    auditoria = BASE / "datos" / "procesados" / f"auditoria_decision_vuf_00030416_{ahora}.csv"
    auditoria.parent.mkdir(parents=True, exist_ok=True)

    con.execute("BEGIN")
    con.execute("""
        UPDATE registros
        SET decision_administrativa = ?,
            fecha_actualizacion = CURRENT_TIMESTAMP
        WHERE id = ?
    """, ("IMPROCEDENTE", 558))
    con.commit()

    verificacion = con.execute("""
        SELECT id, solicitud_numero, administrado, decision_administrativa
        FROM registros WHERE id = 558
    """).fetchone()

    with auditoria.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id", "vuf", "administrado",
                "campo", "valor_anterior", "valor_nuevo", "fuente"
            ]
        )
        writer.writeheader()
        writer.writerow({
            "id": 558,
            "vuf": "00030416",
            "administrado": row["administrado"],
            "campo": "decision_administrativa",
            "valor_anterior": "DESAPROBADO",
            "valor_nuevo": "IMPROCEDENTE",
            "fuente": "RD_2026_DEPURADO_V2.xlsx / extracción del PDF RD 00477",
        })

    print("\n===== CORRECCIÓN VERIFICADA =====")
    print(dict(verificacion))
    print("Respaldo:", respaldo)
    print("Auditoría:", auditoria)

except Exception:
    con.rollback()
    raise
finally:
    con.close()
