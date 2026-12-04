from pathlib import Path
from datetime import datetime, date
from collections import Counter
import sqlite3
import re
import unicodedata
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "database" / "matriz_dgaam.db"
AUDITORIA = BASE / "auditorias" / "auditoria_expediente_mas_rd_20261126_191153.xlsx"
FUENTES = {
    "RD_2025_DEPURADO_V2.xlsx": BASE / "datos" / "originales" / "RD_2025_DEPURADO_V2.xlsx",
    "RD_2026_DEPURADO_V2.xlsx": BASE / "datos" / "originales" / "RD_2026_DEPURADO_V2.xlsx",
}

CAMPOS = {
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

def txt(v):
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s.lower() in {"nan", "none", "nat"} else s

def rd_num(v):
    s = txt(v).upper()
    m = re.search(r"^\s*0*(\d+)(?:\s*[-/]|$)", s)
    return str(int(m.group(1))) if m else ""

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


def guardar_excel(ruta, hojas):
    wb = Workbook()
    wb.remove(wb.active)

    for nombre, filas in hojas.items():
        ws = wb.create_sheet(nombre[:31])
        encabezados = list(dict.fromkeys(
            k for fila in filas for k in fila.keys()
        )) if filas else ["Resultado"]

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
            ancho = max((len(str(c.value or "")) for c in col[:300]), default=10)
            ws.column_dimensions[letra].width = min(max(ancho + 2, 12), 48)

    wb.save(ruta)

def main():
    if not DB.exists() or not AUDITORIA.exists():
        raise FileNotFoundError("No se encuentra la base o la auditoría.")

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    df = pd.read_excel(
        AUDITORIA, sheet_name="CORRESPONDENCIAS_FUERTES", dtype=str
    ).fillna("")

    # Excluir cualquier fuente o ID que aparezca más de una vez.
    claves = ["ARCHIVO_FUENTE", "FILA_EXCEL"]
    duplicadas_fuente = set(
        map(tuple, df.loc[df.duplicated(claves, keep=False), claves].values)
    )
    duplicados_id = set(
        df.loc[df.duplicated(["ID_SQLITE"], keep=False), "ID_SQLITE"]
    )

    df = df[
        ~df.apply(lambda r: (r["ARCHIVO_FUENTE"], r["FILA_EXCEL"]) in duplicadas_fuente, axis=1)
        & ~df["ID_SQLITE"].isin(duplicados_id)
    ].copy()

    if len(df) != 40:
        raise RuntimeError(
            f"Se esperaban 40 correspondencias inequívocas; se encontraron {len(df)}. "
            "No se modificó SQLite."
        )

    if df["ID_SQLITE"].duplicated().any() or df.duplicated(claves).any():
        raise RuntimeError("Persisten duplicados. No se modificó SQLite.")

    # Cargar exactamente las filas fuente señaladas por la auditoría.
    cache = {}
    fuentes = []

    for _, a in df.iterrows():
        nombre = a["ARCHIVO_FUENTE"]
        if nombre not in FUENTES:
            raise RuntimeError(f"Fuente no autorizada: {nombre}")

        if nombre not in cache:
            cache[nombre] = pd.read_excel(
                FUENTES[nombre], sheet_name="REGISTROS_DEPURADOS", dtype=str
            ).fillna("")

        numero_fila = int(float(a["FILA_EXCEL"]))
        indice = numero_fila - 2
        fuente_df = cache[nombre]

        if indice < 0 or indice >= len(fuente_df):
            raise RuntimeError(f"Fila Excel fuera de rango: {nombre}, {numero_fila}")

        f = fuente_df.iloc[indice]
        if txt(f.get("nombre_archivo")) != txt(a["NOMBRE_ARCHIVO"]):
            raise RuntimeError(
                f"No coincide el nombre del PDF en {nombre}, fila {numero_fila}."
            )

        fuentes.append((a, f))

    carpeta_resp = BASE / "respaldos" / f"antes_actualizacion_por_expediente_{marca}"
    carpeta_resp.mkdir(parents=True, exist_ok=False)
    respaldo = carpeta_resp / "matriz_dgaam_antes_actualizacion.db"

    carpeta_aud = BASE / "auditorias"
    archivo_aud = carpeta_aud / f"auditoria_actualizacion_por_expediente_{marca}.xlsx"
    archivo_txt = carpeta_aud / f"resumen_actualizacion_por_expediente_{marca}.txt"

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    cambios = []
    omitidos = []
    sin_cambios = []
    actualizadas = 0

    try:
        dest = sqlite3.connect(respaldo)
        try:
            con.backup(dest)
        finally:
            dest.close()

        columnas = {r["name"] for r in con.execute("PRAGMA table_info(registros)")}
        faltan = set(CAMPOS) | {
            "id", "tipo_documento", "solicitud_numero",
            "numero_resolucion_directoral", "expediente"
        }
        if faltan - columnas:
            raise RuntimeError(f"Faltan columnas en SQLite: {sorted(faltan-columnas)}")

        no_doc = sorted(columnas - set(CAMPOS))
        consulta_snapshot = (
            "SELECT " + ", ".join('"' + c.replace('"', '""') + '"' for c in no_doc)
            + " FROM registros ORDER BY id"
        )
        snapshot_antes = [tuple(r) for r in con.execute(consulta_snapshot)]
        cantidad_antes = con.execute("SELECT COUNT(*) FROM registros").fetchone()[0]

        con.execute("BEGIN IMMEDIATE")

        for a, f in fuentes:
            rid = int(a["ID_SQLITE"])
            actual = con.execute(
                "SELECT * FROM registros WHERE id = ?", (rid,)
            ).fetchone()

            if not actual:
                raise RuntimeError(f"No existe el ID SQLite {rid}.")

            if txt(actual["tipo_documento"]).upper() != "RD":
                raise RuntimeError(f"El ID {rid} ya no es tipo RD.")

            # Confirmar que el registro siga siendo el mismo auditado.
            if rd_num(actual["numero_resolucion_directoral"]) != rd_num(a["RD_SQLITE"]):
                raise RuntimeError(f"Cambió el número RD del ID {rid} desde la auditoría.")

            if txt(actual["expediente"]) != txt(a["EXPEDIENTE_SQLITE"]):
                raise RuntimeError(f"Cambió el expediente del ID {rid} desde la auditoría.")

            asignaciones = {}

            for campo_db, campo_fuente in CAMPOS.items():
                valor = txt(f.get(campo_fuente, ""))
                if not valor:
                    continue

                if campo_db == "numero_resolucion_directoral":
                    rd_pdf = txt(a["RD_ARCHIVO"])
                    if not rd_pdf or rd_num(valor) != rd_pdf:
                        omitidos.append({
                            "id_sqlite": rid,
                            "campo": campo_db,
                            "valor_fuente": valor,
                            "RD_ARCHIVO": rd_pdf,
                            "motivo": "El número RD de la fuente no coincide con el PDF; se conserva el actual."
                        })
                        continue
                    nuevo = valor.strip()

                elif campo_db in {"fecha_emision", "fecha_informe"}:
                    nuevo = fecha_iso(valor)
                    if not nuevo:
                        omitidos.append({
                            "id_sqlite": rid,
                            "campo": campo_db,
                            "valor_fuente": valor,
                            "motivo": "Fecha no interpretable; se conserva el valor actual."
                        })
                        continue

                elif campo_db == "decision_administrativa":
                    nuevo = re.sub(r"\s+", " ", valor).strip().upper()

                else:
                    nuevo = valor.strip()

                anterior = txt(actual[campo_db])
                if anterior != nuevo:
                    asignaciones[campo_db] = nuevo
                    cambios.append({
                        "id_sqlite": rid,
                        "VUF_auditoria": a["VUF"],
                        "archivo_fuente": a["ARCHIVO_FUENTE"],
                        "fila_excel": a["FILA_EXCEL"],
                        "nombre_archivo": a["NOMBRE_ARCHIVO"],
                        "expediente": a["EXPEDIENTE_FUENTE"],
                        "campo": campo_db,
                        "valor_anterior": anterior,
                        "valor_nuevo": nuevo,
                    })

            if asignaciones:
                sql = ", ".join(f'"{c}" = ?' for c in asignaciones)
                con.execute(
                    f"UPDATE registros SET {sql} WHERE id = ?",
                    [*asignaciones.values(), rid]
                )
                actualizadas += 1
            else:
                sin_cambios.append({"id_sqlite": rid, "archivo": a["NOMBRE_ARCHIVO"]})

        snapshot_despues = [tuple(r) for r in con.execute(consulta_snapshot)]
        cantidad_despues = con.execute("SELECT COUNT(*) FROM registros").fetchone()[0]

        if snapshot_antes != snapshot_despues:
            raise RuntimeError("Cambió una columna no documental. Se cancela.")
        if cantidad_antes != cantidad_despues:
            raise RuntimeError("Cambió la cantidad de registros. Se cancela.")

        resumen = [
            {"indicador": "Correspondencias inequívocas procesadas", "cantidad": len(fuentes)},
            {"indicador": "Registros actualizados", "cantidad": actualizadas},
            {"indicador": "Campos documentales modificados", "cantidad": len(cambios)},
            {"indicador": "Campos omitidos por inconsistencia o fecha", "cantidad": len(omitidos)},
            {"indicador": "Registros sin diferencias aplicables", "cantidad": len(sin_cambios)},
            {"indicador": "IDs ambiguos excluidos (RD 477)", "cantidad": 2},
            {"indicador": "Verificación de columnas no documentales", "cantidad": "CORRECTA"},
            {"indicador": "Verificación de cantidad de registros", "cantidad": "CORRECTA"},
            {"indicador": "Respaldo", "cantidad": str(respaldo)},
        ]

        guardar_excel(archivo_aud, {
            "RESUMEN": resumen,
            "CAMBIOS": cambios,
            "CAMPOS_OMITIDOS": omitidos,
            "SIN_CAMBIOS": sin_cambios,
        })

        con.commit()

        lineas = [
            "ACTUALIZACIÓN DOCUMENTAL POR EXPEDIENTE + RD",
            f"Fecha: {datetime.now().isoformat(timespec='seconds')}",
            f"Base: {DB}",
            f"Respaldo: {respaldo}",
            f"Auditoría: {archivo_aud}",
            "",
        ] + [f"{x['indicador']}: {x['cantidad']}" for x in resumen]

        archivo_txt.write_text("\n".join(lineas), encoding="utf-8")

        print("\n===== ACTUALIZACIÓN COMPLETADA =====")
        for linea in lineas:
            print(linea)

    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

if __name__ == "__main__":
    main()
