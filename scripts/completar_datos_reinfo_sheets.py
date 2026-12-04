from __future__ import annotations

import csv
import json
import re
import shutil
import sqlite3
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "database" / "matriz_dgaam.db"
RECIBIDOS = ROOT / "datos" / "recibidos"
PROCESADOS = ROOT / "datos" / "procesados"
LOG_DIR = ROOT / "logs"
SCRIPTS = ROOT / "scripts"

sys.path.insert(0, str(SCRIPTS))
from reinfo_portal_seguro import consultar_reinfo_portal


def ahora():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def normalizar(valor):
    texto = str(valor or "").strip().upper()
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", texto)


ALIAS_DEPARTAMENTOS = {
    "CUSCO": "CUSCO",
    "CUZCO": "CUSCO",
    "ANCASH": "ANCASH",
    "HUANUCO": "HUANUCO",
    "APURIMAC": "APURIMAC",
    "SAN MARTIN": "SAN MARTIN",
    "SAN MARTÍN": "SAN MARTIN",
    "CALLAO": "CALLAO",
    "PROVINCIA CONSTITUCIONAL DEL CALLAO": "CALLAO",
    "LA LIBERTAD": "LA LIBERTAD",
    "LA LLIBERTAD": "LA LIBERTAD",
}

DEPARTAMENTOS = {
    "AMAZONAS", "ANCASH", "APURIMAC", "AREQUIPA", "AYACUCHO",
    "CAJAMARCA", "CALLAO", "CUSCO", "HUANCAVELICA", "HUANUCO",
    "ICA", "JUNIN", "LA LIBERTAD", "LAMBAYEQUE", "LIMA",
    "LORETO", "MADRE DE DIOS", "MOQUEGUA", "PASCO", "PIURA",
    "PUNO", "SAN MARTIN", "TACNA", "TUMBES", "UCAYALI",
}


def departamento_canonico(valor):
    n = normalizar(valor)
    if not n or n in {"--", "-", "N/A", "NA"}:
        return None
    n = ALIAS_DEPARTAMENTOS.get(n, n)
    return n if n in DEPARTAMENTOS else None


def valor_fila(fila, encabezados, nombres):
    mapa = {
        normalizar(h).replace(" ", "").replace("_", ""): i
        for i, h in enumerate(encabezados)
    }
    for nombre in nombres:
        clave = normalizar(nombre).replace(" ", "").replace("_", "")
        if clave in mapa and mapa[clave] < len(fila):
            return str(fila[mapa[clave]] or "").strip()
    return ""


def clave_campo(nombre):
    return re.sub(r"[^a-z0-9]", "", normalizar(nombre).lower())


def obtener(registro, candidatos):
    if not isinstance(registro, dict):
        return ""
    campos = {clave_campo(k): v for k, v in registro.items()}
    for candidato in candidatos:
        v = campos.get(clave_campo(candidato))
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def extraer_rucs(valor):
    return list(dict.fromkeys(re.findall(r"(?<!\d)\d{11}(?!\d)", str(valor or ""))))


