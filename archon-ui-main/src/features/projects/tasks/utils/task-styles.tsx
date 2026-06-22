import { Bot, User } from "lucide-react";
import type { Assignee, DatabaseTaskStatus } from "../types";

// Drag and drop constants
export const ItemTypes = {
  TASK: "task",
};

// Get icon for assignee
export const getAssigneeIcon = (assigneeName: Assignee) => {
  switch (assigneeName) {
    case "User":
      return <User className="w-4 h-4 text-blue-400" />;
    case "Coding Agent":
      return <Bot className="w-4 h-4 text-purple-400" />;
    case "Archon":
      return <img src="/logo-neon.png" alt="Archon" className="w-4 h-4" />;
    default:
      return <User className="w-4 h-4 text-blue-400" />;
  }
};

// Get glow effect for assignee
export const getAssigneeGlow = (assigneeName: Assignee) => {
  switch (assigneeName) {
    case "User":
      return "shadow-[0_0_10px_rgba(59,130,246,0.4)]";
    case "Coding Agent":
      return "shadow-[0_0_10px_rgba(168,85,247,0.4)]";
    case "Archon":
      return "shadow-[0_0_10px_rgba(34,211,238,0.4)]";
    default:
      return "shadow-[0_0_10px_rgba(59,130,246,0.4)]";
  }
};

// Get color based on task priority/order
export const getOrderColor = (order: number) => {
  if (order <= 3) return "bg-rose-500 dark:bg-rose-400";
  if (order <= 6) return "bg-orange-500 dark:bg-orange-400";
  if (order <= 10) return "bg-blue-500 dark:bg-blue-400";
  return "bg-green-500 dark:bg-green-400";
};

// Get glow effect based on task priority/order
export const getOrderGlow = (order: number) => {
  if (order <= 3) return "shadow-[0_0_10px_rgba(244,63,94,0.7)]";
  if (order <= 6) return "shadow-[0_0_10px_rgba(249,115,22,0.7)]";
  if (order <= 10) return "shadow-[0_0_10px_rgba(59,130,246,0.7)]";
  return "shadow-[0_0_10px_rgba(34,197,94,0.7)]";
};

// Get column header color based on status - Extended workflow (for badge with background)
export const getColumnColor = (status: DatabaseTaskStatus) => {
  switch (status) {
    case "new":
      return "bg-gray-500/10 text-gray-600 dark:text-gray-400 border-gray-500/30";
    case "backend_dev":
      return "bg-orange-500/10 text-orange-600 dark:text-orange-400 border-orange-500/30";
    case "frontend_dev":
      return "bg-blue-500/10 text-blue-600 dark:text-blue-400 border-blue-500/30";
    case "backend_tests":
      return "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30";
    case "frontend_tests":
      return "bg-cyan-500/10 text-cyan-600 dark:text-cyan-400 border-cyan-500/30";
    case "code_review":
      return "bg-purple-500/10 text-purple-600 dark:text-purple-400 border-purple-500/30";
    case "ai_analysis":
      return "bg-pink-500/10 text-pink-600 dark:text-pink-400 border-pink-500/30";
    case "done":
      return "bg-green-500/10 text-green-600 dark:text-green-400 border-green-500/30";
    case "summary":
      return "bg-teal-500/10 text-teal-600 dark:text-teal-400 border-teal-500/30";
    default:
      return "bg-gray-500/10 text-gray-600 dark:text-gray-400 border-gray-500/30";
  }
};

// Get column header glow based on status - Extended workflow
export const getColumnGlow = (status: DatabaseTaskStatus) => {
  switch (status) {
    case "new":
      return "bg-gray-500/30 dark:bg-gray-400/40";
    case "backend_dev":
      return "bg-orange-500/30 dark:bg-orange-400/40 shadow-[0_0_10px_2px_rgba(249,115,22,0.2)] dark:shadow-[0_0_10px_2px_rgba(251,146,60,0.3)]";
    case "frontend_dev":
      return "bg-blue-500/30 dark:bg-blue-400/40 shadow-[0_0_10px_2px_rgba(59,130,246,0.2)] dark:shadow-[0_0_10px_2px_rgba(96,165,250,0.3)]";
    case "backend_tests":
      return "bg-amber-500/30 dark:bg-amber-400/40 shadow-[0_0_10px_2px_rgba(245,158,11,0.2)] dark:shadow-[0_0_10px_2px_rgba(251,191,36,0.3)]";
    case "frontend_tests":
      return "bg-cyan-500/30 dark:bg-cyan-400/40 shadow-[0_0_10px_2px_rgba(6,182,212,0.2)] dark:shadow-[0_0_10px_2px_rgba(34,211,238,0.3)]";
    case "code_review":
      return "bg-purple-500/30 dark:bg-purple-400/40 shadow-[0_0_10px_2px_rgba(168,85,247,0.2)] dark:shadow-[0_0_10px_2px_rgba(192,132,252,0.3)]";
    case "ai_analysis":
      return "bg-pink-500/30 dark:bg-pink-400/40 shadow-[0_0_10px_2px_rgba(236,72,153,0.2)] dark:shadow-[0_0_10px_2px_rgba(244,114,182,0.3)]";
    case "done":
      return "bg-green-500/30 dark:bg-green-400/40 shadow-[0_0_10px_2px_rgba(34,197,94,0.2)] dark:shadow-[0_0_10px_2px_rgba(74,222,128,0.3)]";
    case "summary":
      return "bg-teal-500/30 dark:bg-teal-400/40 shadow-[0_0_10px_2px_rgba(20,184,166,0.2)] dark:shadow-[0_0_10px_2px_rgba(45,212,191,0.3)]";
  }
};
