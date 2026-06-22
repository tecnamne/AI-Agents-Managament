/**
 * Knowledge Tag Filter
 * Provides multi-select filtering with manual tag entry
 */

import * as Popover from "@radix-ui/react-popover";
import { Filter, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { Button, Checkbox, Input } from "../../ui/primitives";
import { cn, glassmorphism } from "../../ui/primitives/styles";

interface KnowledgeTagFilterProps {
  selectedTags: string[];
  availableTags: string[];
  onChange: (tags: string[]) => void;
}

export const KnowledgeTagFilter: React.FC<KnowledgeTagFilterProps> = ({
  selectedTags,
  availableTags,
  onChange,
}) => {
  const [open, setOpen] = useState(false);
  const [inputValue, setInputValue] = useState("");

  const normalizedTags = useMemo(() => {
    const tagSet = new Set<string>();
    for (const tag of availableTags ?? []) {
      if (tag) {
        tagSet.add(tag);
      }
    }
    for (const tag of selectedTags ?? []) {
      if (tag) {
        tagSet.add(tag);
      }
    }
    return Array.from(tagSet).sort((a, b) => a.localeCompare(b));
  }, [availableTags, selectedTags]);

  const hasSelection = selectedTags.length > 0;
  const selectionLabel = hasSelection ? selectedTags.join(" + ") : "All tags";

  const toggleTag = (tag: string, checked: boolean) => {
    if (checked) {
      if (!selectedTags.includes(tag)) {
        onChange([...selectedTags, tag]);
      }
    } else {
      onChange(selectedTags.filter((t) => t !== tag));
    }
  };

  const handleCustomTag = () => {
    const trimmed = inputValue.trim();
    if (!trimmed) {
      return;
    }
    if (!selectedTags.includes(trimmed)) {
      onChange([...selectedTags, trimmed]);
    }
    setInputValue("");
  };

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          variant="outline"
          size="sm"
          className={cn(
            "flex items-center gap-2 px-3 py-2 text-sm",
            hasSelection && "border-cyan-400/60 text-cyan-300",
          )}
        >
          <Filter className="h-4 w-4" />
          <span className="truncate max-w-[160px]">{selectionLabel}</span>
        </Button>
      </Popover.Trigger>
      <Popover.Content
        align="start"
        sideOffset={8}
        className={cn(
          "w-72 rounded-lg p-4 shadow-xl border border-white/10 z-[200]",
          glassmorphism.background.strong,
          glassmorphism.shadow.lg,
        )}
      >
        <div className="flex items-center justify-between mb-3">
          <p className="text-sm font-semibold text-white/90">Filter by tags</p>
          {hasSelection && (
            <button
              type="button"
              className="text-xs text-cyan-300 hover:text-cyan-200 transition"
              onClick={() => onChange([])}
            >
              Clear
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 mb-3">
          <Input
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Add tag..."
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                handleCustomTag();
              }
            }}
            className="flex-1"
          />
          <Button
            size="icon"
            variant="ghost"
            aria-label="Add tag"
            onClick={() => handleCustomTag()}
            disabled={!inputValue.trim()}
          >
            <Plus className="h-4 w-4" />
          </Button>
        </div>

        <div className="max-h-56 overflow-y-auto pr-1 space-y-2">
          {normalizedTags.length === 0 && (
            <p className="text-sm text-gray-400">No tags yet. Add one above to start filtering.</p>
          )}
          {normalizedTags.map((tag) => (
            <label key={tag} className="flex items-center gap-2 text-sm text-white/80">
              <Checkbox
                checked={selectedTags.includes(tag)}
                onCheckedChange={(checked) => toggleTag(tag, checked === true)}
                color="cyan"
              />
              <span className="truncate">{tag}</span>
            </label>
          ))}
        </div>

        {hasSelection && (
          <p className="mt-3 text-xs text-gray-400">
            Active combination: <span className="text-white/90">{selectionLabel}</span>
          </p>
        )}
      </Popover.Content>
    </Popover.Root>
  );
};
