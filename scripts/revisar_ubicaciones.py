import runpy, contextlib, io
from pathlib import Path

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
base = Path("datos/originales")

config = [
    ("APROBADOS.xlsx", "FORMALIZADOS", 5, (8, 9, 10)),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 5, (8, 9, 10)),
    ("DESAPROBADOS.xlsx", "Sheet1", 2, None),
]

for archivo, hoja, inicio, columnas in config:
    filas = leer(base / archivo)[hoja]
    total = 0
    completos = 0
    for n, c in filas:
        if n < inicio:
            continue
        if archivo == "DESAPROBADOS.xlsx":
            total += 1
            # Ubigeo DM se encuentra en la columna I
            completos += bool(c.get(8, "").strip())
        else:
            if not c.get(1, "").strip():
                continue
            total += 1
            completos += all(c.get(i, "").strip() for i in columnas)
    print(f"{archivo}: {total} registros; {completos} con ubicación completa; {total-completos} incompletos")
