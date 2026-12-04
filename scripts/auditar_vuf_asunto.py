import pandas as pd
import re
from pathlib import Path

carpeta = Path("datos/procesados")
archivos = [
    "CONSOLIDADO_desde_22_04_de_2026_CONSOLIDADO_2026.csv",
    "CONSOLIDADO_desde_22_04_de_2026_CARLA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_VICTORIA.csv",
    "CONSOLIDADO_desde_22_04_de_2026_Hoja_1.csv",
]

resultados = []

for nombre in archivos:
    ruta = carpeta / nombre
    if not ruta.exists():
        continue

    df = pd.read_csv(ruta, dtype=str, keep_default_na=False, encoding="utf-8-sig")

    columnas = {c.strip().upper(): c for c in df.columns}
    col_vuf = next((columnas[k] for k in columnas if "VUF" in k), None)
    col_asunto = next((columnas[k] for k in columnas if "ASUNTO" in k), None)
    col_exp = next((columnas[k] for k in columnas if "EXPEDIENTE" in k), None)

    if not col_vuf or not col_asunto:
        print(f"Columnas no identificadas: {nombre}")
        continue

    for _, fila in df.iterrows():
        vuf = str(fila[col_vuf]).strip()
        asunto = str(fila[col_asunto]).strip()

        if not re.search(r"[Ee][+-]?\d+", vuf):
            continue

        coincidencia = re.search(r"VUF\s*:\s*([^_\r\n]+)", asunto, re.IGNORECASE)
        candidatos = coincidencia.group(1).strip() if coincidencia else ""

        numeros = re.findall(r"\d+", candidatos)

        resultados.append({
            "archivo_origen": nombre,
            "fila_origen": fila.get("fila_origen", ""),
            "expediente_original": fila.get(col_exp, "") if col_exp else "",
            "vuf_original": vuf,
            "asunto_original": asunto,
            "vuf_extraido_del_asunto": candidatos,
            "candidatos_vuf": ";".join(numeros),
            "cantidad_candidatos": len(numeros),
            "observacion": "REVISAR VUF NUMERICO ALTERADO"
        })

salida = carpeta / "revision_vuf_notacion_cientifica.csv"
pd.DataFrame(resultados).to_csv(salida, index=False, encoding="utf-8-sig")

print("Registros encontrados:", len(resultados))
print("Archivo generado:", salida)
if resultados:
    print(pd.DataFrame(resultados)[
        ["expediente_original", "vuf_original", "candidatos_vuf"]
    ].to_string(index=False))
