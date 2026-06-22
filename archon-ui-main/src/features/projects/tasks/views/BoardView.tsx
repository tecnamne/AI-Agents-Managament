import { useState, useCallback } from "react";
import { KanbanColumn } from "../components/KanbanColumn";
import type { Task } from "../types";
import { STATUS_ORDER, STATUS_DISPLAY_NAMES } from "../types";
import { aiAnalysisService } from "../services/aiAnalysisService";
import { sprintReviewService } from "../services/sprintReviewService";

interface BoardViewProps {
  tasks: Task[];
  projectId: string;
  workflowStages?: string[];
  onTaskMove: (taskId: string, newStatus: Task["status"]) => void;
  onTaskReorder: (taskId: string, targetIndex: number, status: Task["status"]) => void;
  onTaskEdit?: (task: Task) => void;
  onTaskDelete?: (task: Task) => void;
}

export const BoardView = ({
  tasks,
  projectId,
  workflowStages,
  onTaskMove,
  onTaskReorder,
  onTaskEdit,
  onTaskDelete,
}: BoardViewProps) => {
  const [hoveredTaskId, setHoveredTaskId] = useState<string | null>(null);
  const [playLoadingStatus, setPlayLoadingStatus] = useState<Task["status"] | null>(null);

  // Use per-project stages if configured, otherwise fall back to all stages
  const activeStages = (workflowStages && workflowStages.length > 0
    ? workflowStages
    : STATUS_ORDER) as Task["status"][];

  // Simple task filtering for board view
  const getTasksByStatus = (status: Task["status"]) => {
    return tasks.filter((task) => task.status === status).sort((a, b) => a.task_order - b.task_order);
  };

  // Handle Play button click for AI agents
  const handlePlayClick = useCallback(async (status: Task["status"]) => {
    if (playLoadingStatus) return; // Prevent double-click
    setPlayLoadingStatus(status);

    try {
      if (status === "ai_analysis") {
        // Stage 1: Run Summary Agent
        const result = await aiAnalysisService.runSummaryAgent(projectId);
        if (result.success) {
          alert(`✅ AI Summary создан!\n\nПроанализировано задач: ${result.tasks_analyzed}\nПеремещено в Checked: ${result.tasks_moved}\n\nОбновите страницу для просмотра.`);
          window.location.reload();
        } else {
          alert(`❌ Ошибка: ${result.error}`);
        }
      } else if (status === "done") {
        // Stage 2: Prompt for GitLab credentials and run Incident Analysis Agent
        // Find the summary task in the done column
        const doneTasks = getTasksByStatus("done");
        const summaryTask = doneTasks.find(t => t.title.startsWith("[AI Summary]"));
        
        if (!summaryTask) {
          alert("❌ Не найдена задача с AI Summary в колонке Checked.\nСначала запустите Summary Agent (Play на AI Analysis).");
          return;
        }

        // Use saved GitLab config (defaults to ExamplePlatform GitLab)
        const gitlabConfig = aiAnalysisService.getGitLabConfig();

        const repoList = gitlabConfig.gitlab_project_ids.map(p => `  • ${p.label} (ID: ${p.id})`).join("\n");
        const confirmed = confirm(
          `🔍 Запустить AI Incident Analysis?\n\nGitLab: ${gitlabConfig.gitlab_url}\nРепозитории:\n${repoList}\n\nАнализ кода + предсказание инцидентов.\nЭто может занять несколько минут.`
        );
        if (!confirmed) return;

        const result = await aiAnalysisService.runIncidentAnalysisAgent(
          projectId,
          summaryTask.id,
          gitlabConfig,
        );
        
        if (result.success) {
          alert("✅ AI Incident Analysis завершён!\n\nОтчёт с предсказанием инцидентов создан.\nОбновите страницу для просмотра.");
          window.location.reload();
        } else {
          alert(`❌ Ошибка: ${result.error}`);
        }
      } else if (status === "summary") {
        // Sprint Review Plan: Generate from Azure DevOps Wiki + Work Items
        const confirmed = confirm(
          "📋 Сгенерировать Sprint Review Plan?\n\n" +
          "Будет загружена последняя страница Sprint из Azure DevOps Wiki,\n" +
          "прочитаны Release Notes каждой задачи и сформирован план для демо.\n\n" +
          "Это может занять 1-2 минуты."
        );
        if (!confirmed) return;

        const result = await sprintReviewService.generatePlan(projectId);

        if (result.success) {
          alert(
            `✅ Sprint Review Plan сгенерирован!\n\n` +
            `Спринт: ${result.sprint_name}\n` +
            `Обработано задач: ${result.work_items_processed}\n` +
            `Описаний сгенерировано: ${result.descriptions_generated}\n\n` +
            `Обновите страницу для просмотра.`
          );
          window.location.reload();
        } else {
          alert(`❌ Ошибка: ${result.error}`);
        }
      }
    } catch (error) {
      alert(`❌ Ошибка: ${error instanceof Error ? error.message : "Unknown error"}`);
    } finally {
      setPlayLoadingStatus(null);
    }
  }, [projectId, playLoadingStatus, tasks]);

  // Column configuration - per-project or full workflow
  const columns: Array<{ status: Task["status"]; title: string }> = activeStages.map((status) => ({
    status,
    title: STATUS_DISPLAY_NAMES[status],
  }));

  // Dynamic grid columns based on stage count
  const colCount = columns.length;
  const gridClass = colCount <= 2
    ? "grid-cols-2"
    : colCount <= 4
      ? "grid-cols-2 md:grid-cols-4"
      : "grid-cols-2 md:grid-cols-4 lg:grid-cols-8";

  return (
    <div className="flex flex-col h-full min-h-[70vh] relative">
      {/* Board Columns Grid - dynamic based on project workflow */}
      <div className={`grid ${gridClass} gap-2 flex-1 p-2 min-h-[500px]`}>
        {columns.map(({ status, title }) => (
          <KanbanColumn
            key={status}
            status={status}
            title={title}
            tasks={getTasksByStatus(status)}
            projectId={projectId}
            onTaskMove={onTaskMove}
            onTaskReorder={onTaskReorder}
            onTaskEdit={onTaskEdit}
            onTaskDelete={onTaskDelete}
            hoveredTaskId={hoveredTaskId}
            onTaskHover={setHoveredTaskId}
            onPlayClick={handlePlayClick}
            isPlayLoading={playLoadingStatus === status}
          />
        ))}
      </div>
    </div>
  );
};
