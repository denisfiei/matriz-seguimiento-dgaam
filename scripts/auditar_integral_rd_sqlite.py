from pathlib import Path
from datetime import datetime, date
from collections import defaultdict, Counter
import sqlite3
import re
import unicodedata

from openpyxl import load_workbook, Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

RAIZ = Path.cwd()
DB = RAIZ / "database" / "matriz_dgaam.db"
EXCEL_2025 = RAIZ / "datos" / "originales" / "RD_2025_DEPURADO_V2.xlsx"
EXCEL_2026 = RAIZ / "datos" / "originales" / "RD_2026_DEPURADO_V2.xlsx"
SALIDA = RAIZ / "datos" / "procesados"
SALIDA.mkdir(parents=True, exist_ok=True)

MARCA = datetime.now().strftime("%Y%m%d_%H%M%S")
ARCHIVO_SALIDA = SALIDA / f"auditoria_integral_rd_sqlite_{MARCA}.xlsx"
ARCHIVO_SCRIPT = RAIZ / "scripts" / "auditar_integral_rd_sqlite.py"

def texto(valor):
    if valor is None:
        return ""
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%Y-%m-%d")
    return str(valor).strip()

def sin_acentos(valor):
    return "".join(
        c for c in unicodedata.normalize("NFD", str(valor))
        if unicodedata.category(c) != "Mn"
    )

def vufs_de(valor):
    codigos = set(re.findall(r"(?<!\d)\d{8}(?!\d)", texto(valor)))
    # Excluir valores auxiliares que no son VUF v?lidos.
    return sorted(codigo for codigo in codigos if int(codigo) > 1)

def normalizar_numero(valor):
    return re.sub(r"\s+", "", texto(valor)).upper()

def normalizar_decision(valor):
    v = sin_acentos(texto(valor)).upper()
    if v == "APROBADO":
        return "APROBADO"
    if v == "IMPROCEDENTE":
        return "DESAPROBADO"
    if v == "DESISTIMIENTO":
        return "DESISTIMIENTO"
    if v == "ABANDONO":
        return "ABANDONADO"
    return ""

MESES = {
    "enero": "01", "febrero": "02", "marzo": "03",
    "abril": "04", "mayo": "05", "junio": "06",
    "julio": "07", "agosto": "08", "septiembre": "09",
    "setiembre": "09", "octubre": "10", "noviembre": "11",
    "diciembre": "12",
}

def normalizar_fecha(valor):
    if valor is None or texto(valor) == "":
        return ""
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%Y-%m-%d")

    original = sin_acentos(texto(valor)).lower()
    original = original.replace(",", " ").replace(".", " ")
    original = re.sub(r"\s+", " ", original).strip()

    # Fecha ISO o fecha numérica reconocible.
    try:
        return datetime.fromisoformat(original).strftime("%Y-%m-%d")
    except Exception:
        pass

    m = re.search(
        r"(\d{1,2})\s+de\s+([a-z]+)\s+de\s+(\d{4})",
        original
    )
    if m and m.group(2) in MESES:
        return f"{m.group(3)}-{MESES[m.group(2)]}-{int(m.group(1)):02d}"

    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", original)
    if m:
        a, b, c = map(int, m.groups())
        if a <= 12 and b > 12:
            a, b = b, a
        if a <= 31 and b <= 12:
            return f"{c:04d}-{b:02d}-{a:02d}"

    return ""

def cargar_excel(ruta, anio):
    wb = load_workbook(ruta, read_only=True, data_only=True)
    ws = wb["REGISTROS_DEPURADOS"]
    encabezados = [texto(c) for c in next(
        ws.iter_rows(min_row=1, max_row=1, values_only=True)
    )]
    registros = []

    for numero_fila, valores in enumerate(
        ws.iter_rows(min_row=2, values_only=True), start=2
    ):
        fila = dict(zip(encabezados, valores))
        vufs = vufs_de(fila.get("vuf_o_solicitudes"))

        base = {
            "anio_fuente": anio,
            "fila_excel": numero_fila,
            "archivo": texto(fila.get("nombre_archivo")),
            "sentido": texto(fila.get("sentido_resolucion")),
            "numero_informe": texto(fila.get("numero_informe")),
            "fecha_informe_original": texto(fila.get("fecha_informe")),
            "numero_rd": texto(fila.get("numero_resolucion_directoral")),
            "fecha_rd_original": texto(fila.get("fecha_resolucion_directoral")),
            "expediente_fuente": texto(fila.get("expedientes_referencia")),
            "vuf_original": texto(fila.get("vuf_o_solicitudes")),
        }

        if not vufs:
            sin_vuf.append(base)
        else:
            for vuf in vufs:
                registro = dict(base)
                registro["vuf"] = vuf
                registros.append(registro)

    wb.close()
    return registros

