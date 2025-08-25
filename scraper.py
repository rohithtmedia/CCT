import requests
from bs4 import BeautifulSoup
import json
import time
import random
from urllib.parse import urljoin, urlparse
from fake_useragent import UserAgent
from config import REQUEST_DELAY, TIMEOUT

class WebScraper:
    def __init__(self):
        self.session = requests.Session()
        self.ua = UserAgent()
        self.session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })
    
    def get_random_user_agent(self):
        """Get a random user agent"""
        try:
            return self.ua.random
        except:
            # Fallback user agents
            fallback_agents = [
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            ]
            return random.choice(fallback_agents)
    
    def scrape_page(self, url):
        """Scrape a single page and extract SEO elements"""
        try:
            # Set random user agent
            self.session.headers.update({'User-Agent': self.get_random_user_agent()})
            
            # Make request
            response = self.session.get(url, timeout=TIMEOUT)
            response.raise_for_status()
            
            # Parse HTML
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract data
            data = {
                'title': self.extract_title(soup),
                'meta_description': self.extract_meta_description(soup),
                'h1': self.extract_h1(soup),
                'h2_tags': self.extract_h2_tags(soup),
                'body_content': self.extract_body_content(soup),
                'canonical_url': self.extract_canonical(soup, url),
                'schema_markup': self.extract_schema(soup),
                'status_code': response.status_code
            }
            
            # Add delay to be respectful
            time.sleep(REQUEST_DELAY)
            
            return data
            
        except Exception as e:
            print(f"Error scraping {url}: {str(e)}")
            return {
                'title': None,
                'meta_description': None,
                'h1': None,
                'h2_tags': None,
                'body_content': None,
                'canonical_url': None,
                'schema_markup': None,
                'status_code': None,
                'error': str(e)
            }
    
    def extract_title(self, soup):
        """Extract page title"""
        title_tag = soup.find('title')
        return title_tag.get_text().strip() if title_tag else None
    
    def extract_meta_description(self, soup):
        """Extract meta description"""
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        return meta_desc.get('content', '').strip() if meta_desc else None
    
    def extract_h1(self, soup):
        """Extract H1 tag"""
        h1_tag = soup.find('h1')
        return h1_tag.get_text().strip() if h1_tag else None
    
    def extract_h2_tags(self, soup):
        """Extract all H2 tags"""
        h2_tags = soup.find_all('h2')
        h2_list = [h2.get_text().strip() for h2 in h2_tags]
        return json.dumps(h2_list) if h2_list else None
    
    def extract_body_content(self, soup):
        """Extract main body content with better structure"""
        # Remove unwanted elements
        for element in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
            element.decompose()
        
        # Extract structured content
        content_parts = []
        
        # Find main content area (common selectors)
        main_content = soup.find('main') or soup.find('article') or soup.find('div', class_=['content', 'main', 'post', 'article'])
        
        if main_content:
            content_soup = main_content
        else:
            content_soup = soup.find('body') or soup
        
        # Extract headings with their hierarchy
        for heading in content_soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
            heading_text = heading.get_text().strip()
            if heading_text and len(heading_text) > 2:  # Skip very short headings
                level = heading.name.upper()
                content_parts.append(f"\n=== {level}: {heading_text} ===\n")
        
        # Extract paragraphs
        for p in content_soup.find_all('p'):
            p_text = p.get_text().strip()
            if p_text and len(p_text) > 20:  # Only meaningful paragraphs
                content_parts.append(f"{p_text}\n\n")
        
        # Extract list items with structure
        for ul in content_soup.find_all(['ul', 'ol']):
            list_items = []
            for li in ul.find_all('li'):
                li_text = li.get_text().strip()
                if li_text:
                    list_items.append(f"  • {li_text}")
            
            if list_items:
                content_parts.append("LIST:\n" + "\n".join(list_items) + "\n\n")
        
        # Extract table content if present
        for table in content_soup.find_all('table')[:3]:  # Limit to first 3 tables
            table_content = []
            for row in table.find_all('tr')[:5]:  # Limit to first 5 rows
                cells = [cell.get_text().strip() for cell in row.find_all(['td', 'th'])]
                if cells:
                    table_content.append(" | ".join(cells))
            
            if table_content:
                content_parts.append("TABLE:\n" + "\n".join(table_content) + "\n\n")
        
        # Join all content
        structured_content = ''.join(content_parts)
        
        # Clean up excessive whitespace and format
        lines = []
        for line in structured_content.split('\n'):
            line = line.strip()
            if line:
                lines.append(line)
        
        # Join with single newlines and format
        final_content = '\n'.join(lines)
        
        # Add some basic formatting
        final_content = final_content.replace('\n===', '\n\n===')  # Space before headings
        final_content = final_content.replace('===\n', '===\n')    # Space after headings
        
        # Truncate to reasonable length but preserve structure
        if len(final_content) > 10000:
            # Try to cut at a natural break point
            cut_point = final_content.rfind('\n\n', 0, 10000)
            if cut_point > 5000:
                final_content = final_content[:cut_point] + "\n\n... [Content truncated for storage]"
            else:
                final_content = final_content[:10000] + "... [Content truncated for storage]"
        
        return final_content if final_content else "No structured content found"
    
    def extract_canonical(self, soup, base_url):
        """Extract canonical URL"""
        canonical = soup.find('link', attrs={'rel': 'canonical'})
        if canonical:
            canonical_url = canonical.get('href', '')
            return urljoin(base_url, canonical_url) if canonical_url else None
        return None
    
    def extract_schema(self, soup):
        """Extract JSON-LD schema markup"""
        schemas = soup.find_all('script', type='application/ld+json')
        schema_list = []
        
        for schema in schemas:
            try:
                if schema.string:
                    schema_data = json.loads(schema.string)
                    schema_list.append(schema_data)
            except json.JSONDecodeError:
                continue
        
        return json.dumps(schema_list, indent=2) if schema_list else None
