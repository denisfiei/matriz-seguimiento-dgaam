from pathlib import Path
import pandas as pd
import re

base = Path("datos/procesados")

sol = pd.read_csv(base / "solicitudes_maestro_con_ubigeo.csv", dtype=str, encoding="utf-8-sig").fillna("")
ruta_doc_corregida = base / "matriz_documental_con_vinculos_corregida.csv"
ruta_doc = ruta_doc_corregida if ruta_doc_corregida.exists() else base / "matriz_documental_con_vinculos.csv"
doc = pd.read_csv(ruta_doc, dtype=str, encoding="utf-8-sig").fillna("")
rec_todos = pd.read_csv(
    base / "vuf_recuperados_clasificados.csv",
    dtype=str,
    encoding="utf-8-sig"
).fillna("")

# Las hojas secundarias se conservan para auditor?a, pero no generan
# documentos ni solicitudes operativas.
if "hoja_origen" not in rec_todos.columns:
    raise RuntimeError("El archivo de VUF recuperados no contiene hoja_origen.")

rec_secundarios = rec_todos[
    rec_todos["hoja_origen"].str.strip().ne("CONSOLIDADO 2026")
].copy()

rec_secundarios.to_csv(
    base / "vuf_recuperados_hojas_secundarias_solo_auditoria.csv",
    index=False,
    encoding="utf-8-sig"
)

rec = rec_todos[
    rec_todos["hoja_origen"].str.strip().eq("CONSOLIDADO 2026")
].copy()

def llave(valor):
    x = str(valor).strip()
    if re.fullmatch(r"\d+\.0", x):
        x = x[:-2]
    if re.fullmatch(r"\d+", x):
        return x.zfill(8)
    return ""


# Cruces de instrumento ambiental y decisi?n administrativa.
# Se leen los Excel originales sin modificarlos.
import zipfile
import xml.etree.ElementTree as ET

def leer_hoja_xlsx(ruta):
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(ruta) as z:
        nombres = z.namelist()
        compartidas = []
        if "xl/sharedStrings.xml" in nombres:
            raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in raiz.findall("m:si", ns):
                compartidas.append(
                    "".join(t.text or "" for t in si.findall(".//m:t", ns))
                )
        hoja = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        resultado = []
        for fila in hoja.findall(".//m:sheetData/m:row", ns):
            numero_fila = int(fila.attrib.get("r", "0"))
            valores = {}
            for celda in fila.findall("m:c", ns):
                referencia = celda.attrib.get("r", "")
                letras = re.match(r"[A-Z]+", referencia)
                if not letras:
                    continue
                columna = 0
                for caracter in letras.group():
                    columna = columna * 26 + ord(caracter) - 64
                tipo = celda.attrib.get("t", "")
                valor = celda.find("m:v", ns)
                if tipo == "inlineStr":
                    dato = "".join(
                        t.text or "" for t in celda.findall(".//m:t", ns)
                    )
                elif valor is None:
                    dato = ""
                else:
                    dato = valor.text or ""
                    if tipo == "s":
                        dato = compartidas[int(dato)]
                valores[columna] = str(dato).strip()
            resultado.append((numero_fila, valores))
        return resultado

instrumentos = {}
decisiones = {}

for n, fila in leer_hoja_xlsx(Path("datos/originales/APROBADOS.xlsx")):
    if n >= 5:
        clave = llave(fila.get(2, ""))
        registrado = fila.get(14, "").strip()
        if clave and registrado:
            instrumentos.setdefault(clave, registrado)
            decisiones.setdefault(clave, "Aprobados")

for n, fila in leer_hoja_xlsx(Path("datos/originales/FORMALIZADOS.xlsx")):
    if n >= 5:
        clave = llave(fila.get(2, ""))
        registrado = fila.get(14, "").strip()
        if clave:
            if registrado:
                instrumentos.setdefault(clave, registrado)
            decisiones.setdefault(clave, "Formalizados")

antecedentes_desaprobados = {}

for n, fila in leer_hoja_xlsx(Path("datos/originales/DESAPROBADOS.xlsx")):
    if n >= 2:
        texto = fila.get(1, "").strip()
        coincidencia = re.match(r"^\s*(\d+)\s*-\s*([^-]+)", texto)
        if coincidencia:
            clave = llave(coincidencia.group(1))
            estado = coincidencia.group(2).strip()
            if clave and estado:
                antecedentes_desaprobados.setdefault(clave, [])
                if estado not in antecedentes_desaprobados[clave]:
                    antecedentes_desaprobados[clave].append(estado)
                decisiones.setdefault(clave, estado)

