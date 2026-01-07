#!/usr/bin/env python3
"""
ULTRA - RepairShopper Data Sync
Pulls all data from RepairShopper API and stores in local PostgreSQL

Setup:
1. pip install requests psycopg2-binary python-dotenv
2. Create .env file with:
   RS_API_KEY=your_api_key_here
   RS_SUBDOMAIN=your_subdomain
   DB_HOST=localhost
   DB_NAME=ultra
   DB_USER=postgres
   DB_PASSWORD=your_password
3. Run: python repairshopper_sync.py
"""

import os
import sys
import time
import requests
import psycopg2
from psycopg2.extras import execute_values, RealDictCursor
from datetime import datetime
from dotenv import load_dotenv
import json

load_dotenv()

# Config
RS_API_KEY = os.getenv('RS_API_KEY')
RS_SUBDOMAIN = os.getenv('RS_SUBDOMAIN')
RS_BASE_URL = f"https://{RS_SUBDOMAIN}.repairshopr.com/api/v1"

DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'database': os.getenv('DB_NAME', 'ultra'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD')
}

# API request helper
def rs_api_request(endpoint, params=None):
    """Make authenticated request to RepairShopper API"""
    headers = {'Authorization': f'Bearer {RS_API_KEY}'}
    url = f"{RS_BASE_URL}/{endpoint}"
    
    if params is None:
        params = {}
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"API Error on {endpoint}: {e}")
        return None

def rs_api_paginated(endpoint, params=None):
    """Fetch all pages from a paginated endpoint"""
    if params is None:
        params = {}
    
    params['page'] = 1
    params['per_page'] = 100  # Max per page
    
    all_results = []
    
    while True:
        print(f"  Fetching {endpoint} page {params['page']}...")
        data = rs_api_request(endpoint, params)
        
        if not data or not isinstance(data, dict):
            break
        
        # RepairShopper returns data in different formats depending on endpoint
        if 'customers' in data:
            results = data['customers']
        elif 'tickets' in data:
            results = data['tickets']
        elif 'line_items' in data:
            results = data['line_items']
        elif 'products' in data:
            results = data['products']
        else:
            results = data if isinstance(data, list) else []
        
        if not results:
            break
        
        all_results.extend(results)
        
        # Check if there are more pages
        if len(results) < params['per_page']:
            break
        
        params['page'] += 1
        time.sleep(0.5)  # Rate limiting
    
    return all_results

def get_db_connection():
    """Connect to PostgreSQL"""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except psycopg2.Error as e:
        print(f"Database connection error: {e}")
        sys.exit(1)

def log_sync(conn, source, sync_type, started_at):
    """Create sync log entry"""
    with conn.cursor() as cur:
        cur.execute("""
            INSERT INTO sync_log (source, sync_type, started_at, status)
            VALUES (%s, %s, %s, 'running')
            RETURNING id
        """, (source, sync_type, started_at))
        conn.commit()
        return cur.fetchone()[0]

def update_sync_log(conn, log_id, stats, status='completed'):
    """Update sync log with results"""
    with conn.cursor() as cur:
        cur.execute("""
            UPDATE sync_log
            SET 
                records_fetched = %s,
                records_updated = %s,
                records_created = %s,
                errors_count = %s,
                error_details = %s,
                completed_at = NOW(),
                duration_seconds = EXTRACT(EPOCH FROM (NOW() - started_at)),
                status = %s
            WHERE id = %s
        """, (
            stats.get('fetched', 0),
            stats.get('updated', 0),
            stats.get('created', 0),
            stats.get('errors', 0),
            json.dumps(stats.get('error_details', [])),
            status,
            log_id
        ))
        conn.commit()

