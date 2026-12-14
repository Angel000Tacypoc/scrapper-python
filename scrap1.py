import os
import re
import time
import unicodedata
from collections import deque
from urllib.parse import urljoin, urlparse, unquote

import requests
from bs4 import BeautifulSoup


BASE_URL = "https://elhacker.info/"
CARPETA_DESCARGAS = "descargas"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
TEXTOS_IGNORADOS = {"parent directory", "name", "last modified", "size"}


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def normalizar_texto(texto):
    """Quita acentos y pasa a minusculas para una comparacion mas flexible."""
    texto = unicodedata.normalize("NFKD", texto)
    texto = texto.encode("ascii", "ignore").decode("ascii")
    return texto.lower().strip()


def preparar_palabras_clave(texto):
    """Permite ingresar varias palabras clave separadas por coma."""
    partes = [normalizar_texto(p) for p in texto.split(",")]
    return [p for p in partes if p]


def obtener_crawl_delay(url_base, valor_por_defecto=1.0):
    """Utilidad opcional para sitios que quieras consultar antes de ejecutar.
    No se usa dentro del crawler principal de este proyecto.
    """
    return valor_por_defecto


def es_enlace_navegable(href):
    if not href:
        return False
    if href.startswith("?"):
        return False
    if href.startswith("http://") or href.startswith("https://"):
        return False
    if href.startswith("mailto:"):
        return False
    return True


def sanitizar_componente(componente):
    """Reemplaza caracteres invalidos para nombres de archivo/carpeta en Windows."""
    return re.sub(r'[<>:"|?*]', "_", componente).strip()


def ruta_local_desde_url(url_archivo):
    parsed = urlparse(url_archivo)
    ruta_relativa = unquote(parsed.path).lstrip("/")
    partes = [sanitizar_componente(p) for p in ruta_relativa.split("/") if p]
    return os.path.join(CARPETA_DESCARGAS, *partes)


# ---------------------------------------------------------------------------
# Crawler
# ---------------------------------------------------------------------------

def listar_directorio(url_objetivo, headers=HEADERS, timeout=10, reintentos=3):
    """Devuelve una lista de tuplas (nombre, url_absoluta, es_carpeta) para
    una carpeta del listado tipo Apache, o None si hubo un error irrecuperable."""
    try:
        response = requests.get(url_objetivo, headers=headers, timeout=timeout)
    except requests.exceptions.RequestException as e:
        print(f"  [!] Error de conexion en {url_objetivo}: {e}")
        return None

    if response.status_code == 429 and reintentos > 0:
        print("  [!] Too Many Requests (429). Esperando 10 segundos...")
        time.sleep(10)
        return listar_directorio(url_objetivo, headers, timeout, reintentos - 1)

    if response.status_code != 200:
        print(f"  [!] Status {response.status_code} en {url_objetivo}")
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    resultados = []
    # El listado puede usar <pre> o una tabla HTML, segun el servidor.
    for a in soup.find_all("a", href=True):
        href = a.get("href")
        nombre = a.text.strip()

        if not es_enlace_navegable(href):
            continue
        if nombre.lower() in TEXTOS_IGNORADOS:
            continue

        url_absoluta = urljoin(url_objetivo, href)
        if not url_absoluta.startswith(BASE_URL):
            continue  # no salir del dominio/ruta base

        es_carpeta = href.endswith("/")
        resultados.append((nombre, url_absoluta, es_carpeta))

    return resultados