tipos_por_solicitud = {}
for n, fila in leer_hoja_xlsx(
    Path("datos/originales/CONSOLIDADO desde 22_04 de 2026.xlsx")
):
    if n >= 2:
        clave = llave(fila.get(10, ""))
        tipo = fila.get(6, "").strip()
        if clave and tipo:
            tipos_por_solicitud.setdefault(clave, [])
            if tipo not in tipos_por_solicitud[clave]:
                tipos_por_solicitud[clave].append(tipo)

for clave, tipos in tipos_por_solicitud.items():
    decisiones.setdefault(clave, tipos[0])

# Conservar antecedentes de DESAPROBADOS incluso si luego fueron aprobados.
filas_historial = []
for clave, estados in antecedentes_desaprobados.items():
    decision_final = decisiones.get(clave, "")
    filas_historial.append({
        "solicitud_numero": clave,
        "estado_en_desaprobados": " / ".join(estados),
        "decision_prioritaria": decision_final,
        "tambien_aparece_como_aprobado_o_formalizado":
            decision_final in ("Aprobados", "Formalizados")
    })

pd.DataFrame(filas_historial).to_csv(
    base / "auditoria_historial_decisiones.csv",
    index=False,
    encoding="utf-8-sig"
)

pd.DataFrame([
    {"solicitud_numero": clave, "tipos_en_consolidado": " / ".join(tipos)}
    for clave, tipos in tipos_por_solicitud.items() if len(tipos) > 1
]).to_csv(
    base / "auditoria_tipos_multiples_consolidado.csv",
    index=False, encoding="utf-8-sig"
)

def instrumento_de(clave):
    return instrumentos.get(llave(clave), "")

def normalizar_decision(valor):
    original = str(valor or "").strip()
    if not original:
        return ""
    equivalencias = {
        "APROBADOS": "APROBADO",
        "APROBADO": "APROBADO",
        "FORMALIZADOS": "FORMALIZADO",
        "FORMALIZADO": "FORMALIZADO",
        "DESAPROBADOS": "DESAPROBADO",
        "DESAPROBADO": "DESAPROBADO",
        "ABANDONADOS": "ABANDONADO",
        "ABANDONADO": "ABANDONADO",
        "DESISTIDOS": "DESISTIDO",
        "DESISTIDO": "DESISTIDO",
        "DESISTIMIENTOS": "DESISTIMIENTO",
        "DESISTIMIENTO": "DESISTIMIENTO",
        "ANULADOS": "ANULADO",
        "ANULADO": "ANULADO",
        "OBSERVACIONES": "OBSERVACI?N",
        "OBSERVACION": "OBSERVACI?N",
        "OBSERVACI?N": "OBSERVACI?N",
        "PENDIENTES": "PENDIENTE",
        "PENDIENTE": "PENDIENTE",
    }
    clave = original.upper()
    return equivalencias.get(clave, clave)

def decision_de(clave):
    return normalizar_decision(decisiones.get(llave(clave), ""))


def extraer_vufs_validos(valor):
    x = str(valor).strip()

    # No extraer números de referencias mezcladas o notación científica.
    if re.search(r"SIGED|MPD|[0-9](?:\.[0-9]+)?E[+-]?[0-9]+", x, re.I):
        return []

    encontrados = re.findall(r"(?<!\d)\d+(?!\d)", x)
    validos = []

    for numero in encontrados:
        significativo = numero.lstrip("0") or "0"

        # Los VUF observados tienen hasta seis dígitos significativos.
        if 1 <= len(significativo) <= 6 and int(significativo) > 0:
            validos.append(significativo.zfill(8))

    return list(dict.fromkeys(validos))

# Maestro original.
sol["llave"] = sol["solicitud_id_extraido"].map(llave)
maestro = {}

for _, r in sol.iterrows():
    if r["llave"]:
        maestro[r["llave"]] = r

# Documentos que ya tienen VUF vinculado.
doc["llave"] = doc.apply(
    lambda r: llave(r.get("vuf_vinculo", "")) or llave(r.get("vuf", "")),
    axis=1
)

