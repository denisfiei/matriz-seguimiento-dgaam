
# -*- coding: utf-8 -*-
"""
CONSULTA MASIVA REINFO - MATRIZ DGAAM

Características:
- Consulta el portal REINFO mediante el cliente existente.
- Lee SQLite en modo SOLO LECTURA.
- También admite CSV de migración de Excel.
- Consulta por RUC.
- Cruza exclusivamente RUC + ID_UNIDAD.
- Guarda respuestas originales y hash.
- Permite reanudar consultas.
- Genera auditorías CSV.
- NO modifica SQLite.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import logging
import re
import sqlite3
import sys
import time
import traceback

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

DB_DEFAULT = ROOT / "database" / "matriz_dgaam.db"

MODULO_REINFO = ROOT / "scripts" / "reinfo_portal_seguro.py"

SALIDA = ROOT / "datos" / "procesados" / "reinfo_masivo"

CHECKPOINT = SALIDA / "checkpoint_reinfo_masivo.jsonl"
LOG_FILE = SALIDA / "reinfo_ejecucion.log"


def fecha_actual():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def normalizar_ruc(valor):
    valor = str(valor or "").strip()

    if valor.endswith(".0"):
        valor = valor[:-2]

    return re.sub(r"\D", "", valor)


def normalizar_codigo(valor):
    return re.sub(
        r"\s+",
        "",
        str(valor or "").strip()
    ).upper()


def serializar(valor):
    return json.dumps(
        valor,
        ensure_ascii=False,
        default=str
    )


def cargar_cliente_reinfo():

    if not MODULO_REINFO.exists():
        raise FileNotFoundError(
            f"No existe el módulo REINFO: {MODULO_REINFO}"
        )

    spec = importlib.util.spec_from_file_location(
        "reinfo_portal_matriz",
        MODULO_REINFO
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "No se pudo cargar el módulo REINFO."
        )

    modulo = importlib.util.module_from_spec(spec)

    sys.modules[spec.name] = modulo

    spec.loader.exec_module(modulo)

    funcion = getattr(
        modulo,
        "consultar_reinfo_portal",
        None
    )

    if not callable(funcion):
        raise RuntimeError(
            "No se encontró consultar_reinfo_portal."
        )

    return funcion


def leer_pares_sqlite(db):

    uri = (
        f"file:{db.resolve().as_posix()}?mode=ro"
    )

    con = sqlite3.connect(uri, uri=True)

    try:

        integridad = con.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integridad != "ok":
            raise RuntimeError(
                f"SQLite no está íntegra: {integridad}"
            )

        filas = con.execute("""
            SELECT DISTINCT
                TRIM(ruc),
                TRIM(codigo_actividad)
            FROM registros
            WHERE TRIM(COALESCE(ruc, '')) <> ''
              AND TRIM(COALESCE(codigo_actividad, '')) <> ''
            ORDER BY ruc, codigo_actividad
        """).fetchall()

    finally:
        con.close()

    return {
        (
            normalizar_ruc(ruc),
            normalizar_codigo(codigo)
        )
        for ruc, codigo in filas
        if normalizar_ruc(ruc)
        and normalizar_codigo(codigo)
    }


def leer_pares_csv(archivo):

    if not archivo.exists():
        raise FileNotFoundError(archivo)

    with archivo.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        muestra = f.read(4096)
        f.seek(0)

        try:
            dialecto = csv.Sniffer().sniff(
                muestra,
                delimiters=",;\t|"
            )
        except csv.Error:
            dialecto = csv.excel

        lector = csv.DictReader(
            f,
            dialect=dialecto
        )

        if not lector.fieldnames:
            raise ValueError(
                "El CSV no contiene encabezados."
            )

        encabezados = {
            str(h).strip().lower(): h
            for h in lector.fieldnames
            if h
        }

        if (
            "ruc" not in encabezados
            or "codigo_actividad" not in encabezados
        ):
            raise ValueError(
                "El CSV debe tener las columnas "
                "'ruc' y 'codigo_actividad'. "
                f"Columnas detectadas: {lector.fieldnames}"
            )

        pares = set()

        for fila in lector:

            ruc = normalizar_ruc(
                fila.get(encabezados["ruc"])
            )

            codigo = normalizar_codigo(
                fila.get(encabezados["codigo_actividad"])
            )

            if ruc and codigo:
                pares.add((ruc, codigo))

    return pares


def cargar_checkpoint():

    resultados = {}

    if not CHECKPOINT.exists():
        return resultados

    with CHECKPOINT.open(
        "r",
        encoding="utf-8"
    ) as f:

        for numero, linea in enumerate(f, 1):

            if not linea.strip():
                continue

            try:
                registro = json.loads(linea)
            except json.JSONDecodeError:
                print(
                    f"AVISO: línea inválida en checkpoint: {numero}"
                )
                continue

            ruc = normalizar_ruc(
                registro.get("ruc_consultado")
            )

            if ruc:
                respuesta = registro.get("respuesta") or {}
                filas = respuesta.get(
                    "registros_originales",
                    respuesta.get("registros", [])
                )

                if not isinstance(filas, list):
                    filas = []

                if registro.get("estado") == "COMPLETA":
                    total = respuesta.get("total_resultados_portal")
                    ruc_ajeno = any(
                        normalizar_ruc(fila.get("ruc")) != ruc
                        for fila in filas
                        if isinstance(fila, dict)
                    )

                    if (
                        total is None
                        or len(filas) != total
                        or ruc_ajeno
                    ):
                        registro["estado"] = "PARCIAL"
                        registro["validacion_checkpoint"] = (
                            "RECLASIFICADO_POR_VALIDACION_DE_INTEGRIDAD"
                        )

                resultados[ruc] = registro

    return resultados


def guardar_checkpoint(registro):

    CHECKPOINT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with CHECKPOINT.open(
        "a",
        encoding="utf-8",
        newline="\n"
    ) as f:

        f.write(serializar(registro) + "\n")
        f.flush()


def exportar_csv(archivo, filas):

    columnas = sorted({
        clave
        for fila in filas
        for clave in fila
    })

    if not columnas:
        columnas = ["resultado"]

    with archivo.open(
        "w",
        encoding="utf-8-sig",
        newline=""
    ) as f:

        escritor = csv.DictWriter(
            f,
            fieldnames=columnas,
            extrasaction="ignore"
        )

        escritor.writeheader()

        for fila in filas:

            salida = {}

            for clave, valor in fila.items():

                if isinstance(valor, (dict, list)):
                    salida[clave] = serializar(valor)
                else:
                    salida[clave] = valor

            escritor.writerow(salida)


def ejecutar_consultas(
    rucs,
    consultar,
    pausa,
    reintentos,
    reintentar_parciales
):

    checkpoint = cargar_checkpoint()

    pendientes = []

    for ruc in rucs:

        anterior = checkpoint.get(ruc)

        if anterior:

            estado = anterior.get("estado")

            if estado == "COMPLETA":
                continue

            if (
                estado == "PARCIAL"
                and not reintentar_parciales
            ):
                continue

        pendientes.append(ruc)

    print("\nRUC identificados:", len(rucs))
    print("Consultas pendientes:", len(pendientes))
    print("Consultas completas previas:",
          sum(
              1 for r in rucs
              if checkpoint.get(r, {}).get("estado") == "COMPLETA"
          ))

    for indice, ruc in enumerate(pendientes, 1):

        print(
            f"\n[{indice}/{len(pendientes)}] "
            f"Consultando RUC: {ruc}"
        )

        for intento in range(1, reintentos + 2):

            try:

                respuesta = consultar(
                    "RUC",
                    ruc
                )

                if not isinstance(respuesta, dict):
                    raise TypeError(
                        "El portal devolvió una respuesta inesperada."
                    )

                completa = bool(
                    respuesta.get("resultados_completos")
                )

                estado = (
                    "COMPLETA"
                    if completa
                    else "PARCIAL"
                )

                guardar_checkpoint({
                    "fecha_registro": fecha_actual(),
                    "ruc_consultado": ruc,
                    "intento": intento,
                    "estado": estado,
                    "respuesta": respuesta
                })

                logging.info(
                    "RUC=%s ESTADO=%s OBTENIDOS=%s TOTAL=%s",
                    ruc, estado,
                    respuesta.get("resultados_obtenidos"),
                    respuesta.get("total_resultados_portal")
                )

                print(
                    "Estado:",
                    estado,
                    "| Resultados:",
                    respuesta.get("resultados_obtenidos"),
                    "| Total portal:",
                    respuesta.get("total_resultados_portal")
                )

                if completa:
                    break

                if intento <= reintentos:
                    time.sleep(pausa * intento)

            except Exception as error:

                guardar_checkpoint({
                    "fecha_registro": fecha_actual(),
                    "ruc_consultado": ruc,
                    "intento": intento,
                    "estado": "ERROR",
                    "error": str(error),
                    "traceback": traceback.format_exc()
                })

                logging.exception(
                    "FALLO RUC=%s INTENTO=%s: %s",
                    ruc, intento, error
                )

                print(
                    "ERROR:",
                    type(error).__name__,
                    str(error)
                )

                if intento <= reintentos:
                    time.sleep(pausa * intento)

        if indice < len(pendientes):
            time.sleep(pausa)


def generar_auditoria(pares, carpeta):

    checkpoint = cargar_checkpoint()

    esperados = {}

    for ruc, codigo in pares:
        esperados.setdefault(ruc, set()).add(codigo)

    estados = []
    resultados_portal = []
    coincidencias = []
    pendientes = []
    adicionales = []
    anomalos = []

    for ruc in sorted(esperados):

        registro = checkpoint.get(ruc)

        if not registro:

            estado = "SIN_RESPUESTA"
            respuesta = {}

        else:

            estado = registro.get("estado", "ERROR")
            respuesta = registro.get("respuesta") or {}

        registros = respuesta.get(
            "registros_originales",
            respuesta.get("registros", [])
        )

        if not isinstance(registros, list):
            registros = []

        ruc_ajeno = any(
            isinstance(fila, dict)
            and normalizar_ruc(fila.get("ruc")) != ruc
            for fila in registros
        )

        total_portal = respuesta.get("total_resultados_portal")
        total_coincide = (
            total_portal is not None
            and len(registros) == total_portal
        )

        if estado == "COMPLETA" and (
            not total_coincide or ruc_ajeno
        ):
            estado = "PARCIAL"

        estados.append({
            "ruc": ruc,
            "estado": estado,
            "fecha_consulta": respuesta.get("fecha_consulta"),
            "total_resultados_portal":
                respuesta.get("total_resultados_portal"),
            "resultados_obtenidos":
                respuesta.get("resultados_obtenidos"),
            "paginas_consultadas":
                respuesta.get("paginas_consultadas"),
            "paginas_totales":
                respuesta.get("paginas_totales"),
            "resultados_completos":
                respuesta.get("resultados_completos"),
            "hash_sha256":
                respuesta.get("hash_sha256"),
            "mensaje_portal":
                respuesta.get("mensaje_portal"),
            "error":
                registro.get("error") if registro else None
        })

        codigos_encontrados = set()

        for original in registros:

            if not isinstance(original, dict):
                continue

            fila = dict(original)

            fila["ruc_consultado"] = ruc
            fila["estado_consulta"] = estado
            fila["hash_respuesta"] = respuesta.get(
                "hash_sha256"
            )

            resultados_portal.append(fila)

            ruc_resultado = normalizar_ruc(
                original.get("ruc")
            )

            codigo_resultado = normalizar_codigo(
                original.get("id_unidad")
            )

            if ruc_resultado != ruc:
                anomalos.append({
                    "ruc_consultado": ruc,
                    "ruc_recibido": ruc_resultado,
                    "id_unidad": codigo_resultado,
                    "nombre_derecho": original.get("nombre_derecho"),
                    "declarante": original.get("declarante"),
                    "estado_reinfo": original.get("estado"),
                    "motivo": "RUC_RESULTADO_DIFERENTE_AL_CONSULTADO",
                    "estado_consulta": estado,
                    "hash_sha256": respuesta.get("hash_sha256")
                })
                continue

            if estado == "COMPLETA":

                if codigo_resultado in esperados[ruc]:

                    codigos_encontrados.add(
                        codigo_resultado
                    )

                    coincidencias.append({
                        "ruc": ruc,
                        "codigo_actividad": codigo_resultado,
                        "nombre_derecho":
                            original.get("nombre_derecho"),
                        "declarante":
                            original.get("declarante"),
                        "departamento":
                            original.get("departamento"),
                        "provincia":
                            original.get("provincia"),
                        "distrito":
                            original.get("distrito"),
                        "estado_reinfo":
                            original.get("estado"),
                        "numero_fila_portal":
                            original.get("numero_fila_portal"),
                        "fecha_consulta":
                            respuesta.get("fecha_consulta"),
                        "hash_sha256":
                            respuesta.get("hash_sha256")
                    })

                else:

                    adicionales.append({
                        "ruc": ruc,
                        "id_unidad": codigo_resultado,
                        "nombre_derecho":
                            original.get("nombre_derecho"),
                        "declarante":
                            original.get("declarante"),
                        "estado_reinfo":
                            original.get("estado")
                    })

        for codigo in sorted(esperados[ruc]):

            if estado == "COMPLETA":

                if codigo not in codigos_encontrados:

                    pendientes.append({
                        "ruc": ruc,
                        "codigo_actividad": codigo,
                        "motivo":
                            "NO_ENCONTRADO_EN_CONSULTA_COMPLETA"
                    })

            else:

                pendientes.append({
                    "ruc": ruc,
                    "codigo_actividad": codigo,
                    "motivo":
                        f"CONSULTA_{estado}_NO_CONCLUYENTE"
                })

    # Consolidar coincidencias únicas por par exacto.
    unicas = {}

    for fila in coincidencias:

        clave = (
            fila["ruc"],
            fila["codigo_actividad"]
        )

        unicas.setdefault(clave, fila)

    exportar_csv(
        carpeta / "01_estado_consultas.csv",
        estados
    )

    exportar_csv(
        carpeta / "02_resultados_originales_portal.csv",
        resultados_portal
    )

    exportar_csv(
        carpeta / "03_coincidencias_exactas.csv",
        list(unicas.values())
    )

    exportar_csv(
        carpeta / "04_pares_pendientes.csv",
        pendientes
    )

    exportar_csv(
        carpeta / "05_resultados_adicionales.csv",
        adicionales
    )

    exportar_csv(
        carpeta / "06_resultados_anomalos.csv",
        anomalos
    )

    conteo = {}

    for fila in estados:
        estado = fila["estado"]
        conteo[estado] = conteo.get(estado, 0) + 1

    resumen = {
        "fecha_ejecucion": fecha_actual(),
        "pares_esperados": len(pares),
        "ruc_unicos": len(esperados),
        "estados": conteo,
        "resultados_portal": len(resultados_portal),
        "coincidencias_exactas_unicas": len(unicas),
        "pares_pendientes": len(pendientes),
        "resultados_adicionales": len(adicionales),
        "sqlite_modificada": False
    }

    (carpeta / "resumen.json").write_text(
        json.dumps(
            resumen,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("\n========================================")
    print("RESUMEN DE AUDITORÍA REINFO")
    print("========================================")
    print(json.dumps(
        resumen,
        ensure_ascii=False,
        indent=2
    ))


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--source",
        choices=["sqlite", "csv"],
        default="sqlite"
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DB_DEFAULT
    )

    parser.add_argument(
        "--csv",
        type=Path
    )

    parser.add_argument(
        "--pause",
        type=float,
        default=2.0
    )

    parser.add_argument(
        "--retries",
        type=int,
        default=2
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=0
    )

    parser.add_argument(
        "--retry-partials",
        action="store_true"
    )

    args = parser.parse_args()

    if args.pause < 0 or args.retries < 0:
        parser.error(
            "La pausa y los reintentos no pueden ser negativos."
        )

    SALIDA.mkdir(
        parents=True,
        exist_ok=True
    )

    logging.basicConfig(
        filename=str(LOG_FILE),
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        encoding="utf-8"
    )

    if args.source == "sqlite":

        pares = leer_pares_sqlite(args.db)

    else:

        if not args.csv:
            parser.error(
                "Debes indicar --csv cuando uses --source csv."
            )

        pares = leer_pares_csv(args.csv)

    rucs = sorted({
        ruc for ruc, codigo in pares
    })

    if args.limit:

        rucs = rucs[:args.limit]

        pares = {
            (ruc, codigo)
            for ruc, codigo in pares
            if ruc in set(rucs)
        }

    if not rucs:
        raise RuntimeError(
            "No se encontraron RUC para consultar."
        )

    carpeta = SALIDA / (
        "auditoria_" +
        datetime.now().strftime("%Y%m%d_%H%M%S")
    )

    carpeta.mkdir(
        parents=True,
        exist_ok=True
    )

    print("========================================")
    print("CONSULTA MASIVA REINFO")
    print("========================================")
    print("Origen:", args.source)
    print("Pares:", len(pares))
    print("RUC únicos:", len(rucs))
    print("Pausa:", args.pause)
    print("Reintentos:", args.retries)
    print("Checkpoint:", CHECKPOINT)

    consultar = cargar_cliente_reinfo()

    ejecutar_consultas(
        rucs=rucs,
        consultar=consultar,
        pausa=args.pause,
        reintentos=args.retries,
        reintentar_parciales=args.retry_partials
    )

    generar_auditoria(
        pares=pares,
        carpeta=carpeta
    )

    print("\nCarpeta de resultados:")
    print(carpeta.resolve())

    print("\nSQLite NO fue modificada.")


if __name__ == "__main__":
    main()