def buscar_en_sitio(palabras_clave, url_inicio=BASE_URL, delay=0.2, max_profundidad=3, limite_resultados=20, imprimir_en_caliente=True):
    """Busca coincidencias por palabra clave usando DFS profundo y early exit.
    Profundidad máxima: 3 subcarpetas; devuelve solo los matches relevantes."""
    if not palabras_clave:
        return []

    visitados = set()
    pila = [(url_inicio, 0)]
    coincidencias = []
    paginas_visitadas = 0

    print(f"\nBuscando palabras: {palabras_clave} en {url_inicio} (profundidad max: {max_profundidad})")

    while pila and len(coincidencias) < limite_resultados:
        url_actual, profundidad = pila.pop()
        if url_actual in visitados:
            continue
        visitados.add(url_actual)

        entradas = listar_directorio(url_actual)
        paginas_visitadas += 1
        time.sleep(delay)

        if not entradas:
            continue

        carpetas = []
        for nombre, url_absoluta, es_carpeta in entradas:
            nombre_normalizado = normalizar_texto(nombre)
            if any(palabra in nombre_normalizado for palabra in palabras_clave):
                item = {
                    "nombre": nombre,
                    "url": url_absoluta,
                    "tipo": "carpeta" if es_carpeta else "archivo",
                }
                coincidencias.append(item)
                if imprimir_en_caliente:
                    print(f"[MATCH] {item['tipo']}: {item['nombre']} -> {item['url']}")
                if len(coincidencias) >= limite_resultados:
                    break

            if es_carpeta and url_absoluta not in visitados and profundidad < max_profundidad:
                carpetas.append((url_absoluta, profundidad + 1))

        if len(coincidencias) >= limite_resultados:
            break

        for url_hija, nueva_prof in reversed(carpetas):
            pila.append((url_hija, nueva_prof))

    print(f"\n[OK] Coincidencias relevantes: {len(coincidencias)} | Paginas revisadas: {paginas_visitadas}\n")
    return coincidencias


def recolectar_archivos_de_carpeta(url_carpeta, delay=1.0):
    """Recorre recursivamente una carpeta que hizo match y devuelve TODOS los
    archivos que contiene (para poder descargarla completa)."""
    archivos = []
    visitados = set()
    cola = deque([url_carpeta])

    while cola:
        actual = cola.popleft()
        if actual in visitados:
            continue
        visitados.add(actual)

        entradas = listar_directorio(actual)
        time.sleep(delay)
        if not entradas:
            continue

        for nombre, url_absoluta, es_carpeta in entradas:
            if es_carpeta:
                cola.append(url_absoluta)
            else:
                archivos.append((nombre, url_absoluta))

    return archivos


def descargar_archivo(url_archivo, destino):
    """Descarga un archivo y lo guarda en disco."""
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    try:
        respuesta = requests.get(url_archivo, headers=HEADERS, timeout=20, stream=True)
        respuesta.raise_for_status()
        with open(destino, "wb") as archivo:
            for bloque in respuesta.iter_content(chunk_size=8192):
                if bloque:
                    archivo.write(bloque)
        return True
    except requests.exceptions.RequestException as exc:
        print(f"  [!] No se pudo descargar {url_archivo}: {exc}")
        return False


def descargar_coincidencias(resultados, delay=1.0):
    """Descarga todos los archivos asociados a cada carpeta coincidente."""
    descargados = []
    for item in resultados:
        if item["tipo"] != "carpeta":
            continue
        archivos = recolectar_archivos_de_carpeta(item["url"], delay=delay)
        for nombre, url_archivo in archivos:
            destino = ruta_local_desde_url(url_archivo)
            if descargar_archivo(url_archivo, destino):
                descargados.append(destino)
    return descargados


def main():
    """Menu simple para probar el crawler desde la consola."""
    print("\n=== Scraper de elhacker.info ===")
    texto = input("Palabras clave (separadas por coma, ej: curso, linux): ").strip()
    if not texto:
        texto = "curso"

    palabras = preparar_palabras_clave(texto)
    delay = 0.2
    resultados = buscar_en_sitio(
        palabras,
        delay=delay,
        max_profundidad=3,
        limite_resultados=20,
        imprimir_en_caliente=True,
    )
    if not resultados:
        print("No se encontraron coincidencias.")
        return

    print("\nCoincidencias relevantes:")
    for indice, item in enumerate(resultados, start=1):
        print(f"{indice}. {item['nombre']} [{item['tipo']}] -> {item['url']}")

    respuesta = input("\n¿Deseas descargar todos los archivos de las carpetas encontradas? [s/N]: ").strip().lower()
    if respuesta in {"s", "si", "y", "yes"}:
        os.makedirs(CARPETA_DESCARGAS, exist_ok=True)
        descargados = descargar_coincidencias(resultados, delay=delay)
        print(f"\n[OK] Archivos descargados: {len(descargados)}")


if __name__ == "__main__":
    main()

