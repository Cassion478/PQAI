import httpx
from datetime import datetime
import xml.etree.ElementTree as ET
from typing import List
import logging
from ingestion.models import ArxivPaper

logger = logging.getLogger("arxiv_fetcher")

class ArxivFetcher:
    def __init__(self, timeout: float = 30.0):
        self.base_url = "https://export.arxiv.org/api/query"
        self.timeout = timeout
        self.client = httpx.Client(timeout=self.timeout, follow_redirects=True)

    def fetch(self, query: str, max_results: int = 5, start: int = 0) -> List[ArxivPaper]:
        params = {
            "search_query": query,
            "max_results": max_results,
            "start": start
        }
        
        try:
            response = self.client.get(self.base_url, params=params)
            response.raise_for_status()
        except httpx.HTTPError as e:
            logger.error(f"HTTP error occurred while fetching from arXiv: {e}")
            raise
            
        return self.parse_response(response.text)

    def parse_response(self, xml_data: str) -> List[ArxivPaper]:
        root = ET.fromstring(xml_data)
        ns = {'atom': 'http://www.w3.org/2005/Atom'}
        
        papers = []
        for entry in root.findall('atom:entry', ns):
            arxiv_id_full = entry.find('atom:id', ns).text
            # Arxiv ID is usually like http://arxiv.org/abs/2105.12345 or http://arxiv.org/abs/hep-th/9901001
            arxiv_id = arxiv_id_full.split('/abs/')[-1]
            
            title = ' '.join(entry.find('atom:title', ns).text.split())
            abstract = entry.find('atom:summary', ns).text
            published_str = entry.find('atom:published', ns).text
            updated_str = entry.find('atom:updated', ns).text
            
            published = datetime.strptime(published_str, "%Y-%m-%dT%H:%M:%SZ")
            updated = datetime.strptime(updated_str, "%Y-%m-%dT%H:%M:%SZ")
            
            authors = [author.find('atom:name', ns).text for author in entry.findall('atom:author', ns)]
            categories = [cat.attrib.get('term', '') for cat in entry.findall('atom:category', ns) if 'term' in cat.attrib]
            
            papers.append(ArxivPaper(
                arxiv_id=arxiv_id,
                title=title,
                abstract=abstract,
                authors=authors,
                categories=categories,
                published=published,
                updated=updated
            ))
            
        return papers
