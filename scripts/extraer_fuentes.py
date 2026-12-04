from pathlib import Path
from datetime import datetime, date
import contextlib
import io
import runpy
import shutil
import re
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

BASE = Path("datos/originales")
SALIDA = Path("datos/procesados")
SALIDA.mkdir(parents=True, exist_ok=True)

# Mantener el lector XML para DESAPROBADOS.xlsx.
with contextlib.redirect_stdout(io.StringIO()):
    g = runpy.run_path("scripts/diagnostico_datos.py")

leer_xml = g["leer_excel"]

fuentes = [
    ("APROBADOS.xlsx", "FORMALIZADOS", 4, 5),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 4, 5),
    ("DESAPROBADOS.xlsx", "Sheet1", 1, 2),
    ("CONSOLIDADO desde 22_04 de 2026.xlsx", "CONSOLIDADO 2026", 1, 2),
    ("CONSOLIDADO desde 22_04 de 2026.xlsx", "Hoja 1", 1, 2),
    ("CONSOLIDADO desde 22_04 de 2026.xlsx", "CARLA", 1, 2),
    ("CONSOLIDADO desde 22_04 de 2026.xlsx", "VICTORIA", 1, 2),
]

auditoria = []
resumen = []

def convertir_celda(valor, formato, tipo):
    """Convierte valores sin inventar información ni formatos documentales."""

    if valor is None:
        return ""

    if isinstance(valor, (datetime, date)):
        if isinstance(valor, datetime) and valor.time().isoformat() != "00:00:00":
            return valor.isoformat(sep=" ")
        return valor.strftime("%Y-%m-%d")

    if isinstance(valor, bool):
        return str(valor)

    if isinstance(valor, (int, float)):
        numero = float(valor)

        if numero.is_integer():
            entero = str(int(numero))

            # Aplicar ceros iniciales solo si el formato Excel
            # consiste exclusivamente en una máscara de ceros.
            seccion = str(formato or "").split(";")[0].strip()

            if re.fullmatch(r"0+", seccion):
                return entero.zfill(len(seccion))

            return entero

        return str(valor)

    return str(valor).strip()


def registrar_conversion(archivo, hoja, fila, columna,
                         original, resultado, formato, tipo):
    original_texto = str(original)
    if original_texto != resultado:
        auditoria.append({
            "archivo_origen": archivo,
            "hoja_origen": hoja,
            "fila_origen": fila,
            "columna": columna,
            "tipo_celda": tipo,
            "formato_excel": formato,
            "valor_original": original_texto,
            "valor_extraido": resultado,
        })


def extraer_openpyxl(archivo, hoja, fila_encabezado, primera_fila):
    ruta = BASE / archivo
    wb = load_workbook(ruta, data_only=True, read_only=False)

    try:
        ws = wb[hoja]

        encabezado = {}
        for col in range(1, ws.max_column + 1):
            valor = ws.cell(fila_encabezado, col).value
            encabezado[col - 1] = (
                "" if valor is None else str(valor).strip()
            )

        columnas = []
        usadas = set()

        for i in range(ws.max_column):
            nombre = encabezado.get(i, "")
            if not nombre:
                nombre = f"SIN_ENCABEZADO_{get_column_letter(i + 1)}"

            original = nombre
            if nombre in usadas:
                nombre = f"{original}_{get_column_letter(i + 1)}"

            usadas.add(nombre)
            columnas.append(nombre)

        registros = []

        for fila in range(primera_fila, ws.max_row + 1):
            registro = {
                "archivo_origen": archivo,
                "hoja_origen": hoja,
                "fila_origen": fila,
            }

            valores = []

            for col in range(1, ws.max_column + 1):
                celda = ws.cell(fila, col)
                nombre_columna = columnas[col - 1]

                resultado = convertir_celda(
                    celda.value,
                    celda.number_format,
                    celda.data_type
                )

                registrar_conversion(
                    archivo,
                    hoja,
                    fila,
                    nombre_columna,
                    celda.value,
                    resultado,
                    celda.number_format,
                    celda.data_type
                )

                valores.append(resultado)

            if not any(valores):
                continue

            registro.update(dict(zip(columnas, valores)))
            registros.append(registro)

        return registros

    finally:
        wb.close()


def extraer_xml(archivo, hoja, fila_encabezado, primera_fila):
    hojas = leer_xml(BASE / archivo)
    filas = hojas[hoja]

    encabezado = next(
        (c for n, c in filas if n == fila_encabezado), {}
    )

    max_col = max(
        [max(encabezado.keys(), default=-1)] +
        [max(c.keys(), default=-1) for n, c in filas]
    )

    columnas = []
    usadas = set()

    for i in range(max_col + 1):
        nombre = str(encabezado.get(i, "")).strip()

        if not nombre:
            nombre = f"SIN_ENCABEZADO_{get_column_letter(i + 1)}"

        original = nombre
        if nombre in usadas:
            nombre = f"{original}_{get_column_letter(i + 1)}"

        usadas.add(nombre)
        columnas.append(nombre)

    registros = []

    for numero_fila, celdas in filas:
        if numero_fila < primera_fila:
            continue

        valores = [
            str(celdas.get(i, "")).strip()
            for i in range(max_col + 1)
        ]

        if not any(valores):
            continue

        registro = {
            "archivo_origen": archivo,
            "hoja_origen": hoja,
            "fila_origen": numero_fila,
        }
        registro.update(dict(zip(columnas, valores)))
        registros.append(registro)

    return registros


print("=" * 85)
print("EXTRACCION NORMALIZADA DE FUENTES")
print("=" * 85)

for archivo, hoja, fila_encabezado, primera_fila in fuentes:
    print(f"\nProcesando: {archivo} | {hoja}")

    if archivo == "DESAPROBADOS.xlsx":
        registros = extraer_xml(
            archivo, hoja, fila_encabezado, primera_fila
        )
        metodo = "XML"
    else:
        registros = extraer_openpyxl(
            archivo, hoja, fila_encabezado, primera_fila
        )
        metodo = "OPENPYXL"

    nombre_salida = (
        Path(archivo).stem.replace(" ", "_").replace(".", "")
        + "_"
        + hoja.replace(" ", "_")
        + ".csv"
    )

    destino = SALIDA / nombre_salida

    pd.DataFrame(registros).to_csv(
        destino,
        index=False,
        encoding="utf-8-sig"
    )

    resumen.append({
        "archivo": archivo,
        "hoja": hoja,
        "metodo": metodo,
        "registros": len(registros),
        "csv_generado": str(destino),
    })

    print(f"  Método: {metodo}")
    print(f"  Registros: {len(registros)}")
    print(f"  Salida: {destino}")

auditoria_path = SALIDA / "auditoria_extraccion_fuentes.csv"

pd.DataFrame(auditoria).to_csv(
    auditoria_path,
    index=False,
    encoding="utf-8-sig"
)

resumen_path = SALIDA / "resumen_extraccion_fuentes.csv"

pd.DataFrame(resumen).to_csv(
    resumen_path,
    index=False,
    encoding="utf-8-sig"
)

print("\n" + "=" * 85)
print("RESUMEN")
print("=" * 85)
print("Archivos procesados:", len(resumen))
print("Conversiones auditadas:", len(auditoria))
print("Auditoría:", auditoria_path)
print("Resumen:", resumen_path)
print("\nEXTRACCION TERMINADA.")
print("Los Excel originales y SQLite no fueron modificados.")
