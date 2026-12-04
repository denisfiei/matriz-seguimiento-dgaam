from pathlib import Path
import pandas as pd

base = Path("datos/procesados")
df = pd.read_csv(
    base / "solicitudes_administrados_base.csv",
    dtype=str,
    encoding="utf-8-sig"
).fillna("")

# Historial íntegro: no se elimina ni fusiona ningún registro.
df.to_csv(
    base / "historial_solicitudes_fuente.csv",
    index=False,
    encoding="utf-8-sig"
)

def valores_unicos(serie):
    valores = sorted(set(
        str(x).strip() for x in serie
        if str(x).strip()
    ))
    return " | ".join(valores)

maestro = (
    df.groupby("solicitud_id_extraido", sort=True)
    .agg(
        cantidad_registros=("id_registro_solicitud", "size"),
        fuentes=("estado_fuente", valores_unicos),
        estados=("estado_en_fuente", valores_unicos),
        fechas_registro=("fecha_registro", valores_unicos),
        ruc=("ruc", valores_unicos),
        administrados=("administrado", valores_unicos),
        tipos_persona=("tipo_persona", valores_unicos),
        codigos_dm=("codigo_dm", valores_unicos),
        actividades=("actividad_minera", valores_unicos),
        departamentos=("departamento", valores_unicos),
        provincias=("provincia", valores_unicos),
        distritos=("distrito", valores_unicos),
        evaluadores=("evaluador", valores_unicos),
    )
    .reset_index()
)

maestro["cantidad_fuentes"] = maestro["fuentes"].apply(
    lambda x: len(x.split(" | ")) if x else 0
)

maestro["coincide_aprobados_desaprobados"] = (
    maestro["fuentes"].str.contains("APROBADOS", regex=False) &
    maestro["fuentes"].str.contains("DESAPROBADOS", regex=False)
)

maestro["requiere_revision"] = (
    maestro["ruc"].str.contains(r"\|") |
    maestro["administrados"].str.contains(r"\|") |
    maestro["codigos_dm"].str.contains(r"\|")
)

maestro.insert(0, "id_solicitud", range(1, len(maestro) + 1))

maestro.to_csv(
    base / "solicitudes_maestro.csv",
    index=False,
    encoding="utf-8-sig"
)

print("SOLICITUDES MAESTRAS:", len(maestro))
print("Registros de historial:", len(df))
print("Coinciden APROBADOS y DESAPROBADOS:",
      int(maestro["coincide_aprobados_desaprobados"].sum()))
print("Con múltiples registros:", int(maestro["cantidad_registros"].gt(1).sum()))
print("Con datos que requieren revisión:", int(maestro["requiere_revision"].sum()))

print("\nArchivos:")
print(" - solicitudes_maestro.csv")
print(" - historial_solicitudes_fuente.csv")
