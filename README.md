# SISTEMA DE MATRIZ DE SEGUIMIENTO DGAAM

Sistema local de seguimiento documental y dashboard de la Dirección General de Asuntos Ambientales Mineros (DGAAM) del MINEM.

## Requisitos
- Windows 10/11
- Python 3.13
- Git

## Instalación

Clonar el repositorio:

    git clone https://github.com/denisfiei/matriz-seguimiento-dgaam.git
    cd matriz-seguimiento-dgaam

Crear entorno virtual:

    python -m venv .venv

Activar entorno:

    .\.venv\Scripts\Activate.ps1

Instalar dependencias:

    python -m pip install -r requirements.txt

## Base de datos

El repositorio incluye database/schema.sql con la estructura de la base de datos. No contiene registros operativos.

La base debe inicializarse desde el esquema SQL antes de ejecutar la aplicación.

## Configuración

Las credenciales, claves secretas, tokens y endpoints privados deben configurarse localmente. Nunca deben publicarse en GitHub.

## Ejecución

    python app.py

Acceso local:

    http://127.0.0.1:8080

## Actualización

    git pull origin main

## Publicación de cambios

    git add .
    git commit -m "Descripción del cambio"
    git push

## Recursos incluidos

- Código de la aplicación.
- Dashboard y archivos estáticos.
- Scripts de procesamiento y validación.
- Esquema SQL.
- Recursos geográficos UBIGEO y GeoJSON.

## Seguridad

Repositorio privado. No incorporar bases de datos operativas, credenciales ni información institucional sensible.
