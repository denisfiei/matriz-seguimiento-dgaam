import pandas as pd
from pathlib import Path
from datetime import datetime

ruta = Path("datos/catalogos/equivalencias_ubigeo.csv")
df = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig").fillna("")

filtro = (
    df["departamento_origen"].str.strip().str.upper().eq("APURIMAC")
    & df["provincia_origen"].str.strip().str.upper().eq("GRAU")
    & df["distrito_origen"].str.strip().str.upper().eq("GAMARRA")
)

if filtro.sum() != 1:
    raise SystemExit(f"ERROR: se esperaba una fila y se encontraron {filtro.sum()}")

respaldo = ruta.with_name(
    f"equivalencias_ubigeo_antes_gamarra_{datetime.now():%Y%m%d_%H%M%S}.csv"
)
ruta.replace(respaldo)

df.loc[filtro, "departamento_inei"] = "APURIMAC"
df.loc[filtro, "provincia_inei"] = "GRAU"
df.loc[filtro, "distrito_inei"] = "MARISCAL GAMARRA"
df.loc[filtro, "ubigeo_inei"] = "030703"
df.loc[filtro, "estado_validacion"] = "VALIDADA"
df.loc[filtro, "observacion"] = "Equivalencia confirmada: GAMARRA corresponde a MARISCAL GAMARRA, UBIGEO 030703"

df.to_csv(ruta, index=False, encoding="utf-8-sig")

print("EQUIVALENCIA ACTUALIZADA")
print(df.loc[filtro].to_string(index=False))
print("\nRespaldo:", respaldo)
