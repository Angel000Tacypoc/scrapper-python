# Scraper de Ciudad del Saber

Consulta el directorio de organizaciones de Ciudad del Saber y prioriza empresas de tecnología, emprendimientos y startups mediante señales observables en el nombre, categoría y datos públicos.

La puntuación es orientativa. No demuestra que una organización esté contratando; sirve para ordenar una revisión comercial o de oportunidades laborales.

## Uso

Desde esta carpeta o desde la raíz del proyecto:

```powershell
..\scrapping-elhacker.venv\Scripts\python.exe scraper.py --startup-only --keywords "software,datos"
```

`--startup-only` añade señales de startup, emprendimiento, tecnología e innovación al ranking. Es una priorización heurística: el backend actual no expone de forma compatible el filtro de categoría que usa una versión anterior del frontend.

Para consultar todas las categorías:

```powershell
..\scrapping-elhacker.venv\Scripts\python.exe scraper.py --keywords "tecnologia,empleo"
```

Los resultados se guardan en `resultados/organizaciones_priorizadas.csv` y `resultados/organizaciones_priorizadas.json`.

El scraper lee `robots.txt`, limita la frecuencia de peticiones, reintenta respuestas temporales y no descarga recursos del sitio.
