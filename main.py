import difflib
import json
from datetime import datetime
from database import CompetitorDB
from scraper import WebScraper

class CompetitorTracker:
    def __init__(self):
        self.db = CompetitorDB()
        self.scraper = WebScraper()
    
    def add_competitor_urls(self, competitor_name, urls, crawl_frequency=24):
        """Add multiple URLs for a competitor"""
        added_count = 0
        for url in urls:
            url_id = self.db.add_url(competitor_name, url, crawl_frequency)
            if url_id:
                print(f"✅ Added URL: {url} (ID: {url_id})")
                added_count += 1
            else:
                print(f"⚠️  URL already exists: {url}")
        print(f"\n📊 Added {added_count} new URLs for {competitor_name}")
    
    def crawl_all_urls(self):
        """Crawl all active URLs and detect changes"""
        urls_to_crawl = self.db.get_urls_to_crawl()
        
        if not urls_to_crawl:
            print("❌ No URLs found to crawl. Please add some competitor URLs first.")
            return
        
        print(f"🚀 Starting crawl of {len(urls_to_crawl)} URLs...")
        
        crawled_count = 0
        changes_count = 0
        
        for url_data in urls_to_crawl:
            url_id, url, competitor_name, crawl_frequency = url_data
            print(f"\n📄 Crawling: {competitor_name} - {url}")
            
            # Scrape current data
            current_data = self.scraper.scrape_page(url)
            
            if current_data['status_code']:
                # Get last crawl data
                last_crawl = self.db.get_last_crawl(url_id)
                
                # Save current crawl
                crawl_id = self.db.save_crawl_data(url_id, current_data)
                
                # Compare with previous crawl if exists
                if last_crawl:
                    detected_changes = self.detect_changes(url_id, crawl_id, last_crawl, current_data)
                    changes_count += detected_changes
                    if detected_changes > 0:
                        print(f"  🔄 {detected_changes} changes detected")
                    else:
                        print(f"  ✅ No changes detected")
                else:
                    print(f"  📝 First crawl - baseline established")
                
                crawled_count += 1
            else:
                print(f"  ❌ Failed to crawl (Error: {current_data.get('error', 'Unknown')})")
        
        print(f"\n🎯 Crawl Summary:")
        print(f"   • URLs crawled: {crawled_count}/{len(urls_to_crawl)}")
        print(f"   • Total changes detected: {changes_count}")
    
    def detect_changes(self, url_id, crawl_id, last_crawl, current_data):
        """Detect changes between crawls"""
        # Map database columns to current data keys
        field_mapping = {
            3: ('title', 'title'),
            4: ('meta_description', 'meta_description'),
            5: ('h1', 'h1'),
            6: ('h2_tags', 'h2_tags'),
            7: ('body_content', 'body_content'),
            8: ('canonical_url', 'canonical_url'),
            9: ('schema_markup', 'schema_markup')
        }
        
        changes_detected = 0
        
        for col_index, (field_name, data_key) in field_mapping.items():
            old_value = last_crawl[col_index]
            new_value = current_data[data_key]
            
            # Compare values
            if self.has_significant_change(old_value, new_value, field_name):
                self.db.log_change(url_id, crawl_id, field_name, old_value, new_value)
                changes_detected += 1
                print(f"    📝 Change detected in {field_name}")
        
        return changes_detected
    
    def has_significant_change(self, old_value, new_value, field_type):
        """Determine if a change is significant enough to log"""
        # Handle None values
        if old_value is None and new_value is None:
            return False
        if old_value is None or new_value is None:
            return True
        
        # Convert to strings for comparison
        old_str = str(old_value).strip()
        new_str = str(new_value).strip()
        
        # For body content, use similarity ratio to avoid minor formatting changes
        if field_type == 'body_content':
            if len(old_str) == 0 and len(new_str) == 0:
                return False
            similarity = difflib.SequenceMatcher(None, old_str, new_str).ratio()
            return similarity < 0.95  # Consider significant if less than 95% similar
        
        # For other fields, exact comparison
        return old_str != new_str
    
    def generate_report(self, days=7, output_file=None):
        """Generate a changes report"""
        changes = self.db.get_changes_report(days)
        
        if not changes:
            print(f"📊 No changes detected in the last {days} days.")
            return
        
        report = f"\n{'='*80}\n"
        report += f"🔍 COMPETITOR CHANGES REPORT - Last {days} Days\n"
        report += f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        report += f"{'='*80}\n\n"
        
        current_competitor = None
        change_count = 0
        
        for change in changes:
            competitor, url, field_name, old_value, new_value, change_date = change
            change_count += 1
            
            if competitor != current_competitor:
                report += f"\n🏢 {competitor}\n{'-'*50}\n"
                current_competitor = competitor
            
            report += f"📄 URL: {url}\n"
            report += f"🔄 Field: {field_name.upper()}\n"
            report += f"📅 Changed: {change_date}\n"
            
            # Truncate long values for readability
            old_display = str(old_value)[:150] + "..." if len(str(old_value)) > 150 else str(old_value)
            new_display = str(new_value)[:150] + "..." if len(str(new_value)) > 150 else str(new_value)
            
            report += f"❌ OLD: {old_display}\n"
            report += f"✅ NEW: {new_display}\n"
            report += f"{'-'*50}\n"
        
        report += f"\n📊 Summary: {change_count} total changes detected\n"
        
        print(report)
        
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"💾 Report saved to: {output_file}")
    
    def list_competitors(self):
        """List all competitors and their URLs"""
        urls = self.db.get_urls_to_crawl()
        
        if not urls:
            print("❌ No competitors added yet. Use option 1 to add some.")
            return
        
        competitors = {}
        for url_data in urls:
            url_id, url, competitor_name, crawl_frequency = url_data
            if competitor_name not in competitors:
                competitors[competitor_name] = []
            competitors[competitor_name].append(url)
        
        print("\n📊 Current Competitors & URLs:")
        print("="*60)
        total_urls = 0
        for competitor, urls in competitors.items():
            print(f"\n🏢 {competitor} ({len(urls)} URLs)")
            for i, url in enumerate(urls, 1):
                print(f"  {i}. {url}")
                total_urls += 1
        
        print(f"\n📈 Total: {len(competitors)} competitors, {total_urls} URLs")
    
    def close(self):
        """Close database connection"""
        self.db.close()

