/**
 * Sprint Review Service
 * Handles communication with the Sprint Review Plan API endpoint
 */

import { callAPIWithETag } from "../../../shared/api/apiClient";

interface SprintReviewResult {
  success: boolean;
  error?: string;
  sprint_name?: string;
  work_items_processed?: number;
  descriptions_generated?: number;
  task_id?: string;
  plan_preview?: string;
}

export const sprintReviewService = {
  /**
   * Generate a Sprint Review Plan
   * Fetches latest Sprint wiki page from Azure DevOps, reads Release Notes,
   * and generates concise descriptions for stakeholder presentation.
   */
  async generatePlan(projectId: string): Promise<SprintReviewResult> {
    return callAPIWithETag<SprintReviewResult>("/api/sprint-review/generate", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    });
  },
};