# Recuperar VUF adicionales desde el campo VUF de los documentos pendientes.
recuperados = []
excluidos = []

for _, r in rec.iterrows():
    vufs = extraer_vufs_validos(r.get("vuf", ""))

    if not vufs:
        excluidos.append(r.to_dict())
        continue

    for v in vufs:
        fila = r.to_dict()
        fila["llave"] = v
        fila["origen_vinculo"] = "VUF RECUPERADO DEL CAMPO ORIGINAL"
        recuperados.append(fila)

# Los VUF recuperados son candidatos de auditor?a.
# No se incorporan como documentos ni generan solicitudes autom?ticamente.
rec_ok = pd.DataFrame(columns=doc.columns)
rec_auditoria = pd.DataFrame(recuperados)

rec_auditoria.to_csv(
    base / "vuf_recuperados_consolidado_2026_solo_auditoria.csv",
    index=False,
    encoding="utf-8-sig"
)

# Identificar VUF documentales que no existen en el maestro.
vufs_documentales = set(doc.loc[doc["llave"].ne(""), "llave"])
nuevas = sorted(vufs_documentales - set(maestro))

# Se reportan, pero no se crean solicitudes autom?ticamente.
pd.DataFrame({
    "solicitud_numero": nuevas,
    "origen": ["CONSOLIDADO DOCUMENTAL"] * len(nuevas),
    "situacion": ["PENDIENTE_VALIDACION_NO_INCORPORADA"] * len(nuevas)
}).to_csv(
    base / "solicitudes_nuevas_desde_vuf.csv",
    index=False,
    encoding="utf-8-sig"
)

# Preservar los documentos cuyo VUF no est? en el maestro.
documentos_sin_maestro = doc[
    doc["llave"].ne("") & ~doc["llave"].isin(maestro)
].copy()

documentos_sin_maestro.to_csv(
    base / "documentos_vuf_sin_solicitud_maestro.csv",
    index=False,
    encoding="utf-8-sig"
)

# Agrupar documentos por solicitud.
grupos = {
    k: g for k, g in doc[doc["llave"].ne("")].groupby("llave", sort=False)
}

filas = []
con_documentos = 0
sin_documentos = 0

for k, s in maestro.items():
    documentos = grupos.get(k)

    if documentos is None or documentos.empty:
        documentos = [None]
        sin_documentos += 1
    else:
        documentos = [r for _, r in documentos.iterrows()]
        con_documentos += 1

    for d in documentos:
        d = {} if d is None else d
        tipo = str(d.get("tipo_documento", ""))
        numero = d.get("numero_documento", "")

        filas.append({
            "tipo_documento": tipo,
            "numero_documento": numero,
            "numero_resolucion_directoral": numero if tipo.strip().upper() == "RD" else "",
            "fecha_emision": d.get("fecha_emision", ""),
            "numero_informe": d.get("numero_informe", ""),
            "fecha_informe": d.get("fecha_informe", ""),
            "expediente": d.get("expediente_vinculo", "") or d.get("expediente", ""),
            "fecha_ingreso": s.get("fechas_registro", ""),
            "solicitud_numero": s.get("solicitud_id_extraido", "") or k,
            "administrado": s.get("administrados", ""),
            "ruc": s.get("ruc", ""),
            "instrumento_ambiental": instrumento_de(k),
            "actividad": s.get("actividades", ""),
            "codigo_actividad": s.get("codigos_dm", ""),
            "distrito": s.get("distritos", ""),
            "provincia": s.get("provincias", ""),
            "departamento": s.get("departamentos", ""),
            "decision_administrativa": decision_de(k),
            "archivo_origen": d.get("archivo_origen", ""),
            "hoja_origen": d.get("hoja_origen", ""),
            "fila_origen": d.get("fila_origen", ""),
        })

# Incorporar documentos cuyo VUF no existe en el maestro.
# Se conservan como documentos operativos, sin inventar datos de solicitud.
documentos_sin_maestro_incluidos = 0

