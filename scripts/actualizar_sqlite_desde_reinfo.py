from pathlib import Path
from datetime import datetime
from collections import defaultdict
import sqlite3
import csv
import re
import time
import traceback

from reinfo_portal_seguro import consultar_reinfo_portal

BASE = Path(".")
DB = BASE / "database" / "matriz_dgaam.db"

FECHA = datetime.now().strftime("%Y%m%d_%H%M%S")
SALIDA = BASE / "datos" / "procesados" / "reinfo_masivo" / f"actualizacion_sqlite_{FECHA}"
SALIDA.mkdir(parents=True, exist_ok=True)

BACKUP_DIR = BASE / "respaldos" / f"antes_reinfo_sqlite_{FECHA}"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
BACKUP = BACKUP_DIR / "matriz_dgaam_antes.db"

# Campos que REINFO puede completar.
MAPEO = {
    "nombre_derecho": "actividad",
    "departamento": "departamento",
    "provincia": "provincia",
    "distrito": "distrito",
    "declarante": "administrado",
}

VALORES_VACIOS = ("", "-", "--", "null", "none", "nan", "nat")

def limpiar(valor):
    if valor is None:
        return ""
    valor = str(valor).strip()
    if valor.lower() in VALORES_VACIOS:
        return ""
    return valor

def es_vacio_sql(valor):
    return (
        valor is None
        or str(valor).strip().lower() in VALORES_VACIOS
    )

def normalizar_ruc(valor):
    return re.sub(r"\D", "", limpiar(valor))

def normalizar_codigo(valor):
    return limpiar(valor).upper()

def guardar_csv(ruta, filas, columnas):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)

