from pathlib import Path
from datetime import datetime
from collections import Counter
import csv
import json
import hashlib

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

BASE = Path.cwd()
ORIGEN = BASE / "datos" / "procesados" / "reinfo_masivo" / "matriz_enriquecimiento_20261203_143011"

ARCHIVOS = {
    "matriz": ORIGEN / "01_matriz_enriquecimiento_propuesta.csv",
    "control": ORIGEN / "02_control_integridad_por_par.csv",
    "pendientes": ORIGEN / "03_pares_pendientes_sin_asignar.csv",
    "adicionales": ORIGEN / "04_resultados_adicionales_sin_asignar.csv",
    "anomalias": ORIGEN / "05_resultados_anomalos_excluidos.csv",
}

PROPUESTAS = [
    "actividad_reinfo_propuesta",
    "departamento_reinfo_propuesto",
    "provincia_reinfo_propuesta",
    "distrito_reinfo_propuesto",
    "declarante_reinfo_propuesto",
    "estado_reinfo",
    "fila_portal_reinfo",
]

SALIDA = BASE / "datos" / "procesados" / "reinfo_masivo" / (
    "integracion_reinfo_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)

def leer_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        muestra = f.read(8192)
        f.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t|")
        except csv.Error:
            dialecto = csv.excel
        lector = csv.DictReader(f, dialect=dialecto)
        filas = list(lector)
        campos = lector.fieldnames or []
    return campos, filas

def escribir_csv(path, campos, filas):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()

def hoja_desde_filas(wb, nombre, campos, filas):
    ws = wb.create_sheet(nombre)
    ws.append(campos)

    for fila in filas:
        ws.append([fila.get(c, "") for c in campos])

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.sheet_view.showGridLines = False

    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.row_dimensions[1].height = 32

    for col_idx, campo in enumerate(campos, 1):
        max_len = len(str(campo))
        for row_idx in range(2, min(ws.max_row, 250) + 1):
            valor = ws.cell(row_idx, col_idx).value
            if valor is not None:
                max_len = max(max_len, min(len(str(valor)), 55))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 2, 12), 42)

    if ws.max_row > 1 and ws.max_column > 0:
        ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
        tabla = Table(
            displayName="Tabla_" + "".join(c for c in nombre if c.isalnum())[:20],
            ref=ref
        )
        tabla.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False
        )
        ws.add_table(tabla)

    return ws

