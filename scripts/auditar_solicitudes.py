from pathlib import Path
import pandas as pd

base = Path("datos/procesados")
ruta = base / "solicitudes_administrados_base.csv"
df = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig").fillna("")

# Conservar solicitud_original intacta y extraer el estado separado.
es_desaprobado = df["estado_fuente"].eq("DESAPROBADOS")
df.loc[es_desaprobado, "estado_en_fuente"] = (
    df.loc[es_desaprobado, "solicitud_original"]
    .str.extract(r"^\s*\d+\s*-\s*([^-]+)", expand=False)
    .fillna("")
    .str.strip()
)

# Identificar solicitudes presentes en más de una fuente.
resumen = (
    df.groupby("solicitud_id_extraido")
    .agg(
        cantidad_registros=("solicitud_id_extraido", "size"),
        fuentes=("estado_fuente", lambda x: " | ".join(sorted(set(x)))),
        rucs=("ruc", lambda x: " | ".join(sorted(set(v.strip() for v in x if v.strip())))),
        administrados=("administrado", lambda x: " | ".join(sorted(set(v.strip() for v in x if v.strip())))),
        estados=("estado_en_fuente", lambda x: " | ".join(sorted(set(v.strip() for v in x if v.strip())))),
    )
    .reset_index()
)

resumen["cantidad_fuentes"] = resumen["fuentes"].apply(lambda x: len(x.split(" | ")))
resumen["requiere_revision"] = (
    resumen["cantidad_registros"].gt(1) |
    resumen["rucs"].str.contains(r"\|") |
    resumen["administrados"].str.contains(r"\|")
)

df.to_csv(ruta, index=False, encoding="utf-8-sig")
resumen.to_csv(base / "auditoria_solicitudes.csv", index=False, encoding="utf-8-sig")

print("ESTADOS DESAPROBADOS:")
print(df.loc[es_desaprobado, "estado_en_fuente"].value_counts().to_string())

print("\nSOLICITUDES:")
print("Identificadores únicos:", resumen["solicitud_id_extraido"].nunique())
print("Con más de un registro:", resumen["cantidad_registros"].gt(1).sum())
print("Presentes en varias fuentes:", resumen["cantidad_fuentes"].gt(1).sum())
print("Con RUC distintos:", resumen["rucs"].str.contains(r"\|").sum())
print("Con nombres distintos:", resumen["administrados"].str.contains(r"\|").sum())

print("\nArchivos actualizados:")
print(ruta)
print(base / "auditoria_solicitudes.csv")
