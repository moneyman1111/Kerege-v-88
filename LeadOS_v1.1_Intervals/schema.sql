-- LeadOS MVP Phase 1 Schema

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tg_id BIGINT UNIQUE NOT NULL,
    lang TEXT NOT NULL DEFAULT 'EN',
    sub_tier TEXT NOT NULL DEFAULT 'trial', -- trial, starter, pro
    sub_status TEXT NOT NULL DEFAULT 'inactive', -- active, inactive, expired
    trial_start TIMESTAMP WITH TIME ZONE,
    trial_end TIMESTAMP WITH TIME ZONE,
    card_bound BOOLEAN NOT NULL DEFAULT FALSE, -- Required for trial
    portfolio_data TEXT,
    last_check_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(), -- New field for interval tracking
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE streams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    keywords TEXT[],
    platforms TEXT[],
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE TABLE leads (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    source TEXT NOT NULL,
    job_title TEXT NOT NULL,
    job_desc TEXT,
    job_url TEXT UNIQUE NOT NULL,
    job_hash TEXT UNIQUE NOT NULL,
    ai_pitch TEXT,
    is_premium BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index for performance
CREATE INDEX idx_leads_hash ON leads(job_hash);
CREATE INDEX idx_streams_user ON streams(user_id);
