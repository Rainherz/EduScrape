import asyncio
import json
import logging
import random
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from .base_scraper import BaseScraper

class CourseraScraper(BaseScraper):
    def __init__(self, headless=True):
        super().__init__(headless)
        self.base_url = "https://www.coursera.org"

    async def get_course_urls(self, query, max_pages=1):
        """
        Navega por las páginas de búsqueda de Coursera para una consulta dada
        y recolecta los enlaces a los cursos individuales.
        """
        course_urls = set()
        logging.info(f"[Coursera] Iniciando búsqueda para: '{query}' (páx. máx: {max_pages})")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            for page_num in range(1, max_pages + 1):
                search_url = f"{self.base_url}/search?query={query}&page={page_num}"
                logging.info(f"[Coursera] Buscando en página {page_num}: {search_url}")
                
                try:
                    await page.goto(search_url, wait_until="networkidle", timeout=60000)
                    await page.wait_for_timeout(2000)
                    
                    html = await page.content()
                    soup = BeautifulSoup(html, "html.parser")
                    
                    links = soup.select("a[href*='/learn/']")
                    page_urls_count = 0
                    
                    for link in links:
                        href = link.get("href")
                        if not href:
                            continue
                        
                        if href.startswith("/"):
                            full_url = f"{self.base_url}{href}"
                        elif href.startswith("http"):
                            full_url = href
                        else:
                            continue
                        
                        if "?" in full_url:
                            full_url = full_url.split("?")[0]
                            
                        if "/learn/" in full_url:
                            if full_url not in course_urls:
                                course_urls.add(full_url)
                                page_urls_count += 1
                                
                    logging.info(f"[Coursera] Página {page_num}: Encontrados {page_urls_count} enlaces nuevos.")
                    await asyncio.sleep(random.uniform(2, 4))
                    
                except Exception as e:
                    logging.error(f"[Coursera] Error en página de búsqueda {page_num}: {e}")
                    
            await browser.close()
            
        logging.info(f"[Coursera] Búsqueda finalizada. Encontradas {len(course_urls)} URLs.")
        return list(course_urls)

    async def scrape_course_detail(self, page, url):
        """
        Navega a la URL de un curso individual y extrae la información structured JSON-LD
        con fallbacks a selectores HTML tradicionales.
        """
        logging.info(f"[Coursera] Extrayendo datos de: {url}")
        course_data = {
            "url": url,
            "titulo": None,
            "descripcion": None,
            "proveedor": None,
            "rating": None,
            "num_valoraciones": None,
            "estudiantes_inscritos": None,
            "idioma": None,
            "nivel": None,
            "habilidades_aprendidas": [],
            "temario": [],
            "ayuda_economica_disponible": None,
            "certificado_otorgado": None,
            "imagen_url": None,
            "categorias": [],
            "prerrequisitos": [],
            "idiomas_disponibles": [],
            "ofertas": [],
            "resenas": []
        }

        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
            await page.wait_for_timeout(1000)
            
            html = await page.content()
            soup = BeautifulSoup(html, "html.parser")
            
            # Buscar el bloque JSON-LD de tipo "Course"
            ld_json_scripts = soup.find_all("script", type="application/ld+json")
            course_json = None
            
            for script in ld_json_scripts:
                try:
                    data = json.loads(script.string or "")
                    if isinstance(data, list):
                        for item in data:
                            if item.get("@type") == "Course":
                                course_json = item
                                break
                    elif data.get("@type") == "Course":
                        course_json = data
                        break
                except Exception:
                    continue
                if course_json:
                    break
            
            if course_json:
                logging.info(f"[Coursera] JSON-LD encontrado para {url}")
                course_data["titulo"] = course_json.get("name")
                course_data["descripcion"] = course_json.get("description")
                
                provider = course_json.get("provider")
                if isinstance(provider, dict):
                    course_data["proveedor"] = provider.get("name")
                elif isinstance(provider, str):
                    course_data["proveedor"] = provider
                
                rating = course_json.get("aggregateRating")
                if isinstance(rating, dict):
                    course_data["rating"] = rating.get("ratingValue")
                    course_data["num_valoraciones"] = rating.get("ratingCount")
                
                course_data["estudiantes_inscritos"] = course_json.get("totalHistoricalEnrollment")
                course_data["idioma"] = course_json.get("inLanguage")
                course_data["nivel"] = course_json.get("educationalLevel")
                
                teaches = course_json.get("teaches")
                if teaches:
                    if isinstance(teaches, list):
                        course_data["habilidades_aprendidas"] = teaches
                    elif isinstance(teaches, str):
                        course_data["habilidades_aprendidas"] = [teaches]
                
                syllabus = course_json.get("syllabusSections")
                if syllabus and isinstance(syllabus, list):
                    for section in syllabus:
                        if isinstance(section, dict):
                            course_data["temario"].append({
                                "titulo_seccion": section.get("name"),
                                "descripcion_seccion": section.get("description")
                            })

                course_data["ayuda_economica_disponible"] = course_json.get("financialAidEligible")
                
                cert = course_json.get("educationalCredentialAwarded")
                if isinstance(cert, dict):
                    course_data["certificado_otorgado"] = cert.get("name")
                elif isinstance(cert, list):
                    course_data["certificado_otorgado"] = [
                        c.get("name") if isinstance(c, dict) else c for c in cert if c
                    ]
                else:
                    course_data["certificado_otorgado"] = cert
                
                image_val = course_json.get("image")
                if isinstance(image_val, list) and len(image_val) > 0:
                    course_data["imagen_url"] = image_val[0]
                else:
                    course_data["imagen_url"] = image_val
                
                about = course_json.get("about")
                if about:
                    if isinstance(about, list):
                        course_data["categorias"] = [
                            item.get("name") if isinstance(item, dict) else item 
                            for item in about if item
                        ]
                    elif isinstance(about, dict):
                        names = about.get("name")
                        if isinstance(names, list):
                            course_data["categorias"] = names
                        else:
                            course_data["categorias"] = [names]
                    else:
                        course_data["categorias"] = [about]
                
                prereqs = course_json.get("coursePrerequisites")
                if prereqs:
                    if isinstance(prereqs, list):
                        course_data["prerrequisitos"] = [
                            item.get("name") if isinstance(item, dict) else item 
                            for item in prereqs if item
                        ]
                    elif isinstance(prereqs, dict):
                        course_data["prerrequisitos"] = [prereqs.get("name")]
                    else:
                        course_data["prerrequisitos"] = [prereqs]
                        
                langs = course_json.get("availableLanguage")
                if langs:
                    if isinstance(langs, list):
                        course_data["idiomas_disponibles"] = langs
                    else:
                        course_data["idiomas_disponibles"] = [langs]

                offers = course_json.get("offers")
                offers_clean = []
                if offers:
                    if isinstance(offers, list):
                        for offer in offers:
                            if isinstance(offer, dict):
                                offers_clean.append({
                                    "precio": offer.get("price"),
                                    "moneda": offer.get("priceCurrency"),
                                    "categoria": offer.get("category")
                                })
                    elif isinstance(offers, dict):
                        offers_clean.append({
                            "precio": offers.get("price"),
                            "moneda": offers.get("priceCurrency"),
                            "categoria": offers.get("category")
                        })
                course_data["ofertas"] = offers_clean

                reviews = course_json.get("review")
                reviews_clean = []
                if reviews:
                    if isinstance(reviews, list):
                        for rev in reviews:
                            if isinstance(rev, dict):
                                author = rev.get("author")
                                author_name = author.get("name") if isinstance(author, dict) else author
                                rating_obj = rev.get("reviewRating")
                                rating_val = rating_obj.get("ratingValue") if isinstance(rating_obj, dict) else None
                                reviews_clean.append({
                                    "autor": author_name,
                                    "fecha": rev.get("datePublished"),
                                    "comentario": rev.get("reviewBody"),
                                    "calificacion": rating_val
                                })
                    elif isinstance(reviews, dict):
                        author = reviews.get("author")
                        author_name = author.get("name") if isinstance(author, dict) else author
                        rating_obj = reviews.get("reviewRating")
                        rating_val = rating_obj.get("ratingValue") if isinstance(rating_obj, dict) else None
                        reviews_clean.append({
                            "autor": author_name,
                            "fecha": reviews.get("datePublished"),
                            "comentario": reviews.get("reviewBody"),
                            "calificacion": rating_val
                        })
                course_data["resenas"] = reviews_clean

            if not course_data["titulo"]:
                h1 = soup.find("h1")
                if h1:
                    course_data["titulo"] = h1.text.strip()
            
            if not course_data["descripcion"]:
                desc = soup.select_one("div.content-section, [class*='description'], [class*='about-section']")
                if desc:
                    course_data["descripcion"] = desc.text.strip()

        except Exception as e:
            logging.error(f"[Coursera] Error extrayendo datos de {url}: {e}")
            
        return course_data

    async def run(self, query, max_pages=1, output_file="coursera_courses.json"):
        """
        Ejecuta el pipeline completo de scraping para Coursera.
        """
        urls = await self.get_course_urls(query, max_pages)
        if not urls:
            logging.warning("[Coursera] No se encontraron URLs de cursos para extraer.")
            return []

        results = []
        logging.info(f"[Coursera] Comenzando extracción de detalles para {len(urls)} cursos...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            for i, url in enumerate(urls, 1):
                logging.info(f"[Coursera] [{i}/{len(urls)}] Procesando...")
                course_info = await self.scrape_course_detail(page, url)
                results.append(course_info)
                
                delay = random.uniform(2.5, 5.0)
                logging.info(f"[Coursera] Esperando {delay:.2f} segundos...")
                await asyncio.sleep(delay)
                
            await browser.close()

        try:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=4)
            logging.info(f"[Coursera] ¡Guardados {len(results)} cursos en '{output_file}'")
        except Exception as e:
            logging.error(f"[Coursera] Error guardando JSON: {e}")

        return results
