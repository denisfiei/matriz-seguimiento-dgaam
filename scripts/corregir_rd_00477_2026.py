from pathlib import Path
from datetime import datetime
import sqlite3
import csv

BASE = Path(__file__).resolve().parent.parent
DB = BASE / "database" / "matriz_dgaam.db"

RD = "00477-2026-MINEM/DGAAM"
INFORME = "01483-2026/MINEM-DGAAM-DEAM-DGAM"
FECHA = "2026-07-16"
EXPEDIENTE = "I-22716-2026"

OBJETIVOS = {
    557: ("00030393", "EUDOCIA IDME ARAPA"),
    558: ("00030416", "IVAN MARCOS CHIPANA IDME"),
}

CAMPOS = [
    "tipo_documento",
    "numero_documento",
    "numero_resolucion_directoral",
    "fecha_emision",
    "numero_informe",
    "fecha_informe",
    "expediente",
]

def main():
    if not DB.exists():
        raise SystemExit(f"No existe la base de datos: {DB}")

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    try:
        encontrados = {}
        for rid, (vuf, titular) in OBJETIVOS.items():
            row = con.execute(
                "SELECT * FROM registros WHERE id = ?", (rid,)
            ).fetchone()

            if row is None:
                raise SystemExit(f"No existe el registro ID {rid}")

            if str(row["solicitud_numero"]).strip() != vuf:
                raise SystemExit(
                    f"El ID {rid} no tiene el VUF esperado {vuf}. "
                    f"Encontrado: {row['solicitud_numero']}"
                )

            if str(row["administrado"]).strip().upper() != titular:
                raise SystemExit(
                    f"El titular del ID {rid} no coincide. "
                    f"Encontrado: {row['administrado']}"
                )

            encontrados[rid] = row

        ahora = datetime.now().strftime("%Y%m%d_%H%M%S")
        carpeta = BASE / "respaldos" / f"antes_corregir_rd_00477_{ahora}"
        carpeta.mkdir(parents=True, exist_ok=True)
        respaldo = carpeta / "matriz_dgaam_antes.db"

        destino = sqlite3.connect(respaldo)
        con.backup(destino)
        destino.close()

        auditoria = BASE / "datos" / "procesados" / (
            f"auditoria_rd_00477_{ahora}.csv"
        )
        auditoria.parent.mkdir(parents=True, exist_ok=True)

        nuevos = {
            "tipo_documento": "RD",
            "numero_documento": RD,
            "numero_resolucion_directoral": RD,
            "fecha_emision": FECHA,
            "numero_informe": INFORME,
            "fecha_informe": FECHA,
            "expediente": EXPEDIENTE,
        }

        filas_auditoria = []
        total_antes = con.execute(
            "SELECT COUNT(*) FROM registros"
        ).fetchone()[0]

        con.execute("BEGIN")
        for rid, anterior in encontrados.items():
            cambios = {}
            for campo in CAMPOS:
                valor_anterior = anterior[campo]
                valor_nuevo = nuevos[campo]
                if valor_anterior != valor_nuevo:
                    cambios[campo] = (valor_anterior, valor_nuevo)

            for campo, (valor_anterior, valor_nuevo) in cambios.items():
                filas_auditoria.append({
                    "id": rid,
                    "vuf": OBJETIVOS[rid][0],
                    "titular": OBJETIVOS[rid][1],
                    "campo": campo,
                    "valor_anterior": valor_anterior,
                    "valor_nuevo": valor_nuevo,
                    "fuente": "RD_2026_DEPURADO_V2.xlsx / PDF RD 477",
                })

            con.execute("""
                UPDATE registros
                SET tipo_documento = ?,
                    numero_documento = ?,
                    numero_resolucion_directoral = ?,
                    fecha_emision = ?,
                    numero_informe = ?,
                    fecha_informe = ?,
                    expediente = ?,
                    fecha_actualizacion = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                nuevos["tipo_documento"],
                nuevos["numero_documento"],
                nuevos["numero_resolucion_directoral"],
                nuevos["fecha_emision"],
                nuevos["numero_informe"],
                nuevos["fecha_informe"],
                nuevos["expediente"],
                rid,
            ))

        con.commit()

        total_despues = con.execute(
            "SELECT COUNT(*) FROM registros"
        ).fetchone()[0]

        if total_antes != total_despues:
            raise RuntimeError("Cambió el total de registros. Revisar la base.")

        with auditoria.open("w", newline="", encoding="utf-8-sig") as f:
            columnas = [
                "id", "vuf", "titular", "campo",
                "valor_anterior", "valor_nuevo", "fuente"
            ]
            writer = csv.DictWriter(f, fieldnames=columnas)
            writer.writeheader()
            writer.writerows(filas_auditoria)

        print("\n===== CORRECCIÓN RD 00477 =====")
        for rid in OBJETIVOS:
            row = con.execute("""
                SELECT id, solicitud_numero, administrado,
                       tipo_documento, numero_documento,
                       numero_resolucion_directoral, fecha_emision,
                       numero_informe, fecha_informe, expediente,
                       decision_administrativa
                FROM registros WHERE id = ?
            """, (rid,)).fetchone()
            print(dict(row))

        print("\nCambios auditados:", len(filas_auditoria))
        print("Registros totales:", total_despues)
        print("Respaldo:", respaldo)
        print("Auditoría:", auditoria)

    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

if __name__ == "__main__":
    main()
