import zipfile
import xml.etree.ElementTree as ET
import re
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parents[1]
ORIG = BASE / "datos" / "originales"

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships"
}

def columna(ref):
    letras = re.match(r"[A-Z]+", ref).group()
    n = 0
    for c in letras:
        n = n * 26 + ord(c) - 64
    return n - 1

def leer_excel(ruta):
    with zipfile.ZipFile(ruta) as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        relaciones = {r.attrib["Id"]: r.attrib["Target"] for r in rels}
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", NS):
                strings.append("".join(t.text or "" for t in si.findall(".//m:t", NS)))

        resultado = {}
        for sh in wb.findall("m:sheets/m:sheet", NS):
            nombre = sh.attrib["name"]
            target = relaciones[sh.attrib["{"+NS["r"]+"}id"]]
            ruta_xml = target.lstrip("/") if target.startswith("/") else "xl/" + target
            partes = []
            for p in ruta_xml.split("/"):
                if p == "..":
                    partes.pop()
                elif p != ".":
                    partes.append(p)
            raiz = ET.fromstring(z.read("/".join(partes)))
            filas = []
            for row in raiz.findall(".//m:sheetData/m:row", NS):
                datos = {}
                for c in row.findall("m:c", NS):
                    ref = c.attrib.get("r", "")
                    if not ref:
                        continue
                    tipo = c.attrib.get("t")
                    v = c.find("m:v", NS)
                    valor = ""
                    if tipo == "inlineStr":
                        valor = "".join(t.text or "" for t in c.findall(".//m:t", NS))
                    elif v is not None:
                        valor = v.text or ""
                        if tipo == "s":
                            valor = strings[int(valor)]
                    datos[columna(ref)] = str(valor).strip()
                filas.append((int(row.attrib["r"]), datos))
            resultado[nombre] = filas
        return resultado

def normalizar(valor):
    s = str(valor or "").strip().upper()
    s = re.sub(r"\.0$", "", s)
    return re.sub(r"\s+", "", s)

def mostrar(nombre, valores):
    validos = [v for v in valores if v]
    conteo = Counter(validos)
    repetidos = {k: v for k, v in conteo.items() if v > 1}
    print(f"\n{nombre}: {len(validos)} registros; {len(set(validos))} valores únicos; {len(repetidos)} valores repetidos")
    if repetidos:
        print("  Ejemplos repetidos:", list(repetidos.items())[:8])
    return set(validos)

print("=" * 65)
print("DIAGNOSTICO DE COINCIDENCIAS - MATRIZ DGAAM")
print("=" * 65)

solicitudes = {}
for archivo, hoja, fila_inicio, columna_id in [
    ("APROBADOS.xlsx", "FORMALIZADOS", 5, 1),
    ("FORMALIZADOS.xlsx", "FORMALIZADOS", 5, 1),
    ("DESAPROBADOS.xlsx", "Sheet1", 2, 0),
]:
    hojas = leer_excel(ORIG / archivo)
    filas = hojas.get(hoja, [])
    valores = []
    for numero, datos in filas:
        if numero < fila_inicio:
            continue
        bruto = datos.get(columna_id, "")
        if archivo == "DESAPROBADOS.xlsx":
            m = re.match(r"\s*(\d+)", bruto)
            valor = m.group(1) if m else ""
        else:
            valor = normalizar(bruto)
        if valor:
            valores.append(valor)
    solicitudes[archivo] = mostrar(archivo, valores)

print("\nCOINCIDENCIAS DE SOLICITUDES")
nombres = list(solicitudes)
for i in range(len(nombres)):
    for j in range(i + 1, len(nombres)):
        a, b = nombres[i], nombres[j]
        comunes = solicitudes[a] & solicitudes[b]
        print(f"{a} / {b}: {len(comunes)} coincidencias")

archivo = "CONSOLIDADO desde 22_04 de 2026.xlsx"
hojas = leer_excel(ORIG / archivo)

config = {
    "CONSOLIDADO 2026": (3, 9),
    "CARLA": (9, 10),
    "VICTORIA": (2, 8),
    "Hoja 1": (2, 10),
}

expedientes = {}
vufs = {}

for hoja, (col_exp, col_vuf) in config.items():
    filas = hojas.get(hoja, [])
    lista_exp, lista_vuf = [], []
    for numero, datos in filas:
        if numero <= 1:
            continue
        exp = normalizar(datos.get(col_exp, ""))
        vuf_bruto = normalizar(datos.get(col_vuf, ""))
        vuf = re.sub(r"^VUF", "", vuf_bruto)
        if exp:
            lista_exp.append(exp)
        if vuf and vuf not in ("--", "-", "N/A"):
            lista_vuf.append(vuf)
    expedientes[hoja] = mostrar(f"{hoja} - EXPEDIENTES", lista_exp)
    vufs[hoja] = mostrar(f"{hoja} - VUF", lista_vuf)

print("\nCOINCIDENCIAS DE VUF ENTRE HOJAS")
nombres = list(vufs)
for i in range(len(nombres)):
    for j in range(i + 1, len(nombres)):
        a, b = nombres[i], nombres[j]
        print(f"{a} / {b}: {len(vufs[a] & vufs[b])} coincidencias")

print("\nCOINCIDENCIAS DE EXPEDIENTES ENTRE HOJAS")
nombres = list(expedientes)
for i in range(len(nombres)):
    for j in range(i + 1, len(nombres)):
        a, b = nombres[i], nombres[j]
        print(f"{a} / {b}: {len(expedientes[a] & expedientes[b])} coincidencias")

print("\nDIAGNOSTICO TERMINADO. NO SE MODIFICARON LOS ARCHIVOS.")
