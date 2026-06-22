import { Activity, CheckCircle2, ClipboardList, Code, Eye, FlaskConical, Loader2, ListTodo, Play, Sparkles, TestTube2 } from "lucide-react";
import { useRef } from "react";
import { useDrop } from "react-dnd";
import { cn } from "../../../ui/primitives/styles";
import type { Task } from "../types";
import { getColumnColor, getColumnGlow, ItemTypes } from "../utils/task-styles";
import { TaskCard } from "./TaskCard";

interface KanbanColumnProps {
  status: Task["status"];
  title: string;
  tasks: Task[];
  projectId: string;
  onTaskMove: (taskId: string, newStatus: Task["status"]) => void;
  onTaskReorder: (taskId: string, targetIndex: number, status: Task["status"]) => void;
  onTaskEdit?: (task: Task) => void;
  onTaskDelete?: (task: Task) => void;
  hoveredTaskId: string | null;
  onTaskHover: (taskId: string | null) => void;
  onPlayClick?: (status: Task["status"]) => void;
  isPlayLoading?: boolean;
}

export const KanbanColumn = ({
  status,
  title,
  tasks,
  projectId,
  onTaskMove,
  onTaskReorder,
  onTaskEdit,
  onTaskDelete,
  hoveredTaskId,
  onTaskHover,
  onPlayClick,
  isPlayLoading,
}: KanbanColumnProps) => {
  const ref = useRef<HTMLDivElement>(null);

  const [, drop] = useDrop({
    accept: ItemTypes.TASK,
    drop: (item: { id: string; status: Task["status"] }) => {
      if (item.status !== status) {
        onTaskMove(item.id, status);
      }
    },
  });

  drop(ref);

  // Get icon based on status for 8-stage workflow
  const getStatusIcon = () => {
    switch (status) {
      case "new":
        return <ListTodo className="w-3 h-3" />;
      case "backend_dev":
        return <Code className="w-3 h-3" />;
      case "frontend_dev":
        return <Activity className="w-3 h-3" />;
      case "backend_tests":
        return <TestTube2 className="w-3 h-3" />;
      case "frontend_tests":
        return <FlaskConical className="w-3 h-3" />;
      case "code_review":
        return <Eye className="w-3 h-3" />;
      case "ai_analysis":
        return <Sparkles className="w-3 h-3" />;
      case "done":
        return <CheckCircle2 className="w-3 h-3" />;
      case "summary":
        return <ClipboardList className="w-3 h-3" />;
      default:
        return <ListTodo className="w-3 h-3" />;
    }
  };

  // Columns that support the Play button (AI agents)
  const showPlayButton = onPlayClick && (status === "ai_analysis" || status === "done" || status === "summary");

  return (
    <div ref={ref} className="flex flex-col h-full">
      {/* Column Header - pill badge with optional Play button */}
      <div className="text-center py-3 relative">
        <div className="flex items-center justify-center gap-2">
          <div
            className={cn(
              "inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-xs font-medium border backdrop-blur-md",
              getColumnColor(status),
            )}
          >
            {getStatusIcon()}
            <span className="font-medium truncate max-w-[60px]">{title}</span>
            <span className="font-bold">{tasks.length}</span>
          </div>
          {showPlayButton && (
            <button
              onClick={() => onPlayClick(status)}
              disabled={isPlayLoading}
              className={cn(
                "w-7 h-7 rounded-full flex items-center justify-center border transition-all duration-300",
                "backdrop-blur-md shadow-sm hover:shadow-md",
                isPlayLoading
                  ? "bg-gray-500/20 border-gray-500/30 cursor-wait"
                  : status === "ai_analysis"
                    ? "bg-purple-500/20 border-purple-400/50 hover:bg-purple-500/40 hover:border-purple-400 hover:shadow-[0_0_12px_rgba(168,85,247,0.5)] text-purple-400"
                    : status === "summary"
                      ? "bg-teal-500/20 border-teal-400/50 hover:bg-teal-500/40 hover:border-teal-400 hover:shadow-[0_0_12px_rgba(20,184,166,0.5)] text-teal-400"
                      : "bg-green-500/20 border-green-400/50 hover:bg-green-500/40 hover:border-green-400 hover:shadow-[0_0_12px_rgba(34,197,94,0.5)] text-green-400",
              )}
              title={status === "ai_analysis" ? "Run AI Summary Agent" : status === "summary" ? "Generate Sprint Review Plan" : "Run AI Code Review Agent"}
            >
              {isPlayLoading ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Play className="w-3.5 h-3.5 ml-0.5" />
              )}
            </button>
          )}
        </div>
        {/* Colored underline */}
        <div
          className={cn(
            "absolute bottom-0 left-[15%] right-[15%] w-[70%] mx-auto h-[1px]",
            getColumnGlow(status),
            "shadow-md",
          )}
        />
      </div>

      {/* Tasks Container */}
      <div className="px-2 flex-1 overflow-y-auto space-y-2 py-3 scrollbar-thin scrollbar-thumb-gray-300 dark:scrollbar-thumb-gray-700">
        {tasks.map((task, index) => (
          <TaskCard
            key={task.id}
            task={task}
            index={index}
            projectId={projectId}
            onTaskReorder={onTaskReorder}
            onEdit={onTaskEdit}
            onDelete={onTaskDelete}
            hoveredTaskId={hoveredTaskId}
            onTaskHover={onTaskHover}
          />
        ))}
      </div>
    </div>
  );
};