def sync_customers(conn):
    """Sync all customers from RepairShopper"""
    print("\n=== Syncing Customers ===")
    started_at = datetime.now()
    log_id = log_sync(conn, 'repairshopper_customers', 'full', started_at)
    
    stats = {'fetched': 0, 'created': 0, 'updated': 0, 'errors': 0, 'error_details': []}
    
    try:
        customers = rs_api_paginated('customers')
        stats['fetched'] = len(customers)
        print(f"Fetched {len(customers)} customers")
        
        with conn.cursor() as cur:
            for customer in customers:
                try:
                    # Calculate lifetime value from RepairShopper if available
                    lifetime_value = customer.get('lifetime_value', 0) or 0
                    
                    cur.execute("""
                        INSERT INTO customers (
                            rs_customer_id, name, email, phone, 
                            lifetime_value, notes, created_at, synced_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (rs_customer_id) 
                        DO UPDATE SET
                            name = EXCLUDED.name,
                            email = EXCLUDED.email,
                            phone = EXCLUDED.phone,
                            lifetime_value = EXCLUDED.lifetime_value,
                            notes = EXCLUDED.notes,
                            synced_at = NOW()
                    """, (
                        customer['id'],
                        customer.get('firstname', '') + ' ' + customer.get('lastname', ''),
                        customer.get('email'),
                        customer.get('phone'),
                        lifetime_value,
                        customer.get('notes'),
                        customer.get('created_at')
                    ))
                    
                    if cur.rowcount == 1:
                        stats['created'] += 1
                    else:
                        stats['updated'] += 1
                
                except Exception as e:
                    stats['errors'] += 1
                    stats['error_details'].append(f"Customer {customer.get('id')}: {str(e)}")
            
            conn.commit()
    
    except Exception as e:
        stats['errors'] += 1
        stats['error_details'].append(f"Fatal: {str(e)}")
        update_sync_log(conn, log_id, stats, status='failed')
        raise
    
    update_sync_log(conn, log_id, stats)
    print(f"✓ Created: {stats['created']}, Updated: {stats['updated']}, Errors: {stats['errors']}")

