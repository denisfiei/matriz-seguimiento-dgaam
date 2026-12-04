
# -*- coding: utf-8 -*-

from pathlib import Path
from datetime import datetime
import csv
import json
import re
import sqlite3
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "database" / "matriz_dgaam.db"

AUDITORIA = (
    ROOT
    / "datos"
    / "procesados"
    / "reinfo_masivo"
    / "auditoria_20261202_181622"
)

SALIDA = (
    ROOT
    / "datos"
    / "procesados"
    / "reinfo_masivo"
    / ("diagnostico_detallado_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
)


def norm_ruc(v):
    return re.sub(r"\D", "", str(v or ""))


def norm_codigo(v):
    return re.sub(r"\s+", "", str(v or "")).upper()


def leer_csv(nombre):
    with (AUDITORIA / nombre).open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        return list(csv.DictReader(f))


def exportar(nombre, filas):
    if not filas:
        print("Sin filas:", nombre)
        return

    columnas = list(dict.fromkeys(
        k for fila in filas for k in fila.keys()
    ))

    with (SALIDA / nombre).open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        w = csv.DictWriter(
            f, fieldnames=columnas, extrasaction="ignore"
        )
        w.writeheader()
        w.writerows(filas)

    print("Generado:", nombre, "| filas:", len(filas))


def main():

    SALIDA.mkdir(parents=True, exist_ok=True)

    pendientes = leer_csv("04_pares_pendientes.csv")
    originales = leer_csv("02_resultados_originales_portal.csv")
    coincidencias = leer_csv("03_coincidencias_exactas.csv")
    adicionales = leer_csv("05_resultados_adicionales.csv")

    con = sqlite3.connect(
        f"file:{DB.resolve().as_posix()}?mode=ro",
        uri=True
    )
    con.row_factory = sqlite3.Row

    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("SQLite no supera integrity_check")

        matriz = con.execute("""
            SELECT *
            FROM registros
            WHERE TRIM(COALESCE(ruc, '')) <> ''
              AND TRIM(COALESCE(codigo_actividad, '')) <> ''
            ORDER BY ruc, codigo_actividad, id
        """).fetchall()

    finally:
        con.close()

    por_par = defaultdict(list)

    for fila in matriz:
        d = dict(fila)
        clave = (
            norm_ruc(d.get("ruc")),
            norm_codigo(d.get("codigo_actividad"))
        )
        por_par[clave].append(d)

    # 1. Detalle de los 194 pares pendientes, con registros Matriz.
    detalle_pendientes = []

    for p in pendientes:
        ruc = norm_ruc(p.get("ruc"))
        codigo = norm_codigo(p.get("codigo_actividad"))

        filas_matriz = por_par.get((ruc, codigo), [])

        if not filas_matriz:
            detalle_pendientes.append({
                "ruc": ruc,
                "codigo_actividad": codigo,
                "hallazgo": "PAR_NO_LOCALIZADO_EN_SQLITE",
                "id_matriz": "",
                "administrado": "",
                "actividad": "",
                "distrito": "",
                "provincia": "",
                "departamento": ""
            })
        else:
            for m in filas_matriz:
                detalle_pendientes.append({
                    "ruc": ruc,
                    "codigo_actividad": codigo,
                    "hallazgo": "PENDIENTE_CON_REGISTRO_MATRIZ",
                    "id_matriz": m.get("id"),
                    "administrado": m.get("administrado"),
                    "actividad": m.get("actividad"),
                    "distrito": m.get("distrito"),
                    "provincia": m.get("provincia"),
                    "departamento": m.get("departamento"),
                    "tipo_documento": m.get("tipo_documento"),
                    "numero_documento": m.get("numero_documento")
                })

    exportar("01_detalle_194_pendientes_matriz.csv", detalle_pendientes)

    # 2. Clasificación de todas las filas originales del portal.
    clasificacion = []
    grupos = defaultdict(list)

    for n, fila in enumerate(originales, 1):

        ruc_consultado = norm_ruc(fila.get("ruc_consultado"))
        ruc_resultado = norm_ruc(fila.get("ruc"))
        codigo = norm_codigo(fila.get("id_unidad"))

        if not ruc_resultado:
            categoria = "RUC_RESULTADO_VACIO"
        elif ruc_resultado != ruc_consultado:
            categoria = "RUC_RESULTADO_DIFERENTE_AL_CONSULTADO"
        elif not codigo:
            categoria = "ID_UNIDAD_VACIO"
        else:
            categoria = "RESULTADO_CON_RUC_Y_CODIGO"

        clave = (ruc_resultado, codigo)

        if ruc_resultado and codigo:
            grupos[clave].append(fila)

        clasificacion.append({
            "fila_auditoria": n,
            "categoria": categoria,
            "ruc_consultado": ruc_consultado,
            "ruc_resultado": ruc_resultado,
            "id_unidad": codigo,
            "nombre_derecho": fila.get("nombre_derecho"),
            "declarante": fila.get("declarante"),
            "departamento": fila.get("departamento"),
            "provincia": fila.get("provincia"),
            "distrito": fila.get("distrito"),
            "estado": fila.get("estado"),
            "numero_fila_portal": fila.get("numero_fila_portal")
        })

    exportar("02_clasificacion_3626_filas.csv", clasificacion)

    # 3. Todos los resultados cuyo par aparece más de una vez.
    duplicados = []

    for clave, filas in grupos.items():
        if len(filas) > 1:
            for fila in filas:
                duplicados.append({
                    "ruc": clave[0],
                    "id_unidad": clave[1],
                    "cantidad_filas_par": len(filas),
                    "nombre_derecho": fila.get("nombre_derecho"),
                    "declarante": fila.get("declarante"),
                    "departamento": fila.get("departamento"),
                    "provincia": fila.get("provincia"),
                    "distrito": fila.get("distrito"),
                    "estado": fila.get("estado"),
                    "numero_fila_portal": fila.get("numero_fila_portal")
                })

    exportar("03_detalle_pares_repetidos_portal.csv", duplicados)

    # 4. Diferencias entre el conjunto esperado y el portal.
    esperados = set(por_par.keys())
    devueltos = set(grupos.keys())

    pares_no_encontrados = esperados - devueltos
    pares_extra = devueltos - esperados

    exportar(
        "04_pares_esperados_no_devuelto_portal.csv",
        [
            {"ruc": r, "codigo_actividad": c}
            for r, c in sorted(pares_no_encontrados)
        ]
    )

    exportar(
        "05_pares_portal_no_existentes_en_matriz.csv",
        [
            {
                "ruc": r,
                "id_unidad": c,
                "filas_portal": len(grupos[(r, c)]),
                "nombre_derecho": grupos[(r, c)][0].get("nombre_derecho")
            }
            for r, c in sorted(pares_extra)
        ]
    )

    # 5. Resumen de control.
    categorias = defaultdict(int)

    for fila in clasificacion:
        categorias[fila["categoria"]] += 1

    resumen = {
        "fecha": datetime.now().astimezone().isoformat(),
        "filas_originales_portal": len(originales),
        "pares_unicos_portal_con_ruc_codigo": len(grupos),
        "pares_esperados_sqlite": len(esperados),
        "pares_no_encontrados": len(pares_no_encontrados),
        "pares_extra_portal": len(pares_extra),
        "pares_repetidos_portal": sum(
            1 for filas in grupos.values() if len(filas) > 1
        ),
        "filas_pertenecientes_a_pares_repetidos": len(duplicados),
        "filas_por_categoria": dict(categorias),
        "coincidencias_csv_original": len(coincidencias),
        "adicionales_csv_original": len(adicionales),
        "sqlite_modificada": False
    }

    (SALIDA / "resumen_diagnostico.json").write_text(
        json.dumps(resumen, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("\n========== RESUMEN DIAGNOSTICO ==========")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    print("\nCarpeta:", SALIDA.resolve())
    print("SQLite NO fue modificada.")


if __name__ == "__main__":
    main()