for k in nuevas:
    documentos = grupos.get(k)
    if documentos is None or documentos.empty:
        continue

    for _, d in documentos.iterrows():
        tipo = str(d.get("tipo_documento", ""))

        filas.append({
            "tipo_documento": tipo,
            "numero_documento": d.get("numero_documento", ""),
            "numero_resolucion_directoral": (
                d.get("numero_documento", "") if tipo.strip().upper() == "RD" else ""
            ),
            "fecha_emision": d.get("fecha_emision", ""),
            "numero_informe": d.get("numero_informe", ""),
            "fecha_informe": d.get("fecha_informe", ""),
            "expediente": d.get("expediente_vinculo", "") or d.get("expediente", ""),
            "fecha_ingreso": "",
            "solicitud_numero": k,
            "administrado": "",
            "ruc": "",
            "instrumento_ambiental": instrumento_de(k),
            "actividad": "",
            "codigo_actividad": "",
            "distrito": "",
            "provincia": "",
            "departamento": "",
            "decision_administrativa": decision_de(k),
            "archivo_origen": d.get("archivo_origen", ""),
            "hoja_origen": d.get("hoja_origen", ""),
            "fila_origen": d.get("fila_origen", ""),
        })
        documentos_sin_maestro_incluidos += 1

resultado = pd.DataFrame(filas)
resultado.insert(0, "numero", range(1, len(resultado) + 1))

# ================================================================
# INTEGRACION REINFO AUTOMATICA - INICIO
# Fuente expl?cita, validada y trazable. No modifica SQLite.
# ================================================================
import json

ruta_reinfo = (
    base
    / "reinfo_masivo"
    / "integracion_reinfo_20261203_151258"
    / "01_matriz_dgaam_con_propuestas_reinfo.csv"
)

if not ruta_reinfo.exists():
    raise FileNotFoundError(
        f"No se encuentra la fuente de integraci?n REINFO: {ruta_reinfo}"
    )

reinfo = pd.read_csv(
    ruta_reinfo,
    dtype=str,
    encoding="utf-8-sig"
).fillna("")

campos_requeridos_reinfo = [
    "ruc_cruce_normalizado",
    "codigo_cruce_normalizado",
    "reinfo_clasificacion",
    "reinfo_coincidencia_exacta",
    "reinfo_conflictos",
    "actividad_reinfo_propuesta",
    "departamento_reinfo_propuesto",
    "provincia_reinfo_propuesta",
    "distrito_reinfo_propuesto",
    "declarante_reinfo_propuesto",
    "estado_reinfo",
    "fila_portal_reinfo",
    "reinfo_origen",
    "reinfo_fecha_generacion",
    "reinfo_hash_coincidencias",
]

faltantes_reinfo = [
    c for c in campos_requeridos_reinfo if c not in reinfo.columns
]
if faltantes_reinfo:
    raise RuntimeError(
        "La fuente REINFO no contiene los campos requeridos: "
        + ", ".join(faltantes_reinfo)
    )

def normalizar_ruc_reinfo(valor):
    return re.sub(r"\D", "", str(valor or ""))

def normalizar_codigo_reinfo(valor):
    x = str(valor or "").strip()
    if re.fullmatch(r"\d+\.0", x):
        x = x[:-2]
    return x

def conflicto_declarado_reinfo(valor):
    x = str(valor or "").strip().upper()
    if x in ("", "0", "0.0", "NO", "FALSE", "N"):
        return False
    try:
        return float(x.replace(",", ".")) > 0
    except ValueError:
        return True

# La matriz de origen se cruza con la fuente ?nicamente por RUC + c?digo.
reinfo["_ruc_key"] = reinfo["ruc_cruce_normalizado"].map(
    normalizar_ruc_reinfo
)
reinfo["_codigo_key"] = reinfo["codigo_cruce_normalizado"].map(
    normalizar_codigo_reinfo
)

exactos_reinfo = reinfo[
    reinfo["reinfo_clasificacion"].str.strip().eq("COINCIDENCIA_EXACTA")
    & reinfo["reinfo_coincidencia_exacta"].str.strip().str.upper().eq("SI")
].copy()

exactos_reinfo = exactos_reinfo[
    exactos_reinfo["_ruc_key"].ne("")
    & exactos_reinfo["_codigo_key"].ne("")
].copy()

campos_propuesta_reinfo = [
    "actividad_reinfo_propuesta",
    "departamento_reinfo_propuesto",
    "provincia_reinfo_propuesta",
    "distrito_reinfo_propuesto",
    "declarante_reinfo_propuesto",
    "estado_reinfo",
    "fila_portal_reinfo",
    "reinfo_origen",
    "reinfo_fecha_generacion",
    "reinfo_hash_coincidencias",
]