def main():
    print("=" * 78)
    print("INTEGRACIÓN DE PROPUESTAS REINFO - MATRIZ DE TRABAJO")
    print("SQLite: NO SE MODIFICA | Portal REINFO: NO SE CONSULTA")
    print("=" * 78)

    for nombre, path in ARCHIVOS.items():
        if not path.exists():
            raise FileNotFoundError(f"No se encuentra {nombre}: {path}")

    campos, matriz = leer_csv(ARCHIVOS["matriz"])
    _, control = leer_csv(ARCHIVOS["control"])
    _, pendientes = leer_csv(ARCHIVOS["pendientes"])
    _, adicionales = leer_csv(ARCHIVOS["adicionales"])
    _, anomalias = leer_csv(ARCHIVOS["anomalias"])

    requeridos = {
        "id", "ruc", "codigo_actividad",
        "reinfo_coincidencia_exacta", "reinfo_clasificacion",
        *PROPUESTAS
    }
    faltan = requeridos - set(campos)
    if faltan:
        raise RuntimeError(f"Faltan columnas en matriz de origen: {sorted(faltan)}")

    # Validación independiente antes de generar los archivos finales.
    exactos = []
    excepciones = []
    conteo = Counter()
    errores = []

    for fila in matriz:
        clasificacion = str(fila.get("reinfo_clasificacion", "")).strip()
        exacta = str(fila.get("reinfo_coincidencia_exacta", "")).strip().upper() == "SI"

        if exacta:
            exactos.append(fila)
            if clasificacion not in ("COINCIDENCIA_EXACTA", "COINCIDENCIA_CON_CONFLICTO"):
                errores.append(f"ID {fila.get('id')}: marca exacta y clasificación incompatible")
        else:
            excepciones.append(fila)
            valores = [str(fila.get(c, "") or "").strip() for c in PROPUESTAS]
            if any(valores):
                errores.append(
                    f"ID {fila.get('id')}: contiene propuesta sin coincidencia exacta"
                )

        if clasificacion == "COINCIDENCIA_CON_CONFLICTO":
            errores.append(f"ID {fila.get('id')}: conflicto pendiente de resolver")

        conteo[clasificacion] += 1

    if errores:
        print("\nVALIDACIÓN DETENIDA:")
        for error in errores[:30]:
            print(" -", error)
        raise RuntimeError(f"Se detectaron {len(errores)} inconsistencias. No se generó la integración.")

    if len(matriz) != 3969:
        raise RuntimeError(
            f"El total de registros cambió: se esperaban 3969 y se encontraron {len(matriz)}. "
            "Revisar la fuente antes de continuar."
        )

    # Agregar una clasificación operativa, sin tocar campos originales.
    campo_estado_integracion = "reinfo_estado_integracion"
    if campo_estado_integracion not in campos:
        campos.append(campo_estado_integracion)

    for fila in matriz:
        clasificacion = fila.get("reinfo_clasificacion", "")
        if clasificacion == "COINCIDENCIA_EXACTA":
            fila[campo_estado_integracion] = "PROPUESTA_REINFO_DISPONIBLE"
        elif clasificacion == "SIN_CLAVE_MATRIZ":
            fila[campo_estado_integracion] = "PENDIENTE_POR_CLAVE_INCOMPLETA"
        elif clasificacion == "ADICIONAL_NO_ASIGNADO":
            fila[campo_estado_integracion] = "RESULTADO_ADICIONAL_NO_ASIGNADO"
        else:
            fila[campo_estado_integracion] = "SIN_COINCIDENCIA_EXACTA"

    # Recalcular subconjuntos con el nuevo campo.
    exactos = [
        f for f in matriz
        if f.get("reinfo_coincidencia_exacta", "").strip().upper() == "SI"
    ]
    excepciones = [f for f in matriz if f not in exactos]

    SALIDA.mkdir(parents=True, exist_ok=True)

    # CSV completo de trabajo.
    escribir_csv(
        SALIDA / "01_matriz_dgaam_con_propuestas_reinfo.csv",
        campos,
        matriz
    )

    # CSV específico de registros con propuesta.
    escribir_csv(
        SALIDA / "02_registros_con_propuesta_reinfo.csv",
        campos,
        exactos
    )

    # CSV específico de excepciones.
    escribir_csv(
        SALIDA / "03_registros_pendientes_y_sin_coincidencia.csv",
        campos,
        excepciones
    )

    # Libro Excel con hojas separadas.
    wb = Workbook()
    ws_resumen = wb.active
    ws_resumen.title = "RESUMEN"

    fecha = datetime.now().astimezone().isoformat(timespec="seconds")
    resumen_filas = [
        ["INDICADOR", "VALOR"],
        ["Fecha de integración", fecha],
        ["Registros originales de Matriz", len(matriz)],
        ["Registros con coincidencia exacta", len(exactos)],
        ["Registros pendientes o sin coincidencia", len(excepciones)],
        ["Coincidencias con conflicto", conteo["COINCIDENCIA_CON_CONFLICTO"]],
        ["Sin clave Matriz", conteo["SIN_CLAVE_MATRIZ"]],
        ["Sin coincidencia", conteo["SIN_COINCIDENCIA"]],
        ["Adicionales no asignados", conteo["ADICIONAL_NO_ASIGNADO"]],
        ["Filas pendientes de auditoría REINFO", len(pendientes)],
        ["Resultados adicionales conservados", len(adicionales)],
        ["Resultados anómalos excluidos", len(anomalias)],
        ["SQLite modificada", "NO"],
        ["Consultas nuevas al portal", "NO"],
        ["Regla de cruce", "RUC + codigo_actividad exactos"],
        ["Valores originales", "Conservados sin sobrescritura"],
        ["Resultados adicionales", "No asignados a registros Matriz"],
        ["Conflictos", "No se permiten en esta integración"],
        ["SHA256 matriz de origen", sha256(ARCHIVOS["matriz"])],
    ]

    for fila in resumen_filas:
        ws_resumen.append(fila)

    for celda in ws_resumen[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
    ws_resumen.column_dimensions["A"].width = 42
    ws_resumen.column_dimensions["B"].width = 75
    ws_resumen.freeze_panes = "A2"
    ws_resumen.sheet_view.showGridLines = False

    hoja_desde_filas(wb, "MATRIZ_COMPLETA", campos, matriz)
    hoja_desde_filas(wb, "CON_PROPUESTA", campos, exactos)
    hoja_desde_filas(wb, "EXCEPCIONES", campos, excepciones)

    hoja_desde_filas(
        wb, "CONTROL_PARES",
        list(control[0].keys()) if control else [],
        control
    )
    hoja_desde_filas(
        wb, "PARES_PENDIENTES",
        list(pendientes[0].keys()) if pendientes else [],
        pendientes
    )
    hoja_desde_filas(
        wb, "ADICIONALES_NO_ASIGNADOS",
        list(adicionales[0].keys()) if adicionales else [],
        adicionales
    )
    hoja_desde_filas(
        wb, "ANOMALIAS_EXCLUIDAS",
        list(anomalias[0].keys()) if anomalias else [],
        anomalias
    )

    archivo_xlsx = SALIDA / "MATRIZ_DGAAM_INTEGRACION_REINFO_PROPUESTA.xlsx"
    wb.save(archivo_xlsx)

    # Verificar que el libro se pueda abrir y que conserve las hojas.
    prueba = load_workbook(archivo_xlsx, read_only=True)
    hojas = prueba.sheetnames
    prueba.close()

    resumen = {
        "fecha_integracion": fecha,
        "registros_matriz": len(matriz),
        "registros_con_propuesta_exacta": len(exactos),
        "registros_en_excepciones": len(excepciones),
        "clasificacion": dict(conteo),
        "archivos_fuente": {
            nombre: str(path) for nombre, path in ARCHIVOS.items()
        },
        "sha256_matriz_origen": sha256(ARCHIVOS["matriz"]),
        "archivo_excel": str(archivo_xlsx),
        "hojas_excel": hojas,
        "validaciones": {
            "propuestas_sin_coincidencia_exacta": 0,
            "conflictos": 0,
            "registros_originales_conservados": True,
            "adicionales_asignados": 0,
            "sqlite_modificada": False,
            "portal_consultado": False,
        }
    }

    with (SALIDA / "resumen_integracion.json").open("w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 78)
    print("INTEGRACIÓN GENERADA Y VALIDADA")
    print("=" * 78)
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    print("\nCarpeta de salida:")
    print(SALIDA)

if __name__ == "__main__":
    main()
