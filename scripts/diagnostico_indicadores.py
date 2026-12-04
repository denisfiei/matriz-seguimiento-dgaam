import sqlite3
from pathlib import Path

db_path = Path("database/matriz_dgaam.db")
db = sqlite3.connect(db_path)
db.row_factory = sqlite3.Row

print("Base de datos:", db_path.resolve())

columnas = db.execute("PRAGMA table_info(registros)").fetchall()
print("\nCOLUMNAS:")
for c in columnas:
    print(f"- {c['name']} ({c['type']})")

for campo in ["tipo_documento", "decision_administrativa", "departamento"]:
    print(f"\nVALORES DE {campo.upper()}:")
    filas = db.execute(
        f'''SELECT "{campo}", COUNT(*) AS total
            FROM registros
            WHERE TRIM(COALESCE("{campo}", "")) <> ""
            GROUP BY "{campo}"
            ORDER BY total DESC
            LIMIT 20'''
    ).fetchall()
    for fila in filas:
        print(f"- {fila[0]}: {fila[1]}")

print("\nFECHAS:")
for campo in ["fecha_emision", "fecha_informe", "fecha_ingreso"]:
    fila = db.execute(
        f'''SELECT COUNT(*) AS total,
                   MIN("{campo}") AS primera,
                   MAX("{campo}") AS ultima
            FROM registros
            WHERE TRIM(COALESCE("{campo}", "")) <> ""'''
    ).fetchone()
    print(f"- {campo}: {dict(fila)}")

db.close()