def valor_actual(registro, campo):
    return texto(registro.get(campo))

# ------------------ CARGA DE FUENTES ------------------

sin_vuf = []
fuentes = []
fuentes += cargar_excel(EXCEL_2025, 2025)
fuentes += cargar_excel(EXCEL_2026, 2026)

fuente_por_vuf = defaultdict(list)
for fila in fuentes:
    fuente_por_vuf[fila["vuf"]].append(fila)

# ------------------ CARGA SQLITE SOLO LECTURA ------------------

con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
cur = con.cursor()

columnas = [r["name"] for r in cur.execute("PRAGMA table_info(registros)")]

registros_db = cur.execute("SELECT * FROM registros").fetchall()
db_por_vuf = defaultdict(list)
sin_vuf_db = []

for fila in registros_db:
    registro = dict(fila)
    codigos = vufs_de(registro.get("solicitud_numero"))
    if len(codigos) == 1:
        db_por_vuf[codigos[0]].append(registro)
    else:
        sin_vuf_db.append(registro)

# ------------------ COMPARACION POR CAMPO ------------------

campos = [
    ("numero_informe", "numero_informe", "numero"),
    ("fecha_informe", "fecha_informe_original", "fecha"),
    ("numero_resolucion_directoral", "numero_rd", "numero"),
    ("fecha_emision", "fecha_rd_original", "fecha"),
    ("decision_administrativa", "sentido", "decision"),
    ("expediente", "expediente_fuente", "texto"),
]

def normalizar(valor, tipo):
    if tipo == "fecha":
        return normalizar_fecha(valor)
    if tipo == "numero":
        return normalizar_numero(valor)
    if tipo == "decision":
        return normalizar_decision(valor)
    return texto(valor).upper()

detalle = []
resumen_campos = Counter()
vufs_excel = set(fuente_por_vuf)
vufs_db = set(db_por_vuf)

for vuf in sorted(vufs_excel):
    filas_fuente = fuente_por_vuf[vuf]
    filas_db = db_por_vuf.get(vuf, [])

    for campo_db, campo_excel, tipo in campos:
        valores_fuente = {}
        for f in filas_fuente:
            original = texto(f.get(campo_excel))
            if tipo == "decision":
                normalizado = normalizar_decision(original)
                if not normalizado:
                    continue
            elif tipo == "fecha":
                normalizado = normalizar_fecha(original)
                if original and not normalizado:
                    continue
            else:
                normalizado = normalizar(original, tipo)

            if normalizado:
                valores_fuente.setdefault(normalizado, []).append(f)

        valores = list(valores_fuente.keys())

        if not filas_db:
            estado = "NO_LOCALIZADO_EN_SQLITE"
        elif len(valores) == 0:
            estado = "FUENTE_SIN_VALOR_UTIL"
        elif len(valores) > 1:
            estado = "VARIOS_VALORES_EN_EXCEL"
        elif len(filas_db) > 1:
            estado = "VARIAS_FILAS_SQLITE"
        else:
            actual = valor_actual(filas_db[0], campo_db)
            fuente = valores[0]
            actual_norm = normalizar(actual, tipo)

            if not actual:
                estado = "ACTUALIZABLE"
            elif actual_norm == fuente:
                estado = "COINCIDE"
            else:
                estado = "DIFERENCIA_REQUIERE_REVISION"

        resumen_campos[(campo_db, estado)] += 1

        if not filas_db:
            filas_db_detalle = [None]
        else:
            filas_db_detalle = filas_db

        for registro_db in filas_db_detalle:
            if valores:
                valor_fuente = " | ".join(valores)
                referencias = " ; ".join(sorted({
                    f'{f["anio_fuente"]}: fila {f["fila_excel"]} ({f["archivo"]})'
                    for v in valores
                    for f in valores_fuente[v]
                }))
            else:
                valor_fuente = ""
                referencias = ""

            detalle.append({
                "VUF": vuf,
                "ID_SQLITE": registro_db.get("id") if registro_db else "",
                "EXPEDIENTE_SQLITE": registro_db.get("expediente") if registro_db else "",
                "CAMPO": campo_db,
                "VALOR_SQLITE": valor_actual(registro_db, campo_db) if registro_db else "",
                "VALOR_EXCEL": valor_fuente,
                "ESTADO": estado,
                "FILAS_SQLITE_PARA_VUF": len(filas_db),
                "VALORES_DISTINTOS_EXCEL": len(valores),
                "REFERENCIA_EXCEL": referencias,
            })

