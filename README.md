# Scraper de elhacker.info

Programa sencillo escrito en Python para explorar el sitio `elhacker.info`,
buscar carpetas o archivos por palabras clave y descargar opcionalmente el
contenido encontrado.

## Requisitos

- Python 3.10 o superior
- Acceso a Internet

## Instalacion

Crear y activar un entorno virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Instalar las dependencias:

```powershell
pip install -r requirements.txt
```

## Uso

Desde la carpeta del proyecto:

```powershell
python scrap1.py
```

Introduce una o varias palabras separadas por comas. Por ejemplo:

```text
curso, linux
```

El programa puede mostrar coincidencias de hasta tres niveles de profundidad
y preguntar si deseas descargar los archivos de las carpetas encontradas.
Las descargas se guardan dentro de la carpeta `descargas/`.

## Dependencias

- `requests`: realiza las solicitudes HTTP.
- `beautifulsoup4`: analiza los enlaces del HTML.

## Consideraciones

- Respeta el servicio y evita usar demasiadas solicitudes seguidas.
- Verifica los permisos y las reglas del sitio antes de descargar contenido.
- El funcionamiento puede cambiar si el sitio modifica su estructura HTML.

## ¿Necesita una pagina web?

Para aprender scraping o usarlo localmente, el programa de consola es suficiente.
Una pagina web seria útil si quieres ofrecer una interfaz visual o permitir
que varias personas usen el scraper sin instalar Python.

Para este proyecto, lo mejor ahora es mantener la version de consola, subirla
a GitHub y publicar el repositorio en su forma actual.
