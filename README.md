# SISTEMA DE MATRIZ DE SEGUIMIENTO DGAAM

Sistema local de seguimiento documental y dashboard de la Dirección General de Asuntos Ambientales Mineros (DGAAM) del MINEM.

## 1. Requisitos

- Windows 10 u 11.
- Python 3.13.
- Git.
- Acceso al repositorio privado de GitHub.

## 2. Descargar el proyecto

Clonar el repositorio:

    git clone https://github.com/denisfiei/matriz-seguimiento-dgaam.git
    cd matriz-seguimiento-dgaam

## 3. Crear el entorno e instalar dependencias

Crear el entorno virtual:

    python -m venv .venv

Instalar las dependencias:

    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

## 4. Inicializar la base de datos

Ejecutar:

    .\.venv\Scripts\python.exe scripts/inicializar_base_datos.py

Este procedimiento crea la base SQLite a partir de database/schema.sql cuando todavía no existe. No incorpora registros operativos.

## 5. Configurar el acceso al sistema

Crear el administrador y generar la clave secreta local:

    .\.venv\Scripts\python.exe scripts/configurar_autenticacion.py

El instalador solicitará el correo y la contraseña del administrador. La contraseña se almacena mediante un hash seguro.

Los archivos de autenticación se generan localmente en config/. No deben publicarse en GitHub.

Este instalador está destinado a instalaciones nuevas. No debe ejecutarse si ya existe una configuración de autenticación.

## 6. Ejecutar la aplicación

    .\.venv\Scripts\python.exe app.py

Acceso local:

    http://127.0.0.1:8080

## 7. Base de datos y datos operativos

El repositorio contiene database/schema.sql y el inicializador de SQLite, pero no contiene la base de datos operativa ni los registros institucionales.

Para utilizar información real, esta debe incorporarse mediante los procedimientos y fuentes autorizados por la institución.

## 8. Integraciones externas

Las integraciones con Google Sheets u otros servicios externos requieren configuración local. Sus URLs privadas, credenciales, tokens y claves no forman parte del repositorio.

## 9. Actualizar el proyecto

Para obtener los cambios publicados:

    git pull origin main

## 10. Publicar cambios

Solo para usuarios autorizados a modificar el repositorio:

    git add .
    git commit -m "Descripción del cambio"
    git push

## 11. Recursos incluidos

- Código de la aplicación Flask.
- Dashboard y archivos estáticos.
- Scripts de procesamiento, validación e inicialización.
- Esquema SQL de la base de datos.
- Recursos geográficos UBIGEO y GeoJSON.
- Dependencias del proyecto.

## 12. Seguridad

El repositorio es privado. No se deben incorporar bases de datos operativas, archivos con información personal o institucional sensible, credenciales, claves secretas ni tokens.
