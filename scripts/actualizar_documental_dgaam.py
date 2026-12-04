# -*- coding: utf-8 -*-
"""
Actualiza exclusivamente los campos documentales de registros RD en matriz_dgaam.db.
Alcance: VUF únicos en las fuentes y con exactamente una fila RD en SQLite.
Genera respaldo, Excel de auditoría y resumen TXT con marca de tiempo.
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


BASE = Path(__file__).resolve().parents[1]
DB = BASE / "database" / "matriz_dgaam.db"
FUENTES = [
    BASE / "datos" / "originales" / "RD_2025_DEPURADO_V2.xlsx",
    BASE / "datos" / "originales" / "RD_2026_DEPURADO_V2.xlsx",
]
HOJA = "REGISTROS_DEPURADOS"
CAMPOS_DOCUMENTALES = {
    "numero_resolucion_directoral": "numero_resolucion_directoral",
    "fecha_emision": "fecha_resolucion_directoral",
    "numero_informe": "numero_informe",
    "fecha_informe": "fecha_informe",
    "decision_administrativa": "sentido_resolucion",
}
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "setiembre": 9, "septiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


def texto(valor) -> str:
    if valor is None:
        return ""
    s = str(valor).strip()
    if s.lower() in {"nan", "none", "nat"}:
        return ""
    if re.fullmatch(r"\d+\.0", s):
        s = s[:-2]
    return s


def normalizar_vuf(valor) -> list[str]:
    s = texto(valor)
    encontrados = []
    for n in re.findall(r"(?<!\d)\d+(?!\d)", s):
        n = n.lstrip("0") or "0"
        if 1 <= len(n) <= 6 and int(n) > 0:
            encontrados.append(n.zfill(8))
    return sorted(set(encontrados))


def sin_tildes(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s)
        if unicodedata.category(c) != "Mn"
    )


def fecha_iso(valor):
    """Convierte fechas num?ricas o escritas en espa?ol a YYYY-MM-DD."""
    s = str(valor).strip() if valor is not None else ""
    if s.lower() in {"", "nan", "none", "nat"}:
        return None

    for fmt in (
        "%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y",
        "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S%z", "%Y/%m/%d %H:%M:%S%z",
    ):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass

    limpio = unicodedata.normalize("NFD", s.lower())
    limpio = "".join(
        c for c in limpio if unicodedata.category(c) != "Mn"
    )
    limpio = re.sub(r"\b(lima|peru)\b\s*,?", " ", limpio)
    limpio = re.sub(r"\bdel\b", "de", limpio)
    limpio = re.sub(r"\s+", " ", limpio).strip(" .;,")

    meses = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
        "setiembre": 9, "septiembre": 9, "octubre": 10,
        "noviembre": 11, "diciembre": 12,
    }

    m = re.search(
        r"\b(\d{1,2})\s*de\s*([a-z]+)\s*de\s*(\d{4})\b",
        limpio
    )
    if m:
        dia, mes_txt, anio = m.groups()
        mes = meses.get(mes_txt)
        if mes:
            try:
                return date(int(anio), mes, int(dia)).isoformat()
            except ValueError:
                return None

    m = re.search(
        r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",
        limpio
    )
    if m:
        dia, mes, anio = map(int, m.groups())
        try:
            return date(anio, mes, dia).isoformat()
        except ValueError:
            return None

    return None


def cargar_fuentes():
    por_vuf = defaultdict(list)
    for archivo in FUENTES:
        if not archivo.exists():
            raise FileNotFoundError(f"No se encuentra la fuente: {archivo}")
        df = pd.read_excel(archivo, sheet_name=HOJA, dtype=str).fillna("")
        requeridas = {"vuf_o_solicitudes", *CAMPOS_DOCUMENTALES.values()}
        faltan = requeridas - set(df.columns)
        if faltan:
            raise RuntimeError(f"{archivo.name}: faltan columnas {sorted(faltan)}")
        for indice, fila in df.iterrows():
            vufs = normalizar_vuf(fila.get("vuf_o_solicitudes", ""))
            if not vufs:
                continue
            detalle = {
                "archivo_fuente": archivo.name,
                "fila_excel": int(indice) + 2,
                "nombre_archivo": texto(fila.get("nombre_archivo", "")),
                "expedientes_referencia": texto(fila.get("expedientes_referencia", "")),
                "vuf_o_solicitudes": texto(fila.get("vuf_o_solicitudes", "")),
            }
            for campo_db, campo_excel in CAMPOS_DOCUMENTALES.items():
                detalle[campo_db + "_fuente"] = texto(fila.get(campo_excel, ""))
            for vuf in vufs:
                por_vuf[vuf].append(detalle.copy())
    return por_vuf


def crear_excel(ruta, hojas):
    wb = Workbook()
    wb.remove(wb.active)
    for nombre, filas in hojas.items():
        ws = wb.create_sheet(title=nombre[:31])
        if filas:
            encabezados = list(dict.fromkeys(k for fila in filas for k in fila.keys()))
        else:
            encabezados = ["Resultado"]
        ws.append(encabezados)
        for fila in filas:
            ws.append([fila.get(k, "") for k in encabezados])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for celda in ws[1]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="244062")
            celda.alignment = Alignment(wrap_text=True, vertical="center")
        for col in ws.columns:
            letra = get_column_letter(col[0].column)
            max_len = max((len(str(c.value or "")) for c in col[:300]), default=10)
            ws.column_dimensions[letra].width = min(max(max_len + 2, 12), 48)
        ws.row_dimensions[1].height = 30
    wb.save(ruta)


def main():
    if not DB.exists():
        raise FileNotFoundError(f"No se encuentra la base de datos: {DB}")

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    carpeta_respaldo = BASE / "respaldos" / f"antes_actualizar_documental_{marca}"
    carpeta_respaldo.mkdir(parents=True, exist_ok=False)
    respaldo = carpeta_respaldo / "matriz_dgaam_antes_actualizacion.db"

    carpeta_auditoria = BASE / "auditorias"
    carpeta_auditoria.mkdir(parents=True, exist_ok=True)
    archivo_auditoria = carpeta_auditoria / f"auditoria_actualizacion_documental_{marca}.xlsx"
    archivo_resumen = carpeta_auditoria / f"resumen_actualizacion_documental_{marca}.txt"

    fuentes = cargar_fuentes()
    ambiguos = {v: filas for v, filas in fuentes.items() if len(filas) > 1}
    unicos = {v: filas[0] for v, filas in fuentes.items() if len(filas) == 1}

    # Conexión normal para realizar respaldo consistente mediante la API de SQLite.
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        dest = sqlite3.connect(respaldo)
        try:
            con.backup(dest)
        finally:
            dest.close()

        columnas = {r["name"] for r in con.execute("PRAGMA table_info(registros)")}
        obligatorias = {
            "id", "tipo_documento", "solicitud_numero",
            *CAMPOS_DOCUMENTALES.keys()
        }
        faltan = obligatorias - columnas
        if faltan:
            raise RuntimeError(f"Faltan columnas en registros: {sorted(faltan)}")

        filas_db = con.execute("""
            SELECT id, solicitud_numero, numero_resolucion_directoral,
                   fecha_emision, numero_informe, fecha_informe,
                   decision_administrativa, expediente
            FROM registros
            WHERE UPPER(TRIM(tipo_documento)) = 'RD'
        """).fetchall()

        por_vuf_db = defaultdict(list)
        for r in filas_db:
            vuf = texto(r["solicitud_numero"])
            if re.fullmatch(r"\d+", vuf):
                vuf = vuf.zfill(8)
            if vuf in unicos:
                por_vuf_db[vuf].append(r)

        cambios = []
        sin_fila = []
        multiples_sqlite = []
        errores_fecha = []
        no_modificados = []
        filas_actualizadas = 0
        total_campos_cambiados = 0

        # Snapshot de todas las columnas no documentales para verificar que no cambien.
        columnas_no_doc = sorted(columnas - set(CAMPOS_DOCUMENTALES))
        consulta_snapshot = (
            "SELECT id, " + ", ".join('"' + c.replace('"', '""') + '"' for c in columnas_no_doc)
            + " FROM registros ORDER BY id"
        )
        snapshot_antes = [tuple(r) for r in con.execute(consulta_snapshot).fetchall()]

        con.execute("BEGIN IMMEDIATE")
        for vuf, fuente in unicos.items():
            coincidencias = por_vuf_db.get(vuf, [])
            if not coincidencias:
                sin_fila.append({
                    "VUF": vuf,
                    "archivo_fuente": fuente["archivo_fuente"],
                    "fila_excel": fuente["fila_excel"],
                    "nombre_archivo": fuente["nombre_archivo"],
                    "expedientes_referencia": fuente["expedientes_referencia"],
                    "observacion": "No existe fila tipo RD para este VUF; no se inserta",
                })
                continue
            if len(coincidencias) > 1:
                for r in coincidencias:
                    multiples_sqlite.append({
                        "VUF": vuf, "id_sqlite": r["id"],
                        "RD_actual": r["numero_resolucion_directoral"],
                        "informe_actual": r["numero_informe"],
                        "expediente_actual": texto(r["expediente"]),
                        "archivo_fuente": fuente["archivo_fuente"],
                        "fila_excel": fuente["fila_excel"],
                        "observacion": "Varias filas RD para el VUF; no se actualiza",
                    })
                continue

            actual = coincidencias[0]
            asignaciones = {}
            for campo_db, campo_excel in CAMPOS_DOCUMENTALES.items():
                valor_fuente = texto(fuente.get(campo_db + "_fuente", ""))
                if not valor_fuente:
                    continue
                if campo_db in {"fecha_emision", "fecha_informe"}:
                    normalizada = fecha_iso(valor_fuente)
                    if not normalizada:
                        errores_fecha.append({
                            "VUF": vuf, "id_sqlite": actual["id"],
                            "campo": campo_db, "valor_fuente": valor_fuente,
                            "archivo_fuente": fuente["archivo_fuente"],
                            "fila_excel": fuente["fila_excel"],
                            "observacion": "Fecha no interpretable; se conserva el valor actual",
                        })
                        continue
                    nuevo = normalizada
                elif campo_db == "decision_administrativa":
                    nuevo = re.sub(r"\s+", " ", valor_fuente).strip().upper()
                else:
                    # Se conserva íntegro el identificador de la fuente, incluidos ceros y sufijos.
                    nuevo = valor_fuente.strip()

                anterior = texto(actual[campo_db])
                if anterior != nuevo:
                    asignaciones[campo_db] = nuevo
                    cambios.append({
                        "VUF": vuf, "id_sqlite": actual["id"],
                        "campo": campo_db, "valor_anterior": anterior,
                        "valor_nuevo": nuevo,
                        "archivo_fuente": fuente["archivo_fuente"],
                        "fila_excel": fuente["fila_excel"],
                        "expedientes_referencia_fuente": fuente["expedientes_referencia"],
                    })

            if asignaciones:
                set_sql = ", ".join(f'"{c}" = ?' for c in asignaciones)
                con.execute(
                    f'UPDATE registros SET {set_sql} WHERE id = ?',
                    [*asignaciones.values(), actual["id"]],
                )
                filas_actualizadas += 1
                total_campos_cambiados += len(asignaciones)
            else:
                no_modificados.append({
                    "VUF": vuf, "id_sqlite": actual["id"],
                    "archivo_fuente": fuente["archivo_fuente"],
                    "fila_excel": fuente["fila_excel"],
                    "observacion": "No hubo diferencias documentales aplicables",
                })

        # Verificación: las columnas no documentales deben permanecer idénticas.
        snapshot_despues = [tuple(r) for r in con.execute(consulta_snapshot).fetchall()]
        if snapshot_antes != snapshot_despues:
            raise RuntimeError(
                "La verificación detectó cambios en columnas no documentales. "
                "Se cancela la transacción."
            )

        resumen = [
            {"indicador": "VUF distintos detectados en fuentes", "cantidad": len(fuentes)},
            {"indicador": "VUF repetidos en fuentes (excluidos)", "cantidad": len(ambiguos)},
            {"indicador": "VUF únicos en fuentes", "cantidad": len(unicos)},
            {"indicador": "VUF únicos con una fila RD SQLite", "cantidad": sum(len(por_vuf_db.get(v, [])) == 1 for v in unicos)},
            {"indicador": "VUF únicos con varias filas RD SQLite (excluidos)", "cantidad": sum(len(por_vuf_db.get(v, [])) > 1 for v in unicos)},
            {"indicador": "VUF únicos sin fila RD SQLite", "cantidad": len(sin_fila)},
            {"indicador": "Filas RD actualizadas", "cantidad": filas_actualizadas},
            {"indicador": "Campos documentales modificados", "cantidad": total_campos_cambiados},
            {"indicador": "Fechas fuente no interpretables", "cantidad": len(errores_fecha)},
            {"indicador": "Filas sin diferencias documentales aplicables", "cantidad": len(no_modificados)},
            {"indicador": "Verificación de campos no documentales", "cantidad": "CORRECTA"},
            {"indicador": "Respaldo", "cantidad": str(respaldo)},
        ]

        hojas = {
            "RESUMEN": resumen,
            "CAMBIOS": cambios,
            "EXCLUIDOS_15_FUENTE": [
                {
                    "VUF": v,
                    "archivo_fuente": f["archivo_fuente"],
                    "fila_excel": f["fila_excel"],
                    "nombre_archivo": f["nombre_archivo"],
                    "expedientes_referencia": f["expedientes_referencia"],
                    "RD_fuente": f["numero_resolucion_directoral_fuente"],
                    "informe_fuente": f["numero_informe_fuente"],
                    "observacion": "VUF aparece en más de una fila fuente; excluido",
                }
                for v, lista in sorted(ambiguos.items()) for f in lista
            ],
            "MULTIPLES_FILAS_SQLITE": multiples_sqlite,
            "SIN_FILA_RD_SQLITE": sin_fila,
            "ERRORES_FECHA": errores_fecha,
            "SIN_CAMBIOS": no_modificados,
        }
        crear_excel(archivo_auditoria, hojas)

        lineas = [
            "ACTUALIZACIÓN DOCUMENTAL DE REGISTROS RD",
            f"Fecha de ejecución: {datetime.now().isoformat(timespec='seconds')}",
            f"Base de datos: {DB}",
            f"Respaldo: {respaldo}",
            f"Auditoría Excel: {archivo_auditoria}",
            "",
        ] + [f"{x['indicador']}: {x['cantidad']}" for x in resumen]
        archivo_resumen.write_text("\n".join(lineas), encoding="utf-8")

        con.commit()
        print("\n===== ACTUALIZACIÓN DOCUMENTAL COMPLETADA =====")
        for linea in lineas:
            print(linea)
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


if __name__ == "__main__":
    main()
