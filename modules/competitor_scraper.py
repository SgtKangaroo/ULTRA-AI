#!/usr/bin/env python3
"""
ULTRA - Competitor Price Scraper
Monitors competitor websites for pricing and services

Targets:
- https://gamershq.com/
- https://www.topcity.tech/
- https://www.mobilewaverepairs.com/

Setup:
pip install requests beautifulsoup4 lxml selenium webdriver-manager
"""

import os
import sys
import time
import requests
from bs4 import BeautifulSoup
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime
from dotenv import load_dotenv
import json
import re

load_dotenv()

DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'database': os.getenv('DB_NAME', 'ultra'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD')
}

# Headers to avoid basic bot detection
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate, br',
    'DNT': '1',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1'
}

def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def fetch_page(url, timeout=15):
    """Fetch a webpage with error handling"""
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"  Error fetching {url}: {e}")
        return None

def extract_price(text):
    """Extract price from text"""
    # Look for price patterns: $XX.XX, $XX, XX.XX
    match = re.search(r'\$?(\d+(?:\.\d{2})?)', text)
    if match:
        return float(match.group(1))
    return None

def scrape_gamershq():
    """Scrape Gamers HQ for gaming PC and component pricing"""
    print("\n=== Scraping Gamers HQ ===")
    
    results = []
    base_url = "https://gamershq.com"
    
    # Try to scrape main shop page
    html = fetch_page(f"{base_url}/shop")
    if not html:
        print("  Failed to fetch Gamers HQ shop page")
        return results
    
    soup = BeautifulSoup(html, 'html.parser')
    
    # Generic product scraping (adjust selectors based on actual site structure)
    # This is a template - may need adjustment after inspecting the site
    products = soup.find_all(['div', 'article'], class_=re.compile(r'product|item', re.I))
    
    print(f"  Found {len(products)} potential products")
    
    for product in products[:20]:  # Limit to first 20
        try:
            # Try to find product name
            name_elem = product.find(['h2', 'h3', 'h4', 'a'], class_=re.compile(r'title|name|product', re.I))
            if not name_elem:
                continue
            
            name = name_elem.get_text(strip=True)
            
            # Try to find price
            price_elem = product.find(['span', 'div', 'p'], class_=re.compile(r'price|cost|amount', re.I))
            if not price_elem:
                continue
            
            price_text = price_elem.get_text(strip=True)
            price = extract_price(price_text)
            
            if price and name:
                # Try to get product link
                link_elem = product.find('a', href=True)
                url = base_url + link_elem['href'] if link_elem and not link_elem['href'].startswith('http') else link_elem['href'] if link_elem else base_url
                
                results.append({
                    'competitor': 'Gamers HQ',
                    'product_name': name,
                    'price': price,
                    'url': url,
                    'details': None
                })
                print(f"  ✓ {name}: ${price}")
        
        except Exception as e:
            continue
    
    print(f"  Scraped {len(results)} products from Gamers HQ")
    return results

def scrape_topcity():
    """Scrape Top City Tech for repair service pricing"""
    print("\n=== Scraping Top City Tech ===")
    
    results = []
    base_url = "https://www.topcity.tech"
    
    # Try services/pricing page
    for path in ['/', '/services', '/pricing', '/repairs']:
        html = fetch_page(f"{base_url}{path}")
        if html:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Look for service listings
            services = soup.find_all(['div', 'li', 'tr'], class_=re.compile(r'service|repair|price', re.I))
            
            for service in services[:20]:
                try:
                    # Extract service name and price
                    text = service.get_text()
                    
                    # Common repair patterns
                    service_patterns = [
                        r'(screen\s+(?:repair|replacement))',
                        r'(battery\s+replacement)',
                        r'(virus\s+removal)',
                        r'(data\s+recovery)',
                        r'(water\s+damage)',
                        r'(diagnostic)',
                    ]
                    
                    service_name = None
                    for pattern in service_patterns:
                        match = re.search(pattern, text, re.IGNORECASE)
                        if match:
                            service_name = match.group(1)
                            break
                    
                    if not service_name:
                        continue
                    
                    price = extract_price(text)
                    
                    if price and service_name:
                        results.append({
                            'competitor': 'Top City Tech',
                            'service_type': service_name,
                            'price': price,
                            'url': f"{base_url}{path}",
                            'details': text[:100]
                        })
                        print(f"  ✓ {service_name}: ${price}")
                
                except Exception as e:
                    continue
            
            if results:
                break  # Found services, no need to check other pages
    
    print(f"  Scraped {len(results)} services from Top City Tech")
    return results

