from pathlib import Path
import pandas as pd
import re

base = Path("datos/procesados")

fuentes = [
    ("APROBADOS_FORMALIZADOS.csv", "APROBADOS"),
    ("FORMALIZADOS_FORMALIZADOS.csv", "FORMALIZADOS"),
    ("DESAPROBADOS_Sheet1.csv", "DESAPROBADOS"),
]

partes = []

for archivo, estado_fuente in fuentes:
    df = pd.read_csv(base / archivo, dtype=str, encoding="utf-8-sig").fillna("")
    salida = pd.DataFrame(index=df.index)

    def obtener(*nombres):
        for nombre in nombres:
            if nombre in df.columns:
                return df[nombre].astype(str)
        return pd.Series([""] * len(df), index=df.index)

    solicitud_raw = obtener("Nº Solicitud", "Nº Solicitud / Estado")
    solicitud_id = solicitud_raw.str.extract(r"^\s*(\d{5,})", expand=False).fillna("")

    salida["solicitud_original"] = solicitud_raw
    salida["solicitud_id_extraido"] = solicitud_id
    salida["estado_en_fuente"] = obtener("REGISTRADO")
    salida["estado_fuente"] = estado_fuente
    salida["fecha_registro"] = obtener("Fecha Registro")
    salida["ruc"] = obtener("RUC")
    salida["tipo_persona"] = obtener("Tipo Persona", "Persona")
    salida["administrado"] = obtener("Nombres/Razón Social", "Nombres / Razón Social")
    salida["codigo_dm"] = obtener("Código DM")
    salida["actividad_minera"] = obtener("Actividad Minera")
    salida["departamento"] = obtener("Departamento")
    salida["provincia"] = obtener("Provincia")
    salida["distrito"] = obtener("Distrito")
    salida["ubigeo_dm_original"] = obtener("Ubigeo DM")
    salida["evaluador"] = obtener("Evaluador")
    salida["tipo_registro"] = obtener("Tipo Registro")
    salida["archivo_origen"] = obtener("archivo_origen")
    salida["hoja_origen"] = obtener("hoja_origen")
    salida["fila_origen"] = obtener("fila_origen")

    salida["id_registro_solicitud"] = [
        f"{estado_fuente}-{i+1:06d}" for i in range(len(salida))
    ]
    partes.append(salida)

matriz = pd.concat(partes, ignore_index=True)

ruta = base / "solicitudes_administrados_base.csv"
matriz.to_csv(ruta, index=False, encoding="utf-8-sig")

print("BASE DE SOLICITUDES Y ADMINISTRADOS")
print("Filas conservadas:", len(matriz))
print("\nFilas por fuente:")
print(matriz["estado_fuente"].value_counts().to_string())
print("\nSolicitudes con identificador extraído:", matriz["solicitud_id_extraido"].ne("").sum())
print("RUC informados:", matriz["ruc"].str.strip().replace("", pd.NA).nunique())
print("Administrados informados:", matriz["administrado"].str.strip().replace("", pd.NA).nunique())
print("Archivo:", ruta)
