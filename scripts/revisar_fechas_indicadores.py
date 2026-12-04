from pathlib import Path
import sys
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import conectar

with conectar() as db:
    for campo in ("fecha_emision", "fecha_ingreso"):
        filas = db.execute(f"""
            SELECT numero, {campo}, expediente, solicitud_numero
            FROM registros
            WHERE TRIM(COALESCE({campo}, '')) <> ''
        """).fetchall()

        validas = []
        invalidas = []

        for fila in filas:
            valor = str(fila[campo]).strip()
            try:
                fecha = datetime.strptime(valor, "%d/%m/%Y").date()
                validas.append((fecha, dict(fila)))
            except ValueError:
                invalidas.append(dict(fila))

        validas.sort(key=lambda x: x[0])

        print(f"\n=== {campo.upper()} ===")
        print("Con valor:", len(filas))
        print("Fechas válidas DD/MM/YYYY:", len(validas))
        print("Fechas no válidas:", len(invalidas))

        if validas:
            print("\n5 FECHAS MÁS ANTIGUAS:")
            for fecha, fila in validas[:5]:
                print(fecha, "| N°:", fila["numero"],
                      "| Expediente:", fila["expediente"],
                      "| Solicitud:", fila["solicitud_numero"])

            print("\n5 FECHAS MÁS RECIENTES:")
            for fecha, fila in validas[-5:]:
                print(fecha, "| N°:", fila["numero"],
                      "| Expediente:", fila["expediente"],
                      "| Solicitud:", fila["solicitud_numero"])

        if invalidas:
            print("\nMUESTRA DE FECHAS NO VÁLIDAS:")
            for fila in invalidas[:10]:
                print(repr(fila[campo]), "| N°:", fila["numero"])
