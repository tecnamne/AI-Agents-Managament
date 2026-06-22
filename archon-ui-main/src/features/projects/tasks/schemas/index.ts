import { z } from "zod";

// Base validation schemas - Extended workflow with 8 stages
export const DatabaseTaskStatusSchema = z.enum([
  "new",
  "backend_dev",
  "frontend_dev",
  "backend_tests",
  "frontend_tests",
  "code_review",
  "ai_analysis",
  "done",
]);
export const TaskPrioritySchema = z.enum(["low", "medium", "high", "critical"]);
export const TaskTypeSchema = z.enum(["frontend", "backend", "fullstack"]);

// Assignee schema - flexible string for any agent name
export const AssigneeSchema = z
  .string()
  .min(1, "Assignee cannot be empty")
  .max(100, "Assignee name must be less than 100 characters");

// Review note schema
export const ReviewNoteSchema = z.object({
  id: z.string(),
  stage: DatabaseTaskStatusSchema,
  type: z.enum(["issue", "suggestion", "approved"]),
  message: z.string(),
  created_at: z.string(),
  resolved: z.boolean().optional(),
  resolved_at: z.string().optional(),
});

// Checklist item schema
export const ChecklistItemSchema = z.object({
  id: z.string(),
  stage: DatabaseTaskStatusSchema,
  title: z.string(),
  completed: z.boolean(),
  completed_at: z.string().optional(),
});

// Task schemas
export const CreateTaskSchema = z.object({
  project_id: z.string().uuid("Project ID must be a valid UUID"),
  parent_task_id: z.string().uuid("Parent task ID must be a valid UUID").optional(),
  title: z.string().min(1, "Task title is required").max(255, "Task title must be less than 255 characters"),
  description: z.string().max(10000, "Task description must be less than 10000 characters").default(""),
  status: DatabaseTaskStatusSchema.default("new"),
  assignee: AssigneeSchema.default("User"),
  task_order: z.number().int().min(0).default(0),
  feature: z.string().max(100, "Feature name must be less than 100 characters").optional(),
  featureColor: z
    .string()
    .regex(/^#[0-9A-F]{6}$/i, "Feature color must be a valid hex color")
    .optional(),
  priority: TaskPrioritySchema.default("medium"),
  task_type: TaskTypeSchema.default("backend"),
  linked_task_id: z.string().uuid("Linked task ID must be a valid UUID").optional(),
  sources: z.array(z.any()).default([]),
  code_examples: z.array(z.any()).default([]),
});

export const UpdateTaskSchema = CreateTaskSchema.partial().omit({
  project_id: true,
});

export const TaskSchema = z.object({
  id: z.string().uuid("Task ID must be a valid UUID"),
  project_id: z.string().uuid("Project ID must be a valid UUID"),
  parent_task_id: z.string().uuid().optional(),
  title: z.string().min(1),
  description: z.string(),
  status: DatabaseTaskStatusSchema,
  assignee: AssigneeSchema,
  task_order: z.number().int().min(0),
  sources: z.array(z.any()).default([]),
  code_examples: z.array(z.any()).default([]),
  created_at: z.string().datetime(),
  updated_at: z.string().datetime(),

  // Extended UI properties
  feature: z.string().optional(),
  featureColor: z.string().optional(),
  priority: TaskPrioritySchema.optional(),
});

// Update task status schema (for drag & drop operations)
export const UpdateTaskStatusSchema = z.object({
  task_id: z.string().uuid("Task ID must be a valid UUID"),
  status: DatabaseTaskStatusSchema,
});

// Validation helper functions
export function validateTask(data: unknown) {
  return TaskSchema.safeParse(data);
}

export function validateCreateTask(data: unknown) {
  return CreateTaskSchema.safeParse(data);
}

export function validateUpdateTask(data: unknown) {
  return UpdateTaskSchema.safeParse(data);
}

export function validateUpdateTaskStatus(data: unknown) {
  return UpdateTaskStatusSchema.safeParse(data);
}

// Export type inference helpers
export type CreateTaskInput = z.infer<typeof CreateTaskSchema>;
export type UpdateTaskInput = z.infer<typeof UpdateTaskSchema>;
export type UpdateTaskStatusInput = z.infer<typeof UpdateTaskStatusSchema>;
export type TaskInput = z.infer<typeof TaskSchema>;
