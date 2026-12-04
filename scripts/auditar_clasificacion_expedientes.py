import re
import sqlite3
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime
import pandas as pd

BASE = Path(r"C:\proyectos\Matriz seguimiento")
DB = BASE / "database" / "matriz_dgaam.db"
FUENTES = [
    BASE / "datos" / "originales" / "RD_2025_DEPURADO_V2.xlsx",
    BASE / "datos" / "originales" / "RD_2026_DEPURADO_V2.xlsx",
]
SALIDA = BASE / "auditorias"
SALIDA.mkdir(parents=True, exist_ok=True)

def extraer_vufs(valor):
    texto = str(valor or "").strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]
    resultado = set()
    for n in re.findall(r"(?<!\d)\d+(?!\d)", texto):
        n = n.lstrip("0") or "0"
        if n != "0" and len(n) <= 8:
            resultado.add(n.zfill(8))
    return sorted(resultado)

def extraer_expedientes(valor):
    texto = str(valor or "").upper()
    texto = texto.replace("–", "-").replace("—", "-")

    referencias_i = set()
    for m in re.finditer(
        r"\bI\s*[-/]?\s*0*(\d+)\s*(?:[-/]\s*((?:19|20)\d{2}))?\b",
        texto
    ):
        numero = str(int(m.group(1)))
        anio = m.group(2) or ""
        referencias_i.add((numero, anio))

    codigos_numericos = set()
    for n in re.findall(r"(?<!\d)\d{5,10}(?!\d)", texto):
        if not (1900 <= int(n) <= 2099):
            codigos_numericos.add(str(int(n)))

    return referencias_i, codigos_numericos

def normalizar_vuf_db(valor):
    s = str(valor or "").strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s.zfill(8) if s.isdigit() else s

def clasificar(exp_fuente, exp_db):
    refs_f, nums_f = extraer_expedientes(exp_fuente)
    refs_d, nums_d = extraer_expedientes(exp_db)

    coincidencias = []
    for nf, af in refs_f:
        for nd, ad in refs_d:
            if nf == nd:
                if af and ad and af == ad:
                    coincidencias.append(
                        ("EXPEDIENTE_EXACTO", f"I-{nf}-{af}")
                    )
                elif af and ad and af != ad:
                    coincidencias.append(
                        ("MISMO_NUMERO_ANIO_DIFERENTE",
                         f"I-{nf}: {af} frente a {ad}")
                    )
                else:
                    coincidencias.append(
                        ("MISMO_NUMERO_ANIO_INCOMPLETO",
                         f"I-{nf}: {af or 'sin año'} frente a {ad or 'sin año'}")
                    )

    if coincidencias:
        prioridad = {
            "EXPEDIENTE_EXACTO": 1,
            "MISMO_NUMERO_ANIO_INCOMPLETO": 2,
            "MISMO_NUMERO_ANIO_DIFERENTE": 3,
        }
        coincidencias.sort(key=lambda x: prioridad[x[0]])
        tipo = coincidencias[0][0]
        detalle = "; ".join(sorted(set(x[1] for x in coincidencias)))
        return tipo, detalle

    comunes = nums_f.intersection(nums_d)
    if comunes:
        return "COINCIDENCIA_CODIGO_NUMERICO", ", ".join(sorted(comunes))

    return None, ""

print("===== VALIDACIÓN DETALLADA DE EXPEDIENTES =====")

# Leer Excel fuente
fuentes = []
for archivo in FUENTES:
    if not archivo.exists():
        raise FileNotFoundError(archivo)

    df = pd.read_excel(
        archivo, sheet_name="REGISTROS_DEPURADOS", dtype=str
    ).fillna("")

    for indice, fila in df.iterrows():
        vufs = extraer_vufs(fila.get("vuf_o_solicitudes", ""))
        for vuf in vufs:
            fuentes.append({
                "VUF": vuf,
                "ARCHIVO_FUENTE": archivo.name,
                "FILA_EXCEL": indice + 2,
                "NOMBRE_ARCHIVO": fila.get("nombre_archivo", ""),
                "DECISION_FUENTE": fila.get("sentido_resolucion", ""),
                "RD_FUENTE": fila.get("numero_resolucion_directoral", ""),
                "FECHA_RD_FUENTE": fila.get("fecha_resolucion_directoral", ""),
                "INFORME_FUENTE": fila.get("numero_informe", ""),
                "FECHA_INFORME_FUENTE": fila.get("fecha_informe", ""),
                "EXPEDIENTE_FUENTE": fila.get("expedientes_referencia", ""),
            })

