from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, make_response
from datetime import datetime
from database import CompetitorDB
from scraper import WebScraper
import json
import csv
import io
import difflib

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'  # Change this to a random secret key

# Add this filter for JSON parsing in templates
@app.template_filter('from_json')
def from_json(value):
    try:
        return json.loads(value) if value else []
    except:
        return []

# Add custom filter for better comparison
@app.template_filter('content_changed')
def content_changed(current_val, previous_val):
    """Check if content meaningfully changed between two values"""
    if current_val is None and previous_val is None:
        return False
    if current_val is None or previous_val is None:
        return True
    
    current_str = str(current_val).strip()
    previous_str = str(previous_val).strip()
    
    if current_str == previous_str:
        return False
    
    # Use similarity matching for better accuracy
    similarity = difflib.SequenceMatcher(None, current_str, previous_str).ratio()
    return similarity < 0.98  # 98% threshold to avoid false positives

class WebCompetitorTracker:
    def __init__(self):
        self.db = CompetitorDB()
        self.scraper = WebScraper()
    
    def get_all_competitors(self):
        """Get all competitors with their URLs"""
        urls = self.db.get_urls_to_crawl()
        competitors = {}
        
        for url_data in urls:
            url_id, url, competitor_name, crawl_frequency = url_data
            if competitor_name not in competitors:
                competitors[competitor_name] = {
                    'name': competitor_name,
                    'urls': [],
                    'total_urls': 0
                }
            competitors[competitor_name]['urls'].append({
                'id': url_id,
                'url': url,
                'frequency': crawl_frequency
            })
            competitors[competitor_name]['total_urls'] = len(competitors[competitor_name]['urls'])
        
        return competitors
    
    def get_recent_changes(self, days=7):
        """Get recent changes"""
        return self.db.get_changes_report(days)

tracker = WebCompetitorTracker()

@app.route('/')
def index():
    """Main dashboard"""
    competitors = tracker.get_all_competitors()
    recent_changes = tracker.get_recent_changes(7)
    
    stats = {
        'total_competitors': len(competitors),
        'total_urls': sum(comp['total_urls'] for comp in competitors.values()),
        'recent_changes': len(recent_changes)
    }
    
    return render_template('index.html', 
                         competitors=competitors, 
                         recent_changes=recent_changes, 
                         stats=stats)

@app.route('/add_competitor')
def add_competitor_form():
    """Show form to add competitor"""
    return render_template('add_competitor.html')

@app.route('/add_competitor', methods=['POST'])
def add_competitor():
    """Handle competitor addition"""
    competitor_name = request.form.get('competitor_name', '').strip()
    urls_text = request.form.get('urls', '').strip()
    crawl_frequency = float(request.form.get('crawl_frequency', 24))
    
    if not competitor_name:
        flash('Competitor name is required!', 'error')
        return redirect(url_for('add_competitor_form'))
    
    if not urls_text:
        flash('At least one URL is required!', 'error')
        return redirect(url_for('add_competitor_form'))
    
    # Parse URLs (one per line)
    urls = [url.strip() for url in urls_text.split('\n') if url.strip()]
    valid_urls = [url for url in urls if url.startswith(('http://', 'https://'))]
    
    if not valid_urls:
        flash('Please provide valid URLs starting with http:// or https://', 'error')
        return redirect(url_for('add_competitor_form'))
    
    # Add URLs to database
    added_count = 0
    for url in valid_urls:
        try:
            tracker.db.add_url(competitor_name, url, crawl_frequency)
            added_count += 1
        except Exception as e:
            flash(f'Error adding {url}: {str(e)}', 'error')
    
    if added_count > 0:
        flash(f'Successfully added {added_count} URLs for {competitor_name}!', 'success')
    
    return redirect(url_for('index'))

@app.route('/crawl_now')
def crawl_now():
    """Start crawling all URLs"""
    try:
        urls_to_crawl = tracker.db.get_urls_to_crawl()
        if not urls_to_crawl:
            flash('No URLs to crawl. Add some competitors first!', 'warning')
            return redirect(url_for('index'))
        
        crawled_count = 0
        changes_count = 0
        failed_count = 0
        
        for url_data in urls_to_crawl:
            url_id, url, competitor_name, crawl_frequency = url_data
            
            # Scrape current data
            current_data = tracker.scraper.scrape_page(url)
            
            if current_data['status_code']:
                # Get last crawl data
                last_crawl = tracker.db.get_last_crawl(url_id)
                
                # Save current crawl
                crawl_id = tracker.db.save_crawl_data(url_id, current_data)
                
                # Compare with previous crawl if exists
                if last_crawl:
                    detected_changes = detect_changes(url_id, crawl_id, last_crawl, current_data)
                    changes_count += detected_changes
                
                crawled_count += 1
            else:
                failed_count += 1
        
        if crawled_count > 0:
            flash(f'Crawl completed! Processed {crawled_count} URLs, detected {changes_count} changes. {failed_count} failed.', 'success')
        else:
            flash(f'Crawl failed for all URLs. Check your internet connection and URL validity.', 'error')
        
    except Exception as e:
        flash(f'Error during crawling: {str(e)}', 'error')
    
    return redirect(url_for('index'))

