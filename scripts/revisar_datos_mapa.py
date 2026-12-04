from pathlib import Path
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import conectar

archivos = [
    Path("datos/catalogos/ubigeo_inei.csv"),
    Path("datos/catalogos/equivalencias_ubigeo.csv")
]

for archivo in archivos:
    print(f"\n=== {archivo} ===")
    df = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig").fillna("")
    print("Filas:", len(df))
    print("Columnas:", list(df.columns))
    print(df.head(5).to_string(index=False))

with conectar() as db:
    for campo in ("departamento", "provincia", "distrito"):
        print(f"\n=== {campo.upper()} EN LA MATRIZ ===")
        filas = db.execute(f"""
            SELECT COUNT(DISTINCT TRIM({campo}))
            FROM registros
            WHERE TRIM(COALESCE({campo}, '')) <> ''
        """).fetchone()
        print("Valores distintos:", filas[0])

        muestra = db.execute(f"""
            SELECT TRIM({campo}), COUNT(*) AS total
            FROM registros
            WHERE TRIM(COALESCE({campo}, '')) <> ''
            GROUP BY TRIM({campo})
            ORDER BY total DESC
            LIMIT 10
        """).fetchall()

        for fila in muestra:
            print(f"{fila[0]}: {fila[1]}")

    total = db.execute("SELECT COUNT(*) FROM registros").fetchone()[0]
    ubicados = db.execute("""
        SELECT COUNT(*) FROM registros
        WHERE TRIM(COALESCE(departamento, '')) <> ''
          AND TRIM(COALESCE(provincia, '')) <> ''
          AND TRIM(COALESCE(distrito, '')) <> ''
    """).fetchone()[0]

    print("\n=== COBERTURA TERRITORIAL ===")
    print("Total:", total)
    print("Con departamento, provincia y distrito:", ubicados)
    print("Sin ubicación completa:", total - ubicados)
