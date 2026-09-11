import httpx
from datetime import datetime
import xml.etree.ElementTree as ET
from typing import List
import logging
import time
from ingestion.models import ArxivPaper

logger = logging.getLogger("arxiv_fetcher")

class ArxivFetcher:
    def __init__(self, timeout: float = 30.0, rate_limit_delay: float = 3.0, max_retries: int = 3):
        self.base_url = "https://export.arxiv.org/api/query"
        self.timeout = timeout
        self.rate_limit_delay = rate_limit_delay
        self.max_retries = max_retries
        self.client = httpx.Client(timeout=self.timeout, follow_redirects=True)
        self.last_request_time = 0.0

    def _wait_for_rate_limit(self):
        elapsed = time.time() - self.last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)

    def _execute_request_with_retry(self, params: dict) -> httpx.Response:
        for attempt in range(1, self.max_retries + 1):
            self._wait_for_rate_limit()
            try:
                response = self.client.get(self.base_url, params=params)
                self.last_request_time = time.time()
                response.raise_for_status()
                return response
            except httpx.HTTPError as e:
                logger.warning(f"HTTP error on attempt {attempt}/{self.max_retries}: {e}")
                self.last_request_time = time.time()
                if attempt == self.max_retries:
                    logger.error(f"Failed to fetch from arXiv after {self.max_retries} attempts.")
                    raise
                # Exponential backoff: e.g., 3s, 6s, 12s
                backoff_time = self.rate_limit_delay * (2 ** (attempt - 1))
                logger.info(f"Retrying in {backoff_time}s...")
                time.sleep(backoff_time)
        
        raise RuntimeError("Unreachable")

    def fetch(self, query: str, max_results: int = 5, start: int = 0) -> List[ArxivPaper]:
        page_size = min(100, max_results)  # Fetch up to 100 papers per page to respect limits
        all_papers = []
        
        fetched = 0
        current_start = start
        
        while fetched < max_results:
            fetch_size = min(page_size, max_results - fetched)
            params = {
                "search_query": query,
                "max_results": fetch_size,
                "start": current_start
            }
            
            logger.info(f"Fetching {fetch_size} papers from arXiv (start={current_start})...")
            response = self._execute_request_with_retry(params)
            
            page_papers = self.parse_response(response.text)
            
            if not page_papers:
                logger.info("No more papers returned from arXiv.")
                break
                
            all_papers.extend(page_papers)
            fetched += len(page_papers)
            current_start += len(page_papers)
            
            # If the API returned fewer papers than we requested, we've hit the end of the results.
            if len(page_papers) < fetch_size:
                break
                
        return all_papers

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