# Un VUF se cuenta una sola vez por fila Excel
unicos = {}
for r in fuentes:
    unicos[(r["ARCHIVO_FUENTE"], r["FILA_EXCEL"], r["VUF"])] = r
fuentes = list(unicos.values())

conteo = Counter(r["VUF"] for r in fuentes)
vuf_repetidos = {v for v, n in conteo.items() if n > 1}

# Leer SQLite solo lectura
uri = DB.resolve().as_uri() + "?mode=ro"
con = sqlite3.connect(uri, uri=True)
db_rows = con.execute("""
    SELECT id, solicitud_numero, numero_resolucion_directoral,
           numero_informe, expediente
    FROM registros
    WHERE UPPER(TRIM(tipo_documento)) = 'RD'
""").fetchall()
con.close()

registros = []
por_vuf = defaultdict(list)

for r in db_rows:
    item = {
        "ID_SQLITE": r[0],
        "VUF_SQLITE": normalizar_vuf_db(r[1]),
        "RD_SQLITE": r[2] or "",
        "INFORME_SQLITE": r[3] or "",
        "EXPEDIENTE_SQLITE": r[4] or "",
    }
    registros.append(item)
    por_vuf[item["VUF_SQLITE"]].append(item)

detalle = []
sin_coincidencia = []

for fuente in fuentes:
    vuf = fuente["VUF"]
    filas_vuf = por_vuf.get(vuf, [])

    # Casos ya procesados: VUF único y una sola fila RD
    if vuf not in vuf_repetidos and len(filas_vuf) == 1:
        continue

    candidatos = []
    for db in registros:
        tipo, evidencia = clasificar(
            fuente["EXPEDIENTE_FUENTE"],
            db["EXPEDIENTE_SQLITE"]
        )
        if tipo:
            candidatos.append((db, tipo, evidencia))

    motivo = (
        "VUF_REPETIDO_EN_FUENTES" if vuf in vuf_repetidos
        else "VARIAS_FILAS_RD_SQLITE" if len(filas_vuf) > 1
        else "SIN_FILA_RD_SQLITE"
    )

    if not candidatos:
        sin_coincidencia.append({
            **fuente,
            "MOTIVO_PENDIENTE": motivo,
            "EXPEDIENTES_EXTRAIDOS": str(
                sorted(extraer_expedientes(
                    fuente["EXPEDIENTE_FUENTE"]
                )[0])
            ),
            "CODIGOS_NUMERICOS_EXTRAIDOS": str(
                sorted(extraer_expedientes(
                    fuente["EXPEDIENTE_FUENTE"]
                )[1])
            ),
        })
        continue

    for db, tipo, evidencia in candidatos:
        detalle.append({
            **fuente,
            "MOTIVO_PENDIENTE": motivo,
            "TIPO_COINCIDENCIA": tipo,
            "EVIDENCIA_COINCIDENCIA": evidencia,
            "ID_SQLITE": db["ID_SQLITE"],
            "VUF_SQLITE": db["VUF_SQLITE"],
            "RD_SQLITE": db["RD_SQLITE"],
            "INFORME_SQLITE": db["INFORME_SQLITE"],
            "EXPEDIENTE_SQLITE": db["EXPEDIENTE_SQLITE"],
            "VUF_COINCIDE": "SI" if vuf == db["VUF_SQLITE"] else "NO",
        })

# Detectar registros SQLite propuestos para más de una fila fuente
usos = defaultdict(set)
for r in detalle:
    usos[r["ID_SQLITE"]].add(
        (r["ARCHIVO_FUENTE"], r["FILA_EXCEL"], r["VUF"])
    )

