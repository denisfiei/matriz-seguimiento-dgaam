from pathlib import Path
from datetime import datetime
import sqlite3
import csv
import json
import hashlib
import re
import unicodedata
from collections import defaultdict

BASE = Path.cwd()
DB = BASE / "database" / "matriz_dgaam.db"
AUD = BASE / "datos" / "procesados" / "reinfo_masivo" / "auditoria_20261203_142334"

ARCHIVOS = {
    "exactas": AUD / "03_coincidencias_exactas.csv",
    "pendientes": AUD / "04_pares_pendientes.csv",
    "adicionales": AUD / "05_resultados_adicionales.csv",
    "anomalias": AUD / "06_resultados_anomalos.csv",
}

SALIDA = BASE / "datos" / "procesados" / "reinfo_masivo" / (
    "matriz_enriquecimiento_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)

ALIASES = {
    "ruc": [
        "ruc_reinfo", "ruc_portal", "ruc", "ruc_matriz",
        "ruc_consultado", "numero_ruc"
    ],
    "codigo": [
        "id_unidad", "id_unidad_reinfo", "codigo_actividad_reinfo",
        "codigo_actividad", "codigo", "idunidad", "id_unidad_matriz"
    ],
    "actividad": [
        "nombre_derecho", "nombre_dm", "actividad_reinfo",
        "nombre_derecho_minero", "derecho_minero"
    ],
    "declarante": ["declarante", "nombre_declarante", "titular"],
    "departamento": ["departamento", "depto"],
    "provincia": ["provincia"],
    "distrito": ["distrito"],
    "estado": ["estado", "estado_reinfo", "situacion"],
    "fila_portal": ["numero_fila_portal", "fila_portal", "n_fila"],
    "fecha_consulta": ["fecha_consulta", "consultado_en", "fecha_ejecucion"],
}

CAMPOS_PROPUESTA = {
    "actividad_reinfo_propuesta": "actividad",
    "departamento_reinfo_propuesto": "departamento",
    "provincia_reinfo_propuesta": "provincia",
    "distrito_reinfo_propuesto": "distrito",
    "declarante_reinfo_propuesto": "declarante",
    "estado_reinfo": "estado",
    "fila_portal_reinfo": "fila_portal",
}

def normalizar_encabezado(valor):
    valor = unicodedata.normalize("NFKD", str(valor or ""))
    valor = "".join(c for c in valor if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", valor.lower())

def normalizar_ruc(valor):
    return re.sub(r"\D", "", str(valor or ""))

def normalizar_codigo(valor):
    valor = str(valor or "").strip()
    if valor.endswith(".0"):
        valor = valor[:-2]
    return valor.upper()

def clave(ruc, codigo):
    return (normalizar_ruc(ruc), normalizar_codigo(codigo))

def hash_archivo(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()

def leer_csv(path):
    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        muestra = f.read(8192)
        f.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel
        lector = csv.DictReader(f, dialect=dialecto)
        filas = list(lector)
        encabezados = lector.fieldnames or []
    return encabezados, filas

def detectar_columnas(encabezados, archivo):
    por_normalizado = {normalizar_encabezado(x): x for x in encabezados}
    detectadas = {}
    for campo, opciones in ALIASES.items():
        for opcion in opciones:
            n = normalizar_encabezado(opcion)
            if n in por_normalizado:
                detectadas[campo] = por_normalizado[n]
                break

    if "ruc" not in detectadas or "codigo" not in detectadas:
        print(f"\nERROR: no se identificaron las columnas de cruce en {archivo.name}")
        print("Encabezados encontrados:")
        for h in encabezados:
            print(" -", h)
        print("Se requieren columnas equivalentes a RUC e ID_UNIDAD/codigo_actividad.")
        raise RuntimeError("No se puede garantizar el cruce exacto. Proceso detenido.")
    return detectadas

def valor(fila, columnas, campo):
    col = columnas.get(campo)
    return str(fila.get(col, "") or "").strip() if col else ""

def escribir_csv(path, filas, campos):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)

def main():
    print("=" * 78)
    print("GENERADOR DE MATRIZ DE ENRIQUECIMIENTO REINFO")
    print("Modo SQLite: SOLO LECTURA")
    print("=" * 78)

    if not DB.exists():
        raise FileNotFoundError(f"No existe la base: {DB}")

    for nombre, path in ARCHIVOS.items():
        if not path.exists():
            raise FileNotFoundError(f"Falta archivo de auditoría ({nombre}): {path}")

    SALIDA.mkdir(parents=True, exist_ok=True)

    # 1. Leer SQLite exclusivamente en modo read-only.
    uri = DB.resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row

    tablas = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='registros'"
    ).fetchall()
    if not tablas:
        raise RuntimeError("No existe la tabla registros en la base indicada.")

    esquema = con.execute("PRAGMA table_info(registros)").fetchall()
    columnas_db = [x["name"] for x in esquema]
    print("\nColumnas reales de registros:")
    print(", ".join(columnas_db))

    obligatorias = {"id", "ruc", "codigo_actividad"}
    faltantes = obligatorias - set(columnas_db)
    if faltantes:
        raise RuntimeError(f"Faltan columnas necesarias en SQLite: {sorted(faltantes)}")

    registros = [
        dict(r) for r in con.execute("SELECT * FROM registros ORDER BY id").fetchall()
    ]
    con.close()
    print(f"Registros SQLite leídos: {len(registros)}")

    # 2. Leer las cuatro fuentes de auditoría.
    datos = {}
    columnas_fuente = {}
    for nombre, path in ARCHIVOS.items():
        headers, filas = leer_csv(path)
        datos[nombre] = filas
        if nombre in ("exactas", "adicionales"):
            columnas_fuente[nombre] = detectar_columnas(headers, path)
        print(f"{nombre}: {len(filas)} filas")
        if nombre in columnas_fuente:
            print("  Columnas de cruce:", columnas_fuente[nombre])

    # 3. Construir índice únicamente desde coincidencias exactas.
    indice = defaultdict(list)
    pares_exactos_fuente = set()
    filas_exactas_validas = 0
    filas_exactas_rechazadas = 0

    cols = columnas_fuente["exactas"]
    for fila in datos["exactas"]:
        k = clave(valor(fila, cols, "ruc"), valor(fila, cols, "codigo"))
        if not k[0] or not k[1]:
            filas_exactas_rechazadas += 1
            continue
        indice[k].append(fila)
        pares_exactos_fuente.add(k)
        filas_exactas_validas += 1

    # Detectar conflictos de valores para cada par. No elegir arbitrariamente.
    propuestas_por_par = {}
    conflictos_por_par = {}
    for k, filas in indice.items():
        propuesta = {}
        conflictos = []
        for campo in CAMPOS_PROPUESTA:
            campo_fuente = CAMPOS_PROPUESTA[campo]
            valores = sorted({
                valor(f, cols, campo_fuente)
                for f in filas
                if valor(f, cols, campo_fuente)
            })
            if len(valores) == 1:
                propuesta[campo] = valores[0]
            elif len(valores) > 1:
                propuesta[campo] = ""
                conflictos.append(campo)
            else:
                propuesta[campo] = ""
        propuestas_por_par[k] = propuesta
        if conflictos:
            conflictos_por_par[k] = conflictos

    # 4. Validar los adicionales: nunca se incorporan al índice de asignación.
    cols_ad = columnas_fuente["adicionales"]
    pares_adicionales = set()
    for fila in datos["adicionales"]:
        k = clave(valor(fila, cols_ad, "ruc"), valor(fila, cols_ad, "codigo"))
        if k[0] and k[1]:
            pares_adicionales.add(k)

    # 5. Crear matriz con columnas originales + columnas de propuesta.
    campos_extra = [
        "ruc_cruce_normalizado",
        "codigo_cruce_normalizado",
        "reinfo_clasificacion",
        "reinfo_coincidencia_exacta",
        "reinfo_conflictos",
        "reinfo_cantidad_filas_fuente",
        "reinfo_cantidad_registros_matriz_par",
        "reinfo_origen",
        "reinfo_fecha_generacion",
        "reinfo_hash_coincidencias",
    ] + list(CAMPOS_PROPUESTA.keys())

    hash_exactas = hash_archivo(ARCHIVOS["exactas"])
    fecha_generacion = datetime.now().astimezone().isoformat(timespec="seconds")

    conteo_por_par = defaultdict(int)
    for r in registros:
        k = clave(r.get("ruc"), r.get("codigo_actividad"))
        if k[0] and k[1]:
            conteo_por_par[k] += 1

    matriz = []
    asignados = 0
    sin_coincidencia = 0
    con_conflicto = 0
    registros_sin_clave = 0

    for registro in registros:
        k = clave(registro.get("ruc"), registro.get("codigo_actividad"))
        salida = dict(registro)
        salida.update({
            "ruc_cruce_normalizado": k[0],
            "codigo_cruce_normalizado": k[1],
            "reinfo_coincidencia_exacta": "NO",
            "reinfo_conflictos": "",
            "reinfo_cantidad_filas_fuente": 0,
            "reinfo_cantidad_registros_matriz_par": conteo_por_par.get(k, 0),
            "reinfo_origen": str(ARCHIVOS["exactas"].relative_to(BASE)),
            "reinfo_fecha_generacion": fecha_generacion,
            "reinfo_hash_coincidencias": hash_exactas,
        })

        if not k[0] or not k[1]:
            clasificacion = "SIN_CLAVE_MATRIZ"
            registros_sin_clave += 1
        elif k in indice:
            salida["reinfo_coincidencia_exacta"] = "SI"
            salida["reinfo_cantidad_filas_fuente"] = len(indice[k])
            conflictos = conflictos_por_par.get(k, [])
            salida["reinfo_conflictos"] = ";".join(conflictos)
            salida.update(propuestas_por_par[k])
            if conflictos:
                clasificacion = "COINCIDENCIA_CON_CONFLICTO"
                con_conflicto += 1
            else:
                clasificacion = "COINCIDENCIA_EXACTA"
            asignados += 1
        elif k in pares_adicionales:
            clasificacion = "ADICIONAL_NO_ASIGNADO"
            sin_coincidencia += 1
        else:
            clasificacion = "SIN_COINCIDENCIA"
            sin_coincidencia += 1

        salida["reinfo_clasificacion"] = clasificacion
        matriz.append(salida)

    # 6. Controles de integridad por par.
    pares_matriz = {
        clave(r.get("ruc"), r.get("codigo_actividad"))
        for r in registros
        if clave(r.get("ruc"), r.get("codigo_actividad"))[0]
        and clave(r.get("ruc"), r.get("codigo_actividad"))[1]
    }

    control = []
    for k in sorted(pares_matriz | pares_exactos_fuente | pares_adicionales):
        n_matriz = conteo_por_par.get(k, 0)
        n_exactas = len(indice.get(k, []))
        if k in indice:
            estado = "COINCIDENCIA_EXACTA"
        elif k in pares_adicionales:
            estado = "ADICIONAL_NO_ASIGNADO"
        elif k in pares_matriz:
            estado = "PENDIENTE_O_SIN_RESULTADO_EXACTO"
        else:
            estado = "FUENTE_SIN_PAREJA_EN_MATRIZ"

        control.append({
            "ruc": k[0],
            "codigo_actividad": k[1],
            "registros_matriz": n_matriz,
            "filas_coincidencia_exacta": n_exactas,
            "es_adicional": "SI" if k in pares_adicionales else "NO",
            "conflictos": ";".join(conflictos_por_par.get(k, [])),
            "clasificacion": estado,
        })

    # 7. Exportar archivos.
    campos_matriz = list(registros[0].keys()) + [
        c for c in campos_extra if c not in registros[0]
    ] if registros else campos_extra

    escribir_csv(SALIDA / "01_matriz_enriquecimiento_propuesta.csv", matriz, campos_matriz)
    escribir_csv(
        SALIDA / "02_control_integridad_por_par.csv",
        control,
        ["ruc", "codigo_actividad", "registros_matriz",
         "filas_coincidencia_exacta", "es_adicional", "conflictos", "clasificacion"]
    )

    # Fuentes de auditoría separadas, sin asignarlas a registros.
    for nombre, archivo_salida in [
        ("pendientes", "03_pares_pendientes_sin_asignar.csv"),
        ("adicionales", "04_resultados_adicionales_sin_asignar.csv"),
        ("anomalias", "05_resultados_anomalos_excluidos.csv"),
    ]:
        filas = datos[nombre]
        headers = list(filas[0].keys()) if filas else []
        escribir_csv(SALIDA / archivo_salida, filas, headers)

    resumen = {
        "fecha_generacion": fecha_generacion,
        "base_sqlite": str(DB),
        "sqlite_modo": "read-only",
        "sqlite_modificada": False,
        "tabla": "registros",
        "registros_sqlite": len(registros),
        "pares_matriz": len(pares_matriz),
        "filas_coincidencias_exactas_fuente": filas_exactas_validas,
        "filas_exactas_sin_clave": filas_exactas_rechazadas,
        "pares_exactos_fuente": len(pares_exactos_fuente),
        "pares_adicionales": len(pares_adicionales),
        "registros_matriz_con_coincidencia_exacta": asignados,
        "registros_matriz_sin_coincidencia_o_adicionales": sin_coincidencia,
        "registros_matriz_con_conflicto": con_conflicto,
        "registros_matriz_sin_clave": registros_sin_clave,
        "pares_con_conflictos": len(conflictos_por_par),
        "filas_pendientes_fuente": len(datos["pendientes"]),
        "filas_adicionales_fuente": len(datos["adicionales"]),
        "filas_anomalas_excluidas": len(datos["anomalias"]),
        "sha256_coincidencias_exactas": hash_exactas,
        "regla_cruce": "RUC + codigo_actividad exactos",
        "regla_adicionales": "No se asignan a registros de Matriz",
        "regla_conflictos": "Valores contradictorios quedan vacíos y marcados",
        "actualizacion_sqlite": False,
    }

    with (SALIDA / "resumen.json").open("w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 78)
    print("PROCESO TERMINADO")
    print("=" * 78)
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    print("\nArchivos generados en:")
    print(SALIDA)

if __name__ == "__main__":
    main()
