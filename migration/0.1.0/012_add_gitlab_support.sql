-- =====================================================
-- Agent Work Orders - Add GitLab Support
-- =====================================================
-- This migration adds GitLab support to existing installations
-- Run this AFTER agent_work_orders_repositories.sql if you already have data
--
-- Changes:
-- 1. Adds vcs_provider column
-- 2. Updates URL constraint to support GitLab
-- =====================================================

-- Add vcs_provider column if not exists
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'archon_configured_repositories'
        AND column_name = 'vcs_provider'
    ) THEN
        ALTER TABLE archon_configured_repositories
        ADD COLUMN vcs_provider TEXT DEFAULT 'github' CHECK (vcs_provider IN ('github', 'gitlab'));
    END IF;
END $$;

-- Drop old constraint and add new one supporting GitLab
ALTER TABLE archon_configured_repositories
DROP CONSTRAINT IF EXISTS valid_repository_url;

ALTER TABLE archon_configured_repositories
ADD CONSTRAINT valid_repository_url CHECK (
    repository_url ~ '^https://(github\.com|gitlab\.com|gitlab\.[a-zA-Z0-9.-]+)/[a-zA-Z0-9_.-]+(/[a-zA-Z0-9_.-]+)+/?$'
);

-- Update existing GitHub URLs to have provider set
UPDATE archon_configured_repositories
SET vcs_provider = 'github'
WHERE vcs_provider IS NULL AND repository_url LIKE '%github.com%';

-- Verify migration
DO $$
DECLARE
    col_exists boolean;
BEGIN
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'archon_configured_repositories'
        AND column_name = 'vcs_provider'
    ) INTO col_exists;
    
    IF col_exists THEN
        RAISE NOTICE 'GitLab support migration completed successfully';
    ELSE
        RAISE EXCEPTION 'Migration failed: vcs_provider column not created';
    END IF;
END $$;
