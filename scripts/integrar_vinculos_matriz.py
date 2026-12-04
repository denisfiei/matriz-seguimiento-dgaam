from pathlib import Path
import pandas as pd
import subprocess
import sys

base = Path("datos/procesados")

matriz = pd.read_csv(base / "matriz_documental_base.csv", dtype=str, encoding="utf-8-sig").fillna("")
vinculos = pd.read_csv(base / "vinculos_expediente_vuf_integrados.csv", dtype=str, encoding="utf-8-sig").fillna("")

columnas = [
    "expediente", "vuf", "expediente_original", "vuf_original",
    "hoja_auditada", "archivo_origen", "hoja_origen", "fila_origen",
    "tipo_vinculacion", "estado_confirmacion"
]

for c in columnas:
    if c not in vinculos.columns:
        vinculos[c] = ""

vinculos = vinculos[columnas].copy()
vinculos["estado_confirmacion"] = vinculos["estado_confirmacion"].replace("", "PENDIENTE_DE_CLASIFICACION")

# Unir solo por procedencia exacta; no por expediente ni por VUF aislados.
llaves = ["archivo_origen", "hoja_origen", "fila_origen"]
for df in (matriz, vinculos):
    for c in llaves:
        df[c] = df[c].astype(str).str.strip()

resultado = matriz.merge(
    vinculos,
    on=llaves,
    how="left",
    suffixes=("", "_vinculo"),
    validate="one_to_many"
)

ruta = base / "matriz_documental_con_vinculos.csv"
resultado.to_csv(ruta, index=False, encoding="utf-8-sig")

print("MATRIZ DOCUMENTAL CON VÍNCULOS")
print("Filas base:", len(matriz))
print("Filas resultantes:", len(resultado))
print("Filas con vínculo:", resultado["tipo_vinculacion"].notna().sum())
print("\nTipo de vinculación:")
print(resultado["tipo_vinculacion"].fillna("SIN_VINCULO").value_counts().to_string())
print("\nConfirmación:")
print(resultado["estado_confirmacion"].fillna("SIN_VINCULO").value_counts().to_string())
print("Archivo:", ruta)


# Aplicar las correcciones validadas despu?s de integrar los v?nculos.
script_migracion = Path(__file__).with_name("aplicar_correcciones_migracion.py")
print("\\nAPLICANDO CORRECCIONES VALIDADAS...")
subprocess.run([sys.executable, str(script_migracion)], check=True)
