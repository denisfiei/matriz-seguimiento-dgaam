import runpy
import contextlib
import io
from pathlib import Path

with contextlib.redirect_stdout(io.StringIO()):
    funciones = runpy.run_path("scripts/diagnostico_datos.py")

leer_excel = funciones["leer_excel"]

archivo = Path("datos/originales/CONSOLIDADO desde 22_04 de 2026.xlsx")
hojas = leer_excel(archivo)

revisiones = {
    "CONSOLIDADO 2026": [1790, 2050, 3558],
    "CARLA": [1790],
    "VICTORIA": [149, 1657],
}

for nombre_hoja, filas in revisiones.items():
    print("\n" + "=" * 70)
    print("HOJA:", nombre_hoja)
    print("=" * 70)

    registros = hojas[nombre_hoja]
    encabezados = registros[0][1]

    for numero_fila in filas:
        encontrado = next(
            (datos for n, datos in registros if n == numero_fila),
            None
        )

        print(f"\nFILA ORIGINAL {numero_fila}")

        if encontrado is None:
            print("No encontrada")
            continue

        for columna, valor in encontrado.items():
            encabezado = encabezados.get(columna, f"Columna {columna + 1}")
            if str(valor).strip():
                print(f"{encabezado}: {valor!r}")