# ------------------ IDENTIDAD DEL DOCUMENTO ------------------

identidad = []
for vuf in sorted(vufs_excel):
    fs = fuente_por_vuf[vuf]
    ds = db_por_vuf.get(vuf, [])
    rds = sorted({
        normalizar_numero(f["numero_rd"])
        for f in fs if f["numero_rd"]
    })
    rd_originales = sorted({
        f["numero_rd"] for f in fs if f["numero_rd"]
    })

    for d in ds or [None]:
        tipo_actual = valor_actual(d, "tipo_documento") if d else ""
        numero_actual = valor_actual(d, "numero_documento") if d else ""
        rd_actual = valor_actual(d, "numero_resolucion_directoral") if d else ""

        if not d:
            estado = "NO_LOCALIZADO_EN_SQLITE"
        elif len(ds) > 1:
            estado = "VARIAS_FILAS_SQLITE_REVISAR_IDENTIDAD"
        elif len(rds) > 1:
            estado = "VARIAS_RD_REVISAR_IDENTIDAD"
        elif tipo_actual.upper() == "AD":
            estado = "CONSERVAR_AD_RD_VINCULADA"
        elif tipo_actual.upper() == "RD":
            if rds and normalizar_numero(numero_actual) == rds[0]:
                estado = "IDENTIDAD_RD_COINCIDE"
            else:
                estado = "TIPO_RD_NUMERO_DOCUMENTO_DIFIERE"
        else:
            estado = "REVISAR_IDENTIDAD_DOCUMENTAL"

        identidad.append({
            "VUF": vuf,
            "ID_SQLITE": d.get("id") if d else "",
            "TIPO_DOCUMENTO_SQLITE": tipo_actual,
            "NUMERO_DOCUMENTO_SQLITE": numero_actual,
            "NUMERO_RD_SQLITE": rd_actual,
            "NUMERO_RD_EXCEL": " | ".join(rd_originales),
            "ESTADO": estado,
            "FILAS_SQLITE_PARA_VUF": len(ds),
            "ARCHIVOS_EXCEL": " | ".join(sorted({f["archivo"] for f in fs if f["archivo"]})),
        })

# ------------------ CASOS MULTIPLES ------------------

multiples_rd = []
for vuf, fs in fuente_por_vuf.items():
    grupos = defaultdict(list)
    for f in fs:
        if f["numero_rd"]:
            grupos[f["numero_rd"]].append(f)
    if len(grupos) > 1:
        for rd, filas in grupos.items():
            for f in filas:
                multiples_rd.append({
                    "VUF": vuf,
                    "NUMERO_RD": rd,
                    "ARCHIVO": f["archivo"],
                    "ANIO": f["anio_fuente"],
                    "FILA_EXCEL": f["fila_excel"],
                    "NUMERO_INFORME": f["numero_informe"],
                    "FECHA_RD": f["fecha_rd_original"],
                    "SENTIDO": f["sentido"],
                    "EXPEDIENTE_REFERENCIA": f["expediente_fuente"],
                })

multiples_sqlite = []
for vuf, ds in db_por_vuf.items():
    if len(ds) > 1:
        for d in ds:
            multiples_sqlite.append({
                "VUF": vuf,
                "ID": d["id"],
                "TIPO_DOCUMENTO": d.get("tipo_documento"),
                "NUMERO_DOCUMENTO": d.get("numero_documento"),
                "NUMERO_RD": d.get("numero_resolucion_directoral"),
                "NUMERO_INFORME": d.get("numero_informe"),
                "EXPEDIENTE": d.get("expediente"),
                "DECISION": d.get("decision_administrativa"),
            })

no_localizados = []
for vuf in sorted(vufs_excel - vufs_db):
    for f in fuente_por_vuf[vuf]:
        no_localizados.append({
            "VUF": vuf,
            "ANIO": f["anio_fuente"],
            "FILA_EXCEL": f["fila_excel"],
            "ARCHIVO": f["archivo"],
            "NUMERO_RD": f["numero_rd"],
            "NUMERO_INFORME": f["numero_informe"],
            "SENTIDO": f["sentido"],
            "EXPEDIENTE_REFERENCIA": f["expediente_fuente"],
        })

sin_vuf_excel = [{
    "ANIO": f["anio_fuente"],
    "FILA_EXCEL": f["fila_excel"],
    "ARCHIVO": f["archivo"],
    "VUF_O_SOLICITUDES_ORIGINAL": f["vuf_original"],
    "NUMERO_RD": f["numero_rd"],
    "NUMERO_INFORME": f["numero_informe"],
    "SENTIDO": f["sentido"],
    "EXPEDIENTE_REFERENCIA": f["expediente_fuente"],
} for f in sin_vuf]

