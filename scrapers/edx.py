import asyncio
import json
import logging
import random
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright
from .base_scraper import BaseScraper

class EdxScraper(BaseScraper):
    def __init__(self, headless=True):
        super().__init__(headless)
        self.base_url = "https://www.edx.org"

    async def get_course_urls(self, query, max_courses=5):
        """
        Navega por las páginas de búsqueda de edX para una consulta dada
        y recolecta los enlaces a los cursos individuales.
        """
        course_urls = set()
        search_url = f"{self.base_url}/search?q={query}"
        logging.info(f"[edX] Iniciando búsqueda para: '{query}' en {search_url}")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=self.headless)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 800}
            )
            page = await context.new_page()

            try:
                await page.goto(search_url, wait_until="domcontentloaded", timeout=50000)
                # Esperar a que los elementos del buscador se carguen
                await page.wait_for_timeout(5000)
                
                html = await page.content()
                soup = BeautifulSoup(html, "html.parser")
                
                # Encontrar enlaces de cursos
                all_links = soup.find_all("a")
                logging.info(f"[edX] Encontrados {len(all_links)} enlaces en total en la página de búsqueda.")
                
                for link in all_links:
                    href = link.get("href", "")
                    # edX usualmente contiene /learn/ o /course/ para páginas de detalle
                    if "/learn/" in href or "/course/" in href:
                        # Limpiar parámetros de consulta
                        clean_href = href.split("?")[0]
                        
                        if clean_href.startswith("/"):
                            full_url = f"{self.base_url}{clean_href}"
                        elif clean_href.startswith("http"):
                            full_url = clean_href
                        else:
                            continue
                            
                        course_urls.add(full_url)
                        if len(course_urls) >= max_courses * 2: # Recolectamos de sobra para filtrar después
                            break
                            
            except Exception as e:
                logging.error(f"[edX] Error en página de búsqueda: {e}")
            finally:
                await browser.close()
                
        url_list = list(course_urls)[:max_courses]
        logging.info(f"[edX] Búsqueda finalizada. Encontradas y seleccionadas {len(url_list)} URLs de cursos.")
        return url_list

    async def scrape_course_detail(self, page, url):
        """
        Navega a la URL de un curso individual y extrae la información structured JSON-LD
        con fallbacks a selectores HTML tradicionales y análisis de texto.
        """
        logging.info(f"[edX] Extrayendo datos de: {url}")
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
            "resenas": [],
            "instructores": []
        }

        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=40000)
            await page.wait_for_timeout(2000)
            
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
                            if isinstance(item, dict) and item.get("@type") == "Course":
                                course_json = item
                                break
                    elif isinstance(data, list):
                        for item in data:
                            if isinstance(item, dict) and item.get("@type") == "Course":
                                course_json = item
                                break
                    elif isinstance(data, dict) and data.get("@type") == "Course":
                        course_json = data
                        break
                except Exception:
                    continue
                if course_json:
                    break
            
            if course_json:
                logging.info(f"[edX] JSON-LD encontrado para {url}")
                course_data["titulo"] = course_json.get("name")
                course_data["descripcion"] = course_json.get("description")
                
                # Proveedor (College/University)
                provider = course_json.get("provider")
                if isinstance(provider, list):
                    providers_list = []
                    for p in provider:
                        if isinstance(p, dict):
                            providers_list.append(p.get("name"))
                        elif isinstance(p, str):
                            providers_list.append(p)
                    course_data["proveedor"] = ", ".join([p for p in providers_list if p])
                elif isinstance(provider, dict):
                    course_data["proveedor"] = provider.get("name")
                elif isinstance(provider, str):
                    course_data["proveedor"] = provider

                # Rating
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
                
                course_data["estudiantes_inscritos"] = course_json.get("totalHistoricalEnrollment")
                course_data["idioma"] = course_json.get("inLanguage")
                course_data["nivel"] = course_json.get("educationalLevel")
                
                # Habilidades
                teaches = course_json.get("teaches")
                if teaches:
                    if isinstance(teaches, list):
                        course_data["habilidades_aprendidas"] = teaches
                    elif isinstance(teaches, str):
                        course_data["habilidades_aprendidas"] = [teaches]
                
                # Temario (syllabus)
                syllabus = course_json.get("syllabusSections")
                if syllabus and isinstance(syllabus, list):
                    for section in syllabus:
                        if isinstance(section, dict):
                            course_data["temario"].append({
                                "titulo_seccion": section.get("name"),
                                "descripcion_seccion": section.get("description")
                            })
                elif teaches:
                    for skill in teaches:
                        course_data["temario"].append({
                            "titulo_seccion": skill,
                            "descripcion_seccion": None
                        })
                
                # Ayuda Económica
                course_data["ayuda_economica_disponible"] = course_json.get("financialAidEligible")
                
                # Certificado
                cert = course_json.get("educationalCredentialAwarded")
                if isinstance(cert, dict):
                    course_data["certificado_otorgado"] = cert.get("name")
                elif isinstance(cert, list):
                    course_data["certificado_otorgado"] = [
                        c.get("name") if isinstance(c, dict) else c for c in cert if c
                    ]
                else:
                    course_data["certificado_otorgado"] = cert

                # Imagen
                image_val = course_json.get("image")
                if isinstance(image_val, list) and len(image_val) > 0:
                    course_data["imagen_url"] = image_val[0]
                else:
                    course_data["imagen_url"] = image_val
                
                # Categorías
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
                
                # Prerrequisitos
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
                
                # Idiomas
                langs = course_json.get("availableLanguage")
                if langs:
                    if isinstance(langs, list):
                        course_data["idiomas_disponibles"] = langs
                    else:
                        course_data["idiomas_disponibles"] = [langs]

                # Ofertas (Precios)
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

                # Reseñas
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

                # Instructores
                instructores = []
                course_instances = course_json.get("hasCourseInstance")
                if course_instances and isinstance(course_instances, list):
                    for ci in course_instances:
                        if isinstance(ci, dict):
                            instructors = ci.get("instructor")
                            if instructors:
                                if isinstance(instructors, list):
                                    for inst in instructors:
                                        if isinstance(inst, dict) and inst.get("name"):
                                            instructores.append(inst.get("name"))
                                elif isinstance(instructors, dict) and instructors.get("name"):
                                    instructores.append(instructors.get("name"))
                course_data["instructores"] = list(set(instructores))

            # --- Fallbacks HTML/Text ---
            if not course_data["titulo"]:
                h1 = soup.find("h1")
                if h1:
                    course_data["titulo"] = h1.text.strip()
            
            if not course_data["descripcion"]:
                desc = soup.select_one("div.content-section, [class*='description'], [class*='about-section'], main div div p")
                if desc:
                    course_data["descripcion"] = desc.text.strip()

            if course_data["ayuda_economica_disponible"] is None:
                text_content = soup.get_text().lower()
                if "financial aid" in text_content or "ayuda económica" in text_content or "financial assistance" in text_content:
                    course_data["ayuda_economica_disponible"] = True
                else:
                    course_data["ayuda_economica_disponible"] = False

            if not course_data["certificado_otorgado"]:
                has_paid_cert = False
                for off in course_data["ofertas"]:
                    if off.get("categoria") == "Paid" or off.get("precio") is not None:
                        has_paid_cert = True
                if has_paid_cert:
                    course_data["certificado_otorgado"] = "Verified Certificate"

        except Exception as e:
            logging.error(f"[edX] Error extrayendo datos de {url}: {e}")
            
        return course_data

    async def run(self, query, max_courses=5, output_file="edx_courses.json"):
        """
        Ejecuta el pipeline de scraping de edX utilizando sesiones limpias por cada curso.
        """
        urls = await self.get_course_urls(query, max_courses)
        if not urls:
            logging.warning("[edX] No se encontraron cursos para extraer.")
            return []

        logging.info(f"[edX] Comenzando extracción de {len(urls)} cursos...")
        results = []
        
        for i, url in enumerate(urls, 1):
            logging.info(f"[edX] [{i}/{len(urls)}] Procesando...")
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=self.headless)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    viewport={"width": 1280, "height": 800}
                )
                page = await context.new_page()
                
                course_info = await self.scrape_course_detail(page, url)
                results.append(course_info)
                
                await browser.close()
                
            if i < len(urls):
                delay = random.uniform(3.0, 6.0)
                logging.info(f"[edX] Esperando {delay:.2f} segundos antes del siguiente curso...")
                await asyncio.sleep(delay)

        try:
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(results, f, ensure_ascii=False, indent=4)
            logging.info(f"[edX] ¡Guardados {len(results)} cursos en '{output_file}'")
        except Exception as e:
            logging.error(f"[edX] Error guardando JSON: {e}")

        return results
