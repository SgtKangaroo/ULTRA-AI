#!/usr/bin/env python3
"""
ULTRA - Ticket Quality Analyzer
Scans ticket data and shows quality patterns, tech performance, profit leaks

Run after RepairShopper sync completes.
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'database': os.getenv('DB_NAME', 'ultra'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD')
}

def get_db():
    return psycopg2.connect(**DB_CONFIG, cursor_factory=RealDictCursor)

def print_section(title):
    print(f"\n{'='*80}")
    print(f"  {title}")
    print(f"{'='*80}")

def analyze_ticket_quality():
    """Analyze overall ticket quality by tech"""
    print_section("TICKET QUALITY BY TECH (Last 30 Days)")
    
    conn = get_db()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT 
            COALESCE(tech_assigned, 'Unknown') as tech,
            COUNT(*) as total_tickets,
            ROUND(AVG(quality_score), 1) as avg_quality,
            SUM(CASE WHEN device_brand IS NULL THEN 1 ELSE 0 END) as missing_brand,
            SUM(CASE WHEN device_model IS NULL THEN 1 ELSE 0 END) as missing_model,
            SUM(CASE WHEN device_type IS NULL THEN 1 ELSE 0 END) as missing_type,
            SUM(CASE WHEN has_legal_statement = FALSE THEN 1 ELSE 0 END) as no_customer_quote,
            SUM(CASE WHEN charger_included IS NULL THEN 1 ELSE 0 END) as charger_not_noted,
            SUM(CASE WHEN LENGTH(problem_description) < 20 THEN 1 ELSE 0 END) as poor_description,
            SUM(CASE WHEN discount_given > 0 AND discount_reason IS NULL THEN 1 ELSE 0 END) as undocumented_discounts,
            ROUND(AVG(total_charged), 2) as avg_ticket_value,
            SUM(discount_given) as total_discounts_given
        FROM tickets
        WHERE created_at >= NOW() - INTERVAL '30 days'
        GROUP BY tech_assigned
        ORDER BY total_tickets DESC
    """)
    
    techs = cur.fetchall()
    
    if not techs:
        print("No tickets found in last 30 days")
        return
    
    # Print header
    print(f"\n{'Tech':<15} {'Tickets':<8} {'Quality':<8} {'Issues':<50}")
    print(f"{'-'*15} {'-'*8} {'-'*8} {'-'*50}")
    
    for tech in techs:
        issues = []
        if tech['missing_brand'] > 0:
            issues.append(f"Brand:{tech['missing_brand']}")
        if tech['missing_model'] > 0:
            issues.append(f"Model:{tech['missing_model']}")
        if tech['no_customer_quote'] > 0:
            issues.append(f"NoQuote:{tech['no_customer_quote']}")
        if tech['charger_not_noted'] > 0:
            issues.append(f"Charger:{tech['charger_not_noted']}")
        if tech['poor_description'] > 0:
            issues.append(f"BadDesc:{tech['poor_description']}")
        if tech['undocumented_discounts'] > 0:
            issues.append(f"UnDoc$:{tech['undocumented_discounts']}")
        
        issues_str = ', '.join(issues) if issues else 'None'
        
        print(f"{tech['tech']:<15} {tech['total_tickets']:<8} {tech['avg_quality']:<8} {issues_str}")
    
    print(f"\nQuality Score Scale: 100 = Perfect, 0 = Critical Issues")
    print(f"Target: All techs > 80, < 5 issues per month")
    
    conn.close()