def main():
    if not DB.exists():
        raise FileNotFoundError(f"No existe la base: {DB}")

    con = sqlite3.connect(DB, timeout=120)
    con.row_factory = sqlite3.Row

    auditoria = []
    consultas_log = []
    errores = []
    omisiones = []

    try:
        columnas_db = {
            x["name"] for x in con.execute("PRAGMA table_info(registros)")
        }

        requeridas = {
            "id", "ruc", "codigo_actividad",
            "actividad", "departamento", "provincia",
            "distrito", "administrado",
        }

        faltantes = requeridas - columnas_db
        if faltantes:
            raise RuntimeError(
                "Faltan columnas: " + ", ".join(sorted(faltantes))
            )

        # Respaldo íntegro antes de modificar.
        backup_con = sqlite3.connect(BACKUP)
        con.backup(backup_con)
        backup_con.close()
        print("Respaldo creado:", BACKUP)

        registros = con.execute("""
            SELECT id, ruc, codigo_actividad,
                   actividad, departamento, provincia,
                   distrito, administrado
            FROM registros
        """).fetchall()

        # Consultar todos los RUC válidos, incluso si el registro
        # aparentemente no tiene campos vacíos.
        por_ruc = defaultdict(list)

        for fila in registros:
            ruc = normalizar_ruc(fila["ruc"])
            codigo = normalizar_codigo(fila["codigo_actividad"])

            if len(ruc) != 11:
                omisiones.append({
                    "id": fila["id"],
                    "ruc": fila["ruc"],
                    "codigo_actividad": fila["codigo_actividad"],
                    "motivo": "RUC ausente o no válido",
                })
                continue

            if not codigo:
                omisiones.append({
                    "id": fila["id"],
                    "ruc": ruc,
                    "codigo_actividad": fila["codigo_actividad"],
                    "motivo": "ID_UNIDAD / codigo_actividad vacío",
                })
                continue

            por_ruc[ruc].append(fila)

        print("Registros SQLite:", len(registros))
        print("RUC únicos que se consultarán:", len(por_ruc))
        print("Se consultarán todos los RUC válidos.")

        con.execute("BEGIN IMMEDIATE")

        total_completas = 0
        total_incompletas = 0
        total_coincidencias = 0
        total_registros_modificados = 0
        total_campos = 0

        for indice, (ruc, filas_ruc) in enumerate(por_ruc.items(), 1):
            print(
                f"[{indice}/{len(por_ruc)}] REINFO RUC {ruc}",
                flush=True
            )

            try:
                respuesta = consultar_reinfo_portal("RUC", ruc)

                completa = respuesta.get("resultados_completos") is True
                resultados = respuesta.get("registros", [])

                consultas_log.append({
                    "ruc": ruc,
                    "registros_matriz": len(filas_ruc),
                    "resultados_validos": len(resultados),
                    "consulta_completa": completa,
                    "motivo": ";".join(
                        respuesta.get("motivo_incompletitud", [])
                    ),
                    "fecha": respuesta.get("fecha_consulta", ""),
                    "hash": respuesta.get("hash_sha256", ""),
                    "resultado": "COMPLETA" if completa else "INCOMPLETA",
                })

                # Una consulta incompleta nunca genera actualizaciones.
                if not completa:
                    total_incompletas += 1
                    continue

                total_completas += 1

                # Agrupar por ID_UNIDAD y comprobar consistencia.
                por_codigo = defaultdict(list)

                for dato in resultados:
                    ruc_portal = normalizar_ruc(dato.get("ruc"))
                    codigo_portal = normalizar_codigo(dato.get("id_unidad"))

                    if ruc_portal != ruc or not codigo_portal:
                        continue

                    payload = {
                        destino: limpiar(dato.get(origen))
                        for origen, destino in MAPEO.items()
                    }

                    if any(payload.values()):
                        por_codigo[codigo_portal].append(payload)

                validados = {}

                for codigo, opciones in por_codigo.items():
                    versiones = {
                        tuple(sorted(x.items())) for x in opciones
                    }

                    if len(versiones) == 1:
                        validados[codigo] = opciones[0]
                    else:
                        errores.append(
                            f"RUC {ruc} | ID_UNIDAD {codigo}: "
                            "respuestas contradictorias; no se asignó."
                        )

                for fila in filas_ruc:
                    codigo = normalizar_codigo(fila["codigo_actividad"])

                    # Coincidencia exacta del RUC y del ID_UNIDAD.
                    if codigo not in validados:
                        continue

                    total_coincidencias += 1
                    payload = validados[codigo]
                    cambios_registro = 0

                    for campo, valor_nuevo in payload.items():
                        if not valor_nuevo:
                            continue

                        # Se completa únicamente si SQLite contiene
                        # NULL, cadena vacía, espacios o marcador vacío.
                        cursor = con.execute(
                            f'''
                            UPDATE registros
                            SET "{campo}" = ?
                            WHERE id = ?
                              AND (
                                "{campo}" IS NULL
                                OR LOWER(TRIM(CAST("{campo}" AS TEXT)))
                                   IN ('', '-', '--', 'null', 'none', 'nan', 'nat')
                              )
                            ''',
                            (valor_nuevo, fila["id"])
                        )

                        if cursor.rowcount:
                            cambios_registro += 1
                            total_campos += 1

                            auditoria.append({
                                "id": fila["id"],
                                "ruc": ruc,
                                "codigo_actividad": codigo,
                                "campo": campo,
                                "valor_anterior": limpiar(fila[campo]),
                                "valor_nuevo": valor_nuevo,
                                "criterio": "RUC + ID_UNIDAD EXACTOS",
                                "fuente": "PORTAL REINFO",
                                "fecha_consulta": respuesta.get("fecha_consulta", ""),
                            })

                    if cambios_registro:
                        total_registros_modificados += 1

            except Exception:
                detalle = traceback.format_exc()
                errores.append(f"RUC {ruc}\n{detalle}")
                consultas_log.append({
                    "ruc": ruc,
                    "registros_matriz": len(filas_ruc),
                    "resultados_validos": 0,
                    "consulta_completa": False,
                    "motivo": "ERROR DE CONSULTA",
                    "fecha": "",
                    "hash": "",
                    "resultado": "ERROR",
                })
                print("  Error. Se continúa con el siguiente RUC.")

            time.sleep(0.35)

        con.commit()

        guardar_csv(
            SALIDA / "01_campos_actualizados.csv",
            auditoria,
            [
                "id", "ruc", "codigo_actividad", "campo",
                "valor_anterior", "valor_nuevo", "criterio",
                "fuente", "fecha_consulta",
            ],
        )

        guardar_csv(
            SALIDA / "02_consultas_portal.csv",
            consultas_log,
            [
                "ruc", "registros_matriz", "resultados_validos",
                "consulta_completa", "motivo", "fecha", "hash", "resultado",
            ],
        )

        guardar_csv(
            SALIDA / "03_omisiones.csv",
            omisiones,
            ["id", "ruc", "codigo_actividad", "motivo"],
        )

        with open(SALIDA / "04_errores.log", "w", encoding="utf-8") as f:
            for error in errores:
                f.write(str(error) + "\n\n")

        resumen = [
            "ACTUALIZACION SQLITE - REINFO",
            f"Fecha: {FECHA}",
            f"Registros revisados: {len(registros)}",
            f"RUC consultados: {len(por_ruc)}",
            f"Consultas completas: {total_completas}",
            f"Consultas incompletas: {total_incompletas}",
            f"Coincidencias exactas RUC + ID_UNIDAD: {total_coincidencias}",
            f"Registros modificados: {total_registros_modificados}",
            f"Campos completados: {total_campos}",
            f"Errores: {len(errores)}",
            f"Registros omitidos por falta de clave: {len(omisiones)}",
            f"Respaldo: {BACKUP}",
        ]

        (SALIDA / "resumen.txt").write_text(
            "\n".join(resumen), encoding="utf-8"
        )

        print("\n" + "=" * 70)
        print("ACTUALIZACION FINALIZADA")
        print("=" * 70)
        for linea in resumen:
            print(linea)
        print("Resultados:", SALIDA)

    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

if __name__ == "__main__":
    try:
        main()
    except Exception:
        ruta = BASE / "datos" / "procesados" / "reinfo_masivo" / "error_actualizacion_sqlite.log"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "a", encoding="utf-8") as f:
            f.write("\n" + datetime.now().isoformat() + "\n")
            f.write(traceback.format_exc())
        print("ERROR GENERAL. Revisar:", ruta)
        raise
