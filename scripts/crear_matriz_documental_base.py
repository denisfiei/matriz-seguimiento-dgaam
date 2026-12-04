from pathlib import Path
import pandas as pd
import re

base = Path("datos/procesados")

fuentes = [
    ("CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv", "CONSOLIDADO 2026"),
    ("CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv", "Hoja 1"),
    ("CONSOLIDADO_desde_22_04_de_2026_CARLA.csv", "CARLA"),
    ("CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv", "VICTORIA"),
]

campos = {
    "estado_evaluacion": ["ESTADO DE EVALUACION", "ESTADO ESISTEMA"],
    "item": ["ITEM", "Item"],
    "fecha_emision": ["Fecha"],
    "expediente": ["EXPEDIENTE", "EXPEDIENTE (mpd)"],
    "tipo_documento": ["AD/RD/IMPULSO", "TIPO DOCUEMNTO"],
    "tipo": ["Tipo", "TIPO"],
    "numero_documento": ["Número", "Nº DE DOCUMENTO"],
    "numero_informe": ["Nro Inf", "Nro inf", "N° INF."],
    "asunto": ["Asunto"],
    "vuf": ["VUF"],
    "notificacion": ["NOTIFICACIÓN", "FORMA DE NOTIFICACION"],
    "fecha_notificacion": ["FECHA DE NOTIFICACIÓN", "FECHA"],
    "estado_notificacion": ["ESTADO DE NOTIFICACIÓN"],
    "seguimiento": ["SEGUIMIENTO"],
    "observacion": ["observación", "observación_Q", "OBSERVACIONES GENERALES"],
    "levantamiento_observaciones": ["LEVANTAMIENTO DE OBS"],
    "administrado": ["NOMBRE"],
    "ruc": ["RUC"],
    "departamento": ["DEPARTAMENTO"],
    "accion": ["ACCION"],
    "evaluador": ["EVALUADOR"],
}

salida = []
contraste = []

for archivo, hoja in fuentes:
    df = pd.read_csv(base / archivo, dtype=str, encoding="utf-8-sig").fillna("")
    normalizados = pd.DataFrame(index=df.index)

    for destino, alternativas in campos.items():
        columna = next((c for c in alternativas if c in df.columns), None)
        normalizados[destino] = df[columna] if columna else ""

    for campo in ["archivo_origen", "hoja_origen", "fila_origen"]:
        normalizados[campo] = df[campo] if campo in df.columns else ""

    normalizados["hoja_auditada"] = hoja
    normalizados["estado_registro"] = "REGISTRO_ORIGINAL"

    if hoja == "CONSOLIDADO 2026":
        salida.append(normalizados)
    else:
        contraste.append(normalizados)

if not salida:
    raise RuntimeError("No se encontraron filas de CONSOLIDADO 2026.")

matriz = pd.concat(salida, ignore_index=True)

# ---------------------------------------------------------
# RECUPERAR FECHA DE INFORME DESDE EXCEL DEPURADO DE RD
# ---------------------------------------------------------

def normalizar_numero(valor):
    m = re.search(r"\d+", str(valor).strip())
    return str(int(m.group())) if m else ""

def clave_rd_fuente(valor):
    m = re.match(
        r"^\s*0*(\d+)\s*[-/]\s*((?:19|20)\d{2})",
        str(valor).strip()
    )
    if not m:
        return None
    return str(int(m.group(1))), m.group(2)

def normalizar_expediente(valor):
    return re.sub(r"[^A-Z0-9]", "", str(valor).upper().strip())

def tokens_expediente(valor):
    partes = re.split(r"[,;|\n\r]+", str(valor))
    return {
        normalizar_expediente(parte)
        for parte in partes
        if normalizar_expediente(parte)
    }

