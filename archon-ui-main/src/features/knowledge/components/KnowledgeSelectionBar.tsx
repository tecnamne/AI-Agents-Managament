import { Trash2, X } from "lucide-react";
import { Button } from "../../ui/primitives";

interface KnowledgeSelectionBarProps {
  count: number;
  isDeleting: boolean;
  onClear: () => void;
  onDelete: () => void;
}

export const KnowledgeSelectionBar: React.FC<KnowledgeSelectionBarProps> = ({
  count,
  isDeleting,
  onClear,
  onDelete,
}) => {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between px-6 py-3 bg-cyan-500/5 border-b border-cyan-500/20 text-white">
      <div>
        <p className="font-semibold">
          Selected {count} item{count === 1 ? "" : "s"}
        </p>
        <p className="text-sm text-gray-400">Shift+Click to select ranges. Use cards or table rows to refine.</p>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="ghost" size="sm" onClick={onClear} className="text-gray-300 hover:text-white">
          <X className="w-4 h-4 mr-1" />
          Clear Selection
        </Button>
        <Button
          variant="destructive"
          size="sm"
          onClick={onDelete}
          disabled={isDeleting}
          loading={isDeleting}
          className="min-w-[160px]"
        >
          <Trash2 className="w-4 h-4 mr-2" />
          Delete Selected
        </Button>
      </div>
    </div>
  );
};
