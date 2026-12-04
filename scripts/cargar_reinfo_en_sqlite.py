from pathlib import Path
from datetime import datetime
from collections import defaultdict
import sqlite3
import csv
import re
import traceback

BASE = Path(".")
DB = BASE / "database" / "matriz_dgaam.db"

CARPETA_FUENTE = BASE / "datos" / "procesados" / "reinfo_masivo" / "auditoria_20261203_142334"
FUENTE = CARPETA_FUENTE / "02_resultados_originales_portal.csv"

FECHA = datetime.now().strftime("%Y%m%d_%H%M%S")
SALIDA = BASE / "datos" / "procesados" / "reinfo_masivo" / f"carga_sqlite_{FECHA}"
SALIDA.mkdir(parents=True, exist_ok=True)

BACKUP_DIR = BASE / "respaldos" / f"antes_carga_reinfo_{FECHA}"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
BACKUP = BACKUP_DIR / "matriz_dgaam_antes.db"

MAPEO = {
    "nombre_derecho": "actividad",
    "departamento": "departamento",
    "provincia": "provincia",
    "distrito": "distrito",
    "declarante": "administrado",
}

def limpiar(v):
    if v is None:
        return ""
    s = str(v).strip()
    if s.lower() in ("nan", "none", "null", "nat", "-", "--"):
        return ""
    return s

def ruc(v):
    return re.sub(r"\D", "", limpiar(v))

def codigo(v):
    return limpiar(v).upper()

def vacio_sql(campo):
    return f"""(
        "{campo}" IS NULL
        OR LOWER(TRIM(CAST("{campo}" AS TEXT)))
        IN ('', '-', '--', 'null', 'none', 'nan', 'nat')
    )"""

def guardar_csv(ruta, filas, columnas):
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)

