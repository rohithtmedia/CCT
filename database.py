import sqlite3
import pandas as pd
from datetime import datetime
from config import DATABASE_PATH
import threading

class CompetitorDB:
    def __init__(self):
        self.local = threading.local()
    
    def get_connection(self):
        """Get a thread-local database connection"""
        if not hasattr(self.local, 'conn'):
            self.local.conn = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
            self.create_tables()
        return self.local.conn
    
    def create_tables(self):
        """Create necessary database tables"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Competitors table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS competitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        ''')
        
        # URLs table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS competitor_urls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            competitor_id INTEGER,
            url TEXT NOT NULL,
            crawl_frequency INTEGER DEFAULT 24,
            active BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (competitor_id) REFERENCES competitors (id)
        )
        ''')
        
        # Crawl data table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS crawl_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_id INTEGER,
            crawl_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            title TEXT,
            meta_description TEXT,
            h1 TEXT,
            h2_tags TEXT,
            body_content TEXT,
            canonical_url TEXT,
            schema_markup TEXT,
            status_code INTEGER,
            FOREIGN KEY (url_id) REFERENCES competitor_urls (id)
        )
        ''')
        
        # Changes log table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS changes_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url_id INTEGER,
            crawl_id INTEGER,
            field_name TEXT,
            old_value TEXT,
            new_value TEXT,
            change_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (url_id) REFERENCES competitor_urls (id),
            FOREIGN KEY (crawl_id) REFERENCES crawl_data (id)
        )
        ''')
        
        conn.commit()
        print("✅ Database tables created/verified successfully!")
    
    def add_competitor(self, name):
        """Add a new competitor"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO competitors (name) VALUES (?)", (name,))
            conn.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            cursor.execute("SELECT id FROM competitors WHERE name = ?", (name,))
            result = cursor.fetchone()
            return result[0] if result else None
    
    def add_url(self, competitor_name, url, crawl_frequency=24):
        """Add a URL to track for a competitor"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Get or create competitor
        competitor_id = self.add_competitor(competitor_name)
        
        # Check if URL already exists
        cursor.execute("SELECT id FROM competitor_urls WHERE url = ?", (url,))
        existing = cursor.fetchone()
        
        if existing:
            return existing[0]
        
        cursor.execute("""
        INSERT INTO competitor_urls (competitor_id, url, crawl_frequency) 
        VALUES (?, ?, ?)
        """, (competitor_id, url, crawl_frequency))
        conn.commit()
        return cursor.lastrowid
    
    def get_urls_to_crawl(self):
        """Get all active URLs that need to be crawled"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        SELECT cu.id, cu.url, c.name as competitor_name, cu.crawl_frequency
        FROM competitor_urls cu
        JOIN competitors c ON cu.competitor_id = c.id
        WHERE cu.active = 1
        """)
        return cursor.fetchall()
    
    def save_crawl_data(self, url_id, data):
        """Save crawl data to database"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO crawl_data 
        (url_id, title, meta_description, h1, h2_tags, body_content, canonical_url, schema_markup, status_code)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            url_id, data['title'], data['meta_description'], data['h1'], 
            data['h2_tags'], data['body_content'], data['canonical_url'], 
            data['schema_markup'], data['status_code']
        ))
        conn.commit()
        return cursor.lastrowid
    
    def get_last_crawl(self, url_id):
        """Get the last crawl data for a URL"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        SELECT * FROM crawl_data 
        WHERE url_id = ? 
        ORDER BY crawl_date DESC 
        LIMIT 1
        """, (url_id,))
        return cursor.fetchone()
    
    def log_change(self, url_id, crawl_id, field_name, old_value, new_value):
        """Log a detected change"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        INSERT INTO changes_log (url_id, crawl_id, field_name, old_value, new_value)
        VALUES (?, ?, ?, ?, ?)
        """, (url_id, crawl_id, field_name, old_value, new_value))
        conn.commit()
    
    def get_changes_report(self, days=7):
        """Get changes report for the last N days"""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        SELECT c.name as competitor, cu.url, cl.field_name, cl.old_value, cl.new_value, cl.change_date
        FROM changes_log cl
        JOIN competitor_urls cu ON cl.url_id = cu.id
        JOIN competitors c ON cu.competitor_id = c.id
        WHERE cl.change_date >= datetime('now', '-{} days')
        ORDER BY cl.change_date DESC
        """.format(days))
        return cursor.fetchall()
    
    def close(self):
        """Close database connection"""
        if hasattr(self.local, 'conn'):
            self.local.conn.close()
