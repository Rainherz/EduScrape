# Sistema de Scraping de Cursos (Coursera, Platzi, Udemy & edX)

Este proyecto es un sistema de extracción de datos (scraping) automatizado en **Python** para obtener metadatos estructurados de cursos en plataformas de educación en línea. Soporta **Coursera**, **Platzi**, **Udemy** y **edX** de manera automatizada e integrada en un único punto de entrada CLI.

## Características

* **Extracción Robusta via JSON-LD:** En lugar de depender de selectores CSS visuales inestables, los scrapers localizan e interpretan los bloques de datos estructurados de tipo `application/ld+json` (`schema.org/Course`) inyectados en el código de las páginas. Esto previene que se rompan cuando las plataformas cambien sus diseños visuales.
* **Simulación Humana:** Los scrapers simulan navegadores reales y aplican demoras aleatorias (*jitter*) entre peticiones para respetar la carga de los servidores y evitar bloqueos.
* **Estructura Modular:** El código está organizado bajo el patrón Estrategia en la carpeta `scrapers/`, heredando de una clase base común.
* **Salida JSON Limpia:** Todos los datos se normalizan y exportan a archivos `.json` legibles dentro de la carpeta `data/`.

---

## Estado de las Plataformas

| Plataforma | Estado | Estrategia de Obtención de URLs | Método de Extracción de Datos | Observaciones |
| :--- | :--- | :--- | :--- | :--- |
| **Coursera** | **Operativo** | Búsqueda por palabra clave con paginación (`&page=X`) | JSON-LD directo (`Course`) | Muy estable. Extrae reviews, prerrequisitos, precios y syllabus. |
| **Platzi** | **Operativo** | Carga de catálogo completo y filtrado local por coincidencia de texto | JSON-LD (`Course`) + Scraping de `article` en DOM para el temario | Estable. No implementa bloqueos agresivos. Temario bien estructurado. |
| **Udemy** | **Operativo** | Búsqueda indirecta a través de **Yahoo Search** | JSON-LD (`Course`) | La búsqueda directa de Udemy está detrás de Cloudflare. Usamos Yahoo Search como puente. Además, abrimos un navegador/sesión fresca por cada curso para evitar la persistencia de cookies. |
| **edX** | **Operativo** | Búsqueda por palabra clave con el buscador de edX (`/search?q=X`) | JSON-LD (`Course`) + Fallbacks DOM | Muy estable. Extrae instructores, habilidades aprendidas, nivel, precios y metadatos de universidades. |

---

## Estructura del Proyecto

* **[main.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/main.py):** Punto de entrada único del CLI de scraping.
* **scrapers/**: Paquete que contiene la lógica de extracción de cada plataforma.
  * **[base_scraper.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/scrapers/base_scraper.py):** Interfaz / Clase base de la que heredan todos los scrapers.
  * **[coursera.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/scrapers/coursera.py):** Scraper para Coursera.
  * **[platzi.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/scrapers/platzi.py):** Scraper para Platzi.
  * **[udemy.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/scrapers/udemy.py):** Scraper para Udemy.
  * **[edx.py](file:///home/drajev/Proyectos/Plataform_Courses_Scraping/scrapers/edx.py):** Scraper para edX.
* **data/**: Directorio donde se guardan los archivos JSON resultantes de las extracciones.
* **experiments/**: Directorio con scripts experimentales y capturas de pantalla tomadas durante el desarrollo.

---

## Instalación y Configuración

1. **Entrar al directorio del proyecto:**
   ```bash
   cd /home/drajev/Proyectos/Plataform_Courses_Scraping
   ```

2. **Configurar el entorno virtual y dependencias:**
   *(Si estás usando el entorno virtual ya configurado `venv`, puedes saltarte este paso).*
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
   ```

---

## Ejecución de los Scrapers (CLI)

El archivo `main.py` unifica todos los scrapers en una interfaz de línea de comandos sencilla:

```bash
./venv/bin/python main.py --platform <plataforma> --query "<consulta>" --limit <limite>
```

### Argumentos:
* `--platform`: Plataforma a extraer (`coursera`, `platzi`, `udemy`, `edx`, `all`).
* `--query`: Término de búsqueda o palabras clave (ej. `"machine learning"`).
* `--limit`: Límite de cursos a extraer (para Platzi, Udemy, edX) o páginas a buscar (para Coursera). Por defecto: `5`.
* `--output-dir`: Carpeta destino de los archivos JSON. Por defecto: `data`.
* `--no-headless`: Si se especifica, arranca el navegador en modo visible (headful) para depuración.

### Ejemplos de uso:

* **Extraer cursos de edX sobre estadística:**
  ```bash
  ./venv/bin/python main.py --platform edx --query "statistics" --limit 3
  ```

* **Extraer cursos de Udemy sobre Python:**
  ```bash
  ./venv/bin/python main.py --platform udemy --query "python" --limit 5
  ```

* **Ejecutar todos los scrapers en paralelo/secuencial para una consulta:**
  ```bash
  ./venv/bin/python main.py --platform all --query "data science" --limit 3
  ```

