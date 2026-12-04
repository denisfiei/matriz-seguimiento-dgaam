# -*- coding: utf-8 -*-
from pathlib import Path
from datetime import datetime
import sqlite3
import importlib.util
import sys
import json
import csv
import re
import time
import shutil
import logging
import traceback

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "database" / "matriz_dgaam.db"
MODULO = BASE / "scripts" / "reinfo_portal_seguro.py"

SALIDA = BASE / "datos" / "procesados" / "reinfo_actualizacion"
CHECKPOINT = SALIDA / "checkpoint_geografia.jsonl"
PAUSA = 2
REINTENTOS = 2

CAMPOS = ("departamento", "provincia", "distrito")


def normalizar(valor):
    return re.sub(r"\s+", "", str(valor or "").strip()).upper()


def vacio(valor):
    return valor is None or not str(valor).strip()


def cargar_cliente():
    if not MODULO.exists():
        raise FileNotFoundError(f"No existe: {MODULO}")

    spec = importlib.util.spec_from_file_location(
        "cliente_reinfo_geografia", MODULO
    )
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)

    funcion = getattr(modulo, "consultar_reinfo_portal", None)
    if not callable(funcion):
        raise RuntimeError(
            "No existe la función consultar_reinfo_portal"
        )
    return funcion


def cargar_checkpoint():
    datos = {}
    if not CHECKPOINT.exists():
        return datos

    with CHECKPOINT.open("r", encoding="utf-8") as archivo:
        for linea in archivo:
            try:
                item = json.loads(linea)
                ruc = item.get("ruc")
                if ruc and item.get("estado") == "COMPLETA":
                    datos[ruc] = item.get("respuesta", {})
            except Exception:
                continue
    return datos


