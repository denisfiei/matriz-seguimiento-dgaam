from pathlib import Path
from datetime import datetime
import pandas as pd
import shutil

base = Path("datos")
proc = base / "procesados"
mig = base / "migraciones"

entrada = proc / "matriz_documental_con_vinculos.csv"
cor_doc = mig / "correcciones_documentos.csv"
cor_vin = mig / "correcciones_vinculos.csv"
historial = mig / "historial_migraciones.csv"

if not entrada.exists():
    raise SystemExit(f"No existe la matriz de entrada: {entrada}")

df = pd.read_csv(entrada, dtype=str, encoding="utf-8-sig").fillna("")

# Evitar migraciones vac?as: solo continuar si hay correcciones VALIDADA.
def contiene_validadas(ruta):
    if not ruta.exists():
        return False
    tabla = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig").fillna("")
    return (
        "estado" in tabla.columns
        and tabla["estado"].astype(str).str.strip().str.upper().eq("VALIDADA").any()
    )

if not contiene_validadas(cor_doc) and not contiene_validadas(cor_vin):
    print("SIN CORRECCIONES VALIDADAS. MIGRACION OMITIDA.")
    raise SystemExit(0)

claves = ["archivo_origen", "hoja_origen", "fila_origen"]

for c in claves:
    if c not in df.columns:
        raise SystemExit(f"Falta columna de procedencia: {c}")

def clave(r):
    return tuple(str(r.get(c, "")).strip() for c in claves)

indice = {}
for i, r in df.iterrows():
    indice.setdefault(clave(r), []).append(i)

conflictos = []
aplicadas_doc = 0
aplicadas_vin = 0

# 1. Correcciones de campos documentales
if cor_doc.exists():
    correcciones = pd.read_csv(cor_doc, dtype=str, encoding="utf-8-sig").fillna("")
    requeridas = claves + ["campo", "valor_original", "valor_corregido", "estado"]
    faltan = [c for c in requeridas if c not in correcciones.columns]
    if faltan:
        raise SystemExit(f"Faltan columnas en correcciones_documentos.csv: {faltan}")

    for n, r in correcciones.iterrows():
        if r["estado"].strip().upper() != "VALIDADA":
            continue

        k = clave(r)
        campo = r["campo"].strip()
        valor = r["valor_corregido"]

        posiciones = indice.get(k, [])

        if not posiciones:
            conflictos.append({
                "tipo": "DOCUMENTO",
                "fila_correccion": n + 2,
                "motivo": "PROCEDENCIA_NO_ENCONTRADA",
                "campo": campo,
                "valor_propuesto": valor
            })
            continue

        if campo not in df.columns:
            conflictos.append({
                "tipo": "DOCUMENTO",
                "fila_correccion": n + 2,
                "motivo": "CAMPO_NO_EXISTE",
                "campo": campo,
                "valor_propuesto": valor
            })
            continue

        original = str(r["valor_original"]).strip()
        valores_actuales = [
            str(df.at[posicion, campo]).strip()
            for posicion in posiciones
        ]

        distintos = sorted(set(valores_actuales))

        # Aplicaci?n at?mica: todas las filas o ninguna.
        if any(actual != original for actual in valores_actuales):
            conflictos.append({
                "tipo": "DOCUMENTO",
                "fila_correccion": n + 2,
                "motivo": "VALOR_ORIGINAL_NO_COINCIDE_EN_TODAS_LAS_FILAS",
                "campo": campo,
                "filas_con_misma_procedencia": len(posiciones),
                "valor_original_registrado": original,
                "valores_actuales": " | ".join(distintos),
                "valor_propuesto": valor
            })
            continue

        for posicion in posiciones:
            df.at[posicion, campo] = valor

        aplicadas_doc += 1