def analyze_profit_leaks():
    """Find patterns in profit loss"""
    print_section("PROFIT LEAK ANALYSIS")
    
    conn = get_db()
    cur = conn.cursor()
    
    # Discounts without reason
    cur.execute("""
        SELECT 
            COUNT(*) as count,
            SUM(discount_given) as total_lost,
            AVG(discount_given) as avg_discount
        FROM tickets
        WHERE discount_given > 0 
          AND discount_reason IS NULL
          AND created_at >= NOW() - INTERVAL '30 days'
    """)
    undocumented = cur.fetchone()
    
    print(f"\n1. UNDOCUMENTED DISCOUNTS (Last 30 Days)")
    print(f"   Count: {undocumented['count']}")
    print(f"   Total Lost: ${undocumented['total_lost']:.2f}")
    print(f"   Avg per ticket: ${undocumented['avg_discount']:.2f}")
    print(f"   → ACTION: Require discount reason before ticket closes")
    
    # Low margin tickets
    cur.execute("""
        SELECT 
            t.ticket_number,
            t.tech_assigned,
            SUM(li.cost) as total_cost,
            SUM(li.price) as total_price,
            SUM(li.price - li.cost) as margin,
            CASE 
                WHEN SUM(li.cost) > 0 THEN 
                    ROUND(((SUM(li.price) - SUM(li.cost)) / SUM(li.cost) * 100), 1)
                ELSE 0 
            END as margin_percent
        FROM tickets t
        JOIN line_items li ON t.id = li.ticket_id
        WHERE t.created_at >= NOW() - INTERVAL '30 days'
          AND t.status = 'resolved'
        GROUP BY t.id, t.ticket_number, t.tech_assigned
        HAVING CASE 
                WHEN SUM(li.cost) > 0 THEN 
                    ((SUM(li.price) - SUM(li.cost)) / SUM(li.cost) * 100)
                ELSE 0 
            END < 30
        ORDER BY margin_percent ASC
        LIMIT 10
    """)
    low_margin = cur.fetchall()
    
    print(f"\n2. LOW MARGIN TICKETS (< 30% markup)")
    if low_margin:
        print(f"   {'Ticket':<12} {'Tech':<15} {'Cost':<10} {'Price':<10} {'Margin%':<10}")
        print(f"   {'-'*12} {'-'*15} {'-'*10} {'-'*10} {'-'*10}")
        for ticket in low_margin[:5]:
            print(f"   {ticket['ticket_number']:<12} {ticket['tech_assigned'] or 'Unknown':<15} "
                  f"${ticket['total_cost']:<9.2f} ${ticket['total_price']:<9.2f} {ticket['margin_percent']:<10.1f}%")
        print(f"   → ACTION: Review pricing strategy, especially for {low_margin[0]['tech_assigned']}")
    else:
        print(f"   ✓ No critically low margin tickets found")
    
    # Tickets with labor but no labor charge
    cur.execute("""
        SELECT 
            t.ticket_number,
            t.tech_assigned,
            t.labor_hours,
            SUM(CASE WHEN li.item_type = 'labor' THEN li.price ELSE 0 END) as labor_charged
        FROM tickets t
        LEFT JOIN line_items li ON t.id = li.ticket_id
        WHERE t.labor_hours > 0
          AND t.created_at >= NOW() - INTERVAL '30 days'
        GROUP BY t.id, t.ticket_number, t.tech_assigned, t.labor_hours
        HAVING SUM(CASE WHEN li.item_type = 'labor' THEN li.price ELSE 0 END) = 0
        LIMIT 10
    """)
    missing_labor = cur.fetchall()
    
    print(f"\n3. MISSING LABOR CHARGES")
    if missing_labor:
        print(f"   Found {len(missing_labor)} tickets with {sum(t['labor_hours'] for t in missing_labor):.1f} unbilled hours")
        print(f"   {'Ticket':<12} {'Tech':<15} {'Hours':<8}")
        print(f"   {'-'*12} {'-'*15} {'-'*8}")
        for ticket in missing_labor[:5]:
            print(f"   {ticket['ticket_number']:<12} {ticket['tech_assigned'] or 'Unknown':<15} {ticket['labor_hours']:<8.1f}")
        print(f"   → ACTION: Auto-add labor line items when hours > 0")
    else:
        print(f"   ✓ No missing labor charges found")
    
    conn.close()

