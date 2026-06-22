/**
 * AI Analysis Service
 * Handles communication with the AI Analysis API endpoints
 */

import { callAPIWithETag } from "../../../shared/api/apiClient";

interface SummaryResult {
  success: boolean;
  error?: string;
  tasks_analyzed: number;
  tasks_moved?: number;
  summary_task_id?: string;
  summary_preview?: string;
}

interface IncidentAnalysisResult {
  success: boolean;
  error?: string;
  review_report_preview?: string;
  review_task_id?: string;
  task_id?: string;
}

interface GitLabProject {
  id: string;
  label: string;
}

interface GitLabConfig {
  gitlab_url: string;
  gitlab_token: string;
  gitlab_project_ids: GitLabProject[];
}

const GITLAB_CONFIG_KEY = "archon_gitlab_config";

// Default ExamplePlatform GitLab configuration
const DEFAULT_GITLAB_CONFIG: GitLabConfig = {
  gitlab_url: "https://gitlab.indigosoft.net",
  gitlab_token: "glpat-BG0VQ2j1fLGoM_zHrTgNkW86MQp1OjF4CA.01.0y004hmpi",
  gitlab_project_ids: [
    { id: "8", label: "Backend (.NET)" },
    { id: "9", label: "Frontend (Angular)" },
  ],
};

export const aiAnalysisService = {
  /**
   * Stage 1: Run Summary Agent
   * Analyzes all tasks in AI Analysis column and creates a summary task in Checked
   */
  async runSummaryAgent(projectId: string): Promise<SummaryResult> {
    return callAPIWithETag<SummaryResult>("/api/ai-analysis/summary", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId }),
    });
  },

  /**
   * Stage 2: Run Incident Analysis Agent
   * Connects to GitLab, analyzes code + project structure, predicts production incidents
   */
  async runIncidentAnalysisAgent(
    projectId: string,
    taskId: string,
    gitlabConfig: GitLabConfig,
  ): Promise<IncidentAnalysisResult> {
    return callAPIWithETag<IncidentAnalysisResult>("/api/ai-analysis/incident-analysis", {
      method: "POST",
      body: JSON.stringify({
        project_id: projectId,
        task_id: taskId,
        gitlab_url: gitlabConfig.gitlab_url,
        gitlab_token: gitlabConfig.gitlab_token,
        gitlab_project_ids: gitlabConfig.gitlab_project_ids,
      }),
    });
  },

  /**
   * Get saved GitLab config from localStorage
   */
  getGitLabConfig(): GitLabConfig {
    try {
      const saved = localStorage.getItem(GITLAB_CONFIG_KEY);
      return saved ? JSON.parse(saved) : DEFAULT_GITLAB_CONFIG;
    } catch {
      return DEFAULT_GITLAB_CONFIG;
    }
  },

  /**
   * Save GitLab config to localStorage
   */
  saveGitLabConfig(config: GitLabConfig): void {
    localStorage.setItem(GITLAB_CONFIG_KEY, JSON.stringify(config));
  },

  /**
   * Clear saved GitLab config
   */
  clearGitLabConfig(): void {
    localStorage.removeItem(GITLAB_CONFIG_KEY);
  },
};
