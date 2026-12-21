CREATE TABLE IF NOT EXISTS billing_packages (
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
    ('studio','Studio',650,500000,30,FALSE)
ON CONFLICT (id) DO NOTHING;