def main():
    if not DB.exists():
        raise FileNotFoundError(DB)
    if not FUENTE.exists():
        raise FileNotFoundError(
            f"No se encontró el resultado original REINFO: {FUENTE}"
        )

    # Leer todos los resultados originales.
    with open(FUENTE, encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        filas_portal = list(lector)
        encabezados = lector.fieldnames or []

    if not filas_portal:
        raise RuntimeError("El archivo de resultados REINFO está vacío.")

    # Reconocer nombres de columnas sin depender de mayúsculas.
    nombres = {x.strip().lower(): x for x in encabezados}

    def columna(*opciones):
        for opcion in opciones:
            if opcion.lower() in nombres:
                return nombres[opcion.lower()]
        return None

    col_ruc = columna("ruc")
    col_codigo = columna("id_unidad", "codigo_actividad")
    col_nombre = columna("nombre_derecho", "nombre_dm")
    col_dep = columna("departamento")
    col_prov = columna("provincia")
    col_dist = columna("distrito")
    col_declarante = columna("declarante")
    col_estado = columna("estado")
    col_fila = columna("numero_fila_portal")

    if not col_ruc or not col_codigo:
        raise RuntimeError(
            f"No se identificaron RUC e ID_UNIDAD. Columnas: {encabezados}"
        )

    con = sqlite3.connect(DB, timeout=120)
    con.row_factory = sqlite3.Row

    try:
        columnas_db = {
            x["name"] for x in con.execute("PRAGMA table_info(registros)")
        }

        necesarias = {
            "id", "ruc", "codigo_actividad",
            *MAPEO.values()
        }
        faltan = necesarias - columnas_db
        if faltan:
            raise RuntimeError(
                "Faltan columnas en registros: " + ", ".join(sorted(faltan))
            )

        # Crear respaldo íntegro.
        backup_con = sqlite3.connect(BACKUP)
        con.backup(backup_con)
        backup_con.close()
        print("Respaldo:", BACKUP)

        # Leer claves válidas existentes en la matriz.
        matriz = con.execute("""
            SELECT id, ruc, codigo_actividad,
                   actividad, departamento, provincia,
                   distrito, administrado
            FROM registros
        """).fetchall()

        ids_por_par = defaultdict(list)
        pares_matriz = set()

        for fila in matriz:
            llave = (ruc(fila["ruc"]), codigo(fila["codigo_actividad"]))
            if len(llave[0]) == 11 and llave[1]:
                pares_matriz.add(llave)
                ids_por_par[llave].append(fila)

        # Preparar resultados portal. Solo pares existentes en Matriz.
        por_par = defaultdict(list)
        for dato in filas_portal:
            llave = (ruc(dato.get(col_ruc)), codigo(dato.get(col_codigo)))
            if llave not in pares_matriz:
                continue

            payload = {
                "nombre_derecho": limpiar(dato.get(col_nombre)) if col_nombre else "",
                "departamento": limpiar(dato.get(col_dep)) if col_dep else "",
                "provincia": limpiar(dato.get(col_prov)) if col_prov else "",
                "distrito": limpiar(dato.get(col_dist)) if col_dist else "",
                "declarante": limpiar(dato.get(col_declarante)) if col_declarante else "",
                "estado": limpiar(dato.get(col_estado)) if col_estado else "",
                "numero_fila_portal": limpiar(dato.get(col_fila)) if col_fila else "",
            }

            if any(payload.values()):
                por_par[llave].append(payload)

        # Excluir pares con información contradictoria.
        validados = {}
        conflictos = []

        for llave, opciones in por_par.items():
            versiones = {
                tuple(sorted(x.items())) for x in opciones
            }
            if len(versiones) == 1:
                validados[llave] = opciones[0]
            else:
                conflictos.append({
                    "ruc": llave[0],
                    "id_unidad": llave[1],
                    "filas_portal": len(opciones),
                    "motivo": "Resultados contradictorios para el mismo par",
                })

        # Crear tabla de datos REINFO persistente.
        con.execute("""
            CREATE TABLE IF NOT EXISTS reinfo_registros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ruc TEXT NOT NULL,
                id_unidad TEXT NOT NULL,
                nombre_derecho TEXT,
                departamento TEXT,
                provincia TEXT,
                distrito TEXT,
                declarante TEXT,
                estado TEXT,
                numero_fila_portal TEXT,
                fecha_carga TEXT NOT NULL,
                fuente TEXT NOT NULL,
                UNIQUE(ruc, id_unidad)
            )
        """)

        con.execute("BEGIN IMMEDIATE")

        insertados = 0
        actualizados_reinfo = 0

        for llave, dato in validados.items():
            existente = con.execute("""
                SELECT * FROM reinfo_registros
                WHERE ruc = ? AND id_unidad = ?
            """, llave).fetchone()

            valores = (
                dato["nombre_derecho"],
                dato["departamento"],
                dato["provincia"],
                dato["distrito"],
                dato["declarante"],
                dato["estado"],
                dato["numero_fila_portal"],
            )

            if existente is None:
                con.execute("""
                    INSERT INTO reinfo_registros (
                        ruc, id_unidad, nombre_derecho,
                        departamento, provincia, distrito,
                        declarante, estado, numero_fila_portal,
                        fecha_carga, fuente
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    llave[0], llave[1], *valores,
                    datetime.now().isoformat(),
                    str(FUENTE),
                ))
                insertados += 1
            else:
                # Conservar datos existentes en la tabla REINFO.
                nuevos = []
                for nuevo, campo in zip(
                    valores,
                    [
                        "nombre_derecho", "departamento", "provincia",
                        "distrito", "declarante", "estado",
                        "numero_fila_portal"
                    ]
                ):
                    nuevos.append(
                        nuevo if limpiar(existente[campo]) == "" else existente[campo]
                    )

                con.execute("""
                    UPDATE reinfo_registros
                    SET nombre_derecho = ?, departamento = ?,
                        provincia = ?, distrito = ?, declarante = ?,
                        estado = ?, numero_fila_portal = ?,
                        fecha_carga = ?, fuente = ?
                    WHERE ruc = ? AND id_unidad = ?
                """, (
                    *nuevos, datetime.now().isoformat(),
                    str(FUENTE), llave[0], llave[1]
                ))
                actualizados_reinfo += 1

        # Completar registros existentes. Solo campos vacíos.
        auditoria = []
        registros_modificados = set()

        for llave, dato in validados.items():
            for fila in ids_por_par[llave]:
                for origen, destino in MAPEO.items():
                    valor = limpiar(dato.get(origen))
                    if not valor:
                        continue

                    cursor = con.execute(
                        f"""
                        UPDATE registros
                        SET "{destino}" = ?
                        WHERE id = ? AND {vacio_sql(destino)}
                        """,
                        (valor, fila["id"])
                    )

                    if cursor.rowcount:
                        registros_modificados.add(fila["id"])
                        auditoria.append({
                            "id": fila["id"],
                            "ruc": llave[0],
                            "id_unidad": llave[1],
                            "campo": destino,
                            "valor_nuevo": valor,
                            "fuente": "REINFO",
                            "criterio": "RUC + ID_UNIDAD exactos",
                        })

        con.commit()

        guardar_csv(
            SALIDA / "01_campos_completados.csv",
            auditoria,
            ["id", "ruc", "id_unidad", "campo", "valor_nuevo", "fuente", "criterio"]
        )
        guardar_csv(
            SALIDA / "02_pares_con_conflicto.csv",
            conflictos,
            ["ruc", "id_unidad", "filas_portal", "motivo"]
        )

        total_tabla = con.execute(
            "SELECT COUNT(*) FROM reinfo_registros"
        ).fetchone()[0]

        resumen = [
            "CARGA REINFO EN SQLITE",
            f"Fecha: {FECHA}",
            f"Filas originales del portal: {len(filas_portal)}",
            f"Pares existentes en Matriz: {len(pares_matriz)}",
            f"Pares REINFO validados: {len(validados)}",
            f"Pares contradictorios excluidos: {len(conflictos)}",
            f"Filas insertadas en reinfo_registros: {insertados}",
            f"Filas REINFO previamente existentes: {actualizados_reinfo}",
            f"Total de pares almacenados en reinfo_registros: {total_tabla}",
            f"Registros de Matriz completados: {len(registros_modificados)}",
            f"Campos completados en Matriz: {len(auditoria)}",
            f"Respaldo: {BACKUP}",
        ]

        (SALIDA / "resumen.txt").write_text(
            "\n".join(resumen), encoding="utf-8"
        )

        print("\n" + "=" * 70)
        print("CARGA REINFO EN SQLITE FINALIZADA")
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
        log = BASE / "datos" / "procesados" / "reinfo_masivo" / "error_carga_sqlite.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write("\n" + datetime.now().isoformat() + "\n")
            f.write(traceback.format_exc())
        print("ERROR. Revisar:", log)
        raise