def sync_tickets(conn):
    """Sync all tickets from RepairShopper"""
    print("\n=== Syncing Tickets ===")
    started_at = datetime.now()
    log_id = log_sync(conn, 'repairshopper_tickets', 'full', started_at)
    
    stats = {'fetched': 0, 'created': 0, 'updated': 0, 'errors': 0, 'error_details': []}
    
    try:
        tickets = rs_api_paginated('tickets')
        stats['fetched'] = len(tickets)
        print(f"Fetched {len(tickets)} tickets")
        
        with conn.cursor() as cur:
            for ticket in tickets:
                try:
                    # Get customer_id from our database
                    cur.execute(
                        "SELECT id FROM customers WHERE rs_customer_id = %s",
                        (ticket.get('customer_id'),)
                    )
                    result = cur.fetchone()
                    customer_id = result[0] if result else None
                    
                    # Parse problem description for quality analysis
                    problem = ticket.get('problem_type', '') or ''
                    subject = ticket.get('subject', '') or ''
                    description = f"{subject}\n{problem}".strip()
                    
                    # Extract customer statement if present
                    customer_statement = None
                    has_legal = False
                    if 'customer states' in description.lower() or 'customer reports' in description.lower():
                        has_legal = True
                        # Try to extract the actual quote
                        import re
                        match = re.search(r'customer states[:\s]+([^.]+)', description, re.IGNORECASE)
                        if match:
                            customer_statement = match.group(1).strip()
                    
                    # Extract device info from custom fields or properties
                    properties = ticket.get('properties', {}) or {}
                    device_brand = properties.get('Brand') or properties.get('brand')
                    device_model = properties.get('Model') or properties.get('model')
                    device_type = properties.get('Device Type') or properties.get('device_type')
                    charger_included = properties.get('Charger Included')
                    
                    # If not in properties, try to parse from description
                    if not device_brand and not device_model:
                        # Simple heuristic: look for common brands
                        brands = ['Dell', 'HP', 'Lenovo', 'Asus', 'Acer', 'Apple', 'Samsung', 'Microsoft']
                        for brand in brands:
                            if brand.lower() in description.lower():
                                device_brand = brand
                                break
                    
                    cur.execute("""
                        INSERT INTO tickets (
                            rs_ticket_id, customer_id, ticket_number,
                            device_brand, device_model, device_type, charger_included,
                            problem_description, customer_statement, has_legal_statement,
                            tech_assigned, status, created_at, completed_at,
                            labor_hours, total_cost, total_charged, discount_given,
                            synced_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (rs_ticket_id)
                        DO UPDATE SET
                            customer_id = EXCLUDED.customer_id,
                            device_brand = EXCLUDED.device_brand,
                            device_model = EXCLUDED.device_model,
                            device_type = EXCLUDED.device_type,
                            charger_included = EXCLUDED.charger_included,
                            problem_description = EXCLUDED.problem_description,
                            customer_statement = EXCLUDED.customer_statement,
                            has_legal_statement = EXCLUDED.has_legal_statement,
                            tech_assigned = EXCLUDED.tech_assigned,
                            status = EXCLUDED.status,
                            completed_at = EXCLUDED.completed_at,
                            labor_hours = EXCLUDED.labor_hours,
                            total_cost = EXCLUDED.total_cost,
                            total_charged = EXCLUDED.total_charged,
                            discount_given = EXCLUDED.discount_given,
                            synced_at = NOW()
                        RETURNING id
                    """, (
                        ticket['id'],
                        customer_id,
                        ticket.get('number'),
                        device_brand,
                        device_model,
                        device_type,
                        charger_included,
                        description,
                        customer_statement,
                        has_legal,
                        ticket.get('user_id'),  # May need to map to tech name
                        ticket.get('status'),
                        ticket.get('created_at'),
                        ticket.get('resolved_at'),
                        ticket.get('labor_hours', 0),
                        ticket.get('total_cost', 0),
                        ticket.get('total', 0),
                        ticket.get('discount_amount', 0)
                    ))
                    
                    ticket_id = cur.fetchone()[0]
                    
                    # Calculate and update quality score
                    cur.execute("SELECT calculate_ticket_quality(%s)", (ticket_id,))
                    quality_score = cur.fetchone()[0]
                    cur.execute("UPDATE tickets SET quality_score = %s WHERE id = %s", (quality_score, ticket_id))
                    
                    if cur.rowcount == 1:
                        stats['created'] += 1
                    else:
                        stats['updated'] += 1
                    
                    # Sync line items for this ticket
                    sync_ticket_line_items(conn, ticket['id'], ticket_id)
                
                except Exception as e:
                    stats['errors'] += 1
                    stats['error_details'].append(f"Ticket {ticket.get('id')}: {str(e)}")
            
            conn.commit()
    
    except Exception as e:
        stats['errors'] += 1
        stats['error_details'].append(f"Fatal: {str(e)}")
        update_sync_log(conn, log_id, stats, status='failed')
        raise
    
    update_sync_log(conn, log_id, stats)
    print(f"✓ Created: {stats['created']}, Updated: {stats['updated']}, Errors: {stats['errors']}")