def analyze_stock_issues():
    """Find stock management problems"""
    print_section("STOCK MANAGEMENT ISSUES")
    
    conn = get_db()
    cur = conn.cursor()
    
    # Items sold recently but out of stock
    cur.execute("""
        SELECT 
            i.sku,
            i.name,
            i.current_stock,
            i.times_sold_30d,
            i.revenue_30d,
            i.last_sold,
            i.preferred_vendor
        FROM inventory i
        WHERE i.times_sold_30d > 0
          AND i.current_stock = 0
          AND i.active = TRUE
        ORDER BY i.revenue_30d DESC
        LIMIT 10
    """)
    out_of_stock = cur.fetchall()
    
    print(f"\n1. OUT OF STOCK ITEMS (Recently Sold)")
    if out_of_stock:
        print(f"   {'SKU':<15} {'Name':<30} {'Sold 30d':<10} {'Revenue':<12} {'Last Sold'}")
        print(f"   {'-'*15} {'-'*30} {'-'*10} {'-'*12} {'-'*12}")
        for item in out_of_stock:
            last_sold = item['last_sold'].strftime('%Y-%m-%d') if item['last_sold'] else 'Never'
            print(f"   {item['sku']:<15} {item['name'][:30]:<30} {item['times_sold_30d']:<10} "
                  f"${item['revenue_30d']:<11.2f} {last_sold}")
        print(f"   → ACTION: Reorder these {len(out_of_stock)} items immediately")
    else:
        print(f"   ✓ No critical stock-outs found")
    
    # Dead stock (high stock, no sales)
    cur.execute("""
        SELECT 
            i.sku,
            i.name,
            i.current_stock,
            i.times_sold_90d,
            i.avg_cost * i.current_stock as money_tied_up,
            i.last_sold
        FROM inventory i
        WHERE i.current_stock >= 5
          AND i.times_sold_90d = 0
          AND i.active = TRUE
        ORDER BY money_tied_up DESC
        LIMIT 10
    """)
    dead_stock = cur.fetchall()
    
    print(f"\n2. DEAD STOCK (High stock, no sales in 90 days)")
    if dead_stock:
        total_tied_up = sum(item['money_tied_up'] or 0 for item in dead_stock)
        print(f"   Total Capital Tied Up: ${total_tied_up:.2f}")
        print(f"   {'SKU':<15} {'Name':<30} {'Stock':<8} {'Value':<12}")
        print(f"   {'-'*15} {'-'*30} {'-'*8} {'-'*12}")
        for item in dead_stock[:5]:
            print(f"   {item['sku']:<15} {item['name'][:30]:<30} {item['current_stock']:<8} "
                  f"${item['money_tied_up'] or 0:<11.2f}")
        print(f"   → ACTION: Discount/bundle these items to free up capital")
    else:
        print(f"   ✓ No significant dead stock found")
    
    # Items selling well with low stock
    cur.execute("""
        SELECT 
            i.sku,
            i.name,
            i.current_stock,
            i.times_sold_30d,
            i.revenue_30d,
            i.preferred_vendor
        FROM inventory i
        WHERE i.times_sold_30d >= 3
          AND i.current_stock <= 3
          AND i.active = TRUE
        ORDER BY i.revenue_30d DESC
        LIMIT 10
    """)
    running_low = cur.fetchall()
    
    print(f"\n3. FAST MOVERS RUNNING LOW")
    if running_low:
        print(f"   {'SKU':<15} {'Name':<30} {'Stock':<8} {'Sold 30d':<10} {'Revenue'}")
        print(f"   {'-'*15} {'-'*30} {'-'*8} {'-'*10} {'-'*10}")
        for item in running_low:
            print(f"   {item['sku']:<15} {item['name'][:30]:<30} {item['current_stock']:<8} "
                  f"{item['times_sold_30d']:<10} ${item['revenue_30d']:.2f}")
        print(f"   → ACTION: Increase reorder points for these items")
    else:
        print(f"   ✓ Fast movers have adequate stock")
    
    conn.close()

