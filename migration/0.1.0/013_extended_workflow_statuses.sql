-- Migration: Extended Workflow Statuses
-- Description: Expands task_status enum from 4 to 8 stages for full development workflow
-- Date: 2026-01-13
--
-- New workflow:
-- new → backend_dev → frontend_dev → backend_tests → frontend_tests → code_review → ai_analysis → done
--
-- Mapping from old statuses:
-- todo → new
-- doing → backend_dev / frontend_dev (based on task type)
-- review → code_review
-- done → done

-- Step 1: Add new enum values to existing task_status type
-- PostgreSQL allows adding values to existing enums

ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'new' BEFORE 'todo';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'backend_dev' AFTER 'todo';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'frontend_dev' AFTER 'backend_dev';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'backend_tests' AFTER 'frontend_dev';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'frontend_tests' AFTER 'backend_tests';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'code_review' AFTER 'frontend_tests';
ALTER TYPE task_status ADD VALUE IF NOT EXISTS 'ai_analysis' AFTER 'code_review';

-- Step 2: Migrate existing data
-- Map old statuses to new ones:
-- - 'todo' → 'new' (all new tasks start in New)
-- - 'doing' → keep as is temporarily (will be manually sorted)
-- - 'review' → 'code_review'
-- - 'done' → 'done' (unchanged)

UPDATE archon_tasks SET status = 'new' WHERE status = 'todo';
UPDATE archon_tasks SET status = 'code_review' WHERE status = 'review';

-- Step 3: Add task_type column to distinguish Frontend vs Backend tasks
ALTER TABLE archon_tasks 
ADD COLUMN IF NOT EXISTS task_type TEXT DEFAULT 'backend' 
CHECK (task_type IN ('frontend', 'backend', 'fullstack'));

-- Step 4: Add linked_task_id for Frontend ↔ Backend task linking
ALTER TABLE archon_tasks 
ADD COLUMN IF NOT EXISTS linked_task_id UUID REFERENCES archon_tasks(id) ON DELETE SET NULL;

-- Step 5: Add review_notes for storing Code Review and AI Analysis feedback
ALTER TABLE archon_tasks 
ADD COLUMN IF NOT EXISTS review_notes JSONB DEFAULT '[]'::jsonb;

-- Step 6: Add checklist for tracking stage completion criteria
ALTER TABLE archon_tasks 
ADD COLUMN IF NOT EXISTS checklist JSONB DEFAULT '[]'::jsonb;

-- Step 7: Add azure_work_item_id for Azure DevOps sync
ALTER TABLE archon_tasks 
ADD COLUMN IF NOT EXISTS azure_work_item_id INTEGER;

-- Step 8: Create index for faster Azure sync lookups
CREATE INDEX IF NOT EXISTS idx_tasks_azure_work_item_id ON archon_tasks(azure_work_item_id);

-- Step 9: Create index for linked tasks
CREATE INDEX IF NOT EXISTS idx_tasks_linked_task_id ON archon_tasks(linked_task_id);

-- Step 10: Create index for task type filtering
CREATE INDEX IF NOT EXISTS idx_tasks_task_type ON archon_tasks(task_type);

-- Verification query (run manually to check migration):
-- SELECT status, COUNT(*) FROM archon_tasks GROUP BY status ORDER BY status;
