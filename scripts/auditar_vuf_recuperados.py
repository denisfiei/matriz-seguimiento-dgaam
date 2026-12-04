import pandas as pd
import re
from pathlib import Path

base = Path("datos/procesados")
p = base / "documentos_pendientes_vincular_vuf.csv"
df = pd.read_csv(p, dtype=str).fillna("")

def normalizar_vuf(valor):
    x = str(valor).strip()
    if re.fullmatch(r"\d+\.0", x):
        x = x[:-2]
    if x.isdigit():
        return x.zfill(8)
    return ""

def extraer_numeros(texto):
    texto = str(texto).replace(".0", "")
    encontrados = re.findall(r"(?<!\d)\d{1,8}(?!\d)", texto)
    return list(dict.fromkeys(normalizar_vuf(x) for x in encontrados if normalizar_vuf(x)))

resultados = []
sin_vuf = []

for _, r in df.iterrows():
    valor_vuf = str(r.get("vuf", "")).strip()
    asunto = str(r.get("asunto", "")).strip()

    numeros = extraer_numeros(valor_vuf)

    origen = "CAMPO VUF"
    if not numeros and re.search(r"\bVUF\s*:", asunto, re.I):
        coincidencia = re.search(r"\bVUF\s*:\s*(.*)", asunto, re.I | re.S)
        if coincidencia:
            numeros = extraer_numeros(coincidencia.group(1))
            origen = "ASUNTO CON MARCADOR VUF"

    if numeros:
        for vuf in numeros:
            fila = r.to_dict()
            fila["solicitud_numero_recuperada"] = vuf
            fila["origen_recuperacion"] = origen
            resultados.append(fila)
    else:
        sin_vuf.append(r.to_dict())

salida = pd.DataFrame(resultados)
salida.to_csv(base / "vuf_recuperados_auditoria.csv", index=False, encoding="utf-8-sig")

pendientes = pd.DataFrame(sin_vuf)
pendientes.to_csv(base / "documentos_aun_sin_vuf.csv", index=False, encoding="utf-8-sig")

print("DOCUMENTOS PENDIENTES ORIGINALES:", len(df))
print("VINCULOS VUF RECUPERADOS:", len(resultados))
print("SOLICITUDES VUF UNICAS:", salida["solicitud_numero_recuperada"].nunique() if len(salida) else 0)
print("DOCUMENTOS AUN SIN VUF:", len(pendientes))
if len(salida):
    print("\nRECUPERACION POR ORIGEN:")
    print(salida["origen_recuperacion"].value_counts().to_string())
    print("\nEJEMPLOS:")
    cols = ["hoja_auditada", "expediente", "tipo_documento", "vuf", "asunto", "solicitud_numero_recuperada"]
    print(salida[[c for c in cols if c in salida.columns]].head(15).to_string(index=False))