def detect_changes(url_id, crawl_id, last_crawl, current_data):
    """Detect changes between crawls"""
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
        # Safe access to old value with proper bounds checking
        old_value = last_crawl[col_index] if len(last_crawl) > col_index else ""
        new_value = current_data.get(data_key, "")
        
        # Convert None to empty string to avoid N/A issues
        if old_value is None:
            old_value = ""
        if new_value is None:
            new_value = ""
        
        if has_significant_change(old_value, new_value, field_name):
            # Only log if we actually have meaningful content in new_value
            if new_value.strip():  # Only log if new value is not empty
                tracker.db.log_change(url_id, crawl_id, field_name, old_value, new_value)
                changes_detected += 1
    
    return changes_detected

def has_significant_change(old_value, new_value, field_type):
    """Determine if a change is significant - improved version"""
    if old_value is None and new_value is None:
        return False
    if old_value is None or new_value is None:
        return True
    
    old_str = str(old_value).strip()
    new_str = str(new_value).strip()
    
    # For exact matches, no change
    if old_str == new_str:
        return False
    
    # If either is empty, it's a change
    if not old_str and new_str:
        return True
    if old_str and not new_str:
        return True
    
    if field_type == 'body_content':
        if len(old_str) == 0 and len(new_str) == 0:
            return False
        similarity = difflib.SequenceMatcher(None, old_str, new_str).ratio()
        # Increased threshold to 99% to avoid false positives from minor formatting
        return similarity < 0.99
    
    # For other fields, exact comparison
    return old_str != new_str


@app.route('/reports')
def reports():
    """Show reports page"""
    try:
        days = request.args.get('days', 7, type=int)
        changes = tracker.get_recent_changes(days)
        return render_template('reports.html', changes=changes, days=days)
    except Exception as e:
        flash(f'Error loading reports: {str(e)}', 'error')
        return render_template('reports.html', changes=[], days=7)

