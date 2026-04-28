-- Stream Clip Machine - Database Schema
-- PostgreSQL 16
-- Enable extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
-- ============ Streamers ============
CREATE TABLE streamers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    platform VARCHAR(50) NOT NULL,
    -- twitch, youtube, kick
    channel_id VARCHAR(255) NOT NULL,
    priority INTEGER DEFAULT 1,
    clip_threshold DECIMAL(5, 2) DEFAULT 70.0,
    max_clips_per_stream INTEGER DEFAULT 10,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(platform, channel_id)
);
-- ============ Streams ============
CREATE TABLE streams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    streamer_id UUID REFERENCES streamers(id) ON DELETE CASCADE,
    platform VARCHAR(50) NOT NULL,
    external_stream_id VARCHAR(255),
    title TEXT,
    game_name VARCHAR(255),
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    max_viewers INTEGER DEFAULT 0,
    clips_count INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_streams_streamer ON streams(streamer_id);
CREATE INDEX idx_streams_started ON streams(started_at DESC);
-- ============ Clips ============
CREATE TABLE clips (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    stream_id UUID REFERENCES streams(id) ON DELETE CASCADE,
    streamer_id UUID REFERENCES streamers(id) ON DELETE CASCADE,
    -- Timing
    start_offset_seconds DECIMAL(10, 2) NOT NULL,
    duration_seconds DECIMAL(10, 2) NOT NULL,
    extracted_at TIMESTAMPTZ DEFAULT NOW(),
    -- Content
    transcript TEXT,
    title VARCHAR(500),
    description TEXT,
    hashtags TEXT [],
    -- Scores
    virality_score DECIMAL(5, 2),
    controversy_score DECIMAL(5, 2),
    shock_score DECIMAL(5, 2),
    hype_score DECIMAL(5, 2),
    social_discussion_score DECIMAL(5, 2),
    engagement_bait_score DECIMAL(5, 2),
    -- Files
    raw_video_path VARCHAR(500),
    processed_video_path VARCHAR(500),
    thumbnail_path VARCHAR(500),
    -- Status
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, processing, ready, uploading, uploaded, failed
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_clips_stream ON clips(stream_id);
CREATE INDEX idx_clips_streamer ON clips(streamer_id);
CREATE INDEX idx_clips_virality ON clips(virality_score DESC);
CREATE INDEX idx_clips_status ON clips(status);
-- ============ Uploads ============
CREATE TABLE uploads (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    clip_id UUID REFERENCES clips(id) ON DELETE CASCADE,
    -- Platform info
    platform VARCHAR(50) NOT NULL,
    -- tiktok, youtube, instagram
    account_id VARCHAR(255),
    -- Upload result
    platform_video_id VARCHAR(255),
    platform_url VARCHAR(500),
    upload_time_ms INTEGER,
    -- Status
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, uploading, success, failed
    error_message TEXT,
    -- Analytics
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    revenue_cents INTEGER DEFAULT 0,
    uploaded_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_uploads_clip ON uploads(clip_id);
CREATE INDEX idx_uploads_platform ON uploads(platform);
CREATE INDEX idx_uploads_status ON uploads(status);
-- ============ Social Accounts ============
CREATE TABLE social_accounts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    platform VARCHAR(50) NOT NULL,
    account_name VARCHAR(255) NOT NULL,
    -- OAuth tokens (encrypted in production)
    access_token TEXT,
    refresh_token TEXT,
    token_expires_at TIMESTAMPTZ,
    -- Status
    is_active BOOLEAN DEFAULT true,
    last_used_at TIMESTAMPTZ,
    daily_uploads INTEGER DEFAULT 0,
    daily_limit INTEGER DEFAULT 50,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_social_accounts_platform ON social_accounts(platform);
-- ============ Analytics ============
CREATE TABLE daily_analytics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    date DATE NOT NULL,
    -- Counts
    streams_watched INTEGER DEFAULT 0,
    clips_created INTEGER DEFAULT 0,
    clips_uploaded INTEGER DEFAULT 0,
    -- Performance
    total_views INTEGER DEFAULT 0,
    total_likes INTEGER DEFAULT 0,
    total_comments INTEGER DEFAULT 0,
    total_shares INTEGER DEFAULT 0,
    -- Revenue (in cents)
    total_revenue_cents INTEGER DEFAULT 0,
    -- By platform
    tiktok_views INTEGER DEFAULT 0,
    youtube_views INTEGER DEFAULT 0,
    instagram_views INTEGER DEFAULT 0,
    tiktok_revenue_cents INTEGER DEFAULT 0,
    youtube_revenue_cents INTEGER DEFAULT 0,
    instagram_revenue_cents INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(date)
);
CREATE INDEX idx_daily_analytics_date ON daily_analytics(date DESC);
-- ============ Job Queue ============
CREATE TABLE job_queue (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    job_type VARCHAR(50) NOT NULL,
    -- watch_stream, extract_clip, upload_clip
    priority INTEGER DEFAULT 0,
    payload JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    -- pending, running, completed, failed
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    error_message TEXT,
    scheduled_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_job_queue_status ON job_queue(status);
CREATE INDEX idx_job_queue_priority ON job_queue(priority DESC, scheduled_at);
-- ============ Triggers ============
-- Update updated_at on changes
CREATE OR REPLACE FUNCTION update_updated_at() RETURNS TRIGGER AS $$ BEGIN NEW.updated_at = NOW();
RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER streamers_updated_at BEFORE
UPDATE ON streamers FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER clips_updated_at BEFORE
UPDATE ON clips FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER uploads_updated_at BEFORE
UPDATE ON uploads FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER social_accounts_updated_at BEFORE
UPDATE ON social_accounts FOR EACH ROW EXECUTE FUNCTION update_updated_at();