import json
import sqlite3

with open("dashboard/static/geo/distritos.geojson", encoding="utf-8") as f:
    geo = json.load(f)

print("=== ELEMENTOS CON ADVERTENCIAS ===")
for feature in geo["features"]:
    p = feature["properties"]
    if p.get("advertencia"):
        print(
            p.get("ubigeo"),
            p.get("nombre"),
            "| Fuente:", p.get("fuente"),
            "| Confianza:", p.get("confianza"),
            "| Advertencia:", p.get("advertencia")[:250]
        )

print("\n=== ESTRUCTURA DE BASE DE DATOS ===")
con = sqlite3.connect("database/matriz_dgaam.db")
tablas = con.execute("""
    SELECT name FROM sqlite_master
    WHERE type='table' AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""").fetchall()

for (tabla,) in tablas:
    print("\nTABLA:", tabla)
    columnas = con.execute(
        f'PRAGMA table_info("{tabla}")'
    ).fetchall()
    print("COLUMNAS:", [c[1] for c in columnas])

con.close()