def scrape_mobilewave():
    """Scrape Mobile Wave Repairs for phone repair pricing"""
    print("\n=== Scraping Mobile Wave Repairs ===")
    
    results = []
    base_url = "https://www.mobilewaverepairs.com"
    
    html = fetch_page(base_url)
    if not html:
        print("  Failed to fetch Mobile Wave Repairs")
        return results
    
    soup = BeautifulSoup(html, 'html.parser')
    
    # Look for repair pricing tables or lists
    repair_sections = soup.find_all(['div', 'section', 'table'], class_=re.compile(r'repair|price|service', re.I))
    
    for section in repair_sections:
        try:
            # Extract all text and look for device + price patterns
            text = section.get_text()
            
            # Phone repair patterns: "iPhone 12 Screen - $149"
            matches = re.finditer(r'(iPhone|Samsung|Google Pixel|Android|iPad)\s+(\w+)?\s*([^\$]*?)\s*\$?(\d+(?:\.\d{2})?)', text, re.IGNORECASE)
            
            for match in matches:
                device = f"{match.group(1)} {match.group(2) or ''}".strip()
                repair_type = match.group(3).strip()
                price = float(match.group(4))
                
                if price > 10 and price < 1000:  # Reasonable repair price range
                    service_name = f"{device} {repair_type}".strip()
                    results.append({
                        'competitor': 'Mobile Wave Repairs',
                        'service_type': service_name,
                        'price': price,
                        'url': base_url,
                        'details': None
                    })
                    print(f"  ✓ {service_name}: ${price}")
        
        except Exception as e:
            continue
    
    print(f"  Scraped {len(results)} services from Mobile Wave Repairs")
    return results

def store_competitor_data(data):
    """Store scraped competitor data in database"""
    if not data:
        print("\nNo data to store")
        return
    
    print(f"\n=== Storing {len(data)} items in database ===")
    
    conn = get_db()
    cur = conn.cursor()
    
    stored = 0
    
    for item in data:
        try:
            # Get competitor_id
            cur.execute("SELECT id FROM competitors WHERE name = %s", (item['competitor'],))
            result = cur.fetchone()
            
            if not result:
                print(f"  Warning: Competitor '{item['competitor']}' not found in database")
                continue
            
            competitor_id = result['id']
            
            # Insert pricing data
            cur.execute("""
                INSERT INTO competitor_pricing (
                    competitor_id, 
                    service_type, 
                    product_name,
                    price, 
                    details, 
                    url, 
                    scraped_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, NOW())
            """, (
                competitor_id,
                item.get('service_type'),
                item.get('product_name'),
                item['price'],
                item.get('details'),
                item['url']
            ))
            
            stored += 1
        
        except Exception as e:
            print(f"  Error storing item: {e}")
    
    conn.commit()
    print(f"✓ Stored {stored} items")
    
    conn.close()

def analyze_competitive_position():
    """Compare our pricing to competitors"""
    print("\n=== COMPETITIVE ANALYSIS ===")
    
    conn = get_db()
    cur = conn.cursor()
    
    # Get recent competitor data
    cur.execute("""
        SELECT 
            c.name as competitor,
            cp.service_type,
            cp.product_name,
            cp.price,
            cp.scraped_at
        FROM competitor_pricing cp
        JOIN competitors c ON cp.competitor_id = c.id
        WHERE cp.scraped_at >= NOW() - INTERVAL '7 days'
        ORDER BY c.name, cp.price DESC
    """)
    
    pricing = cur.fetchall()
    
    if not pricing:
        print("No recent competitor pricing data found")
        conn.close()
        return
    
    # Group by competitor
    by_competitor = {}
    for item in pricing:
        comp = item['competitor']
        if comp not in by_competitor:
            by_competitor[comp] = []
        by_competitor[comp].append(item)
    
    for competitor, items in by_competitor.items():
        print(f"\n{competitor}:")
        for item in items[:10]:  # Show top 10
            name = item['service_type'] or item['product_name']
            print(f"  ${item['price']:<8.2f} - {name}")
    
    print("\n→ ACTION ITEMS:")
    print("  1. Compare these prices to your current pricing")
    print("  2. Identify services where you can compete")
    print("  3. Find gaps in their offerings you can fill")
    print("  4. Set up alerts if they drop prices below your margin")
    
    conn.close()

def main():
    """Run competitor scraping"""
    print(f"ULTRA Competitor Scraper - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80)
    
    all_data = []
    
    # Scrape each competitor
    # Note: These scrapers are templates and may need adjustment based on actual site structure
    try:
        all_data.extend(scrape_gamershq())
    except Exception as e:
        print(f"Error scraping Gamers HQ: {e}")
    
    time.sleep(2)  # Be polite
    
    try:
        all_data.extend(scrape_topcity())
    except Exception as e:
        print(f"Error scraping Top City Tech: {e}")
    
    time.sleep(2)
    
    try:
        all_data.extend(scrape_mobilewave())
    except Exception as e:
        print(f"Error scraping Mobile Wave: {e}")
    
    # Store results
    if all_data:
        store_competitor_data(all_data)
        analyze_competitive_position()
    else:
        print("\nNo data scraped. Possible issues:")
        print("  1. Websites may have changed structure")
        print("  2. Bot detection blocking requests")
        print("  3. Network issues")
        print("\nSOLUTION: Inspect each site manually and adjust scraper selectors")
    
    print("\n" + "="*80)
    print("Scraping complete")
    print("\nNOTE: Web scraping may require adjustments as sites change.")
    print("For production, consider:")
    print("  - Using Selenium for JavaScript-heavy sites")
    print("  - Adding proxy rotation")
    print("  - Implementing retry logic")
    print("  - Respecting robots.txt")

if __name__ == '__main__':
    main()
