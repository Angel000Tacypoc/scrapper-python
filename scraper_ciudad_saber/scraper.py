import argparse
import csv
import json
import re
import time
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import parse_qs, urldefrag, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


START_URL = "https://ciudaddelsaber.org/es/directorio"
API_URL = "https://backend.ciudaddelsaber.org/api/organizations"
DETAIL_URL = "https://ciudaddelsaber.org/directorio/"
USER_AGENT = "CiudadSaberDirectoryResearch/1.0 (contacto local; respetuoso con robots.txt)"
DEFAULT_DELAY = 1.0
TYPE_STARTUP = "6"

TECH_TERMS = {
    "tecnologia": 3,
    "technology": 3,
    "software": 4,
    "saas": 5,
    "fintech": 5,
    "biotech": 5,
    "edtech": 5,
    "healthtech": 5,
    "deep tech": 5,
    "inteligencia artificial": 5,
    "machine learning": 5,
    "datos": 2,
    "digital": 3,
    "innovacion": 3,
    "app": 2,
    "plataforma": 2,
    "telematics": 4,
}
GROWTH_TERMS = {
    "startup": 5,
    "emprendimiento": 4,
    "emprendimientos": 4,
    "escalable": 4,
    "crecimiento": 3,
    "aceleracion": 3,
    "incubacion": 3,
    "inversion": 3,
}
HIRING_TERMS = {
    "empleo": 5,
    "vacante": 5,
    "vacantes": 5,
    "trabaja con nosotros": 6,
    "careers": 6,
    "join us": 6,
    "equipo": 2,
    "talento": 3,
    "contratacion": 5,
}


@dataclass
class Organization:
    name: str
    category: str
    email: str
    url: str
    text: str
    score: int = 0
    matched_signals: str = ""


def normalize(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(char for char in text if not unicodedata.combining(char)).lower().strip()


def clean_text(text):
    return re.sub(r"\s+", " ", text or "").strip()


def build_url_with_page(url, page):
    parsed = urlparse(url)
    query = parse_qs(parsed.query, keep_blank_values=True)
    query["page"] = [str(page)]
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True), fragment=""))


class DirectoryScraper:
    def __init__(self, delay=DEFAULT_DELAY, timeout=20):
        self.delay = delay
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "es-PA,es;q=0.9"})
        self.last_request = 0.0
        self.robots = {}
        for host in ("ciudaddelsaber.org", "backend.ciudaddelsaber.org"):
            parser = RobotFileParser(f"https://{host}/robots.txt")
            try:
                parser.read()
                self.robots[host] = parser
            except (OSError, requests.RequestException):
                pass

    def fetch(self, url):
        host = urlparse(url).netloc
        if host in self.robots and not self.robots[host].can_fetch(USER_AGENT, url):
            raise RuntimeError(f"robots.txt no permite consultar {url}")
        wait = self.delay - (time.monotonic() - self.last_request)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            try:
                response = self.session.get(url, timeout=self.timeout)
                self.last_request = time.monotonic()
                if response.status_code == 429 and attempt < 2:
                    time.sleep(10 * (attempt + 1))
                    continue
                response.raise_for_status()
                return response.text
            except requests.RequestException:
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"No se pudo obtener {url}")

    @staticmethod
    def parse_api_organizations(payload):
        organizations = []
        for entry in payload.get("data", []):
            attributes = entry.get("attributes", {})
            name = clean_text(attributes.get("directoryName", ""))
            slug = attributes.get("slug", "")
            if not name or not slug:
                continue
            text = clean_text(json.dumps(attributes, ensure_ascii=False))
            category = ""
            category_match = re.search(
                r"\b(EMPRESAS|EMPRENDIMIENTOS|STARTUPS INVERTIDAS|ONG|GOBIERNO NACIONAL|PROGRAMAS ACADEMICOS)\b",
                text.upper(),
            )
            if category_match:
                category = category_match.group(1)
            organizations.append(
                Organization(
                    name=name,
                    category=category,
                    email=attributes.get("email", ""),
                    url=urljoin(DETAIL_URL, slug),
                    text=text,
                )
            )
        return organizations

    @staticmethod
    def parse_organizations(html, base_url):
        soup = BeautifulSoup(html, "html.parser")
        organizations = []
        seen = set()
        for link in soup.select('a[href*="/directorio/"]'):
            url, _ = urldefrag(urljoin(base_url, link.get("href", "")))
            parsed = urlparse(url)
            if parsed.netloc != urlparse(START_URL).netloc or url.rstrip("/") == START_URL:
                continue
            if url in seen:
                continue
            seen.add(url)

            container = link.find_parent(["article", "li"])
            if container is None:
                container = link.parent
            text = clean_text(container.get_text(" ", strip=True))
            heading = container.find(["h2", "h3", "h4"])
            image = container.find("img")
            name = clean_text(heading.get_text(" ", strip=True)) if heading else ""
            if not name and image:
                name = clean_text(image.get("alt", ""))
            if not name:
                name = parsed.path.rstrip("/").rsplit("/", 1)[-1].replace("-", " ")

            category = ""
            category_match = re.search(
                r"\b(EMPRESAS|EMPRENDIMIENTOS|STARTUPS INVERTIDAS|ONG|GOBIERNO NACIONAL|PROGRAMAS ACADEMICOS)\b",
                text.upper(),
            )
            if category_match:
                category = category_match.group(1)
            email_match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
            organizations.append(Organization(name, category, email_match.group(0) if email_match else "", url, text))
        return organizations

    def scrape(self, max_pages=30, type_filter=None):
        results = []
        seen_urls = set()
        for page in range(1, max_pages + 1):
            query = [
                ("fields[]", "directoryName"),
                ("fields[]", "slug"),
                ("fields[]", "email"),
                ("populate", "*"),
                ("pagination[page]", str(page)),
                ("pagination[pageSize]", "100"),
                ("locale", "es"),
            ]
            url = API_URL + "?" + urlencode(query)
            payload = json.loads(self.fetch(url))
            organizations = self.parse_api_organizations(payload)
            new_items = [item for item in organizations if item.url not in seen_urls]
            for item in new_items:
                seen_urls.add(item.url)
            results.extend(new_items)
            print(f"Pagina {page}: {len(new_items)} organizaciones nuevas (total: {len(results)})")
            pagination = payload.get("meta", {}).get("pagination", {})
            if not new_items or page >= pagination.get("pageCount", page):
                break
        return results


