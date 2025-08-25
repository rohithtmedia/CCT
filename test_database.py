# test_database.py
from database import CompetitorDB

print("Testing database setup...")

# Initialize database
db = CompetitorDB()

# Test adding a competitor and URL
competitor_name = "Test Competitor"
test_url = "https://example.com"

url_id = db.add_url(competitor_name, test_url)
print(f"✅ Added test URL with ID: {url_id}")

# Test getting URLs to crawl
urls = db.get_urls_to_crawl()
print(f"✅ Found {len(urls)} URLs to crawl")

db.close()
print("✅ Database test completed successfully!")