lookup_reinfo = {}
conflictos_reinfo = set()
filas_exactas_por_par = {}

for clave, grupo in exactos_reinfo.groupby(
    ["_ruc_key", "_codigo_key"], sort=False
):
    clave = (clave[0], clave[1])
    filas_exactas_por_par[clave] = len(grupo)

    propuestas_distintas = grupo[campos_propuesta_reinfo].drop_duplicates()
    tiene_conflicto_declarado = grupo["reinfo_conflictos"].map(
        conflicto_declarado_reinfo
    ).any()

    if len(propuestas_distintas) > 1 or tiene_conflicto_declarado:
        conflictos_reinfo.add(clave)
        continue

    lookup_reinfo[clave] = grupo.iloc[0].to_dict()

# Construir las claves desde los campos originales de la matriz.
claves_matriz_reinfo = [
    (
        normalizar_ruc_reinfo(ruc),
        normalizar_codigo_reinfo(codigo),
    )
    for ruc, codigo in zip(resultado["ruc"], resultado["codigo_actividad"])
]

estados_reinfo = []
filas_lookup_reinfo = []

for clave in claves_matriz_reinfo:
    if not clave[0] or not clave[1]:
        estados_reinfo.append("SIN_CLAVE_MATRIZ")
        filas_lookup_reinfo.append({})
    elif clave in conflictos_reinfo:
        estados_reinfo.append("CONFLICTO_FUENTE")
        filas_lookup_reinfo.append({})
    elif clave in lookup_reinfo:
        estados_reinfo.append("PROPUESTA_EXACTA")
        filas_lookup_reinfo.append(lookup_reinfo[clave])
    else:
        estados_reinfo.append("SIN_COINCIDENCIA")
        filas_lookup_reinfo.append({})

resultado["reinfo_estado_integracion"] = estados_reinfo

for campo in campos_propuesta_reinfo:
    resultado[campo] = [
        fila.get(campo, "") if estado == "PROPUESTA_EXACTA" else ""
        for fila, estado in zip(filas_lookup_reinfo, estados_reinfo)
    ]

resultado["reinfo_clasificacion"] = [
    "COINCIDENCIA_EXACTA" if estado == "PROPUESTA_EXACTA"
    else estado
    for estado in estados_reinfo
]

resultado["reinfo_coincidencia_exacta"] = [
    "SI" if estado == "PROPUESTA_EXACTA" else "NO"
    for estado in estados_reinfo
]

resultado["reinfo_conflictos"] = [
    "NO" if estado == "PROPUESTA_EXACTA"
    else "SI" if estado == "CONFLICTO_FUENTE"
    else ""
    for estado in estados_reinfo
]

resultado["reinfo_cantidad_filas_fuente"] = [
    str(filas_exactas_por_par.get(clave, ""))
    if estado == "PROPUESTA_EXACTA" else ""
    for clave, estado in zip(claves_matriz_reinfo, estados_reinfo)
]

resultado["reinfo_cantidad_registros_matriz_par"] = [
    "" for _ in estados_reinfo
]

# Auditor?as detalladas de la asignaci?n realizada.
# Se conserva la matriz original y se separan las excepciones.
# ================================================================
# INTEGRACION REINFO AUTOMATICA - FIN
# ================================================================


columnas = [
    "numero", "tipo_documento", "numero_documento",
    "numero_resolucion_directoral", "fecha_emision",
    "numero_informe", "fecha_informe", "expediente",
    "fecha_ingreso", "solicitud_numero", "administrado", "ruc",
    "instrumento_ambiental", "actividad", "codigo_actividad",
    "distrito", "provincia", "departamento", "decision_administrativa",
    "actividad_reinfo_propuesta",
    "departamento_reinfo_propuesto",
    "provincia_reinfo_propuesta",
    "distrito_reinfo_propuesto",
    "declarante_reinfo_propuesto",
    "estado_reinfo",
    "fila_portal_reinfo",
    "reinfo_clasificacion",
    "reinfo_coincidencia_exacta",
    "reinfo_conflictos",
    "reinfo_cantidad_filas_fuente",
    "reinfo_cantidad_registros_matriz_par",
    "reinfo_origen",
    "reinfo_fecha_generacion",
    "reinfo_hash_coincidencias",
    "reinfo_estado_integracion",
    "archivo_origen", "hoja_origen", "fila_origen"
]

