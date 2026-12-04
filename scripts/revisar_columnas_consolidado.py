import runpy, contextlib, io
from pathlib import Path
from openpyxl.utils import get_column_letter

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]
archivo = Path("datos/originales/CONSOLIDADO desde 22_04 de 2026.xlsx")
hojas = leer(archivo)

for hoja in ["CONSOLIDADO 2026", "Hoja 1", "CARLA", "VICTORIA"]:
    print("\n" + "=" * 65)
    print("HOJA:", hoja)
    print("=" * 65)

    filas = hojas[hoja]
    encabezado = next((c for n, c in filas if n == 1), {})

    for indice in range(max(encabezado.keys(), default=-1) + 1):
        letra = get_column_letter(indice + 1)
        valor = encabezado.get(indice, "").strip()
        print(f"{letra}: {valor or '[SIN ENCABEZADO]'}")

    print("\nPRIMERAS 2 FILAS DE DATOS:")
    for n, c in filas:
        if n > 1 and any(str(v).strip() for v in c.values()):
            print(f"Fila {n}: {c}")
            if n >= 3:
                break
