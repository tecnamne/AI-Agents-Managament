-- Add workflow_stages column to archon_projects
-- This allows per-project workflow configuration
-- NULL = use all default stages, otherwise array of stage names
ALTER TABLE archon_projects
ADD COLUMN IF NOT EXISTS workflow_stages JSONB DEFAULT NULL;

-- Example: Set a project to only use specific stages:
-- UPDATE archon_projects SET workflow_stages = '["ai_analysis", "done"]' WHERE id = '<project-id>';
