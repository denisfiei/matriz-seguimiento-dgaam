from pathlib import Path
import pandas as pd

base = Path("datos/procesados")
archivo = base / "vinculos_expediente_vuf_integrados.csv"

df = pd.read_csv(archivo, dtype=str, encoding="utf-8-sig").fillna("")

# Conservar el detalle completo de auditoría.
detalle = df.copy()
detalle.to_csv(
    base / "relaciones_expediente_vuf_detalle.csv",
    index=False,
    encoding="utf-8-sig"
)

# Excluir relaciones sin ambos identificadores.
validos = df[
    df["expediente"].str.strip().ne("") &
    df["vuf"].str.strip().ne("") &
    ~df["expediente"].str.strip().isin(["---", "--"]) &
    ~df["vuf"].str.strip().isin(["---", "--"])
].copy()

# Consolidar solo pares iguales y del mismo tipo de vinculación.
relaciones = (
    validos.groupby(
        ["expediente", "vuf", "tipo_vinculacion", "estado_confirmacion"],
        dropna=False
    )
    .agg(
        cantidad_registros_origen=("fila_origen", "size"),
        hojas_origen=("hoja_origen", lambda x: " | ".join(sorted(set(x)))),
        filas_origen=("fila_origen", lambda x: " | ".join(sorted(set(x)))),
        valores_originales=("vuf_original", lambda x: " | ".join(sorted(set(x)))),
    )
    .reset_index()
)

relaciones.insert(0, "id_relacion", range(1, len(relaciones) + 1))

relaciones.to_csv(
    base / "relaciones_expediente_vuf.csv",
    index=False,
    encoding="utf-8-sig"
)

print("DETALLE conservado:", len(detalle))
print("Relaciones únicas:", len(relaciones))
print("\nPor tipo:")
print(relaciones["tipo_vinculacion"].value_counts().to_string())
print("\nPor confirmación:")
print(relaciones["estado_confirmacion"].value_counts().to_string())
print("\nArchivos generados:")
print(" - datos/procesados/relaciones_expediente_vuf.csv")
print(" - datos/procesados/relaciones_expediente_vuf_detalle.csv")