def obtener_anio_emision(valor):
    texto = str(valor).strip()
    if not texto:
        return ""

    try:
        numero = float(texto)
        if 20000 <= numero <= 80000:
            fecha = pd.Timestamp("1899-12-30") + pd.to_timedelta(
                numero, unit="D"
            )
            return str(fecha.year)
    except (ValueError, TypeError):
        pass

    fecha = pd.to_datetime(texto, errors="coerce", dayfirst=True)
    return str(fecha.year) if pd.notna(fecha) else ""

fuentes_rd = []

for nombre_archivo in [
    "RD_2025_DEPURADO_V2.xlsx",
    "RD_2026_DEPURADO_V2.xlsx"
]:
    ruta_fuente = Path("datos/originales") / nombre_archivo

    if not ruta_fuente.exists():
        raise FileNotFoundError(f"No existe la fuente: {ruta_fuente}")

    fuente = pd.read_excel(
        ruta_fuente,
        sheet_name="REGISTROS_DEPURADOS",
        dtype=str
    ).fillna("")

    requeridas = {
        "numero_resolucion_directoral",
        "numero_informe",
        "fecha_informe",
        "expedientes_referencia"
    }
    faltantes = requeridas - set(fuente.columns)

    if faltantes:
        raise RuntimeError(
            f"Faltan columnas en {nombre_archivo}: {sorted(faltantes)}"
        )

    fuente["_archivo_fuente"] = nombre_archivo
    fuente["_fila_excel_fuente"] = fuente.index + 2
    fuente["_rd_clave"] = fuente["numero_resolucion_directoral"].map(
        clave_rd_fuente
    )
    fuente["_informe_clave"] = fuente["numero_informe"].map(
        normalizar_numero
    )
    fuente["_exp_tokens"] = fuente["expedientes_referencia"].map(
        tokens_expediente
    )

    fuentes_rd.append(fuente)

fuente_rd = pd.concat(fuentes_rd, ignore_index=True)

por_rd_informe = {}
por_rd_expediente = {}

for _, fila_fuente in fuente_rd.iterrows():
    clave_rd = fila_fuente["_rd_clave"]

    if not clave_rd:
        continue

    informe = fila_fuente["_informe_clave"]

    if informe:
        clave = (clave_rd[0], clave_rd[1], informe)
        por_rd_informe.setdefault(clave, []).append(fila_fuente)

    for expediente in fila_fuente["_exp_tokens"]:
        clave = (clave_rd[0], clave_rd[1], expediente)
        por_rd_expediente.setdefault(clave, []).append(fila_fuente)

matriz["fecha_informe"] = ""
matriz["fuente_fecha_informe"] = ""
matriz["fila_fuente_fecha_informe"] = ""
matriz["estado_cruce_fecha_informe"] = "NO_APLICA_DOCUMENTO_NO_RD"

auditoria_fecha = []