resultado = resultado[columnas]

# Auditor?a de la integraci?n REINFO.
auditoria_reinfo = base / "reinfo_masivo" / "auditoria_integracion_matriz_final"
auditoria_reinfo.mkdir(parents=True, exist_ok=True)

asignados_reinfo = resultado[
    resultado["reinfo_estado_integracion"].eq("PROPUESTA_EXACTA")
].copy()

sin_clave_reinfo = resultado[
    resultado["reinfo_estado_integracion"].eq("SIN_CLAVE_MATRIZ")
].copy()

sin_coincidencia_reinfo = resultado[
    resultado["reinfo_estado_integracion"].eq("SIN_COINCIDENCIA")
].copy()

conflictos_matriz_reinfo = resultado[
    resultado["reinfo_estado_integracion"].eq("CONFLICTO_FUENTE")
].copy()

asignados_reinfo.to_csv(
    auditoria_reinfo / "01_registros_con_propuesta_exacta.csv",
    index=False, encoding="utf-8-sig"
)

sin_clave_reinfo.to_csv(
    auditoria_reinfo / "02_registros_sin_clave.csv",
    index=False, encoding="utf-8-sig"
)

sin_coincidencia_reinfo.to_csv(
    auditoria_reinfo / "03_registros_sin_coincidencia.csv",
    index=False, encoding="utf-8-sig"
)

conflictos_matriz_reinfo.to_csv(
    auditoria_reinfo / "04_registros_con_conflicto.csv",
    index=False, encoding="utf-8-sig"
)

resumen_reinfo = {
    "fuente": str(ruta_reinfo),
    "filas_matriz_final": int(len(resultado)),
    "filas_con_propuesta_exacta": int(len(asignados_reinfo)),
    "filas_sin_clave": int(len(sin_clave_reinfo)),
    "filas_sin_coincidencia": int(len(sin_coincidencia_reinfo)),
    "filas_con_conflicto": int(len(conflictos_matriz_reinfo)),
    "pares_exactos_fuente": int(len(lookup_reinfo)),
    "pares_con_conflicto_fuente": int(len(conflictos_reinfo)),
    "filas_exactas_fuente": int(len(exactos_reinfo)),
    "sqlite_modificada": False,
    "portal_consultado": False,
    "campos_originales_sobrescritos": False,
}

with (auditoria_reinfo / "resumen_integracion_reinfo.json").open(
    "w", encoding="utf-8"
) as f:
    json.dump(resumen_reinfo, f, ensure_ascii=False, indent=2)

print("\n===== INTEGRACION REINFO EN MATRIZ FINAL =====")
for clave, valor in resumen_reinfo.items():
    print(f"{clave}: {valor}")
print("Auditor?a:", auditoria_reinfo)

ruta = base / "matriz_final_solicitudes_documentos.csv"
resultado.to_csv(ruta, index=False, encoding="utf-8-sig")

# Archivos de auditoría: no se pierden los registros excluidos.
pd.DataFrame(recuperados).to_csv(
    base / "vuf_recuperados_integrados_auditoria.csv",
    index=False, encoding="utf-8-sig"
)

pd.DataFrame(excluidos).to_csv(
    base / "vuf_excluidos_revision_manual.csv",
    index=False, encoding="utf-8-sig"
)

sin_vuf = doc[doc["llave"].eq("")].copy()
sin_vuf.to_csv(
    base / "documentos_pendientes_vincular_vuf.csv",
    index=False, encoding="utf-8-sig"
)

print("\nMATRIZ INTEGRAL GENERADA")
print("Solicitudes originales:", len(sol))
print("VUF únicos recuperados:", rec_ok["llave"].nunique() if not rec_ok.empty else 0)
print("Vínculos documentales recuperados:", len(rec_ok))
print("Solicitudes nuevas:", len(nuevas))
print("Total de solicitudes:", len(maestro))
print("Solicitudes con documentos:", con_documentos)
print("Solicitudes sin documentos:", sin_documentos)
print("Filas finales:", len(resultado))
print("Documentos pendientes:", len(sin_vuf))
print("Registros excluidos para revisión:", len(excluidos))
print("Columnas:", len(columnas))
print("Archivo:", ruta)

