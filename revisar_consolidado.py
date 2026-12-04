from openpyxl import load_workbook
from pathlib import Path
from collections import Counter

archivo = Path("datos/originales/CONSOLIDADO desde 22_04 de 2026.xlsx")
wb = load_workbook(archivo, read_only=True, data_only=True)
ws = wb["CONSOLIDADO 2026"]

conteo = Counter()
ejemplos = {}

print("=== PRIMERAS 25 FILAS: COLUMNAS E, F Y G ===")
for n, fila in enumerate(
    ws.iter_rows(min_row=1, min_col=5, max_col=7, values_only=True), start=1
):
    tipo, intermedia, numero = fila

    if n <= 25:
        print(f"Fila {n}: E={tipo!r} | F={intermedia!r} | G={numero!r}")

    if tipo is not None:
        clave = str(tipo).strip()
        conteo[clave] += 1
        if clave not in ejemplos and numero is not None:
            ejemplos[clave] = numero

print("\n=== TIPOS DOCUMENTALES EN COLUMNA E ===")
for tipo, cantidad in conteo.most_common():
    print(f"{tipo!r}: {cantidad} filas | Ejemplo columna G: {ejemplos.get(tipo)!r}")

wb.close()