for indice, fila in matriz.iterrows():
    tipo_documento = str(
        fila.get("tipo_documento", "")
    ).strip().upper()

    if tipo_documento != "RD":
        continue

    numero_rd = normalizar_numero(fila.get("numero_documento", ""))
    anio = obtener_anio_emision(fila.get("fecha_emision", ""))
    informe = normalizar_numero(fila.get("numero_informe", ""))
    expediente = normalizar_expediente(fila.get("expediente", ""))

    coincidencias = []

    if numero_rd and anio and informe:
        clave = (numero_rd, anio, informe)
        coincidencias = por_rd_informe.get(clave, [])

    fechas_unicas = sorted({
        str(f.get("fecha_informe", "")).strip()
        for f in coincidencias
        if str(f.get("fecha_informe", "")).strip()
    })

    metodo = ""
    estado = ""

    if len(fechas_unicas) == 1:
        fecha_elegida = fechas_unicas[0]
        estado = "COINCIDENCIA_RD_ANIO_INFORME"
        metodo = "RD + A?O + INFORME"
        elegidas = [
            f for f in coincidencias
            if str(f.get("fecha_informe", "")).strip() == fecha_elegida
        ]
    else:
        coincidencias = []

        if numero_rd and anio and expediente:
            clave = (numero_rd, anio, expediente)
            coincidencias = por_rd_expediente.get(clave, [])

        fechas_unicas = sorted({
            str(f.get("fecha_informe", "")).strip()
            for f in coincidencias
            if str(f.get("fecha_informe", "")).strip()
        })

        if len(fechas_unicas) == 1:
            fecha_elegida = fechas_unicas[0]
            estado = "COINCIDENCIA_RD_EXPEDIENTE"
            metodo = "RD + A?O + EXPEDIENTE"
            elegidas = [
                f for f in coincidencias
                if str(f.get("fecha_informe", "")).strip() == fecha_elegida
            ]
        else:
            fecha_elegida = ""
            elegidas = []

            if len(fechas_unicas) > 1:
                estado = "AMBIGUO_VARIAS_FECHAS"
            elif coincidencias:
                estado = "COINCIDENCIA_FUENTE_SIN_FECHA"
            else:
                estado = "SIN_COINCIDENCIA"

    archivos = sorted({
        str(f["_archivo_fuente"])
        for f in elegidas
    })
    filas_fuente = sorted({
        str(f["_fila_excel_fuente"])
        for f in elegidas
    })

    if fecha_elegida:
        matriz.at[indice, "fecha_informe"] = fecha_elegida
        matriz.at[indice, "fuente_fecha_informe"] = " | ".join(archivos)
        matriz.at[indice, "fila_fuente_fecha_informe"] = " | ".join(
            filas_fuente
        )

    matriz.at[indice, "estado_cruce_fecha_informe"] = estado

    auditoria_fecha.append({
        "id_registro": fila.get("id_registro", ""),
        "numero_documento": fila.get("numero_documento", ""),
        "numero_informe": fila.get("numero_informe", ""),
        "fecha_emision": fila.get("fecha_emision", ""),
        "expediente": fila.get("expediente", ""),
        "fecha_informe": fecha_elegida,
        "metodo_cruce": metodo,
        "estado_cruce": estado,
        "fuente": " | ".join(archivos),
        "filas_fuente": " | ".join(filas_fuente),
    })

ruta_auditoria_fecha = base / "auditoria_fecha_informe_matriz_base.csv"

pd.DataFrame(auditoria_fecha).to_csv(
    ruta_auditoria_fecha,
    index=False,
    encoding="utf-8-sig"
)

print("\nRECUPERACI?N DE FECHA DE INFORME")
if auditoria_fecha:
    print(
        pd.DataFrame(auditoria_fecha)["estado_cruce"]
        .value_counts()
        .to_string()
    )
print(
    "Fechas recuperadas:",
    sum(bool(x["fecha_informe"]) for x in auditoria_fecha)
)
print("Auditor?a:", ruta_auditoria_fecha)

# ---------------------------------------------------------

if contraste:
    matriz_contraste = pd.concat(contraste, ignore_index=True)
else:
    matriz_contraste = pd.DataFrame(columns=matriz.columns)

ruta_contraste = base / "matriz_documental_contraste_hojas_secundarias.csv"
matriz_contraste.to_csv(ruta_contraste, index=False, encoding="utf-8-sig")
matriz.insert(0, "id_registro", range(1, len(matriz) + 1))

ruta = base / "matriz_documental_base.csv"
matriz.to_csv(ruta, index=False, encoding="utf-8-sig")

print("MATRIZ DOCUMENTAL BASE")
print("Filas conservadas:", len(matriz))
print("\nFilas por hoja:")
print(matriz["hoja_auditada"].value_counts().to_string())
print("\nExpedientes informados:", matriz["expediente"].str.strip().replace("", pd.NA).nunique())
print("VUF informados:", matriz["vuf"].str.strip().replace("", pd.NA).nunique())
print("Archivo:", ruta)
print("Filas enviadas solo a contraste:", len(matriz_contraste))
print("Archivo de contraste:", ruta_contraste)
