import asyncio
import json
import logging
import random
import urllib.parse
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from .base_scraper import BaseScraper

class UdemyScraper(BaseScraper):
    def __init__(self, headless=True):
        super().__init__(headless)

    async def get_course_urls(self, query):
        """
        Busca cursos de Udemy en Yahoo Search usando el operador 'site:udemy.com/course/'
        y extrae las URLs reales de los cursos.
        """
        course_urls = set()
        search_query = f"site:udemy.com/course/ {query}"
        encoded_query = urllib.parse.quote_plus(search_query)
        yahoo_url = f"https://search.yahoo.com/search?p={encoded_query}"
        
        logging.info(f"[Udemy] Buscando URLs en Yahoo para '{query}'...")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            try:
                await page.goto(yahoo_url, wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(3000)
                
                html = await page.content()
                soup = BeautifulSoup(html, "html.parser")
                
                links = soup.select("a[href*='udemy.com/course/']")
                for link in links:
                    href = link.get("href")
                    if not href:
                        continue
                    
                    real_url = href
                    if "/RU=" in href:
                        parts = href.split("/RU=")
                        if len(parts) > 1:
                            real_url = urllib.parse.unquote(parts[1].split("/RK=")[0])
                            
                    if "udemy.com/course/" in real_url:
                        real_url = real_url.split("?")[0]
                        if real_url.startswith("http://"):
                            real_url = real_url.replace("http://", "https://")
                        course_urls.add(real_url)
                        
            except Exception as e:
                logging.error(f"[Udemy] Error buscando en Yahoo: {e}")
            finally:
                await browser.close()
                
        logging.info(f"[Udemy] Búsqueda finalizada. Encontradas {len(course_urls)} URLs.")
        return list(course_urls)

    async def scrape_course_detail(self, page, url):
        """
        Navega al curso individual de Udemy y extrae los datos desde el bloque JSON-LD.
        """
        logging.info(f"[Udemy] Extrayendo datos de: {url}")
        course_data = {
            "url": url,
            "titulo": None,
            "descripcion": None,
            "proveedor": "Udemy",
            "rating": None,
            "num_valoraciones": None,
            "estudiantes_inscritos": None,
            "idioma": None,
            "nivel": None,
            "duracion_horas": None,
            "imagen_url": None,
            "categorias": [],
            "prerrequisitos": [],
            "habilidades_aprendidas": [],
            "ofertas": [],
            "temario": []
        }

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(2000)
            
            title = await page.title()
            if "Just a moment" in title or "Cloudflare" in title or "Verificando" in title:
                logging.warning(f"[Udemy] ¡Detección de Cloudflare activada para {url}! Título: '{title}'")
                logging.info("[Udemy] Esperando 10 segundos para ver si se resuelve automáticamente...")
                await page.wait_for_timeout(10000)
                title = await page.title()
                if "Just a moment" in title or "Cloudflare" in title:
                    logging.error("[Udemy] No se pudo saltar Cloudflare. Se recomienda ejecutar el script con headless=False para resolver el captcha manualmente.")

            html = await page.content()
            soup = BeautifulSoup(html, "html.parser")
            
            # Buscar el bloque JSON-LD de tipo "Course"
            ld_json_scripts = soup.find_all("script", type="application/ld+json")
            course_json = None
            
            for script in ld_json_scripts:
                try:
                    data = json.loads(script.string or "")
                    if isinstance(data, dict) and "@graph" in data:
                        for item in data["@graph"]:
                            if item.get("@type") == "Course":
                                course_json = item
                                break
                    elif isinstance(data, list):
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
                logging.info(f"[Udemy] JSON-LD encontrado para {url}")
                course_data["titulo"] = course_json.get("name")
                course_data["descripcion"] = course_json.get("description")
                course_data["nivel"] = course_json.get("educationalLevel")
                course_data["idioma"] = course_json.get("inLanguage")
                course_data["imagen_url"] = course_json.get("image")
                
                rating_obj = course_json.get("aggregateRating")
                if isinstance(rating_obj, dict):
                    try:
                        course_data["rating"] = float(rating_obj.get("ratingValue"))
                    except:
                        course_data["rating"] = rating_obj.get("ratingValue")
                    try:
                        course_data["num_valoraciones"] = int(rating_obj.get("ratingCount"))
                    except:
                        course_data["num_valoraciones"] = rating_obj.get("ratingCount")
                
                author = course_json.get("author")
                if author:
                    if isinstance(author, list):
                        course_data["proveedor"] = ", ".join([
                            a.get("name") if isinstance(a, dict) else a for a in author if a
                        ])
                    elif isinstance(author, dict):
                        course_data["proveedor"] = author.get("name")
                    else:
                        course_data["proveedor"] = author
                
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
                
                audience = course_json.get("audience")
                if audience:
                    aud_type = audience.get("audienceType") if isinstance(audience, dict) else None
                    if isinstance(aud_type, list):
                        course_data["prerrequisitos"] = aud_type
                    elif isinstance(aud_type, str):
                        course_data["prerrequisitos"] = [aud_type]
                
                teaches = course_json.get("teaches")
                if teaches:
                    if isinstance(teaches, list):
                        course_data["habilidades_aprendidas"] = teaches
                    else:
                        course_data["habilidades_aprendidas"] = [teaches]
                
                instance = course_json.get("hasCourseInstance")
                if isinstance(instance, dict):
                    workload = instance.get("courseWorkload")
                    if workload:
                        dur = workload.replace("PT", "").replace("H", " horas ").replace("M", " minutos")
                        course_data["duracion_horas"] = dur.strip()
                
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

                syllabus = course_json.get("syllabusSections")
                if syllabus and isinstance(syllabus, list):
                    for section in syllabus:
                        if isinstance(section, dict):
                            sect_duration = section.get("timeRequired", "")
                            if sect_duration:
                                sect_duration = sect_duration.replace("PT", "").replace("H", "h ").replace("M", "m")
                            
                            course_data["temario"].append({
                                "titulo_seccion": section.get("name"),
                                "duracion_seccion": sect_duration.strip() if sect_duration else None
                            })

            if not course_data["titulo"]:
                h1 = soup.find("h1")
                if h1:
                    course_data["titulo"] = h1.text.strip()
            
            if not course_data["descripcion"]:
                desc = soup.select_one("[data-purpose='lead-syllabus'], .clpt")
                if desc:
                    course_data["descripcion"] = desc.text.strip()
            
            enrollment_el = soup.select_one("[data-purpose='enrollment']")
            if enrollment_el:
                try:
                    text = enrollment_el.text.strip()
                    cleaned_num = "".join([c for c in text if c.isdigit()])
                    if cleaned_num:
                        course_data["estudiantes_inscritos"] = int(cleaned_num)
                except Exception:
                    pass

        except Exception as e:
            logging.error(f"[Udemy] Error extrayendo datos de {url}: {e}")
            
        return course_data

    async def run(self, query, max_courses=5, output_file="udemy_courses.json"):
        """
        Ejecuta el pipeline de scraping de Udemy utilizando sesiones limpias por cada curso.
        """
        urls = await self.get_course_urls(query)
        if not urls:
            logging.warning("[Udemy] No se encontraron cursos para extraer.")
            return []

        urls = urls[:max_courses]
        logging.info(f"[Udemy] Comenzando extracción de {len(urls)} cursos...")

        results = []
        for i, url in enumerate(urls, 1):
            logging.info(f"[Udemy] [{i}/{len(urls)}] Procesando...")
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.headless)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 800},
                    locale="es-ES"
                )
                page = await context.new_page()
                
                course_info = await self.scrape_course_detail(page, url)
                results.append(course_info)
                
                await browser.close()
                
            if i < len(urls):
                delay = random.uniform(4.0, 7.0)
                logging.info(f"[Udemy] Esperando {delay:.2f} segundos antes de iniciar el siguiente navegador...")
                await asyncio.sleep(delay)

        try:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=4)
            logging.info(f"[Udemy] ¡Guardados {len(results)} cursos en '{output_file}'")
        except Exception as e:
            logging.error(f"[Udemy] Error guardando JSON: {e}")

        return results
