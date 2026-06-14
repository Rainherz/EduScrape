import logging

class BaseScraper:
    def __init__(self, headless=True):
        self.headless = headless

    async def get_course_urls(self, query):
        """
        Debe recolectar las URLs de los cursos de la plataforma basándose en una consulta.
        """
        raise NotImplementedError("El método get_course_urls debe ser implementado por la subclase.")

    async def scrape_course_detail(self, page, url):
        """
        Debe navegar a la URL de un curso individual y extraer sus metadatos.
        """
        raise NotImplementedError("El método scrape_course_detail debe ser implementado por la subclase.")

    async def run(self, query, output_file):
        """
        Debe ejecutar el flujo de trabajo completo (recolectar URLs -> extraer datos -> guardar JSON).
        """
        raise NotImplementedError("El método run debe ser implementado por la subclase.")
