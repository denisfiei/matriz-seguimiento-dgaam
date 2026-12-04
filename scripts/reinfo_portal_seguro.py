from pathlib import Path
import importlib.util
import hashlib
from datetime import datetime
import re

ORIGINAL = Path(
    r"C:\proyectos\control documentario\backend\app\services\reinfo_portal.py"
)

spec = importlib.util.spec_from_file_location(
    "_reinfo_portal_original",
    ORIGINAL
)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)


def consultar_reinfo_portal(criterio, valor):
    criterio = str(criterio or "").strip().upper()
    valor = str(valor or "").strip()

    if criterio == "RUC" and not re.fullmatch(r"\d{11}", valor):
        raise ValueError("El RUC debe contener exactamente 11 dígitos.")

    if criterio not in ("RUC", "ID_UNIDAD"):
        raise ValueError("Criterio no permitido.")

    cliente = original.ClientePortalReinfo()
    fecha_inicio = datetime.now()

    html = cliente._buscar(criterio, valor)
    paginas_html = [html]

    total_portal = original._obtener_total(html)
    mensaje = original._obtener_mensaje(html)
    registros_originales = original._extraer_registros(html)

    parser = original.ParserCamposOcultos()
    parser.feed(html)
    campos = parser.campos

    pagina_actual = original._obtener_numero(
        campos.get("txtpagina")
    ) or 1

    total_paginas = original._obtener_numero(
        campos.get("txttotal")
    ) or 1

    paginas_consultadas = 1

    while (
        registros_originales
        and pagina_actual < total_paginas
        and paginas_consultadas < original.MAXIMO_PAGINAS
    ):
        campos["ImgBtnSiguiente.x"] = "10"
        campos["ImgBtnSiguiente.y"] = "10"

        html_siguiente = cliente._solicitar(
            original.URL_PORTAL,
            campos
        )

        original._validar_respuesta(html_siguiente)

        nuevos = original._extraer_registros(html_siguiente)

        if not nuevos:
            raise original.ErrorRespuestaPortal(
                "La siguiente página no devolvió registros."
            )

        parser = original.ParserCamposOcultos()
        parser.feed(html_siguiente)
        nuevos_campos = parser.campos

        nueva_pagina = original._obtener_numero(
            nuevos_campos.get("txtpagina")
        )

        if nueva_pagina is None or nueva_pagina <= pagina_actual:
            raise original.ErrorRespuestaPortal(
                "No se confirmó el avance de página."
            )

        registros_originales.extend(nuevos)
        paginas_html.append(html_siguiente)

        pagina_actual = nueva_pagina
        campos = nuevos_campos
        paginas_consultadas += 1

    # Conservar evidencia completa, sin mezclar resultados ajenos.
    if criterio == "RUC":
        registros_validos = [
            r for r in registros_originales
            if re.sub(r"\D", "", str(r.get("ruc", ""))) == valor
        ]

        registros_anomalos = [
            r for r in registros_originales
            if re.sub(r"\D", "", str(r.get("ruc", ""))) != valor
        ]
    else:
        registros_validos = list(registros_originales)
        registros_anomalos = []

    paginas_completas = pagina_actual >= total_paginas

    total_coincide = (
        total_portal is not None
        and len(registros_originales) == total_portal
    )

    sin_ruc_ajeno = len(registros_anomalos) == 0

    completa = (
        paginas_completas
        and total_coincide
        and sin_ruc_ajeno
    )

    contenido = "\n".join(paginas_html)
    hash_respuesta = hashlib.sha256(
        contenido.encode("utf-8")
    ).hexdigest()

    return {
        "criterio_busqueda": criterio,
        "valor_busqueda": valor,
        "fecha_consulta": fecha_inicio.isoformat(),
        "total_resultados_portal": total_portal,

        # Filas realmente extraídas, incluidas las anómalas.
        "resultados_obtenidos": len(registros_originales),

        # Solo estos registros pueden utilizarse para enriquecer.
        "registros": registros_validos,
        "resultados_validos": len(registros_validos),

        # Evidencia de todas las filas recibidas.
        "registros_originales": registros_originales,
        "registros_anomalos": registros_anomalos,
        "resultados_anomalos": len(registros_anomalos),

        "mensaje_portal": mensaje,
        "paginas_consultadas": paginas_consultadas,
        "paginas_totales": total_paginas,
        "resultados_completos": completa,
        "motivo_incompletitud": (
            []
            if completa
            else [
                motivo for condicion, motivo in (
                    (paginas_completas, "PAGINACION_INCOMPLETA"),
                    (total_coincide, "TOTAL_PORTAL_NO_COINCIDE"),
                    (sin_ruc_ajeno, "RUC_AJENO_EN_RESULTADOS"),
                )
                if not condicion
            ]
        ),
        "hash_sha256": hash_respuesta,
        "url_portal": original.URL_PORTAL,
    }
