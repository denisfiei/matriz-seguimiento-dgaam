import pandas as pd
from pathlib import Path

carpeta = Path("datos/procesados")

base = pd.read_csv(
    carpeta / "vinculos_expediente_vuf.csv",
    dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

candidatos = pd.read_csv(
    carpeta / "candidatos_vuf_unicos.csv",
    dtype=str, keep_default_na=False, encoding="utf-8-sig"
)

# Mantener la estructura original y añadir trazabilidad del estado.
base["estado_confirmacion"] = "PENDIENTE_VALIDACION"

nuevos = []

for _, r in candidatos.iterrows():
    nuevos.append({
        "expediente": r["expediente_normalizado"],
        "vuf": r["vuf_candidato_asunto"],
        "expediente_original": r["expediente_original"],
        "vuf_original": r["vuf_original"],
        "hoja_auditada": "REVISION_ASUNTO",
        "archivo_origen": r["archivos_origen"],
        "hoja_origen": "CONSOLIDADO 2026 | CARLA o VICTORIA",
        "fila_origen": r["filas_origen"],
        "tipo_vinculacion": "CANDIDATO_DESDE_ASUNTO",
        "estado_confirmacion": "PENDIENTE_VALIDACION"
    })

adicionales = pd.DataFrame(nuevos)

integrado = pd.concat([base, adicionales], ignore_index=True)
salida = carpeta / "vinculos_expediente_vuf_integrados.csv"
integrado.to_csv(salida, index=False, encoding="utf-8-sig")

print("Vínculos originales:", len(base))
print("Candidatos añadidos:", len(adicionales))
print("Total integrado:", len(integrado))
print("\nTipos de vinculación:")
print(integrado["tipo_vinculacion"].value_counts().to_string())
print("\nArchivo generado:", salida)
