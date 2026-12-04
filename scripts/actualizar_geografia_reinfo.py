from pathlib import Path
from datetime import datetime
import sqlite3
import shutil
import csv

BASE = Path.cwd()
DB = BASE / "database" / "matriz_dgaam.db"
FECHA = datetime.now().strftime("%Y%m%d_%H%M%S")

def normalizar(valor):
    return str(valor or "").strip().upper()

def vacio(valor):
    return valor is None or not str(valor).strip()

if not DB.exists():
    raise FileNotFoundError(f"No existe la base de datos: {DB}")

# Respaldo
directorio_respaldo = BASE / "respaldos" / f"antes_actualizar_reinfo_{FECHA}"
directorio_respaldo.mkdir(parents=True, exist_ok=True)
respaldo = directorio_respaldo / "matriz_dgaam_antes.db"
shutil.copy2(DB, respaldo)

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row

auditoria = []
actualizados = 0
campos_actualizados = 0

try:
    conn.execute("BEGIN IMMEDIATE")

    # Registros RD y AD con departamento vacío
    pendientes = conn.execute("""
        SELECT id, tipo_documento, solicitud_numero, ruc,
               departamento, provincia, distrito
        FROM registros
        WHERE UPPER(TRIM(tipo_documento)) IN ('RD', 'AD')
          AND (departamento IS NULL OR TRIM(departamento) = '')
          AND ruc IS NOT NULL
          AND TRIM(ruc) <> ''
    """).fetchall()

    # Cargar REINFO vigente
    reinfo = conn.execute("""
        SELECT ruc, id_unidad, nombre_derecho,
               departamento, provincia, distrito, estado
        FROM reinfo_registros
        WHERE UPPER(TRIM(estado)) = 'VIGENTE'
          AND ruc IS NOT NULL
          AND TRIM(ruc) <> ''
    """).fetchall()

    por_ruc = {}
    for fila in reinfo:
        ruc = normalizar(fila["ruc"])
        por_ruc.setdefault(ruc, []).append(dict(fila))

    # Procesar cada registro pendiente
    for registro in pendientes:
        ruc = normalizar(registro["ruc"])
        opciones = por_ruc.get(ruc, [])

        if not opciones:
            auditoria.append({
                "id": registro["id"],
                "tipo_documento": registro["tipo_documento"],
                "vuf_referencia": registro["solicitud_numero"],
                "ruc": ruc,
                "resultado": "SIN COINCIDENCIA VIGENTE",
                "detalle": "No hay resultados VIGENTES para el RUC"
            })
            continue

        # Eliminar duplicados de la misma unidad
        unidades = {}
        for opcion in opciones:
            codigo = normalizar(opcion["id_unidad"])
            if codigo:
                unidades[codigo] = opcion

        opciones = list(unidades.values())

        # Si hay varias unidades, intentar usar provincia/distrito
        if len(opciones) > 1:
            filtradas = []
            for opcion in opciones:
                coincide = True

                for campo in ("provincia", "distrito"):
                    valor_matriz = registro[campo]
                    valor_reinfo = opcion[campo]

                    if not vacio(valor_matriz):
                        if normalizar(valor_matriz) != normalizar(valor_reinfo):
                            coincide = False
                            break

                if coincide:
                    filtradas.append(opcion)

            opciones = filtradas

        if len(opciones) == 0:
            auditoria.append({
                "id": registro["id"],
                "tipo_documento": registro["tipo_documento"],
                "vuf_referencia": registro["solicitud_numero"],
                "ruc": ruc,
                "resultado": "SIN UNIDAD IDENTIFICABLE",
                "detalle": "Las ubicaciones existentes no permiten identificar una unidad"
            })
            continue

        if len(opciones) > 1:
            codigos = ", ".join(
                sorted(normalizar(x["id_unidad"]) for x in opciones)
            )
            auditoria.append({
                "id": registro["id"],
                "tipo_documento": registro["tipo_documento"],
                "vuf_referencia": registro["solicitud_numero"],
                "ruc": ruc,
                "resultado": "VARIAS UNIDADES VIGENTES",
                "detalle": codigos
            })
            continue

        unidad = opciones[0]
        cambios = []

        nuevos = {
            "departamento": unidad["departamento"],
            "provincia": unidad["provincia"],
            "distrito": unidad["distrito"]
        }

        for campo, valor in nuevos.items():
            if vacio(registro[campo]) and not vacio(valor):
                conn.execute(
                    f"UPDATE registros SET {campo} = ? WHERE id = ?",
                    (str(valor).strip(), registro["id"])
                )
                cambios.append(campo)
                campos_actualizados += 1

        if cambios:
            actualizados += 1
            resultado = "ACTUALIZADO"
            detalle = (
                f"Unidad {unidad['id_unidad']} - "
                f"{unidad['nombre_derecho']}"
            )
        else:
            resultado = "SIN CAMBIOS"
            detalle = "La unidad no tiene datos geográficos suficientes"

        auditoria.append({
            "id": registro["id"],
            "tipo_documento": registro["tipo_documento"],
            "vuf_referencia": registro["solicitud_numero"],
            "ruc": ruc,
            "resultado": resultado,
            "detalle": detalle
        })

    conn.commit()

except Exception:
    conn.rollback()
    raise

finally:
    conn.close()

# Log CSV
carpeta_log = BASE / "datos" / "procesados"
carpeta_log.mkdir(parents=True, exist_ok=True)
archivo_log = carpeta_log / f"log_actualizacion_reinfo_{FECHA}.csv"

with open(archivo_log, "w", newline="", encoding="utf-8-sig") as archivo:
    columnas = [
        "id", "tipo_documento", "vuf_referencia",
        "ruc", "resultado", "detalle"
    ]
    escritor = csv.DictWriter(archivo, fieldnames=columnas)
    escritor.writeheader()
    escritor.writerows(auditoria)

print("\n========== ACTUALIZACION GEOGRAFICA REINFO ==========")
print(f"Registros RD/AD pendientes analizados: {len(pendientes)}")
print(f"Registros actualizados: {actualizados}")
print(f"Campos geográficos completados: {campos_actualizados}")
print(f"Pendientes/no resueltos: {sum(1 for x in auditoria if x['resultado'] not in ('ACTUALIZADO', 'SIN CAMBIOS'))}")
print(f"Respaldo: {respaldo}")
print(f"Log: {archivo_log}")
