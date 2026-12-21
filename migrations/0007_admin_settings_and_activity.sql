CREATE TABLE system_settings (
    key VARCHAR(100) PRIMARY KEY,
    value TEXT NOT NULL DEFAULT '',
    description VARCHAR(300) NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT system_settings_key_valid CHECK (key ~ '^[a-z][a-z0-9_.-]{1,99}$')
);

CREATE TABLE admin_activity_logs (
    id BIGSERIAL PRIMARY KEY,
    actor_user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity VARCHAR(150) NOT NULL,
    details JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT admin_activity_details_object CHECK (jsonb_typeof(details) = 'object')
);

CREATE INDEX idx_admin_activity_created ON admin_activity_logs (created_at DESC);

CREATE TABLE billing_packages (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    credits INTEGER NOT NULL CHECK (credits > 0),
    price_vnd BIGINT NOT NULL CHECK (price_vnd > 0),
    bonus_percent INTEGER NOT NULL DEFAULT 0 CHECK (bonus_percent BETWEEN 0 AND 500),
    featured BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO billing_packages (id,name,credits,price_vnd,bonus_percent,featured) VALUES
    ('starter','Khởi đầu',50,50000,0,FALSE),
    ('plus','Phổ biến',110,100000,10,TRUE),
    ('pro','Chuyên nghiệp',240,200000,20,FALSE),
    ('studio','Studio',650,500000,30,FALSE);
