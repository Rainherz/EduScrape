import asyncio
import argparse
import os
import logging
from scrapers import CourseraScraper, PlatziScraper, UdemyScraper, EdxScraper

# Configurar logging global
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)

async def main():
    parser = argparse.ArgumentParser(
        description="Sistema Unificado de Scraping de Plataformas de Cursos (Coursera, Platzi, Udemy)."
    )
    
    parser.add_argument(
        "--platform",
        type=str,
        choices=["coursera", "platzi", "udemy", "edx", "all"],
        required=True,
        help="Plataforma de la cual extraer cursos."
    )
    
    parser.add_argument(
        "--query",
        type=str,
        required=True,
        help="Término o palabra clave de búsqueda (ej. 'python')."
    )
    
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Límite de cursos a extraer (para Udemy/Platzi) o número máximo de páginas de resultados (para Coursera). Por defecto: 5."
    )
    
    parser.add_argument(
        "--output-dir",
        type=str,
        default="data",
        help="Directorio donde guardar los resultados JSON. Por defecto: 'data'."
    )
    
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Si se especifica, ejecuta el navegador en modo visible (headful)."
    )
    
    args = parser.parse_args()
    
    # Asegurar que el directorio de salida existe
    os.makedirs(args.output_dir, exist_ok=True)
    headless_mode = not args.no_headless
    
    platforms_to_scrape = []
    if args.platform == "all":
        platforms_to_scrape = ["coursera", "platzi", "udemy", "edx"]
    else:
        platforms_to_scrape = [args.platform]
        
    logging.info(f"Iniciando pipeline para: {platforms_to_scrape} con búsqueda: '{args.query}'")
    
    for platform in platforms_to_scrape:
        output_file = os.path.join(args.output_dir, f"{platform}_{args.query}.json")
        logging.info(f"\n--- Iniciando Extractor de {platform.upper()} ---")
        
        try:
            if platform == "coursera":
                scraper = CourseraScraper(headless=headless_mode)
                await scraper.run(query=args.query, max_pages=args.limit, output_file=output_file)
            elif platform == "platzi":
                scraper = PlatziScraper(headless=headless_mode)
                await scraper.run(query=args.query, max_courses=args.limit, output_file=output_file)
            elif platform == "udemy":
                scraper = UdemyScraper(headless=headless_mode)
                await scraper.run(query=args.query, max_courses=args.limit, output_file=output_file)
            elif platform == "edx":
                scraper = EdxScraper(headless=headless_mode)
                await scraper.run(query=args.query, max_courses=args.limit, output_file=output_file)
                
            logging.info(f"--- Finalizado Extractor de {platform.upper()}. Salida: {output_file} ---\n")
            
        except Exception as e:
            logging.error(f"Error crítico en el scraper de {platform.upper()}: {e}")

if __name__ == "__main__":
    asyncio.run(main())