for r in detalle:
    r["FUENTES_QUE_PROPONEN_ESTE_ID"] = len(usos[r["ID_SQLITE"]])
    r["ID_SQLITE_COMPARTIDO"] = (
        "SI" if len(usos[r["ID_SQLITE"]]) > 1 else "NO"
    )

# Resumen
conteo_tipos = Counter(r["TIPO_COINCIDENCIA"] for r in detalle)
resumen = [
    {"INDICADOR": "VUF distintos en fuentes", "CANTIDAD": len(conteo)},
    {"INDICADOR": "Filas fuente con VUF", "CANTIDAD": len(fuentes)},
    {"INDICADOR": "VUF repetidos en fuentes", "CANTIDAD": len(vuf_repetidos)},
    {"INDICADOR": "Filas pendientes examinadas", "CANTIDAD": sum(
        1 for r in fuentes
        if r["VUF"] in vuf_repetidos or len(por_vuf.get(r["VUF"], [])) != 1
    )},
    {"INDICADOR": "Candidatos totales", "CANTIDAD": len(detalle)},
    {"INDICADOR": "Pendientes sin coincidencia", "CANTIDAD": len(sin_coincidencia)},
    {"INDICADOR": "IDs SQLite compartidos por varias fuentes", "CANTIDAD": sum(
        1 for k, v in usos.items() if len(v) > 1
    )},
]
for tipo, cantidad in sorted(conteo_tipos.items()):
    resumen.append({"INDICADOR": tipo, "CANTIDAD": cantidad})

# Clasificar candidatos por seguridad de la evidencia
for r in detalle:
    if r["TIPO_COINCIDENCIA"] == "EXPEDIENTE_EXACTO" and r["ID_SQLITE_COMPARTIDO"] == "NO":
        r["REVISION"] = "CANDIDATO FUERTE - VALIDAR RD"
    elif r["TIPO_COINCIDENCIA"] == "MISMO_NUMERO_ANIO_INCOMPLETO" and r["ID_SQLITE_COMPARTIDO"] == "NO":
        r["REVISION"] = "REVISAR AÑO INCOMPLETO"
    elif r["TIPO_COINCIDENCIA"] == "MISMO_NUMERO_ANIO_DIFERENTE":
        r["REVISION"] = "REVISIÓN MANUAL - AÑOS DIFERENTES"
    elif r["TIPO_COINCIDENCIA"] == "COINCIDENCIA_CODIGO_NUMERICO":
        r["REVISION"] = "REVISIÓN MANUAL - CÓDIGO NUMÉRICO"
    else:
        r["REVISION"] = "REVISIÓN MANUAL - POSIBLE AMBIGÜEDAD"

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
salida = SALIDA / f"auditoria_clasificacion_expedientes_{timestamp}.xlsx"
txt = SALIDA / f"resumen_clasificacion_expedientes_{timestamp}.txt"

with pd.ExcelWriter(salida, engine="openpyxl") as writer:
    pd.DataFrame(resumen).to_excel(writer, sheet_name="RESUMEN", index=False)
    pd.DataFrame(detalle).to_excel(writer, sheet_name="CANDIDATOS", index=False)
    pd.DataFrame(sin_coincidencia).to_excel(writer, sheet_name="SIN_COINCIDENCIA", index=False)

    for ws in writer.book.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            largo = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(largo + 2, 12), 45)

with open(txt, "w", encoding="utf-8") as f:
    f.write("AUDITORÍA DE CLASIFICACIÓN DE EXPEDIENTES\n")
    f.write(f"Fecha: {datetime.now().isoformat(timespec='seconds')}\n\n")
    for r in resumen:
        f.write(f"{r['INDICADOR']}: {r['CANTIDAD']}\n")
    f.write("\nProceso de solo lectura. No se modificó SQLite.\n")

print("\n===== RESULTADO =====")
for r in resumen:
    print(f"{r['INDICADOR']}: {r['CANTIDAD']}")

print("\nExcel:", salida)
print("Resumen:", txt)
print("\nSQLITE: SIN MODIFICACIONES")
