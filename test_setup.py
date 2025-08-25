# test_setup.py
try:
    import requests
    import sqlite3
    from bs4 import BeautifulSoup
    import pandas as pd
    import schedule
    from fake_useragent import UserAgent
    import difflib
    import smtplib
    import json
    import time
    import os
    from datetime import datetime
    
    print("✅ All libraries imported successfully!")
    print(f"SQLite3 version: {sqlite3.sqlite_version}")
    print(f"Requests version: {requests.__version__}")
    print(f"BeautifulSoup version: {BeautifulSoup.__version__ if hasattr(BeautifulSoup, '__version__') else 'Available'}")
    print(f"Pandas version: {pd.__version__}")
    
    # Test fake user agent
    ua = UserAgent()
    print(f"Sample User Agent: {ua.random}")
    
except ImportError as e:
    print(f"❌ Import error: {e}")