def sync_ticket_line_items(conn, rs_ticket_id, ticket_id):
    """Sync line items for a specific ticket"""
    try:
        # Get line items from ticket endpoint
        ticket_data = rs_api_request(f'tickets/{rs_ticket_id}')
        if not ticket_data or 'ticket' not in ticket_data:
            return
        
        line_items = ticket_data['ticket'].get('line_items', [])
        
        with conn.cursor() as cur:
            # Delete existing line items for this ticket (simplest approach for now)
            cur.execute("DELETE FROM line_items WHERE ticket_id = %s", (ticket_id,))
            
            for item in line_items:
                cur.execute("""
                    INSERT INTO line_items (
                        ticket_id, rs_line_item_id, item_type, description,
                        quantity, cost, price, inventory_sku
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    ticket_id,
                    item.get('id'),
                    item.get('item_type', 'service'),
                    item.get('name') or item.get('item'),
                    item.get('quantity', 1),
                    item.get('cost', 0),
                    item.get('price', 0),
                    item.get('product_id')  # May need mapping to SKU
                ))
    
    except Exception as e:
        print(f"  Error syncing line items for ticket {rs_ticket_id}: {e}")

def sync_inventory(conn):
    """Sync inventory/products from RepairShopper"""
    print("\n=== Syncing Inventory ===")
    started_at = datetime.now()
    log_id = log_sync(conn, 'repairshopper_inventory', 'full', started_at)
    
    stats = {'fetched': 0, 'created': 0, 'updated': 0, 'errors': 0, 'error_details': []}
    
    try:
        products = rs_api_paginated('products')
        stats['fetched'] = len(products)
        print(f"Fetched {len(products)} products")
        
        with conn.cursor() as cur:
            for product in products:
                try:
                    # Generate SKU if not present
                    sku = product.get('sku') or f"RS_{product['id']}"
                    
                    cur.execute("""
                        INSERT INTO inventory (
                            sku, name, category, rs_product_id,
                            current_stock, avg_cost, target_sale_price,
                            vendor_sku, active, synced_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
                        ON CONFLICT (rs_product_id)
                        DO UPDATE SET
                            name = EXCLUDED.name,
                            category = EXCLUDED.category,
                            current_stock = EXCLUDED.current_stock,
                            avg_cost = EXCLUDED.avg_cost,
                            target_sale_price = EXCLUDED.target_sale_price,
                            active = EXCLUDED.active,
                            synced_at = NOW()
                    """, (
                        sku,
                        product.get('name'),
                        product.get('category'),
                        product['id'],
                        product.get('quantity', 0),
                        product.get('cost', 0),
                        product.get('price', 0),
                        product.get('vendor_sku'),
                        product.get('active', True)
                    ))
                    
                    if cur.rowcount == 1:
                        stats['created'] += 1
                    else:
                        stats['updated'] += 1
                
                except Exception as e:
                    stats['errors'] += 1
                    stats['error_details'].append(f"Product {product.get('id')}: {str(e)}")
            
            conn.commit()
            
            # Update usage statistics
            print("  Calculating inventory usage statistics...")
            cur.execute("SELECT update_inventory_usage()")
            conn.commit()
    
    except Exception as e:
        stats['errors'] += 1
        stats['error_details'].append(f"Fatal: {str(e)}")
        update_sync_log(conn, log_id, stats, status='failed')
        raise
    
    update_sync_log(conn, log_id, stats)
    print(f"✓ Created: {stats['created']}, Updated: {stats['updated']}, Errors: {stats['errors']}")

def main():
    """Run complete sync"""
    if not RS_API_KEY or not RS_SUBDOMAIN:
        print("ERROR: Missing RepairShopper credentials in .env file")
        print("Required: RS_API_KEY, RS_SUBDOMAIN")
        sys.exit(1)
    
    print(f"ULTRA RepairShopper Sync - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Connecting to: {RS_SUBDOMAIN}.repairshopr.com")
    print(f"Database: {DB_CONFIG['database']} @ {DB_CONFIG['host']}")
    
    conn = get_db_connection()
    print("✓ Database connected")
    
    try:
        sync_customers(conn)
        sync_tickets(conn)
        sync_inventory(conn)
        
        print("\n=== Sync Complete ===")
        print("View results:")
        print("  SELECT * FROM v_ticket_quality_summary;")
        print("  SELECT * FROM v_stock_alerts;")
        print("  SELECT * FROM sync_log ORDER BY started_at DESC LIMIT 5;")
    
    except Exception as e:
        print(f"\n✗ Sync failed: {e}")
        sys.exit(1)
    
    finally:
        conn.close()

if __name__ == '__main__':
    main()