# Main CLI interface
def main():
    print("🔍 Competitor Content Tracker")
    print("="*40)
    print("Track your competitors' content changes automatically!")
    
    tracker = CompetitorTracker()
    
    while True:
        print("\n" + "="*50)
        print("🔍 COMPETITOR TRACKER MENU")
        print("="*50)
        print("1. 📝 Add competitor URLs")
        print("2. 🚀 Crawl all URLs now")
        print("3. 📊 Generate changes report")
        print("4. 📋 List all competitors")
        print("5. 🚪 Exit")
        print("="*50)
        
        choice = input("\nEnter your choice (1-5): ").strip()
        
        if choice == '1':
            print("\n📝 ADD COMPETITOR URLs")
            print("-" * 30)
            competitor_name = input("Enter competitor name: ").strip()
            if not competitor_name:
                print("❌ Competitor name cannot be empty.")
                continue
                
            print("Enter URLs (one per line, press Enter twice when done):")
            urls = []
            while True:
                url = input().strip()
                if not url:
                    break
                if url.startswith('http'):
                    urls.append(url)
                else:
                    print(f"⚠️  Invalid URL (must start with http/https): {url}")
            
            if urls:
                crawl_frequency = input("Crawl frequency in hours (default 24): ").strip()
                crawl_frequency = int(crawl_frequency) if crawl_frequency.isdigit() else 24
                
                tracker.add_competitor_urls(competitor_name, urls, crawl_frequency)
            else:
                print("❌ No valid URLs provided.")
        
        elif choice == '2':
            print("\n🚀 CRAWLING ALL URLs...")
            print("-" * 30)
            tracker.crawl_all_urls()
        
        elif choice == '3':
            print("\n📊 GENERATE REPORT")
            print("-" * 30)
            days = input("Report period in days (default 7): ").strip()
            days = int(days) if days.isdigit() else 7
            
            save_file = input("Save to file? (y/n): ").strip().lower()
            output_file = None
            if save_file == 'y':
                output_file = f"data/reports/report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            
            tracker.generate_report(days, output_file)
        
        elif choice == '4':
            tracker.list_competitors()
        
        elif choice == '5':
            print("\n👋 Thank you for using Competitor Tracker!")
            print("Keep monitoring your competition! 🚀")
            break
        
        else:
            print("❌ Invalid choice. Please enter 1-5.")
    
    tracker.close()

if __name__ == "__main__":
    main()
