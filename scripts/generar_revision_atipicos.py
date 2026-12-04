import pandas as pd
import re
from pathlib import Path

base = Path("datos/procesados")
entrada = base / "vinculos_expediente_vuf.csv"
salida = base / "revision_valores_atipicos.csv"

df = pd.read_csv(entrada, dtype=str).fillna("")

def clasificar_expediente(valor):
    v = str(valor).strip()
    if not v:
        return "AUSENTE"
    if "\n" in v or "\r" in v:
        return "VARIOS_VALORES_EN_LINEAS"
    if re.search(r"\b\d{6,}\s+\d{6,}\b", v):
        return "POSIBLES_EXPEDIENTES_MULTIPLES"
    if re.search(r"I-\s+|\s+-\d{4}", v):
        return "FORMATO_CON_ESPACIOS"
    if re.search(r"\s", v):
        return "CONTIENE_ESPACIOS"
    return ""

def clasificar_vuf(valor):
    v = str(valor).strip().upper()

    if v in {"", "--", "---", "-"}:
        return "AUSENTE_O_MARCADOR"

    # Primero reconocer números individuales, incluso con .0
    if re.fullmatch(r"\d+(?:\.0+)?", v):
        return ""

    if re.fullmatch(r"\d+(?:\.\d+)?E[+-]?\d+", v):
        return "NOTACION_CIENTIFICA"

    if "\n" in v or "\r" in v:
        return "VARIOS_VALORES_EN_LINEAS"

    if re.search(r"SIGED|SERNANP|COLECTIVO|MPD", v):
        return "REFERENCIA_O_TEXTO"

    if re.search(r"\d+[.,/ -]+(?:Y\s+)?\d+", v):
        return "POSIBLES_VUF_MULTIPLES_O_INTERVALO"

    if re.search(r"[A-Z]", v):
        return "TEXTO_O_REFERENCIA"

    return "OTRO_FORMATO"

df["revision_expediente"] = df["expediente_original"].apply(clasificar_expediente)
df["revision_vuf"] = df["vuf_original"].apply(clasificar_vuf)

anomalias = df[
    (df["revision_expediente"] != "") |
    (df["revision_vuf"] != "")
].copy()

anomalias.to_csv(salida, index=False, encoding="utf-8-sig")

print("AUDITORÍA CORREGIDA")
print(f"Filas para revisar: {len(anomalias)}")
print(f"Expedientes con observaciones: {(anomalias['revision_expediente'] != '').sum()}")
print(f"VUF con observaciones: {(anomalias['revision_vuf'] != '').sum()}")

print("\nCLASIFICACIÓN DE EXPEDIENTES")
print(anomalias["revision_expediente"].value_counts().to_string())

print("\nCLASIFICACIÓN DE VUF")
print(anomalias["revision_vuf"].value_counts().to_string())

print(f"\nArchivo actualizado: {salida}")