def analyze_tech_patterns():
    """Identify tech-specific patterns affecting profit"""
    print_section("TECH PERFORMANCE PATTERNS")
    
    conn = get_db()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT 
            t.tech_assigned,
            COUNT(*) as total_tickets,
            ROUND(AVG(t.total_charged), 2) as avg_ticket_value,
            SUM(t.discount_given) as total_discounts,
            ROUND(AVG(CASE WHEN li.total_margin IS NOT NULL THEN li.total_margin ELSE 0 END), 2) as avg_margin,
            ROUND(AVG(t.quality_score), 1) as avg_quality
        FROM tickets t
        LEFT JOIN (
            SELECT 
                ticket_id,
                SUM(margin) as total_margin
            FROM line_items
            GROUP BY ticket_id
        ) li ON t.id = li.ticket_id
        WHERE t.created_at >= NOW() - INTERVAL '30 days'
          AND t.tech_assigned IS NOT NULL
        GROUP BY t.tech_assigned
        ORDER BY total_tickets DESC
    """)
    
    tech_stats = cur.fetchall()
    
    if not tech_stats:
        print("No tech performance data available")
        conn.close()
        return
    
    print(f"\n{'Tech':<15} {'Tickets':<8} {'Avg Value':<12} {'Discounts':<12} {'Quality':<8}")
    print(f"{'-'*15} {'-'*8} {'-'*12} {'-'*12} {'-'*8}")
    
    for tech in tech_stats:
        print(f"{tech['tech_assigned']:<15} {tech['total_tickets']:<8} "
              f"${tech['avg_ticket_value']:<11.2f} ${tech['total_discounts']:<11.2f} "
              f"{tech['avg_quality']:<8.1f}")
    
    # Find the tech with highest quality
    best_quality_tech = max(tech_stats, key=lambda x: x['avg_quality'] or 0)
    worst_quality_tech = min(tech_stats, key=lambda x: x['avg_quality'] or 0)
    
    print(f"\nINSIGHTS:")
    print(f"  Best Quality: {best_quality_tech['tech_assigned']} ({best_quality_tech['avg_quality']:.1f})")
    print(f"  Needs Training: {worst_quality_tech['tech_assigned']} ({worst_quality_tech['avg_quality']:.1f})")
    print(f"  → ACTION: Have {worst_quality_tech['tech_assigned']} shadow {best_quality_tech['tech_assigned']}")
    
    conn.close()

def show_recent_quality_failures():
    """Show specific recent tickets with quality issues"""
    print_section("RECENT QUALITY FAILURES (Last 7 Days)")
    
    conn = get_db()
    cur = conn.cursor()
    
    cur.execute("""
        SELECT 
            ticket_number,
            tech_assigned,
            quality_score,
            device_brand,
            device_model,
            device_type,
            has_legal_statement,
            charger_included,
            LENGTH(problem_description) as desc_length,
            created_at
        FROM tickets
        WHERE quality_score < 60
          AND created_at >= NOW() - INTERVAL '7 days'
        ORDER BY quality_score ASC, created_at DESC
        LIMIT 10
    """)
    
    failures = cur.fetchall()
    
    if not failures:
        print("\n✓ No quality failures in last 7 days!")
        conn.close()
        return
    
    print(f"\n{'Ticket':<12} {'Tech':<15} {'Score':<6} {'Issues'}")
    print(f"{'-'*12} {'-'*15} {'-'*6} {'-'*50}")
    
    for ticket in failures:
        issues = []
        if not ticket['device_brand']:
            issues.append("Missing Brand")
        if not ticket['device_model']:
            issues.append("Missing Model")
        if not ticket['device_type']:
            issues.append("Missing Type")
        if not ticket['has_legal_statement']:
            issues.append("No 'Customer States'")
        if ticket['charger_included'] is None:
            issues.append("Charger Not Noted")
        if ticket['desc_length'] < 20:
            issues.append("Poor Description")
        
        issues_str = ', '.join(issues)
        print(f"{ticket['ticket_number']:<12} {ticket['tech_assigned'] or 'Unknown':<15} "
              f"{ticket['quality_score']:<6} {issues_str}")
    
    print(f"\n→ ACTION: Address these tickets with techs immediately")
    
    conn.close()

def generate_action_plan():
    """Generate prioritized action items"""
    print_section("ULTRA ACTION PLAN - DEPLOY IMMEDIATELY")
    
    print("""
1. TICKET QUALITY GATES (Deploy Tomorrow)
   ✓ Before ticket closes, require:
     - Device Brand/Model/Type filled
     - "Customer states" in description
     - Charger included yes/no
     - Minimum 20 char description
   ✓ If failed: Block closure, notify Joseph
   
2. INVOICE COMPLETENESS (Deploy Tomorrow)
   ✓ Before invoice finalized:
     - Compare hours logged to line items
     - Flag if labor hours > 0 but no labor charge
     - Flag if discount > $0 but no reason
   ✓ If flagged: Require override + reason
   
3. STOCK ALERTS (Deploy This Week)
   ✓ Daily email if:
     - Fast mover below reorder point
     - Item sold yesterday but now 0 stock
     - Dead stock > 90 days tied up capital
   
4. TECH TRAINING (Start Monday)
   ✓ Review quality failures with each tech
   ✓ Shadow best performer for 1 day
   ✓ Implement weekly quality score reviews
   
5. PRICING REVIEW (This Week)
   ✓ Analyze all <30% margin tickets
   ✓ Create minimum margin rules
   ✓ Update labor rate if needed
""")

def main():
    print(f"\nULTRA TICKET QUALITY ANALYSIS")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    try:
        analyze_ticket_quality()
        analyze_profit_leaks()
        analyze_stock_issues()
        analyze_tech_patterns()
        show_recent_quality_failures()
        generate_action_plan()
        
        print(f"\n{'='*80}")
        print("Analysis complete. Run this daily for continuous improvement.")
        print(f"{'='*80}\n")
    
    except Exception as e:
        print(f"\nError during analysis: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    main()
