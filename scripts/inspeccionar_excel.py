from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import posixpath
import re

CARPETA = Path(__file__).resolve().parent.parent / "datos" / "originales"

NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships"
}

def columna_numero(referencia):
    letras = re.match(r"[A-Z]+", referencia.upper()).group()
    numero = 0
    for letra in letras:
        numero = numero * 26 + ord(letra) - 64
    return numero

def inspeccionar(archivo):
    print("\n" + "=" * 90)
    print(f"ARCHIVO: {archivo.name}")
    print("=" * 90)

    with ZipFile(archivo) as z:
        nombres = set(z.namelist())

        shared = []
        if "xl/sharedStrings.xml" in nombres:
            raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in elemento.findall(".//main:t", NS))
                for elemento in raiz.findall("main:si", NS)
            ]

        wb = ET.fromstring(z.read("xl/workbook.xml"))
        relaciones = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))

        mapa_relaciones = {
            r.attrib["Id"]: r.attrib["Target"]
            for r in relaciones.findall("pkg:Relationship", NS)
        }

        for hoja in wb.findall("main:sheets/main:sheet", NS):
            nombre = hoja.attrib["name"]
            estado = hoja.attrib.get("state", "visible")
            rid = hoja.attrib["{" + NS["rel"] + "}id"]

            destino = mapa_relaciones[rid]
            if destino.startswith("/"):
                ruta = destino.lstrip("/")
            else:
                ruta = posixpath.normpath(posixpath.join("xl", destino))

            print(f"\nHOJA: {nombre} | Estado: {estado}")
            print(f"Ruta interna: {ruta}")

            raiz = ET.fromstring(z.read(ruta))
            filas = raiz.findall(".//main:sheetData/main:row", NS)

            max_fila = 0
            max_columna = 0
            mostradas = 0

            for fila in filas:
                valores = []

                for celda in fila.findall("main:c", NS):
                    referencia = celda.attrib.get("r", "")
                    tipo = celda.attrib.get("t", "")
                    valor_elemento = celda.find("main:v", NS)

                    if tipo == "inlineStr":
                        valor = "".join(
                            t.text or ""
                            for t in celda.findall(".//main:t", NS)
                        )
                    elif valor_elemento is None:
                        valor = ""
                    else:
                        valor = valor_elemento.text or ""

                        if tipo == "s" and valor:
                            valor = shared[int(valor)]

                    if valor != "":
                        valores.append((referencia, str(valor)[:120]))

                    if referencia:
                        max_columna = max(
                            max_columna, columna_numero(referencia)
                        )

                if valores:
                    max_fila = max(max_fila, int(fila.attrib["r"]))

                    if mostradas < 12:
                        detalle = " | ".join(
                            f"{ref}={valor}" for ref, valor in valores
                        )
                        print(f"Fila {fila.attrib['r']}: {detalle}")
                        mostradas += 1

            print(f"Filas con contenido: {len(filas)}")
            print(f"Última fila con datos: {max_fila}")
            print(f"Última columna utilizada: {max_columna}")

for archivo in sorted(CARPETA.glob("*.xlsx")):
    try:
        inspeccionar(archivo)
    except Exception as error:
        print(f"\nERROR EN {archivo.name}: {type(error).__name__}: {error}")

print("\nINSPECCIÓN FINALIZADA.")
