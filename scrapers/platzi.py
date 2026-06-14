import asyncio
import json
import logging
import random
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from .base_scraper import BaseScraper

class PlatziScraper(BaseScraper):
    def __init__(self, headless=True):
        super().__init__(headless)
        self.base_url = "https://platzi.com"

    async def get_course_urls(self, query):
        """
        Navega al catálogo de cursos de Platzi, recolecta todos los enlaces de cursos
        y filtra aquellos que coincidan con la consulta en su URL o texto.
        """
        course_urls = set()
        catalog_url = f"{self.base_url}/cursos/"
        logging.info(f"[Platzi] Obteniendo enlaces desde el catálogo: {catalog_url}")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            try:
                await page.goto(catalog_url, wait_until="domcontentloaded", timeout=40000)
                await page.wait_for_timeout(3000)
                
                html = await page.content()
                soup = BeautifulSoup(html, "html.parser")
                
                links = soup.select("a[href*='/cursos/']")
                logging.info(f"[Platzi] Se encontraron {len(links)} enlaces de cursos totales en el DOM.")
                
                query_lower = query.lower()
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
                    
                    url_clean = full_url.split("?")[0]
                    if url_clean.endswith("/cursos/") or url_clean.endswith("/cursos"):
                        continue
                        
                    text_lower = link.get_text().lower()
                    if query_lower in url_clean.lower() or query_lower in text_lower:
                        if url_clean not in course_urls:
                            course_urls.add(url_clean)
                            
            except Exception as e:
                logging.error(f"[Platzi] Error procesando el catálogo: {e}")
            finally:
                await browser.close()
                
        logging.info(f"[Platzi] Búsqueda finalizada. Total de URLs filtradas para '{query}': {len(course_urls)}")
        return list(course_urls)

    async def scrape_course_detail(self, page, url):
        """
        Navega a la URL de un curso de Platzi y extrae los datos usando el bloque JSON-LD.
        """
        logging.info(f"[Platzi] Extrayendo datos de: {url}")
        course_data = {
            "url": url,
            "titulo": None,
            "descripcion": None,
            "proveedor": "Platzi",
            "rating": None,
            "num_valoraciones": None,
            "estudiantes_inscritos": None,
            "idioma": "es",
            "nivel": None,
            "duracion_horas": None,
            "imagen_url": None,
            "categorias": [],
            "ofertas": [],
            "temario": []
        }

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(2000)
            
            html = await page.content()
            soup = BeautifulSoup(html, "html.parser")
            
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
                logging.info(f"[Platzi] JSON-LD encontrado para {url}")
                course_data["titulo"] = course_json.get("name")
                course_data["descripcion"] = course_json.get("description")
                course_data["nivel"] = course_json.get("educationalLevel")
                
                image_obj = course_json.get("image")
                if isinstance(image_obj, dict):
                    course_data["imagen_url"] = image_obj.get("url")
                elif isinstance(image_obj, str):
                    course_data["imagen_url"] = image_obj
                
                rating_obj = course_json.get("aggregateRating")
                if isinstance(rating_obj, dict):
                    try:
                        course_data["rating"] = float(rating_obj.get("ratingValue"))
                    except:
                        course_data["rating"] = rating_obj.get("ratingValue")
                    try:
                        course_data["num_valoraciones"] = int(rating_obj.get("reviewCount"))
                    except:
                        course_data["num_valoraciones"] = rating_obj.get("reviewCount")
                
                instance = course_json.get("hasCourseInstance")
                if isinstance(instance, dict):
                    workload = instance.get("courseWorkload")
                    if workload:
                        course_data["duracion_horas"] = workload.replace("PT", "").replace("H", " horas")
                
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
                
                offers = course_json.get("offers")
                offers_clean = []
                if offers:
                    sub_offers = offers.get("offers") if isinstance(offers, dict) else None
                    if sub_offers and isinstance(sub_offers, list):
                        for offer in sub_offers:
                            if isinstance(offer, dict):
                                offers_clean.append({
                                    "plan": offer.get("name"),
                                    "precio": offer.get("price"),
                                    "moneda": offer.get("priceCurrency")
                                })
                    elif isinstance(offers, dict):
                        offers_clean.append({
                            "plan": offers.get("name"),
                            "precio": offers.get("price"),
                            "moneda": offers.get("priceCurrency")
                        })
                course_data["ofertas"] = offers_clean

            if not course_data["titulo"]:
                h1 = soup.find("h1")
                if h1:
                    course_data["titulo"] = h1.text.strip()
            
            if not course_data["descripcion"]:
                desc = soup.select_one(".Hero-description, [class*='description']")
                if desc:
                    course_data["descripcion"] = desc.text.strip()

            # Extraer temario (Syllabus) estructurado de Platzi
            syllabus_container = soup.select_one("[class*='Syllabus-module_Syllabus__']")
            if syllabus_container:
                sections = syllabus_container.find_all("article", recursive=False)
                for section in sections:
                    title_el = section.select_one("h3[class*='SyllabusSection__Title']")
                    section_title = title_el.text.strip() if title_el else None
                    if not section_title:
                        continue
                    
                    classes = []
                    class_els = section.select("h3[class*='Item__Title']")
                    for el in class_els:
                        class_title = el.text.strip()
                        if class_title and class_title not in classes:
                            classes.append(class_title)
                    
                    course_data["temario"].append({
                        "titulo_seccion": section_title,
                        "clases": classes
                    })

        except Exception as e:
            logging.error(f"[Platzi] Error extrayendo datos de {url}: {e}")
            
        return course_data

    async def run(self, query, max_courses=5, output_file="platzi_courses.json"):
        """
        Ejecuta el pipeline de scraping para Platzi.
        """
        urls = await self.get_course_urls(query)
        if not urls:
            logging.warning("[Platzi] No se encontraron cursos para extraer.")
            return []

        urls = urls[:max_courses]
        logging.info(f"[Platzi] Comenzando extracción de {len(urls)} cursos...")

        results = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = await context.new_page()

            for i, url in enumerate(urls, 1):
                logging.info(f"[Platzi] [{i}/{len(urls)}] Procesando...")
                course_info = await self.scrape_course_detail(page, url)
                results.append(course_info)
                
                delay = random.uniform(2.5, 4.5)
                logging.info(f"[Platzi] Esperando {delay:.2f} segundos...")
                await asyncio.sleep(delay)
                
            await browser.close()

        try:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=4)
            logging.info(f"[Platzi] ¡Guardados {len(results)} cursos en '{output_file}'")
        except Exception as e:
            logging.error(f"[Platzi] Error guardando JSON: {e}")

        return results