def score_organization(item, keywords):
    haystack = normalize(" ".join((item.name, item.category, item.text)))
    signals = []
    score = 0
    for group in (TECH_TERMS, GROWTH_TERMS, HIRING_TERMS):
        for term, points in group.items():
            if normalize(term) in haystack:
                score += points
                signals.append(term)
    for keyword in keywords:
        if normalize(keyword) in haystack:
            score += 2
            signals.append(f"keyword:{keyword}")
    item.score = score
    item.matched_signals = ", ".join(dict.fromkeys(signals))
    return item


def export_results(results, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / "organizaciones_priorizadas.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(asdict(results[0]).keys()) if results else ["name"])
        writer.writeheader()
        writer.writerows(asdict(item) for item in results)
    with (output_dir / "organizaciones_priorizadas.json").open("w", encoding="utf-8") as file:
        json.dump([asdict(item) for item in results], file, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Prioriza organizaciones del directorio de Ciudad del Saber.")
    parser.add_argument("--keywords", default="", help="Palabras adicionales separadas por coma.")
    parser.add_argument("--startup-only", action="store_true", help="Consulta el filtro de startups del sitio.")
    parser.add_argument("--max-pages", type=int, default=30)
    parser.add_argument("--min-score", type=int, default=1)
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY)
    parser.add_argument("--output", type=Path, default=Path("resultados"))
    args = parser.parse_args()

    keywords = [item.strip() for item in args.keywords.split(",") if item.strip()]
    if args.startup_only:
        keywords.extend(["startup", "emprendimiento", "tecnologia", "innovacion"])
    scraper = DirectoryScraper(delay=max(0.5, args.delay))
    organizations = scraper.scrape(args.max_pages)
    ranked = [score_organization(item, keywords) for item in organizations]
    ranked = sorted((item for item in ranked if item.score >= args.min_score), key=lambda item: (-item.score, normalize(item.name)))
    export_results(ranked, args.output)
    print(f"\nResultados priorizados: {len(ranked)}")
    for index, item in enumerate(ranked, 1):
        print(f"{index:>3}. [{item.score:>2}] {item.name} | {item.category or 'SIN CATEGORIA'} | {item.email or 'sin email'}")
        print(f"     {item.url}")
    print(f"\nArchivos guardados en: {args.output.resolve()}")


if __name__ == "__main__":
    main()