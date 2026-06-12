-- SynthSenior PostgreSQL Schema Migration
-- Run against the shared vaakshastra PostgreSQL instance.
-- Creates a new schema: synthsenior

-- =====================================================
-- SCHEMA
-- =====================================================

CREATE SCHEMA IF NOT EXISTS synthsenior;

-- =====================================================
-- REPOSITORIES
-- =====================================================

CREATE TABLE IF NOT EXISTS synthsenior.repositories (
    repo_id             VARCHAR(100) PRIMARY KEY, -- e.g., 'username/repo_name'
    clone_url           VARCHAR(255) NOT NULL,
    default_branch      VARCHAR(50) DEFAULT 'main',
    latest_commit_hash  VARCHAR(40),              -- Last synced commit
    sync_status         VARCHAR(20) DEFAULT 'pending' 
                        CHECK (sync_status IN ('pending', 'syncing', 'completed', 'failed')),
    last_synced_at      TIMESTAMPTZ,
    repo_health_score   INTEGER DEFAULT 100,      -- 0-100 score based on debt/incidents
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =====================================================
-- FILES
-- =====================================================

CREATE TABLE IF NOT EXISTS synthsenior.files (
    repo_id             VARCHAR(100) NOT NULL REFERENCES synthsenior.repositories(repo_id),
    file_path           VARCHAR(500) NOT NULL,
    change_frequency    INTEGER DEFAULT 0,        -- Number of times changed
    last_modified_date  TIMESTAMPTZ,
    incident_count      INTEGER DEFAULT 0,        -- Number of times it was part of a 'fix' or 'revert'
    is_deleted          BOOLEAN DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (repo_id, file_path)
);

CREATE INDEX IF NOT EXISTS idx_files_hotspots
    ON synthsenior.files (repo_id, change_frequency DESC);

-- =====================================================
-- COMMITS
-- =====================================================

CREATE TABLE IF NOT EXISTS synthsenior.commits (
    repo_id             VARCHAR(100) NOT NULL REFERENCES synthsenior.repositories(repo_id),
    commit_hash         VARCHAR(40) NOT NULL,
    author_name         VARCHAR(100) NOT NULL,
    author_email        VARCHAR(255) NOT NULL,
    message             TEXT NOT NULL,
    commit_date         TIMESTAMPTZ NOT NULL,
    is_revert           BOOLEAN DEFAULT FALSE,
    is_fix              BOOLEAN DEFAULT FALSE,
    files_changed       INTEGER DEFAULT 0,
    insertions          INTEGER DEFAULT 0,
    deletions           INTEGER DEFAULT 0,
    PRIMARY KEY (repo_id, commit_hash)
);

CREATE INDEX IF NOT EXISTS idx_commits_date
    ON synthsenior.commits (repo_id, commit_date DESC);
CREATE INDEX IF NOT EXISTS idx_commits_author
    ON synthsenior.commits (repo_id, author_email);

-- =====================================================
-- FAILURE ZONES
-- =====================================================

CREATE TABLE IF NOT EXISTS synthsenior.failure_zones (
    zone_id             SERIAL PRIMARY KEY,
    repo_id             VARCHAR(100) NOT NULL REFERENCES synthsenior.repositories(repo_id),
    file_path           VARCHAR(500) NOT NULL,
    incident_commit     VARCHAR(40) NOT NULL,      -- Hash of the 'fix' or 'revert' commit
    description         TEXT NOT NULL,             -- Summary of what broke
    severity            VARCHAR(20) DEFAULT 'medium' 
                        CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    detected_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (repo_id, file_path) REFERENCES synthsenior.files(repo_id, file_path),
    FOREIGN KEY (repo_id, incident_commit) REFERENCES synthsenior.commits(repo_id, commit_hash)
);

CREATE INDEX IF NOT EXISTS idx_failure_zones_file
    ON synthsenior.failure_zones (repo_id, file_path);

-- =====================================================
-- TECHNICAL DEBT
-- =====================================================

CREATE TABLE IF NOT EXISTS synthsenior.technical_debt (
    debt_id             SERIAL PRIMARY KEY,
    repo_id             VARCHAR(100) NOT NULL REFERENCES synthsenior.repositories(repo_id),
    file_path           VARCHAR(500) NOT NULL,
    line_number         INTEGER,
    debt_type           VARCHAR(50) NOT NULL,      -- 'TODO', 'HACK', 'AGED_TEMP', 'COMPLEXITY'
    description         TEXT NOT NULL,
    introduced_commit   VARCHAR(40),               -- When it was added
    days_aged           INTEGER DEFAULT 0,         -- Computed daily
    is_resolved         BOOLEAN DEFAULT FALSE,
    resolved_commit     VARCHAR(40),
    detected_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (repo_id, file_path) REFERENCES synthsenior.files(repo_id, file_path)
);

CREATE INDEX IF NOT EXISTS idx_tech_debt_active
    ON synthsenior.technical_debt (repo_id, is_resolved)
    WHERE is_resolved = FALSE;

-- =====================================================
-- AUTO-UPDATE TRIGGER
-- =====================================================

CREATE OR REPLACE FUNCTION synthsenior.update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_files_updated_at ON synthsenior.files;
CREATE TRIGGER trg_files_updated_at BEFORE UPDATE ON synthsenior.files
FOR EACH ROW EXECUTE FUNCTION synthsenior.update_updated_at();