def guardar_checkpoint(ruc, estado, respuesta=None, error=None):
    CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)
    item = {
        "fecha": datetime.now().astimezone().isoformat(),
        "ruc": ruc,
        "estado": estado,
        "respuesta": respuesta,
        "error": error
    }
    with CHECKPOINT.open("a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
        archivo.flush()


def consultar_ruc(consultar, ruc):
    ultimo_error = None

    for intento in range(1, REINTENTOS + 2):
        try:
            respuesta = consultar("RUC", ruc)

            if not isinstance(respuesta, dict):
                raise TypeError("Respuesta del portal no válida")

            if not respuesta.get("resultados_completos"):
                raise RuntimeError(
                    "Consulta incompleta: el portal no confirmó "
                    "que se recuperaron todos los resultados"
                )

            filas = respuesta.get(
                "registros_originales",
                respuesta.get("registros", [])
            )

            if not isinstance(filas, list):
                raise TypeError("La lista de resultados del portal no es válida")

            # Evitar incorporar respuestas de otro RUC.
            filas_validas = []
            for fila in filas:
                if not isinstance(fila, dict):
                    continue
                if normalizar(fila.get("ruc")) == ruc:
                    filas_validas.append(fila)

            respuesta["_filas_validas"] = filas_validas
            guardar_checkpoint(ruc, "COMPLETA", respuesta)
            return respuesta

        except Exception as error:
            ultimo_error = f"{type(error).__name__}: {error}"
            logging.exception(
                "Error consultando RUC %s, intento %s",
                ruc, intento
            )
            if intento <= REINTENTOS:
                time.sleep(PAUSA * intento)

    guardar_checkpoint(ruc, "ERROR", error=ultimo_error)
    return None


def obtener_unidades_vigentes(respuesta):
    filas = respuesta.get("_filas_validas", [])
    unidades = {}

    for fila in filas:
        if normalizar(fila.get("estado")) != "VIGENTE":
            continue

        codigo = normalizar(fila.get("id_unidad"))
        if not codigo:
            continue

        # Una entrada por código de unidad.
        unidades[codigo] = fila

    return unidades


def elegir_unidad(registro, unidades):
    if not unidades:
        return None, "SIN UNIDAD VIGENTE"

    if len(unidades) == 1:
        return next(iter(unidades.values())), "UNIDAD VIGENTE UNICA"

    codigo_matriz = normalizar(registro["codigo_actividad"])

    if codigo_matriz and codigo_matriz in unidades:
        return unidades[codigo_matriz], "COINCIDENCIA POR CODIGO DE ACTIVIDAD"

    return None, "VARIAS UNIDADES VIGENTES SIN IDENTIFICACION"


def main():
    SALIDA.mkdir(parents=True, exist_ok=True)

    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    logging.basicConfig(
        filename=str(SALIDA / "ejecucion_reinfo.log"),
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        encoding="utf-8"
    )

    if not DB.exists():
        raise FileNotFoundError(DB)

    if not CHECKPOINT.exists():
        CHECKPOINT.touch()

    # Leer registros pendientes de la matriz.
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    pendientes = con.execute("""
        SELECT
            id,
            tipo_documento,
            solicitud_numero,
            ruc,
            codigo_actividad,
            departamento,
            provincia,
            distrito
        FROM registros
        WHERE UPPER(TRIM(tipo_documento)) IN ('RD', 'AD')
          AND (departamento IS NULL OR TRIM(departamento) = '')
          AND ruc IS NOT NULL
          AND TRIM(ruc) <> ''
        ORDER BY id
    """).fetchall()

    con.close()

    print("\n========== ACTUALIZACION REINFO EN VIVO ==========")
    print("Registros pendientes RD/AD:", len(pendientes))

    if not pendientes:
        print("No hay registros pendientes.")
        return

    # RUC únicos: una consulta por RUC, no una por cada fila.
    rucs = sorted({
        re.sub(r"\D", "", str(f["ruc"] or ""))
        for f in pendientes
        if re.sub(r"\D", "", str(f["ruc"] or ""))
    })

    print("RUC únicos para consultar:", len(rucs))

    consultar = cargar_cliente()
    checkpoint = cargar_checkpoint()
    respuestas = {}

    for indice, ruc in enumerate(rucs, 1):
        if ruc in checkpoint:
            respuestas[ruc] = checkpoint[ruc]
            print(f"[{indice}/{len(rucs)}] RUC {ruc}: resultado recuperado del checkpoint")
            continue

        print(f"[{indice}/{len(rucs)}] Consultando REINFO: {ruc}")

        respuesta = consultar_ruc(consultar, ruc)

        if respuesta is not None:
            respuestas[ruc] = respuesta
            print(
                "  Resultados portal:",
                respuesta.get("resultados_obtenidos"),
                "| Total:",
                respuesta.get("total_resultados_portal")
            )
        else:
            print("  ERROR: consulta no completada")

        time.sleep(PAUSA)

    # Preparar las actualizaciones con la información del portal.
    actualizaciones = []
    auditoria = []

    for registro in pendientes:
        ruc = re.sub(r"\D", "", str(registro["ruc"] or ""))
        respuesta = respuestas.get(ruc)

        base_log = {
            "id": registro["id"],
            "tipo_documento": registro["tipo_documento"],
            "vuf_referencia": registro["solicitud_numero"],
            "ruc": ruc,
            "codigo_actividad_matriz": registro["codigo_actividad"]
        }

        if respuesta is None:
            auditoria.append({
                **base_log,
                "resultado": "ERROR DE CONSULTA",
                "detalle": "No se pudo obtener una respuesta completa del portal"
            })
            continue

        unidades = obtener_unidades_vigentes(respuesta)
        unidad, motivo = elegir_unidad(registro, unidades)

        if unidad is None:
            auditoria.append({
                **base_log,
                "resultado": motivo,
                "detalle": "Unidades vigentes: " + ", ".join(unidades.keys())
            })
            continue

        valores = {}
        for campo in CAMPOS:
            valor = unidad.get(campo)
            if vacio(registro[campo]) and not vacio(valor):
                valores[campo] = str(valor).strip()

        if not valores:
            auditoria.append({
                **base_log,
                "resultado": "SIN DATOS GEOGRAFICOS PARA COMPLETAR",
                "detalle": f"Unidad {unidad.get('id_unidad')}"
            })
            continue

        actualizaciones.append({
            "id": registro["id"],
            "valores": valores,
            "unidad": unidad
        })

        auditoria.append({
            **base_log,
            "resultado": "LISTO PARA ACTUALIZAR",
            "unidad_reinfo": unidad.get("id_unidad"),
            "nombre_derecho": unidad.get("nombre_derecho"),
            "departamento_reinfo": unidad.get("departamento"),
            "provincia_reinfo": unidad.get("provincia"),
            "distrito_reinfo": unidad.get("distrito"),
            "campos": ", ".join(valores.keys())
        })

    # Respaldo previo a la modificación de SQLite.
    respaldo_dir = BASE / "respaldos" / f"antes_actualizacion_reinfo_vivo_{marca}"
    respaldo_dir.mkdir(parents=True, exist_ok=True)
    respaldo = respaldo_dir / "matriz_dgaam_antes.db"

    origen = sqlite3.connect(DB)
    destino = sqlite3.connect(respaldo)
    origen.backup(destino)
    destino.close()
    origen.close()

    # Actualizar solo campos que continúen vacíos.
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    total_registros = 0
    total_campos = 0

    try:
        con.execute("BEGIN IMMEDIATE")

        for item in actualizaciones:
            cambios = []

            for campo, valor in item["valores"].items():
                cursor = con.execute(
                    f"""
                    UPDATE registros
                    SET {campo} = ?
                    WHERE id = ?
                      AND ({campo} IS NULL OR TRIM({campo}) = '')
                    """,
                    (valor, item["id"])
                )
                if cursor.rowcount:
                    cambios.append(campo)
                    total_campos += 1

            if cambios:
                total_registros += 1

            for fila in auditoria:
                if fila["id"] == item["id"]:
                    fila["resultado"] = (
                        "ACTUALIZADO" if cambios else "SIN CAMBIOS"
                    )
                    fila["campos_actualizados"] = ", ".join(cambios)
                    break

        con.commit()

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()

    # Log CSV de todos los registros procesados.
    archivo_log = SALIDA / f"resultado_reinfo_{marca}.csv"

    columnas = sorted({
        clave for fila in auditoria for clave in fila
    })

    with archivo_log.open(
        "w", newline="", encoding="utf-8-sig"
    ) as archivo:
        escritor = csv.DictWriter(
            archivo,
            fieldnames=columnas,
            extrasaction="ignore"
        )
        escritor.writeheader()
        escritor.writerows(auditoria)

    # Resumen
    conteo = {}
    for fila in auditoria:
        estado = fila["resultado"]
        conteo[estado] = conteo.get(estado, 0) + 1

    print("\n========== RESULTADO FINAL ==========")
    print("Registros analizados:", len(pendientes))
    print("RUC consultados:", len(rucs))
    print("Registros actualizados:", total_registros)
    print("Campos geográficos completados:", total_campos)
    print("Respaldo:", respaldo)
    print("Log:", archivo_log)
    print("\nDetalle:")
    for estado, cantidad in sorted(conteo.items()):
        print(f"  {estado}: {cantidad}")


if __name__ == "__main__":
    main()
