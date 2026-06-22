/**
 * Core Task Types
 *
 * Main task interfaces and types following vertical slice architecture
 */

// Import priority type from priority.ts to avoid duplication
import type { TaskPriority } from "./priority";
export type { TaskPriority };

// Database status enum - Extended workflow with 8 stages + custom project statuses
export type DatabaseTaskStatus = 
  | "new"           // Входящие задачи
  | "backend_dev"   // Backend разработка
  | "frontend_dev"  // Frontend разработка
  | "backend_tests" // Backend тесты
  | "frontend_tests"// Frontend тесты
  | "code_review"   // Code Review + Security Scan
  | "ai_analysis"   // AI Analysis + E2E + финальная проверка
  | "done"          // Готово к деплою
  | "summary";      // Sprint Review Plan (single-stage project)

// Status display names for UI
export const STATUS_DISPLAY_NAMES: Record<DatabaseTaskStatus, string> = {
  new: "New",
  backend_dev: "Backend Dev",
  frontend_dev: "Frontend Dev",
  backend_tests: "Backend Tests",
  frontend_tests: "Frontend Tests",
  code_review: "Code Review",
  ai_analysis: "AI Analysis",
  done: "Checked",
  summary: "Summary",
};

// Status order for board columns
export const STATUS_ORDER: DatabaseTaskStatus[] = [
  "new",
  "backend_dev",
  "frontend_dev",
  "backend_tests",
  "frontend_tests",
  "code_review",
  "ai_analysis",
  "done",
  "summary",
];

// Task type for FE/BE separation
export type TaskType = "frontend" | "backend" | "fullstack";

// Assignee type - flexible string to support any agent name
export type Assignee = string;

// Common assignee options for UI suggestions
export const COMMON_ASSIGNEES = ["User", "Archon", "Coding Agent"] as const;
export type CommonAssignee = (typeof COMMON_ASSIGNEES)[number];

// Task counts for project overview - extended for all statuses
export interface TaskCounts {
  new: number;
  backend_dev: number;
  frontend_dev: number;
  backend_tests: number;
  frontend_tests: number;
  code_review: number;
  ai_analysis: number;
  done: number;
  summary: number;
}

// Task source and code example types (replacing any)
export type TaskSource =
  | {
      url: string;
      type: string;
      relevance: string;
    }
  | Record<string, unknown>;

export type TaskCodeExample =
  | {
      file: string;
      function: string;
      purpose: string;
    }
  | Record<string, unknown>;

// Base Task interface (matches database schema)
export interface Task {
  id: string;
  project_id: string;
  title: string;
  description: string;
  status: DatabaseTaskStatus;
  assignee: Assignee; // Can be any string - agent names, "User", etc.
  task_order: number;
  feature?: string;
  sources?: TaskSource[];
  code_examples?: TaskCodeExample[];
  created_at: string;
  updated_at: string;

  // Soft delete fields
  archived?: boolean;
  archived_at?: string;
  archived_by?: string;

  // Priority field (required database field)
  priority: TaskPriority;

  // Extended workflow fields
  task_type: TaskType;
  linked_task_id?: string;
  review_notes?: ReviewNote[];
  checklist?: ChecklistItem[];
  azure_work_item_id?: number;

  // Extended UI properties
  featureColor?: string;
}

// Review note for Code Review and AI Analysis feedback
export interface ReviewNote {
  id: string;
  stage: DatabaseTaskStatus;
  type: "issue" | "suggestion" | "approved";
  message: string;
  created_at: string;
  resolved?: boolean;
  resolved_at?: string;
}

// Checklist item for stage completion criteria
export interface ChecklistItem {
  id: string;
  stage: DatabaseTaskStatus;
  title: string;
  completed: boolean;
  completed_at?: string;
}

// Request types
export interface CreateTaskRequest {
  project_id: string;
  title: string;
  description: string;
  status?: DatabaseTaskStatus;
  assignee?: Assignee; // Optional assignee string
  task_order?: number;
  feature?: string;
  featureColor?: string;
  priority?: TaskPriority;
  sources?: TaskSource[];
  code_examples?: TaskCodeExample[];
  task_type?: TaskType;
  linked_task_id?: string;
}

export interface UpdateTaskRequest {
  title?: string;
  description?: string;
  status?: DatabaseTaskStatus;
  assignee?: Assignee; // Optional assignee string
  task_order?: number;
  feature?: string;
  featureColor?: string;
  priority?: TaskPriority;
  sources?: TaskSource[];
  code_examples?: TaskCodeExample[];
  task_type?: TaskType;
  linked_task_id?: string;
  review_notes?: ReviewNote[];
  checklist?: ChecklistItem[];
}
