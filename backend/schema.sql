-- KhetSetu B2B Crop Pooling Platform
-- SQLite & MySQL-Compatible Relational Schema Reference
-- Note: SQLAlchemy ORM in models.py creates and manages these tables automatically.

CREATE TABLE IF NOT EXISTS area_agents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_code VARCHAR(32) UNIQUE NOT NULL,
    name_en VARCHAR(120) NOT NULL,
    name_hi VARCHAR(120) NOT NULL,
    phone VARCHAR(24) NOT NULL,
    whatsapp_number VARCHAR(24) NOT NULL,
    avatar_initials VARCHAR(8) NOT NULL,
    avatar_color VARCHAR(16) NOT NULL,
    zone_name_en VARCHAR(120) NOT NULL,
    zone_name_hi VARCHAR(120) NOT NULL,
    district VARCHAR(80) NOT NULL,
    experience_years INTEGER DEFAULT 4,
    rating FLOAT DEFAULT 4.8,
    verified_lots_count INTEGER DEFAULT 24
);

CREATE TABLE IF NOT EXISTS village_clusters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_code VARCHAR(32) UNIQUE NOT NULL,
    village_name_en VARCHAR(120) NOT NULL,
    village_name_hi VARCHAR(120) NOT NULL,
    district_en VARCHAR(100) NOT NULL,
    district_hi VARCHAR(100) NOT NULL,
    state_en VARCHAR(80) NOT NULL,
    state_hi VARCHAR(80) NOT NULL,
    keywords TEXT NOT NULL,
    agent_id INTEGER NOT NULL,
    FOREIGN KEY (agent_id) REFERENCES area_agents(id)
);

CREATE TABLE IF NOT EXISTS virtual_pools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pool_code VARCHAR(32) UNIQUE NOT NULL,
    crop_key VARCHAR(40) NOT NULL,
    cluster_id INTEGER NOT NULL,
    target_quantity_kg INTEGER NOT NULL DEFAULT 5000,
    current_quantity_kg INTEGER NOT NULL DEFAULT 0,
    farmer_count INTEGER NOT NULL DEFAULT 0,
    quality_status VARCHAR(32) NOT NULL DEFAULT 'pending_check',
    price_per_kg_inr FLOAT NOT NULL,
    expected_ready_date VARCHAR(32) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cluster_id) REFERENCES village_clusters(id)
);

-- Strictly private farmer records: never exposed to public pools or corporate buyers
CREATE TABLE IF NOT EXISTS farmer_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_code VARCHAR(32) UNIQUE NOT NULL,
    farmer_name VARCHAR(120) NOT NULL,
    phone VARCHAR(24) NOT NULL,
    village_input VARCHAR(120) NOT NULL,
    district_input VARCHAR(120) NOT NULL,
    cluster_id INTEGER NOT NULL,
    crop_key VARCHAR(40) NOT NULL,
    quantity_kg INTEGER NOT NULL,
    expected_ready_date VARCHAR(32) NOT NULL,
    source VARCHAR(24) NOT NULL DEFAULT 'web',
    pool_id INTEGER NOT NULL,
    agent_id INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cluster_id) REFERENCES village_clusters(id),
    FOREIGN KEY (pool_id) REFERENCES virtual_pools(id),
    FOREIGN KEY (agent_id) REFERENCES area_agents(id)
);

CREATE TABLE IF NOT EXISTS agent_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_code VARCHAR(32) UNIQUE NOT NULL,
    submission_id INTEGER NOT NULL,
    agent_id INTEGER NOT NULL,
    pool_id INTEGER NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'assigned',
    next_step_hi TEXT NOT NULL,
    next_step_en TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (submission_id) REFERENCES farmer_submissions(id),
    FOREIGN KEY (agent_id) REFERENCES area_agents(id),
    FOREIGN KEY (pool_id) REFERENCES virtual_pools(id)
);

CREATE TABLE IF NOT EXISTS buyer_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code VARCHAR(32) UNIQUE NOT NULL,
    pool_id INTEGER NOT NULL,
    buyer_company VARCHAR(160) NOT NULL,
    contact_person VARCHAR(120) NOT NULL,
    buyer_phone VARCHAR(24) NOT NULL,
    buyer_email VARCHAR(120) NOT NULL,
    ordered_kg INTEGER NOT NULL,
    agreed_price_per_kg FLOAT NOT NULL,
    total_amount_inr FLOAT NOT NULL,
    delivery_city VARCHAR(120) NOT NULL,
    notes TEXT DEFAULT '',
    status VARCHAR(32) NOT NULL DEFAULT 'confirmed',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (pool_id) REFERENCES virtual_pools(id)
);

CREATE TABLE IF NOT EXISTS whatsapp_sessions (
    phone_number VARCHAR(40) PRIMARY KEY,
    state VARCHAR(32) NOT NULL DEFAULT 'idle',
    pending_crop_key VARCHAR(40) DEFAULT '',
    pending_qty_kg INTEGER DEFAULT 0,
    last_message TEXT DEFAULT '',
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
