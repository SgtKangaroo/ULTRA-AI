-- ULTRA Database Schema v1.0
-- Deploy on ULTRA PRIME (Ubuntu Server - PostgreSQL 14+)
-- Run: psql -U postgres -d ultra < schema.sql

-- =============================================================================
-- CORE BUSINESS DATA (RepairShopper Mirror)
-- =============================================================================

CREATE TABLE customers (
  id SERIAL PRIMARY KEY,
  rs_customer_id INT UNIQUE,
  name TEXT NOT NULL,
  email TEXT,
  phone TEXT,
  lifetime_value DECIMAL(10,2) DEFAULT 0,
  discount_count INT DEFAULT 0,
  ticket_count INT DEFAULT 0,
  last_interaction TIMESTAMPTZ,
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  synced_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_customers_rs_id ON customers(rs_customer_id);
CREATE INDEX idx_customers_email ON customers(email);
CREATE INDEX idx_customers_phone ON customers(phone);

-- Ticket quality flags stored as JSONB for flexibility
CREATE TABLE tickets (
  id SERIAL PRIMARY KEY,
  rs_ticket_id INT UNIQUE,
  customer_id INT REFERENCES customers(id),
  ticket_number TEXT,
  
  -- Device info (quality metrics)
  device_brand TEXT,
  device_model TEXT,
  device_type TEXT, -- 'Desktop', 'Laptop', 'Phone', etc.
  serial_number TEXT,
  charger_included BOOLEAN,
  
  -- Ticket content
  problem_description TEXT,
  customer_statement TEXT, -- Extracted "customer states" quotes
  
  -- Assignment & status
  tech_assigned TEXT,
  status TEXT,
  created_at TIMESTAMPTZ,
  completed_at TIMESTAMPTZ,
  
  -- Financial
  labor_hours DECIMAL(5,2),
  total_cost DECIMAL(10,2),
  total_charged DECIMAL(10,2),
  discount_given DECIMAL(10,2) DEFAULT 0,
  discount_reason TEXT,
  
  -- Quality tracking
  quality_score INT, -- 0-100, calculated by ULTRA
  quality_flags JSONB DEFAULT '{}', -- {"missing_brand": true, "no_customer_quote": true}
  has_legal_statement BOOLEAN DEFAULT FALSE, -- Contains "customer states"
  
  synced_at TIMESTAMPTZ DEFAULT NOW(),
  analyzed_at TIMESTAMPTZ
);

CREATE INDEX idx_tickets_rs_id ON tickets(rs_ticket_id);
CREATE INDEX idx_tickets_customer ON tickets(customer_id);
CREATE INDEX idx_tickets_tech ON tickets(tech_assigned);
CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_completed ON tickets(completed_at);
CREATE INDEX idx_tickets_quality ON tickets(quality_score);

CREATE TABLE line_items (
  id SERIAL PRIMARY KEY,
  ticket_id INT REFERENCES tickets(id) ON DELETE CASCADE,
  rs_line_item_id INT,
  
  item_type TEXT, -- 'part', 'labor', 'service', 'product'
  description TEXT,
  quantity INT DEFAULT 1,
  
  cost DECIMAL(10,2) DEFAULT 0,
  price DECIMAL(10,2) DEFAULT 0,
  margin DECIMAL(10,2) GENERATED ALWAYS AS (price - cost) STORED,
  margin_percent DECIMAL(5,2) GENERATED ALWAYS AS 
    (CASE WHEN cost > 0 THEN ((price - cost) / cost * 100) ELSE 0 END) STORED,
  
  inventory_sku TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_line_items_ticket ON line_items(ticket_id);
CREATE INDEX idx_line_items_sku ON line_items(inventory_sku);

-- =============================================================================
-- INVENTORY (External System - Master Data)
-- =============================================================================

CREATE TABLE inventory (
  id SERIAL PRIMARY KEY,
  
  -- Internal tracking
  sku TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  category TEXT,
  subcategory TEXT,
  
  -- RepairShopper sync (if mapped)
  rs_product_id INT UNIQUE,
  
  -- Stock management
  current_stock INT DEFAULT 0,
  reorder_point INT,
  reorder_quantity INT,
  
  -- Pricing
  avg_cost DECIMAL(10,2),
  min_cost DECIMAL(10,2), -- Best price we've seen
  target_sale_price DECIMAL(10,2),
  
  -- Usage tracking
  last_sold TIMESTAMPTZ,
  times_sold_30d INT DEFAULT 0,
  times_sold_90d INT DEFAULT 0,
  revenue_30d DECIMAL(10,2) DEFAULT 0,
  
  -- Sourcing
  preferred_vendor TEXT,
  vendor_sku TEXT,
  vendor_url TEXT,
  
  -- Quality
  quality_issues_count INT DEFAULT 0,
  quality_notes TEXT,
  
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  synced_at TIMESTAMPTZ
);

CREATE INDEX idx_inventory_sku ON inventory(sku);
CREATE INDEX idx_inventory_category ON inventory(category);
CREATE INDEX idx_inventory_stock ON inventory(current_stock);
CREATE INDEX idx_inventory_active ON inventory(active);

-- =============================================================================
-- DECISION LOGGING (ULTRA's Learning System)
-- =============================================================================

CREATE TABLE decisions (
  id SERIAL PRIMARY KEY,
  
  decision_type TEXT NOT NULL, -- 'stock_order', 'pricing', 'quality_override', 'customer_response'
  
  -- Context at decision time
  context JSONB NOT NULL, -- Full snapshot of relevant data
  trigger_event TEXT, -- What caused this decision point
  
  -- Options presented
  options_considered JSONB, -- [{"option": "order_50_units", "cost": 500, "reasoning": "..."}]
  
  -- Decision
  decision_made TEXT NOT NULL,
  made_by TEXT NOT NULL, -- 'joseph', 'owner', 'tech_name', 'ultra_auto'
  reasoning TEXT,
  
  -- ULTRA's assessment
  confidence_score DECIMAL(3,2), -- 0.00 to 1.00
  expected_profit_impact DECIMAL(10,2),
  risk_level TEXT, -- 'low', 'medium', 'high'
  
  -- Compliance with rules
  rule_check JSONB DEFAULT '{"control_preserved": true, "energy_respected": true, "authority_respected": true}',
  
  created_at TIMESTAMPTZ DEFAULT NOW(),
  outcome_recorded BOOLEAN DEFAULT FALSE
);

CREATE INDEX idx_decisions_type ON decisions(decision_type);
CREATE INDEX idx_decisions_maker ON decisions(made_by);
CREATE INDEX idx_decisions_created ON decisions(created_at);
CREATE INDEX idx_decisions_outcome ON decisions(outcome_recorded);

CREATE TABLE decision_outcomes (
  id SERIAL PRIMARY KEY,
  decision_id INT REFERENCES decisions(id) ON DELETE CASCADE,
  
  actual_result TEXT NOT NULL,
  
  -- Impact metrics
  profit_impact DECIMAL(10,2),
  time_impact_hours DECIMAL(5,2),
  quality_impact INT, -- -1 (bad), 0 (neutral), 1 (good)
  customer_satisfaction INT, -- 1-5 scale
  
  -- Learning
  expected_vs_actual TEXT,
  lessons_learned TEXT,
  adjust_confidence_by DECIMAL(3,2), -- +/- adjustment for similar future decisions
  
  recorded_at TIMESTAMPTZ DEFAULT NOW(),
  recorded_by TEXT
);

CREATE INDEX idx_outcomes_decision ON decision_outcomes(decision_id);

-- =============================================================================
-- MARKET INTELLIGENCE
-- =============================================================================

CREATE TABLE vendors (
  id SERIAL PRIMARY KEY,
  name TEXT UNIQUE NOT NULL,
  website TEXT,
  
  contact_info JSONB, -- {"email": "", "phone": "", "rep_name": ""}
  
  -- Performance tracking
  reliability_score DECIMAL(3,2) DEFAULT 0.50, -- 0-1, starts neutral
  avg_ship_days INT,
  on_time_delivery_rate DECIMAL(3,2),
  
  payment_terms TEXT,
  account_number TEXT,
  
  notes TEXT,
  active BOOLEAN DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE vendor_pricing (
  id SERIAL PRIMARY KEY,
  vendor_id INT REFERENCES vendors(id),
  
  product_name TEXT NOT NULL,
  our_sku TEXT, -- Maps to inventory.sku if applicable
  vendor_sku TEXT,
  
  price DECIMAL(10,2) NOT NULL,
  stock_status TEXT, -- 'in_stock', 'low_stock', 'out_of_stock', 'unknown'
  
  url TEXT,
  scraped_at TIMESTAMPTZ DEFAULT NOW(),
  
  -- Profit calculation
  potential_margin DECIMAL(10,2), -- If we have our_sku, calculate vs our target price
  is_opportunity BOOLEAN DEFAULT FALSE -- Flag if margin > threshold
);

CREATE INDEX idx_vendor_pricing_vendor ON vendor_pricing(vendor_id);
CREATE INDEX idx_vendor_pricing_sku ON vendor_pricing(our_sku);
CREATE INDEX idx_vendor_pricing_opportunity ON vendor_pricing(is_opportunity);
CREATE INDEX idx_vendor_pricing_scraped ON vendor_pricing(scraped_at);

CREATE TABLE competitors (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  location TEXT,
  distance_miles DECIMAL(5,2),
  
  website TEXT,
  type TEXT, -- 'repair', 'retail', 'both'
  
  monitored BOOLEAN DEFAULT TRUE,
  scrape_schedule TEXT DEFAULT 'daily', -- 'daily', 'weekly', 'manual'
  
  notes TEXT,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE competitor_pricing (
  id SERIAL PRIMARY KEY,
  competitor_id INT REFERENCES competitors(id),
  
  service_type TEXT, -- 'screen_repair', 'virus_removal', 'gaming_pc', etc.
  product_name TEXT,
  
  price DECIMAL(10,2),
  details TEXT, -- Any specs or conditions
  
  url TEXT,
  scraped_at TIMESTAMPTZ DEFAULT NOW(),
  
  -- Comparison
  our_price DECIMAL(10,2), -- If we offer same service/product
  price_difference DECIMAL(10,2), -- Positive = we're more expensive
  underpricing_us BOOLEAN DEFAULT FALSE
);

CREATE INDEX idx_competitor_pricing_comp ON competitor_pricing(competitor_id);
CREATE INDEX idx_competitor_pricing_underpricing ON competitor_pricing(underpricing_us);
CREATE INDEX idx_competitor_pricing_scraped ON competitor_pricing(scraped_at);

-- =============================================================================
-- STAFF PERFORMANCE
-- =============================================================================

CREATE TABLE tech_performance (
  id SERIAL PRIMARY KEY,
  tech_name TEXT NOT NULL,
  
  period_start DATE NOT NULL,
  period_end DATE NOT NULL,
  
  -- Volume
  tickets_completed INT DEFAULT 0,
  avg_ticket_hours DECIMAL(5,2),
  
  -- Revenue
  total_revenue_generated DECIMAL(10,2) DEFAULT 0,
  avg_ticket_value DECIMAL(10,2),
  
  -- Quality
  quality_score_avg DECIMAL(5,2), -- Average of ticket quality_score
  discounts_issued INT DEFAULT 0,
  discount_total DECIMAL(10,2) DEFAULT 0,
  callbacks INT DEFAULT 0,
  
  -- Ticket quality issues
  missing_device_info_count INT DEFAULT 0,
  missing_customer_statement_count INT DEFAULT 0,
  missing_charger_note_count INT DEFAULT 0,
  poor_description_count INT DEFAULT 0,
  
  -- Profit
  total_margin DECIMAL(10,2) DEFAULT 0,
  avg_margin_percent DECIMAL(5,2),
  
  -- Efficiency
  missed_charges_caught INT DEFAULT 0, -- By ULTRA before close
  
  computed_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_tech_perf_name ON tech_performance(tech_name);
CREATE INDEX idx_tech_perf_period ON tech_performance(period_start, period_end);

-- =============================================================================
-- SYSTEM METADATA
-- =============================================================================

CREATE TABLE sync_log (
  id SERIAL PRIMARY KEY,
  source TEXT NOT NULL, -- 'repairshopper', 'vendor_scraper', 'competitor_scraper'
  sync_type TEXT NOT NULL, -- 'full', 'incremental'
  
  records_fetched INT,
  records_updated INT,
  records_created INT,
  errors_count INT,
  error_details JSONB,
  
  started_at TIMESTAMPTZ NOT NULL,
  completed_at TIMESTAMPTZ,
  duration_seconds INT,
  
  status TEXT DEFAULT 'running' -- 'running', 'completed', 'failed'
);

CREATE INDEX idx_sync_log_source ON sync_log(source);
CREATE INDEX idx_sync_log_started ON sync_log(started_at);

-- =============================================================================
-- INITIAL VENDORS (Your current sources)
-- =============================================================================

INSERT INTO vendors (name, website) VALUES
('Amazon', 'https://www.amazon.com'),
('Winston Group', NULL), -- Add website if you have it
('NewEgg', 'https://www.newegg.com'),
('Micro Center', 'https://www.microcenter.com'),
('Best Buy', 'https://www.bestbuy.com');

-- =============================================================================
-- INITIAL COMPETITORS (Topeka area)
-- =============================================================================

INSERT INTO competitors (name, location, website, type, distance_miles) VALUES
('Gamers HQ', 'Topeka, KS', 'https://gamershq.com/', 'retail', 0),
('Top City Tech', 'Topeka, KS', 'https://www.topcity.tech/', 'repair', 0),
('Mobile Wave Repairs', 'Topeka, KS', 'https://www.mobilewaverepairs.com/', 'repair', 0);

-- =============================================================================
-- VIEWS FOR QUICK ANALYSIS
-- =============================================================================

-- Ticket quality summary
CREATE VIEW v_ticket_quality_summary AS
SELECT 
  tech_assigned,
  COUNT(*) as total_tickets,
  AVG(quality_score) as avg_quality,
  SUM(CASE WHEN device_brand IS NULL THEN 1 ELSE 0 END) as missing_brand,
  SUM(CASE WHEN device_model IS NULL THEN 1 ELSE 0 END) as missing_model,
  SUM(CASE WHEN has_legal_statement = FALSE THEN 1 ELSE 0 END) as no_customer_quote,
  SUM(CASE WHEN charger_included IS NULL THEN 1 ELSE 0 END) as charger_not_noted
FROM tickets
WHERE completed_at >= NOW() - INTERVAL '30 days'
GROUP BY tech_assigned;

-- Stock alerts
CREATE VIEW v_stock_alerts AS
SELECT 
  sku,
  name,
  current_stock,
  reorder_point,
  times_sold_30d,
  revenue_30d,
  preferred_vendor
FROM inventory
WHERE active = TRUE 
  AND current_stock <= reorder_point
  AND times_sold_30d > 0
ORDER BY revenue_30d DESC;

-- Arbitrage opportunities
CREATE VIEW v_arbitrage_opportunities AS
SELECT 
  vp.product_name,
  v.name as vendor,
  vp.price as vendor_price,
  i.target_sale_price,
  (i.target_sale_price - vp.price) as potential_profit,
  ((i.target_sale_price - vp.price) / vp.price * 100) as margin_percent,
  vp.stock_status,
  vp.url
FROM vendor_pricing vp
JOIN vendors v ON vp.vendor_id = v.id
LEFT JOIN inventory i ON vp.our_sku = i.sku
WHERE vp.is_opportunity = TRUE
  AND vp.scraped_at >= NOW() - INTERVAL '7 days'
ORDER BY potential_profit DESC;

-- Competitor price comparison
CREATE VIEW v_price_comparison AS
SELECT 
  c.name as competitor,
  cp.service_type,
  cp.price as their_price,
  cp.our_price,
  cp.price_difference,
  cp.scraped_at
FROM competitor_pricing cp
JOIN competitors c ON cp.competitor_id = c.id
WHERE cp.scraped_at >= NOW() - INTERVAL '7 days'
  AND cp.our_price IS NOT NULL
ORDER BY cp.price_difference DESC;

-- =============================================================================
-- UTILITY FUNCTIONS
-- =============================================================================

-- Calculate ticket quality score (0-100)
CREATE OR REPLACE FUNCTION calculate_ticket_quality(ticket_id_param INT)
RETURNS INT AS $$
DECLARE
  score INT := 100;
BEGIN
  -- Deduct points for missing critical info
  SELECT score - 
    (CASE WHEN device_brand IS NULL THEN 20 ELSE 0 END) -
    (CASE WHEN device_model IS NULL THEN 15 ELSE 0 END) -
    (CASE WHEN device_type IS NULL THEN 10 ELSE 0 END) -
    (CASE WHEN has_legal_statement = FALSE THEN 20 ELSE 0 END) -
    (CASE WHEN charger_included IS NULL THEN 10 ELSE 0 END) -
    (CASE WHEN LENGTH(problem_description) < 20 THEN 15 ELSE 0 END) -
    (CASE WHEN discount_given > 0 AND discount_reason IS NULL THEN 10 ELSE 0 END)
  INTO score
  FROM tickets
  WHERE id = ticket_id_param;
  
  RETURN GREATEST(score, 0); -- Don't go below 0
END;
$$ LANGUAGE plpgsql;

-- Update inventory usage stats (run nightly)
CREATE OR REPLACE FUNCTION update_inventory_usage()
RETURNS void AS $$
BEGIN
  UPDATE inventory i
  SET 
    times_sold_30d = (
      SELECT COUNT(*)
      FROM line_items li
      JOIN tickets t ON li.ticket_id = t.id
      WHERE li.inventory_sku = i.sku
        AND t.completed_at >= NOW() - INTERVAL '30 days'
    ),
    times_sold_90d = (
      SELECT COUNT(*)
      FROM line_items li
      JOIN tickets t ON li.ticket_id = t.id
      WHERE li.inventory_sku = i.sku
        AND t.completed_at >= NOW() - INTERVAL '90 days'
    ),
    revenue_30d = (
      SELECT COALESCE(SUM(li.price * li.quantity), 0)
      FROM line_items li
      JOIN tickets t ON li.ticket_id = t.id
      WHERE li.inventory_sku = i.sku
        AND t.completed_at >= NOW() - INTERVAL '30 days'
    ),
    last_sold = (
      SELECT MAX(t.completed_at)
      FROM line_items li
      JOIN tickets t ON li.ticket_id = t.id
      WHERE li.inventory_sku = i.sku
    ),
    updated_at = NOW();
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- DEPLOYMENT COMPLETE
-- =============================================================================
-- Next: Run RepairShopper sync script to populate data