import os
import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin, quote_plus
from pymongo import MongoClient
from dotenv import load_dotenv
import re
from typing import List, Dict, Optional
import json
from urllib.robotparser import RobotFileParser

load_dotenv()

# Configuration
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "troubleshooter") 
COLLECTION = os.getenv("COLLECTION", "articles")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
collection = db[COLLECTION]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Reliable troubleshooting websites with their specific configurations
TRUSTED_SOURCES = [
    {
        "domain": "ifixit.com",
        "search_template": "https://www.ifixit.com/Search?query={query}",
        "selectors": {
            "title": "h1, .guide-title, .search-result-title",
            "content": ".guide-content, .step-content, .guide-text",
            "steps": ".step-title, .instruction, .step-text"
        },
        "confidence_boost": 0.2
    },
    {
        "domain": "wikihow.com", 
        "search_template": "https://www.wikihow.com/wikiHowTo?search={query}",
        "selectors": {
            "title": "h1.firstHeading, .mw-page-title-main",
            "content": ".step_num + p, .step b, .step-text",
            "steps": ".step, .steps li"
        },
        "confidence_boost": 0.15
    },
    {
        "domain": "instructables.com",
        "search_template": "https://www.instructables.com/search/?q={query}",
        "selectors": {
            "title": "h1, .header-title, .ible-title",
            "content": ".step-body, .step-content, .intro-content",
            "steps": ".step, .step-body"
        },
        "confidence_boost": 0.1
    },
    {
        "domain": "lifewire.com",
        "search_template": "https://www.lifewire.com/search?q={query}",
        "selectors": {
            "title": "h1, .heading__title",
            "content": ".article-content, .mntl-sc-block-group",
            "steps": "ol li, .step-content"
        },
        "confidence_boost": 0.15
    },
    {
        "domain": "howtogeek.com",
        "search_template": "https://www.howtogeek.com/search/{query}/",
        "selectors": {
            "title": "h1, .title",
            "content": ".entry-content, .article-content",
            "steps": "ol li, .step"
        },
        "confidence_boost": 0.1
    }
]

# Fallback search engines for when direct site searches fail
SEARCH_ENGINES = [
    {
        "name": "DuckDuckGo",
        "url": "https://html.duckduckgo.com/html/?q={query}",
        "result_selector": ".result__title a",
        "link_attr": "href"
    }
]

class RobustWebScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache'
        })
        
        # Set session timeout and retries
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry
        
        retry_strategy = Retry(
            total=3,
            status_forcelist=[429, 500, 502, 503, 504],
            backoff_factor=1
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def can_fetch_url(self, url: str) -> bool:
        """Check if we can fetch this URL according to robots.txt"""
        try:
            parsed_url = urlparse(url)
            robots_url = f"{parsed_url.scheme}://{parsed_url.netloc}/robots.txt"
            
            rp = RobotFileParser()
            rp.set_url(robots_url)
            rp.read()
            
            return rp.can_fetch(self.session.headers.get('User-Agent', '*'), url)
        except:
            # If we can't read robots.txt, assume we can fetch
            return True
    
    def search_duckduckgo(self, query: str) -> List[str]:
        """Use DuckDuckGo for search (more scraping-friendly than Google)"""
        urls = []
        
        try:
            # Enhance query for troubleshooting
            enhanced_query = f"{query} troubleshooting fix repair solution how to"
            search_url = f"https://html.duckduckgo.com/html/?q={quote_plus(enhanced_query)}"
            
            logger.info(f"Searching DuckDuckGo for: {enhanced_query}")
            
            response = self.session.get(search_url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract URLs from search results
            for link in soup.find_all('a', class_='result__a'):
                href = link.get('href')
                if href and href.startswith('http'):
                    urls.append(href)
            
            logger.info(f"Found {len(urls)} URLs from DuckDuckGo")
            
        except Exception as e:
            logger.error(f"DuckDuckGo search failed: {e}")
        
        # Add direct searches to trusted sources
        for source in TRUSTED_SOURCES:
            try:
                search_url = source["search_template"].format(query=quote_plus(query))
                urls.append(search_url)
            except:
                continue
        
        return list(dict.fromkeys(urls))[:15]  # Remove duplicates, limit to 15
    
    def get_page_content(self, url: str) -> Optional[str]:
        """Safely fetch page content with proper error handling"""
        try:
            # Check robots.txt compliance
            if not self.can_fetch_url(url):
                logger.warning(f"Robots.txt disallows fetching {url}")
                return None
            
            # Add random delay to avoid being blocked
            time.sleep(random.uniform(1, 3))
            
            logger.info(f"Fetching: {url}")
            response = self.session.get(url, timeout=20)
            response.raise_for_status()
            
            # Check content type
            content_type = response.headers.get('content-type', '').lower()
            if 'text/html' not in content_type:
                logger.warning(f"Skipping non-HTML content: {content_type}")
                return None
            
            return response.text
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed for {url}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {e}")
        
        return None
    
    def extract_structured_content(self, html: str, url: str) -> Dict:
        """Extract structured content using multiple strategies"""
        try:
            soup = BeautifulSoup(html, 'lxml')
            
            # Remove unwanted elements
            unwanted_tags = ['script', 'style', 'nav', 'footer', 'header', 'aside', 
                           'form', 'iframe', 'noscript', 'svg', 'canvas']
            for tag in unwanted_tags:
                for element in soup.find_all(tag):
                    element.decompose()
            
            # Remove unwanted classes/ids
            unwanted_selectors = [
                '[class*="ad"]', '[class*="advertisement"]', '[class*="banner"]',
                '[id*="ad"]', '[class*="social"]', '[class*="share"]',
                '[class*="comment"]', '[class*="sidebar"]'
            ]
            for selector in unwanted_selectors:
                for element in soup.select(selector):
                    element.decompose()
            
            domain = urlparse(url).netloc.lower()
            
            # Use domain-specific selectors if available
            selectors = None
            source_config = None
            for source in TRUSTED_SOURCES:
                if source["domain"] in domain:
                    selectors = source["selectors"]
                    source_config = source
                    break
            
            # Extract title
            title = self._extract_title(soup, selectors)
            
            # Extract main content
            content = self._extract_main_content(soup, selectors)
            
            # Extract steps
            steps = self._extract_steps(soup, selectors)
            
            return {
                "title": title,
                "content": content,
                "steps": steps,
                "url": url,
                "domain": domain,
                "source_config": source_config
            }
            
        except Exception as e:
            logger.error(f"Content extraction failed for {url}: {e}")
            return {}
    
    def _extract_title(self, soup: BeautifulSoup, selectors: Dict) -> str:
        """Extract page title using multiple methods"""
        title = ""
        
        # Try domain-specific selectors first
        if selectors and "title" in selectors:
            for selector in selectors["title"].split(", "):
                title_elem = soup.select_one(selector.strip())
                if title_elem:
                    title = title_elem.get_text().strip()
                    if len(title) > 5:
                        break
        
        # Fallback methods
        if not title:
            fallback_selectors = ['h1', 'title', '.title', '.headline', '.page-title']
            for selector in fallback_selectors:
                elem = soup.select_one(selector)
                if elem:
                    text = elem.get_text().strip()
                    if len(text) > 5:
                        title = text
                        break
        
        # Clean and validate title
        if title:
            title = re.sub(r'\s+', ' ', title).strip()
            title = title[:200]  # Limit length
        
        return title or "Troubleshooting Guide"
    
    def _extract_main_content(self, soup: BeautifulSoup, selectors: Dict) -> str:
        """Extract main content using multiple strategies"""
        content_parts = []
        
        # Try domain-specific selectors first
        if selectors and "content" in selectors:
            for selector in selectors["content"].split(", "):
                elements = soup.select(selector.strip())
                for elem in elements:
                    text = elem.get_text().strip()
                    if len(text) > 30:
                        content_parts.append(text)
        
        # Fallback: look for common content containers
        if not content_parts:
            fallback_selectors = [
                'main', 'article', '.content', '.main-content', 
                '.post-content', '.entry-content', '.article-content',
                '.guide-content', '.tutorial-content'
            ]
            for selector in fallback_selectors:
                elem = soup.select_one(selector)
                if elem:
                    text = elem.get_text()
                    if len(text) > 100:
                        content_parts.append(text)
                        break
        
        # Final fallback: use paragraph text
        if not content_parts:
            paragraphs = soup.find_all('p')
            for p in paragraphs:
                text = p.get_text().strip()
                if len(text) > 50:
                    content_parts.append(text)
        
        # Combine and clean content
        combined_content = " ".join(content_parts)
        combined_content = re.sub(r'\s+', ' ', combined_content).strip()
        
        return combined_content[:5000]  # Limit total length
    
    def _extract_steps(self, soup: BeautifulSoup, selectors: Dict) -> List[str]:
        """Extract step-by-step instructions"""
        steps = []
        
        # Try domain-specific selectors first
        if selectors and "steps" in selectors:
            for selector in selectors["steps"].split(", "):
                step_elements = soup.select(selector.strip())
                for elem in step_elements:
                    text = elem.get_text().strip()
                    if len(text) > 15 and len(text) < 500:
                        # Clean step text
                        text = re.sub(r'\s+', ' ', text)
                        steps.append(text)
        
        # Fallback: look for ordered lists
        if not steps:
            for ol in soup.find_all('ol'):
                for li in ol.find_all('li'):
                    text = li.get_text().strip()
                    if len(text) > 15 and len(text) < 500:
                        text = re.sub(r'\s+', ' ', text)
                        steps.append(text)
                if steps:
                    break
        
        # Look for numbered paragraphs in content
        if not steps:
            content_text = soup.get_text()
            numbered_pattern = r'\b(\d+)[\.\)]\s*([^.]{20,200})'
            matches = re.findall(numbered_pattern, content_text)
            for num, step_text in matches[:10]:  # Limit to 10 steps
                clean_step = re.sub(r'\s+', ' ', step_text.strip())
                if len(clean_step) > 15:
                    steps.append(clean_step)
        
        return steps[:8]  # Limit to 8 steps maximum
    
    def is_content_relevant(self, content: str, query: str) -> bool:
        """Enhanced relevance checking"""
        if not content or len(content) < 100:
            return False
        
        content_lower = content.lower()
        query_lower = query.lower()
        
        # Must contain solution-related keywords
        solution_keywords = [
            'fix', 'repair', 'solution', 'troubleshoot', 'resolve', 'solve',
            'how to', 'steps', 'method', 'tutorial', 'guide', 'instructions'
        ]
        solution_score = sum(1 for keyword in solution_keywords if keyword in content_lower)
        
        if solution_score < 2:  # Must have at least 2 solution keywords
            return False
        
        # Check for query word matches
        query_words = [word for word in query_lower.split() if len(word) > 2]
        if not query_words:
            return False
        
        matching_words = sum(1 for word in query_words if word in content_lower)
        match_ratio = matching_words / len(query_words)
        
        # Must have at least 50% of query words for short queries, 30% for longer ones
        threshold = 0.5 if len(query_words) <= 3 else 0.3
        
        return match_ratio >= threshold
    
    def extract_solutions(self, content: str, query: str, source_config: Dict = None) -> List[Dict]:
        """Extract solutions from content with improved algorithms"""
        if not self.is_content_relevant(content, query):
            return []
        
        solutions = []
        
        # Split content into meaningful chunks
        chunks = self._split_content_into_chunks(content)
        
        for chunk in chunks:
            if len(chunk) < 100:
                continue
                
            solution = self._extract_solution_from_chunk(chunk, query, source_config)
            if solution:
                solutions.append(solution)
        
        # Remove duplicate solutions
        unique_solutions = []
        seen_solutions = set()
        
        for solution in solutions:
            solution_key = solution['solution'][:100].lower()
            if solution_key not in seen_solutions:
                seen_solutions.add(solution_key)
                unique_solutions.append(solution)
        
        return unique_solutions[:3]  # Limit to top 3 solutions per page
    
    def _split_content_into_chunks(self, content: str) -> List[str]:
        """Split content into logical chunks for processing"""
        # First try splitting by double newlines (paragraphs)
        paragraphs = [p.strip() for p in content.split('\n\n') if len(p.strip()) > 100]
        
        if len(paragraphs) > 2:
            return paragraphs
        
        # Fallback: split by sentences, group into chunks
        sentences = [s.strip() for s in content.split('. ') if len(s.strip()) > 20]
        chunks = []
        current_chunk = ""
        
        for sentence in sentences:
            if len(current_chunk + sentence) > 400:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence
            else:
                current_chunk += ". " + sentence if current_chunk else sentence
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    def _extract_solution_from_chunk(self, chunk: str, query: str, source_config: Dict = None) -> Optional[Dict]:
        """Extract solution from a content chunk"""
        # Look for explicit solution patterns
        solution_patterns = [
            r'(?:solution|fix|repair)[:\s]+(.*?)(?:\.|$)',
            r'(?:to fix|to solve|to repair)[:\s]+(.*?)(?:\.|$)',
            r'(?:how to)[:\s]+(.*?)(?:\.|$)',
            r'(?:try this|follow these steps)[:\s]+(.*?)(?:\.|$)'
        ]
        
        solution_text = ""
        for pattern in solution_patterns:
            match = re.search(pattern, chunk, re.IGNORECASE | re.DOTALL)
            if match:
                solution_text = match.group(1).strip()
                break
        
        # If no explicit pattern, use the whole chunk
        if not solution_text or len(solution_text) < 50:
            solution_text = chunk
        
        # Clean solution text
        solution_text = re.sub(r'\s+', ' ', solution_text).strip()
        if len(solution_text) > 800:
            solution_text = solution_text[:800] + "..."
        
        # Extract steps from this chunk
        steps = self._extract_steps_from_text(chunk)
        
        # Calculate confidence score
        confidence = self._calculate_confidence(chunk, query, source_config)
        
        return {
            "problem": query,
            "solution": solution_text,
            "steps": steps,
            "confidence": confidence
        }
    
    def _extract_steps_from_text(self, text: str) -> List[str]:
        """Extract steps from text using multiple patterns"""
        steps = []
        
        # Pattern 1: Numbered steps (1., 2., 3.)
        numbered_pattern = r'\b(\d+)[\.\)]\s*([^.]{15,300})'
        numbered_matches = re.findall(numbered_pattern, text)
        if len(numbered_matches) >= 2:
            steps = [match[1].strip() for match in numbered_matches]
        
        # Pattern 2: Bullet points or dashes
        if not steps:
            bullet_pattern = r'[•\-\*]\s*([^•\-\*]{15,300})'
            bullet_matches = re.findall(bullet_pattern, text)
            if len(bullet_matches) >= 2:
                steps = [match.strip() for match in bullet_matches]
        
        # Pattern 3: Step keywords
        if not steps:
            step_pattern = r'(?:step \d+|first|second|third|then|next|finally)[:\s]*([^.]{15,300})'
            step_matches = re.findall(step_pattern, text, re.IGNORECASE)
            if step_matches:
                steps = [match.strip() for match in step_matches]
        
        # Clean and limit steps
        cleaned_steps = []
        for step in steps[:8]:
            clean_step = re.sub(r'\s+', ' ', step).strip()
            if len(clean_step) > 10 and len(clean_step) < 300:
                cleaned_steps.append(clean_step)
        
        return cleaned_steps
    
    def _calculate_confidence(self, text: str, query: str, source_config: Dict = None) -> float:
        """Calculate confidence score for solution"""
        text_lower = text.lower()
        query_lower = query.lower()
        
        score = 0.0
        
        # Word matching score (0-40 points)
        query_words = set(word for word in query_lower.split() if len(word) > 2)
        text_words = set(text_lower.split())
        if query_words:
            word_match_ratio = len(query_words.intersection(text_words)) / len(query_words)
            score += word_match_ratio * 40
        
        # Solution keyword score (0-30 points)
        solution_keywords = [
            'fix', 'repair', 'solution', 'troubleshoot', 'resolve', 'solve',
            'how to', 'method', 'tutorial', 'guide', 'instructions'
        ]
        keyword_count = sum(1 for keyword in solution_keywords if keyword in text_lower)
        score += min(keyword_count * 5, 30)
        
        # Structure score (0-20 points)
        if re.search(r'\b\d+[\.\)]', text):  # Has numbered steps
            score += 15
        if len(text.split('.')) > 3:  # Has multiple sentences
            score += 5
        
        # Source reliability bonus (0-10 points)
        if source_config and 'confidence_boost' in source_config:
            score += source_config['confidence_boost'] * 50  # Convert to points
        
        return min(score / 100.0, 1.0)  # Normalize to 0-1
    
    def save_to_database(self, solution_data: Dict, url: str, source: str) -> bool:
        """Save solution to MongoDB with enhanced metadata"""
        try:
            doc = {
                "title": solution_data.get("title", "Troubleshooting Solution"),
                "problem": solution_data["problem"],
                "solution": solution_data["solution"],
                "steps": solution_data.get("steps", []),
                "content": solution_data["solution"][:1000],
                "url": url,
                "source": source,
                "confidence": solution_data.get("confidence", 0.5),
                "fetched_at": time.time(),
                "is_scraped": True,
                "is_realtime": True,
                "word_count": len(solution_data["solution"].split()),
                "step_count": len(solution_data.get("steps", []))
            }
            
            # Use upsert to avoid duplicates
            result = collection.update_one(
                {
                    "problem": doc["problem"], 
                    "url": url,
                    "solution": {"$regex": f"^{re.escape(doc['solution'][:50])}", "$options": "i"}
                },
                {"$set": doc},
                upsert=True
            )
            
            action = "Updated" if result.matched_count > 0 else "Inserted"
            logger.info(f"{action} solution: {doc['problem'][:50]}... (confidence: {doc['confidence']:.2f})")
            return True
            
        except Exception as e:
            logger.error(f"Database save failed: {e}")
            return False
    
    def validate_solution_quality(self, solution: Dict) -> bool:
        """Validate if solution meets quality standards"""
        if not solution or not solution.get("solution"):
            return False
        
        solution_text = solution["solution"]
        
        # Minimum length check
        if len(solution_text) < 50:
            return False
        
        # Must contain action words
        action_words = ['use', 'try', 'check', 'replace', 'install', 'remove', 'clean', 'restart']
        has_action = any(word in solution_text.lower() for word in action_words)
        
        # Confidence threshold
        confidence_ok = solution.get("confidence", 0) >= 0.3
        
        return has_action and confidence_ok

def scrape_realtime_solutions(query: str, max_urls: int = 10) -> List[Dict]:
    """Main function to scrape real-time solutions with enhanced error handling"""
    logger.info(f"Starting real-time search for: '{query}'")
    
    if not query or len(query.strip()) < 3:
        logger.error("Query too short or empty")
        return []
    
    scraper = RobustWebScraper()
    solutions_found = []
    processed_urls = 0
    successful_extractions = 0
    
    try:
        # Get search URLs
        urls = scraper.search_duckduckgo(query)
        logger.info(f"Found {len(urls)} URLs to analyze")
        
        if not urls:
            logger.warning("No URLs found to scrape")
            return []
        
        # Process URLs with progress tracking
        for i, url in enumerate(urls[:max_urls]):
            processed_urls += 1
            logger.info(f"Processing ({i+1}/{min(max_urls, len(urls))}): {url}")
            
            try:
                # Fetch page content
                html = scraper.get_page_content(url)
                if not html:
                    logger.warning(f"No content retrieved from {url}")
                    continue
                
                # Extract structured content
                extracted = scraper.extract_structured_content(html, url)
                if not extracted or not extracted.get("content"):
                    logger.warning(f"No structured content extracted from {url}")
                    continue
                
                # Check relevance
                if not scraper.is_content_relevant(extracted["content"], query):
                    logger.info(f"Content not relevant, skipping: {url}")
                    continue
                
                # Extract solutions
                solutions = scraper.extract_solutions(
                    extracted["content"], 
                    query, 
                    extracted.get("source_config")
                )
                
                if not solutions:
                    logger.info(f"No solutions extracted from {url}")
                    continue
                
                successful_extractions += 1
                
                # Process each solution
                for solution in solutions:
                    solution["title"] = extracted["title"]
                    solution["url"] = url
                    solution["source"] = extracted["domain"]
                    
                    # Validate solution quality
                    if scraper.validate_solution_quality(solution):
                        # Save to database
                        if scraper.save_to_database(solution, url, extracted["domain"]):
                            solutions_found.append(solution)
                        else:
                            logger.warning(f"Failed to save solution from {url}")
                    else:
                        logger.info(f"Solution quality too low, skipping from {url}")
                
                logger.info(f"Successfully processed {url}: found {len(solutions)} solutions")
                
            except Exception as e:
                logger.error(f"Error processing {url}: {e}")
                continue
    
    except Exception as e:
        logger.error(f"Critical error in scraping process: {e}")
    
    # Log summary
    logger.info(f"Scraping completed:")
    logger.info(f"  URLs processed: {processed_urls}")
    logger.info(f"  Successful extractions: {successful_extractions}")
    logger.info(f"  Total solutions found: {len(solutions_found)}")
    
    return solutions_found

def test_single_url(url: str, query: str = "test problem") -> Dict:
    """Test scraping a single URL - useful for debugging"""
    logger.info(f"Testing single URL: {url}")
    
    scraper = RobustWebScraper()
    
    try:
        # Fetch content
        html = scraper.get_page_content(url)
        if not html:
            return {"error": "Failed to fetch content"}
        
        # Extract content
        extracted = scraper.extract_structured_content(html, url)
        if not extracted:
            return {"error": "Failed to extract content"}
        
        # Check relevance
        is_relevant = scraper.is_content_relevant(extracted.get("content", ""), query)
        
        # Extract solutions
        solutions = scraper.extract_solutions(extracted.get("content", ""), query)
        
        return {
            "url": url,
            "title": extracted.get("title", ""),
            "content_length": len(extracted.get("content", "")),
            "steps_found": len(extracted.get("steps", [])),
            "is_relevant": is_relevant,
            "solutions_count": len(solutions),
            "solutions": solutions[:2],  # First 2 solutions
            "domain": extracted.get("domain", "")
        }
        
    except Exception as e:
        return {"error": str(e), "url": url}

# Test functions
def test_scraper_comprehensive():
    """Comprehensive test of the scraper functionality"""
    test_cases = [
        {
            "query": "laptop overheating fix",
            "expected_keywords": ["temperature", "fan", "dust", "cooling"]
        },
        {
            "query": "phone battery draining fast",
            "expected_keywords": ["battery", "charge", "power", "drain"]
        },
        {
            "query": "wifi connection keeps dropping",
            "expected_keywords": ["wifi", "connection", "router", "network"]
        }
    ]
    
    for i, test_case in enumerate(test_cases):
        print(f"\n{'='*60}")
        print(f"Test Case {i+1}: {test_case['query']}")
        print(f"{'='*60}")
        
        try:
            solutions = scrape_realtime_solutions(test_case["query"])
            print(f"Found {len(solutions)} solutions")
            
            for j, solution in enumerate(solutions[:2]):
                print(f"\nSolution {j+1}:")
                print(f"  Title: {solution.get('title', 'N/A')}")
                print(f"  Solution: {solution['solution'][:100]}...")
                print(f"  Steps: {len(solution.get('steps', []))}")
                print(f"  Confidence: {solution.get('confidence', 0):.2f}")
                print(f"  Source: {solution.get('source', 'N/A')}")
                
                # Check for expected keywords
                solution_text = solution['solution'].lower()
                found_keywords = [kw for kw in test_case['expected_keywords'] 
                                if kw in solution_text]
                print(f"  Keywords found: {found_keywords}")
            
        except Exception as e:
            print(f"Test failed: {e}")
        
        time.sleep(2)  # Pause between tests

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        
        if command == "test":
            # Run comprehensive tests
            test_scraper_comprehensive()
            
        elif command == "single" and len(sys.argv) > 2:
            # Test single URL
            url = sys.argv[2]
            query = sys.argv[3] if len(sys.argv) > 3 else "troubleshoot problem"
            result = test_single_url(url, query)
            print(json.dumps(result, indent=2))
            
        elif command == "search" and len(sys.argv) > 2:
            # Search for specific query
            query = " ".join(sys.argv[2:])
            solutions = scrape_realtime_solutions(query)
            print(f"Found {len(solutions)} solutions for: {query}")
            for sol in solutions:
                print(f"- {sol['solution'][:80]}... (confidence: {sol.get('confidence', 0):.2f})")
        else:
            print("Usage:")
            print("  python robust_web_scraper.py test")
            print("  python robust_web_scraper.py single <url> [query]")  
            print("  python robust_web_scraper.py search <query>")
    else:
        # Default: run a quick test
        print("Running quick test...")
        solutions = scrape_realtime_solutions("laptop overheating solutions")
        print(f"Test completed. Found {len(solutions)} solutions.")