import runpy
import contextlib
import io
from pathlib import Path

with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer = g["leer_excel"]

archivo = Path("datos/originales/CONSOLIDADO desde 22_04 de 2026.xlsx")
hojas_filas = {
    "CONSOLIDADO 2026": [1331, 1562, 1741]
}

datos = leer(archivo)

for hoja, filas in hojas_filas.items():
    print("\nHOJA:", hoja)
    registros = datos[hoja]
    encabezados = registros[0][1]

    for numero in filas:
        fila = next((d for n, d in registros if n == numero), None)
        print("\nFILA ORIGINAL:", numero)

        if fila:
            for columna, valor in encabezados.items():
                contenido = fila.get(columna, "")
                if str(contenido).strip():
                    print(f"{valor}: {contenido!r}")