def cargar_json_y_reporte():
    raiz = Path(__file__).resolve().parents[1]
    carpeta_datos = raiz / "datos"

    fuentes = sorted(
        carpeta_datos.rglob("fuente_google_sheets_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    reportes = sorted(
        carpeta_datos.rglob("reporte_clasificacion_*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not fuentes:
        raise FileNotFoundError(
            f"No se encontró fuente_google_sheets_*.json dentro de {carpeta_datos}"
        )

    if not reportes:
        raise FileNotFoundError(
            f"No se encontró reporte_clasificacion_*.csv dentro de {carpeta_datos}"
        )

    fuente_path = fuentes[0]
    reporte_path = reportes[0]

    fuente = json.loads(
        fuente_path.read_text(encoding="utf-8-sig")
    )

    with reporte_path.open("r", encoding="utf-8-sig", newline="") as f:
        reporte = list(csv.DictReader(f))

    print(f"Fuente Google Sheets: {fuente_path}")
    print(f"Reporte de clasificación: {reporte_path}")
    print(f"Filas del reporte: {len(reporte)}")

    return fuente_path, reporte_path, fuente, reporte


def cargar_filas_fuente(fuente):
    resultado = {}
    for hoja, info in fuente.get("hojas", {}).items():
        encabezados = info.get("encabezados", [])
        valores = info.get("valores", [])
        for numero_fila, fila in enumerate(valores, start=2):
            if isinstance(fila, dict):
                fila = [fila.get(h, "") for h in encabezados]
            resultado[(hoja, numero_fila)] = (encabezados, fila)
    return resultado


def obtener_ids(conn, registro_reporte):
    ids = []
    for parte in re.findall(r"\d+", str(registro_reporte.get("ids_sqlite", ""))):
        ids.append(int(parte))
    if ids:
        return list(dict.fromkeys(ids))

    vuf = str(registro_reporte.get("vuf_normalizado", "")).strip()
    if not vuf:
        return []

    encontrados = conn.execute(
        """
        SELECT id
        FROM registros
        WHERE REPLACE(TRIM(COALESCE(solicitud_numero,'')), ' ', '') = ?
          AND UPPER(TRIM(COALESCE(tipo_documento,''))) IN ('RD','AD')
        """,
        (vuf,),
    ).fetchall()
    return [r[0] for r in encontrados]


def catalogo_departamentos(conn):
    valores = set(DEPARTAMENTOS)
    try:
        filas = conn.execute("""
            SELECT DISTINCT departamento
            FROM registros
            WHERE departamento IS NOT NULL AND TRIM(departamento) <> ''
        """).fetchall()
        for fila in filas:
            canon = departamento_canonico(fila[0])
            if canon:
                valores.add(canon)
    except sqlite3.Error:
        pass
    return valores


def misma_geografia(registros):
    geografias = set()
    for r in registros:
        dep = departamento_canonico(obtener(r, ["departamento", "dpto"]))
        prov = normalizar(obtener(r, ["provincia"]))
        dist = normalizar(obtener(r, ["distrito"]))
        geografias.add((dep or "", prov, dist))
    return len(geografias) == 1


def datos_reinfo(registro):
    return {
        "departamento": obtener(registro, ["departamento", "dpto"]),
        "provincia": obtener(registro, ["provincia"]),
        "distrito": obtener(registro, ["distrito"]),
        "actividad_minera": obtener(
            registro,
            ["actividad_minera", "nombre_actividad", "actividad", "nombre_derecho"],
        ),
        "codigo_minero": obtener(
            registro,
            ["codigo_minero", "codigo_derecho", "codigo_actividad", "codigo"],
        ),
    }


def completar_vacios(conn, ids, datos):
    campos = [
        "departamento", "provincia", "distrito",
        "actividad_minera", "codigo_minero",
    ]
    asignaciones = []
    valores = []

    for campo in campos:
        valor = str(datos.get(campo) or "").strip()
        if valor:
            asignaciones.append(
                f"{campo} = CASE WHEN TRIM(COALESCE({campo},'')) = '' THEN ? ELSE {campo} END"
            )
            valores.append(valor)

    if not asignaciones or not ids:
        return 0

    cambios = 0
    for registro_id in ids:
        cursor = conn.execute(
            f"UPDATE registros SET {', '.join(asignaciones)} WHERE id = ?",
            (*valores, registro_id),
        )
        cambios += cursor.rowcount
    return cambios


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    PROCESADOS.mkdir(parents=True, exist_ok=True)

    fuente_path, reporte_path, fuente, reporte = cargar_json_y_reporte()
    filas_fuente = cargar_filas_fuente(fuente)

    sello = ahora()
    log_path = LOG_DIR / f"reinfo_sheets_{sello}.jsonl"
    csv_path = PROCESADOS / f"auditoria_reinfo_sheets_{sello}.csv"

    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    # Respaldo consistente de SQLite antes de cualquier cambio.
    backup_dir = ROOT / "respaldos" / f"antes_reinfo_sheets_{sello}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup_db = backup_dir / "matriz_dgaam_antes.db"
    destino = sqlite3.connect(backup_db)
    conn.backup(destino)
    destino.close()

    columnas = {
        r["name"] for r in conn.execute("PRAGMA table_info(registros)")
    }
    for campo in ("actividad_minera", "codigo_minero"):
        if campo not in columnas:
            conn.execute(f"ALTER TABLE registros ADD COLUMN {campo} TEXT")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS auditoria_reinfo_sheets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha TEXT NOT NULL,
            hoja TEXT,
            fila_excel INTEGER,
            ruc TEXT,
            drem_original TEXT,
            departamento_validado TEXT,
            ids_sqlite TEXT,
            criterio TEXT,
            total_resultados INTEGER,
            accion TEXT,
            detalle_json TEXT
        )
    """)
    conn.commit()

    catalogo = catalogo_departamentos(conn)
    cache = {}
    total_consultas = 0
    total_actualizados = 0
    total_sin_resultados = 0
    total_multiples = 0
    total_incompletos = 0
    filas_auditar = []

    try:
        for item in reporte:
            clasificacion = normalizar(item.get("clasificacion", ""))
            tipo = normalizar(item.get("tipo_documento", ""))

            if tipo not in {"RD", "AD"}:
                continue
            if clasificacion != "COMPLETAR" and not clasificacion.startswith("NUEVO"):
                continue

            hoja = item.get("hoja", "")
            try:
                numero_fila = int(item.get("fila", ""))
            except (TypeError, ValueError):
                continue

            # DREM y RUC de la fuente son complementarios.
            fuente_fila = filas_fuente.get((hoja, numero_fila))
            drem = ""
            ruc_fuente = ""

            if fuente_fila:
                encabezados, valores = fuente_fila
                drem = valor_fila(valores, encabezados, ["DREM"])
                ruc_fuente = valor_fila(valores, encabezados, ["RUC"])

            # El RUC del reporte tiene prioridad.
            rucs = extraer_rucs(item.get("ruc", ""))
            if not rucs:
                rucs = extraer_rucs(ruc_fuente)

            ids = obtener_ids(conn, item)
            if not ids:
                continue

            if len(rucs) != 1:
                detalle = {
                    "motivo": "RUC ausente o múltiple; no se consulta para evitar asociación incorrecta",
                    "rucs_detectados": rucs,
                    "drem": drem,
                }
                filas_auditar.append({
                    "hoja": hoja, "fila": numero_fila, "ruc": "",
                    "drem": drem, "departamento": "", "ids": ids,
                    "criterio": "NO_CONSULTADO", "total": 0,
                    "accion": "RUC_AUSENTE_O_MULTIPLE", "detalle": detalle,
                })
                continue

            ruc = rucs[0]
            drem_canonico = departamento_canonico(drem)

            if drem_canonico not in catalogo:
                drem_canonico = None

            # Se consulta una sola vez por RUC.
            # El filtro DREM se aplica después a cada fila de origen.
            if ruc not in cache:
                respuesta = consultar_reinfo_portal("RUC", ruc)
                total_consultas += 1

                completos = bool(respuesta.get("resultados_completos"))
                registros = respuesta.get("registros") or []

                cache[ruc] = {
                    "incompleto": not completos,
                    "respuesta": respuesta,
                    "registros": registros if completos else [],
                }

            consulta = cache[ruc]
            respuesta = consulta["respuesta"]
            registros = consulta["registros"]

            if not consulta["incompleto"] and drem_canonico:
                registros = [
                    r for r in registros
                    if departamento_canonico(
                        obtener(r, ["departamento", "dpto"])
                    ) == drem_canonico
                ]

            criterio = "RUC + DEPARTAMENTO" if drem_canonico else "SOLO RUC"

            accion = ""
            datos = {}
            cambios = 0

            if consulta["incompleto"]:
                accion = "CONSULTA_INCOMPLETA_SIN_ACTUALIZAR"
                total_incompletos += 1

            elif not registros:
                accion = "SIN_RESULTADOS"
                total_sin_resultados += 1

            elif len(registros) == 1:
                datos = datos_reinfo(registros[0])
                if not datos["departamento"] and drem_canonico:
                    datos["departamento"] = drem_canonico

                cambios = completar_vacios(conn, ids, datos)
                accion = "UNA_COINCIDENCIA"
                total_actualizados += cambios

            elif misma_geografia(registros):
                datos_geo = datos_reinfo(registros[0])

                if not datos_geo["departamento"] and drem_canonico:
                    datos_geo["departamento"] = drem_canonico

                # No seleccionar una actividad arbitrariamente.
                actividades = {
                    (
                        datos_reinfo(r)["codigo_minero"],
                        datos_reinfo(r)["actividad_minera"],
                    )
                    for r in registros
                }

                if len(actividades) == 1:
                    codigo, actividad = next(iter(actividades))
                    datos_geo["codigo_minero"] = codigo
                    datos_geo["actividad_minera"] = actividad
                else:
                    datos_geo["codigo_minero"] = ""
                    datos_geo["actividad_minera"] = ""

                cambios = completar_vacios(conn, ids, datos_geo)
                accion = "MULTIPLES_MISMA_GEOGRAFIA"
                total_multiples += 1
                total_actualizados += cambios

            else:
                accion = "MULTIPLES_GEOGRAFIAS_SIN_SELECCION"
                total_multiples += 1

            detalle = {
                "accion": accion,
                "criterio": criterio,
                "drem_original": drem,
                "departamento_validado": drem_canonico,
                "resultados_portal": respuesta.get("total_resultados_portal"),
                "resultados_filtrados": len(registros),
                "resultados": [
                    {
                        **datos_reinfo(r),
                        "ruc": obtener(r, ["ruc"]),
                        "estado": obtener(r, ["estado"]),
                    }
                    for r in registros
                ],
                "cambios_sqlite": cambios,
                "respuesta_completa": respuesta.get("resultados_completos"),
            }

            filas_auditar.append({
                "hoja": hoja,
                "fila": numero_fila,
                "ruc": ruc,
                "drem": drem,
                "departamento": drem_canonico or "",
                "ids": ids,
                "criterio": criterio,
                "total": len(registros),
                "accion": accion,
                "detalle": detalle,
            })

            conn.commit()

        with log_path.open("w", encoding="utf-8") as log:
            for fila in filas_auditar:
                log.write(json.dumps(fila["detalle"], ensure_ascii=False) + "\n")

        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            campos = [
                "hoja", "fila", "ruc", "drem", "departamento",
                "ids", "criterio", "total", "accion", "detalle",
            ]
            writer = csv.DictWriter(f, fieldnames=campos)
            writer.writeheader()
            for fila in filas_auditar:
                writer.writerow({
                    **fila,
                    "ids": ",".join(map(str, fila["ids"])),
                    "detalle": json.dumps(fila["detalle"], ensure_ascii=False),
                })

        for fila in filas_auditar:
            conn.execute("""
                INSERT INTO auditoria_reinfo_sheets
                (fecha, hoja, fila_excel, ruc, drem_original,
                 departamento_validado, ids_sqlite, criterio,
                 total_resultados, accion, detalle_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                datetime.now().isoformat(timespec="seconds"),
                fila["hoja"], fila["fila"], fila["ruc"], fila["drem"],
                fila["departamento"], ",".join(map(str, fila["ids"])),
                fila["criterio"], fila["total"], fila["accion"],
                json.dumps(fila["detalle"], ensure_ascii=False),
            ))
        conn.commit()

        print("\n===== INTEGRACION REINFO - GOOGLE SHEETS =====")
        print("Fuente:", fuente_path.name)
        print("Reporte:", reporte_path.name)
        print("Consultas únicas al portal:", total_consultas)
        print("Registros actualizados:", total_actualizados)
        print("Sin resultados:", total_sin_resultados)
        print("Coincidencias múltiples:", total_multiples)
        print("Consultas incompletas:", total_incompletos)
        print("Respaldo:", backup_db)
        print("Log detallado:", log_path)
        print("Auditoría CSV:", csv_path)

    finally:
        conn.close()


if __name__ == "__main__":
    main()