fechas_no_interpretables = []
for f in fuentes:
    for campo, valor in (
        ("fecha_informe", f["fecha_informe_original"]),
        ("fecha_resolucion_directoral", f["fecha_rd_original"]),
    ):
        if valor and not normalizar_fecha(valor):
            fechas_no_interpretables.append({
                "VUF": f["vuf"],
                "ANIO": f["anio_fuente"],
                "FILA_EXCEL": f["fila_excel"],
                "ARCHIVO": f["archivo"],
                "CAMPO": campo,
                "VALOR_ORIGINAL": valor,
            })

# ------------------ RESUMEN ------------------

total_db = len(registros_db)
resumen = [
    ["Indicador", "Cantidad"],
    ["Registros SQLite", total_db],
    ["Solicitudes distintas SQLite", len(vufs_db)],
    ["VUF distintos en Excel RD 2025/2026", len(vufs_excel)],
    ["VUF coincidentes entre Excel y SQLite", len(vufs_excel & vufs_db)],
    ["VUF Excel no localizados en SQLite", len(vufs_excel - vufs_db)],
    ["VUF SQLite no incluidos en estos Excel", len(vufs_db - vufs_excel)],
    ["Filas Excel sin VUF exacto de 8 dígitos", len(sin_vuf_excel)],
    ["VUF con varias resoluciones RD en Excel", len({r["VUF"] for r in multiples_rd})],
    ["VUF con varias filas SQLite", len({r["VUF"] for r in multiples_sqlite})],
    ["Fechas no interpretables", len(fechas_no_interpretables)],
    ["Filas SQLite sin VUF único identificable", len(sin_vuf_db)],
]

for campo in [
    "tipo_documento", "numero_documento", "numero_resolucion_directoral",
    "numero_informe", "fecha_informe", "fecha_emision", "expediente",
    "decision_administrativa", "actividad",
]:
    if campo in columnas:
        vacios = sum(
            1 for r in registros_db
            if not texto(r[campo])
        )
        resumen.append([f"SQLite: {campo} vacío", vacios])

resumen.append(["", ""])
resumen.append(["Campo comparado", "Estado", "Cantidad"])
for (campo, estado), cantidad in sorted(resumen_campos.items()):
    resumen.append([campo, estado, cantidad])

# ------------------ GENERAR EXCEL ------------------

wb = Workbook()
ws = wb.active
ws.title = "RESUMEN"

for fila in resumen:
    ws.append(fila)

def agregar_hoja(nombre, filas):
    hoja = wb.create_sheet(nombre)
    if not filas:
        hoja.append(["Sin registros para esta categoría"])
        return hoja
    encabezados = list(filas[0].keys())
    hoja.append(encabezados)
    for fila in filas:
        hoja.append([fila.get(c, "") for c in encabezados])
    return hoja

agregar_hoja("DETALLE_CAMPOS", detalle)
agregar_hoja("IDENTIDAD_DOCUMENTO", identidad)
agregar_hoja("VARIAS_RD", multiples_rd)
agregar_hoja("VARIAS_FILAS_SQLITE", multiples_sqlite)
agregar_hoja("NO_LOCALIZADOS", no_localizados)
agregar_hoja("SIN_VUF", sin_vuf_excel)
agregar_hoja("FECHAS_NO_INTERPRETABLES", fechas_no_interpretables)

# Presentación de todas las hojas.
for hoja in wb.worksheets:
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="244062")
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    hoja.row_dimensions[1].height = 30

    for columna in hoja.columns:
        letra = get_column_letter(columna[0].column)
        maximo = 10
        for celda in list(columna)[:300]:
            maximo = max(maximo, len(texto(celda.value)))
        hoja.column_dimensions[letra].width = min(maximo + 2, 55)

wb.save(ARCHIVO_SALIDA)
con.close()

print("\n===== AUDITORIA INTEGRAL GENERADA =====")
print("Archivo:", ARCHIVO_SALIDA)
print("Registros SQLite:", total_db)
print("VUF Excel:", len(vufs_excel))
print("VUF coincidentes:", len(vufs_excel & vufs_db))
print("VUF no localizados:", len(vufs_excel - vufs_db))
print("VUF con varias RD:", len({r["VUF"] for r in multiples_rd}))
print("VUF con varias filas SQLite:", len({r["VUF"] for r in multiples_sqlite}))
print("Filas sin VUF:", len(sin_vuf_excel))
print("Fechas no interpretables:", len(fechas_no_interpretables))
print("Detalle de comparaciones:", len(detalle))
print("Identidad documental:", len(identidad))
print("\nNo se modifico SQLite ni los Excel originales.")