if cor_vin.exists():
    vinculos = pd.read_csv(cor_vin, dtype=str, encoding="utf-8-sig").fillna("")
    requeridas = claves + ["expediente", "vuf", "tipo_vinculacion", "estado"]
    faltan = [c for c in requeridas if c not in vinculos.columns]
    if faltan:
        raise SystemExit(f"Faltan columnas en correcciones_vinculos.csv: {faltan}")

    for n, r in vinculos.iterrows():
        if r["estado"].strip().upper() != "VALIDADA":
            continue

        k = clave(r)
        posiciones = indice.get(k, [])

        if len(posiciones) != 1:
            conflictos.append({
                "tipo": "VINCULO",
                "fila_correccion": n + 2,
                "motivo": "PROCEDENCIA_NO_UNICA_O_NO_ENCONTRADA",
                "campo": "vuf_vinculo",
                "valor_propuesto": r["vuf"]
            })
            continue

        i = posiciones[0]
        cambios = {
            "expediente_vinculo": r["expediente"].strip(),
            "vuf_vinculo": r["vuf"].strip(),
            "tipo_vinculacion": r["tipo_vinculacion"].strip(),
        }

        if not cambios["vuf_vinculo"]:
            conflictos.append({
                "tipo": "VINCULO",
                "fila_correccion": n + 2,
                "motivo": "VUF_VACIO",
                "campo": "vuf_vinculo",
                "valor_propuesto": ""
            })
            continue

        conflicto = False
        for campo, valor in cambios.items():
            if campo not in df.columns:
                df[campo] = ""
            actual = str(df.at[i, campo]).strip()
            if actual and valor and actual != valor:
                conflictos.append({
                    "tipo": "VINCULO",
                    "fila_correccion": n + 2,
                    "motivo": "CONFLICTO_CON_VINCULO_EXISTENTE",
                    "campo": campo,
                    "valor_actual": actual,
                    "valor_propuesto": valor
                })
                conflicto = True

        if conflicto:
            continue

        for campo, valor in cambios.items():
            if valor:
                df.at[i, campo] = valor

        if "estado_confirmacion" not in df.columns:
            df["estado_confirmacion"] = ""
        df.at[i, "estado_confirmacion"] = "VALIDADA_MANUALMENTE"
        aplicadas_vin += 1

# 3. Respaldo y escritura
marca = datetime.now().strftime("%Y%m%d_%H%M%S")
respaldo = proc / f"matriz_documental_con_vinculos_antes_migracion_{marca}.csv"
shutil.copy2(entrada, respaldo)

salida_corregida = proc / "matriz_documental_con_vinculos_corregida.csv"
df.to_csv(salida_corregida, index=False, encoding="utf-8-sig")

# 4. Auditoría de conflictos
ruta_conflictos = mig / f"conflictos_migracion_{marca}.csv"
pd.DataFrame(conflictos).to_csv(ruta_conflictos, index=False, encoding="utf-8-sig")

# 5. Historial
registro = {
    "id_migracion": f"MIG-{marca}",
    "fecha": datetime.now().isoformat(timespec="seconds"),
    "version": "1.0",
    "descripcion": "Aplicación de correcciones documentales y vínculos validados",
    "fuentes": str(entrada),
    "filas_entrada": len(df),
    "filas_salida": len(df),
    "incorporados": 0,
    "modificados": aplicadas_doc + aplicadas_vin,
    "excluidos": len(conflictos),
    "respaldo": str(respaldo),
    "resultado": "EJECUTADA"
}

nuevo = pd.DataFrame([registro])
if historial.exists():
    anterior = pd.read_csv(historial, dtype=str, encoding="utf-8-sig")
    nuevo = pd.concat([anterior, nuevo], ignore_index=True)
nuevo.to_csv(historial, index=False, encoding="utf-8-sig")

print("SCRIPT DE MIGRACIÓN EJECUTADO")
print("Correcciones documentales aplicadas:", aplicadas_doc)
print("Vínculos validados aplicados:", aplicadas_vin)
print("Conflictos para revisión:", len(conflictos))
print("Filas conservadas:", len(df))
print("Respaldo:", respaldo)
print("Auditoría:", ruta_conflictos)
print("Historial:", historial)