@app.route('/api/stats')
def api_stats():
    """API endpoint for dashboard stats"""
    competitors = tracker.get_all_competitors()
    recent_changes = tracker.get_recent_changes(1)  # Last 24 hours
    
    return jsonify({
        'total_competitors': len(competitors),
        'total_urls': sum(comp['total_urls'] for comp in competitors.values()),
        'recent_changes': len(recent_changes),
        'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })

@app.route('/competitor/<competitor_name>')
def view_competitor_data(competitor_name):
    """View detailed crawl data for a specific competitor"""
    try:
        # Get all URLs for this competitor
        cursor = tracker.db.get_connection().cursor()
        cursor.execute("""
        SELECT cu.id, cu.url, cu.crawl_frequency
        FROM competitor_urls cu
        JOIN competitors c ON cu.competitor_id = c.id
        WHERE c.name = ? AND cu.active = 1
        ORDER BY cu.url
        """, (competitor_name,))
        urls = cursor.fetchall()
        
        # Get latest crawl data for each URL
        crawl_data = []
        for url_info in urls:
            url_id, url, frequency = url_info
            cursor.execute("""
            SELECT cd.*, cu.url
            FROM crawl_data cd
            JOIN competitor_urls cu ON cd.url_id = cu.id
            WHERE cd.url_id = ?
            ORDER BY cd.crawl_date DESC
            LIMIT 1
            """, (url_id,))
            
            latest_crawl = cursor.fetchone()
            # Add all URLs even if they don't have crawl data yet
            crawl_data.append({
                'url_id': url_id,
                'url': url,
                'frequency': frequency,
                'crawl_data': latest_crawl
            })
        
        return render_template('competitor_detail.html', 
                             competitor_name=competitor_name, 
                             crawl_data=crawl_data)
        
    except Exception as e:
        flash(f'Error loading competitor data: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/url/<int:url_id>/history')
def url_history(url_id):
    """View crawl history for a specific URL"""
    try:
        cursor = tracker.db.get_connection().cursor()
        
        # Get URL info
        cursor.execute("""
        SELECT cu.url, c.name as competitor_name, cu.id
        FROM competitor_urls cu
        JOIN competitors c ON cu.competitor_id = c.id
        WHERE cu.id = ?
        """, (url_id,))
        
        url_info = cursor.fetchone()
        if not url_info:
            flash('URL not found', 'error')
            return redirect(url_for('index'))
        
        # Get all crawl data for this URL
        cursor.execute("""
        SELECT * FROM crawl_data
        WHERE url_id = ?
        ORDER BY crawl_date DESC
        LIMIT 10
        """, (url_id,))
        
        crawl_history = cursor.fetchall()
        
        # Get recent changes for this URL
        cursor.execute("""
        SELECT * FROM changes_log
        WHERE url_id = ?
        ORDER BY change_date DESC
        LIMIT 20
        """, (url_id,))
        
        changes = cursor.fetchall()
        
        return render_template('url_history.html',
                             url_info=url_info,
                             crawl_history=crawl_history,
                             changes=changes)
        
    except Exception as e:
        flash(f'Error loading URL history: {str(e)}', 'error')
        return redirect(url_for('index'))
@app.route('/url/<int:url_id>/compare')
def url_comparison(url_id):
    """View content changes comparison for a URL"""
    try:
        cursor = tracker.db.get_connection().cursor()
        
        # Get URL info
        cursor.execute("""
        SELECT cu.url, c.name as competitor_name, cu.id
        FROM competitor_urls cu
        JOIN competitors c ON cu.competitor_id = c.id
        WHERE cu.id = ?
        """, (url_id,))
        
        url_info = cursor.fetchone()
        if not url_info:
            flash('URL not found', 'error')
            return redirect(url_for('index'))
        
        # Get crawl history - SELECT ONLY the columns we need (avoid SELECT *)
        cursor.execute("""
        SELECT id, url_id, crawl_date, title, meta_description, h1, h2_tags, body_content, canonical_url, schema_markup, status_code
        FROM crawl_data
        WHERE url_id = ?
        ORDER BY crawl_date DESC
        LIMIT 10
        """, (url_id,))
        
        crawl_history = cursor.fetchall()
        
        # Debug: Print the tuple length to verify
        if crawl_history:
            print(f"Debug - Crawl history tuple length: {len(crawl_history[0])}")
        
        return render_template('url_comparison.html',
                             url_info=url_info,
                             crawl_history=crawl_history)
        
    except Exception as e:
        print(f"Error in url_comparison: {str(e)}")  # For debugging
        flash(f'Error loading comparison: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/export/<format>/<int:days>')
def export_report(format, days):
    """Export report in CSV format"""
    try:
        changes = tracker.get_recent_changes(days)
        
        if format == 'csv':
            output = io.StringIO()
            writer = csv.writer(output)
            
            # Write header
            writer.writerow(['Date', 'Competitor', 'URL', 'Field', 'Old Value', 'New Value'])
            
            # Write data
            for change in changes:
                # Ensure we have enough elements in the tuple
                date_val = change[5] if len(change) > 5 else 'N/A'
                competitor_val = change if len(change) > 0 else 'N/A'
                url_val = change[1] if len(change) > 1 else 'N/A'
                field_val = change[12] if len(change) > 2 else 'N/A'
                old_val = change[13] if len(change) > 3 else 'N/A'
                new_val = change[14] if len(change) > 4 else 'N/A'
                
                # Truncate long values
                if old_val and len(str(old_val)) > 200:
                    old_val = str(old_val)[:200] + '...'
                if new_val and len(str(new_val)) > 200:
                    new_val = str(new_val)[:200] + '...'
                
                writer.writerow([date_val, competitor_val, url_val, field_val, old_val, new_val])
            
            output.seek(0)
            
            response = make_response(output.getvalue())
            response.headers["Content-Disposition"] = f"attachment; filename=competitor_changes_report_{days}days.csv"
            response.headers["Content-type"] = "text/csv"
            
            return response
            
        else:
            flash('Only CSV export is available currently.', 'info')
            return redirect(url_for('reports', days=days))
            
    except Exception as e:
        flash(f'Export error: {str(e)}', 'error')
        return redirect(url_for('reports', days=days))

@app.errorhandler(404)
def not_found_error(error):
    """Handle 404 errors"""
    return render_template('error.html', 
                         error_code=404, 
                         error_message="Page not found"), 404

@app.errorhandler(500)
def internal_error(error):
    """Handle 500 errors"""
    return render_template('error.html', 
                         error_code=500, 
                         error_message="Internal server error"), 500

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)
