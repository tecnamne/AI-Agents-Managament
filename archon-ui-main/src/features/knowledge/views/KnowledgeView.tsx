/**
 * Main Knowledge Base View Component
 * Orchestrates the knowledge base UI using vertical slice architecture
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useToast } from "@/features/shared/hooks/useToast";
import { CrawlingProgress } from "../../progress/components/CrawlingProgress";
import type { ActiveOperation } from "../../progress/types";
import { Button } from "../../ui/primitives";
import { AddKnowledgeDialog } from "../components/AddKnowledgeDialog";
import { KnowledgeHeader } from "../components/KnowledgeHeader";
import { KnowledgeList } from "../components/KnowledgeList";
import { KnowledgeSelectionBar } from "../components/KnowledgeSelectionBar";
import { useBulkDeleteKnowledgeItems, useKnowledgeSummaries } from "../hooks/useKnowledgeQueries";
import { KnowledgeInspector } from "../inspector/components/KnowledgeInspector";
import type { KnowledgeItem, KnowledgeItemsFilter, KnowledgeSelectionChangeHandler } from "../types";

const PAGE_SIZE = 5;

export const KnowledgeView = () => {
  // View state
  const [viewMode, setViewMode] = useState<"grid" | "table">("grid");
  const [searchQuery, setSearchQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | "technical" | "business">("all");
  const [tagFilter, setTagFilter] = useState<string[]>([]);

  // Dialog state
  const [isAddDialogOpen, setIsAddDialogOpen] = useState(false);
  const [inspectorItem, setInspectorItem] = useState<KnowledgeItem | null>(null);
  const [inspectorInitialTab, setInspectorInitialTab] = useState<"documents" | "code">("documents");
  const [selectedSourceIds, setSelectedSourceIds] = useState<Set<string>>(new Set());
  const selectionAnchorIndexRef = useRef<number | null>(null);

  // Build filter object for API - memoize to prevent recreating on every render
  const filter = useMemo<KnowledgeItemsFilter>(() => {
    const f: KnowledgeItemsFilter = {};

    if (searchQuery) {
      f.search = searchQuery;
    }

    if (typeFilter !== "all") {
      f.knowledge_type = typeFilter;
    }

    if (tagFilter.length > 0) {
      f.tags = tagFilter;
    }

    return f;
  }, [searchQuery, typeFilter, tagFilter]);

  // Fetch knowledge summaries (no automatic polling!)
  const {
    items,
    totalItems,
    isLoading,
    isFetching,
    error,
    refetch,
    setActiveCrawlIds,
    activeOperations,
    hasNextPage,
    fetchNextPage,
    isFetchingNextPage,
  } = useKnowledgeSummaries(filter, { pageSize: PAGE_SIZE });
  const bulkDeleteMutation = useBulkDeleteKnowledgeItems();

  const knowledgeItems = useMemo(() => items ?? [], [items]);
  const availableTags = useMemo(() => {
    const tagSet = new Set<string>();
    for (const item of knowledgeItems) {
      const tags = item.metadata?.tags || [];
      for (const tag of tags) {
        if (tag) {
          tagSet.add(tag);
        }
      }
    }
    return Array.from(tagSet).sort((a, b) => a.localeCompare(b));
  }, [knowledgeItems]);
  const hasActiveOperations = activeOperations.length > 0;
  const selectionCount = selectedSourceIds.size;
  const selectionMode = selectionCount > 0;
  const initialLoading = (isLoading || isFetching) && knowledgeItems.length === 0;
  const headerLoading = isLoading || isFetching;

  // Toast notifications
  const { showToast } = useToast();
  const previousOperations = useRef<ActiveOperation[]>([]);

  // Track crawl completions and errors for toast notifications
  useEffect(() => {
    // Find operations that just completed or failed
    const finishedOps = previousOperations.current.filter((prevOp) => {
      const currentOp = activeOperations.find((op) => op.operation_id === prevOp.operation_id);
      // Operation disappeared from active list - check its final status
      return (
        !currentOp &&
        ["crawling", "processing", "storing", "document_storage", "completed", "error", "failed"].includes(
          prevOp.status,
        )
      );
    });

    // Show toast for each finished operation
    finishedOps.forEach((op) => {
      // Check if it was an error or success
      if (op.status === "error" || op.status === "failed") {
        // Show error message with details
        const errorMessage = op.message || "Operation failed";
        showToast(`❌ ${errorMessage}`, "error", 7000);
      } else if (op.status === "completed") {
        // Show success message
        const message = op.message || "Operation completed";
        showToast(`✅ ${message}`, "success", 5000);
      }

      // Remove from active crawl IDs
      setActiveCrawlIds((prev) => prev.filter((id) => id !== op.operation_id));

      // Refetch summaries after any completion
      refetch();
    });

    // Update previous operations
    previousOperations.current = [...activeOperations];
  }, [activeOperations, showToast, refetch, setActiveCrawlIds]);

  // Remove selections that are no longer visible after filtering/refetch
  useEffect(() => {
    setSelectedSourceIds((prev) => {
      if (prev.size === 0) return prev;
      const visibleIds = new Set(knowledgeItems.map((item) => item.source_id));
      let changed = false;
      const next = new Set<string>();
      for (const id of prev) {
        if (visibleIds.has(id)) {
          next.add(id);
        } else {
          changed = true;
        }
      }
      return changed ? next : prev;
    });
  }, [knowledgeItems]);

  useEffect(() => {
    if (selectedSourceIds.size === 0) {
      selectionAnchorIndexRef.current = null;
    }
  }, [selectedSourceIds]);

  const handleSelectionChange = useCallback<KnowledgeSelectionChangeHandler>(
    (sourceId: string, selected: boolean, options) => {
      const itemIndex = knowledgeItems.findIndex((item) => item.source_id === sourceId);
      if (itemIndex === -1) return;

      setSelectedSourceIds((prev) => {
        const next = new Set(prev);
        let changed = false;

        const applySelection = (ids: string[]) => {
          for (const id of ids) {
            if (selected) {
              if (!next.has(id)) {
                next.add(id);
                changed = true;
              }
            } else if (next.has(id)) {
              next.delete(id);
              changed = true;
            }
          }
        };

        if (options?.shiftKey && selectionAnchorIndexRef.current !== null) {
          const start = Math.min(selectionAnchorIndexRef.current, itemIndex);
          const end = Math.max(selectionAnchorIndexRef.current, itemIndex);
          const rangeIds = knowledgeItems.slice(start, end + 1).map((item) => item.source_id);
          applySelection(rangeIds);
        } else {
          applySelection([sourceId]);
        }

        return changed ? next : prev;
      });

      selectionAnchorIndexRef.current = itemIndex;
    },
    [knowledgeItems],
  );

  const clearSelection = useCallback(() => {
    setSelectedSourceIds(new Set());
    selectionAnchorIndexRef.current = null;
  }, []);

  const handleBulkDelete = useCallback(async () => {
    if (selectionCount === 0) return;

    if (!confirm(`Delete ${selectionCount} selected knowledge item${selectionCount === 1 ? "" : "s"}? This cannot be undone.`)) {
      return;
    }

    const ids = Array.from(selectedSourceIds);
    await bulkDeleteMutation.mutateAsync(ids);
    clearSelection();
  }, [selectionCount, selectedSourceIds, bulkDeleteMutation, clearSelection]);

  const handleAddKnowledge = () => {
    setIsAddDialogOpen(true);
  };

  const handleLoadMore = useCallback(() => {
    if (!hasNextPage || isFetchingNextPage) {
      return;
    }
    fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);

  const handleViewDocument = (sourceId: string) => {
    // Find the item and open inspector to documents tab
    const item = knowledgeItems.find((k) => k.source_id === sourceId);
    if (item) {
      setInspectorInitialTab("documents");
      setInspectorItem(item);
    }
  };

  const handleViewCodeExamples = (sourceId: string) => {
    // Open the inspector to code examples tab
    const item = knowledgeItems.find((k) => k.source_id === sourceId);
    if (item) {
      setInspectorInitialTab("code");
      setInspectorItem(item);
    }
  };

  const handleDeleteSuccess = () => {
    // TanStack Query will automatically refetch
  };

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <KnowledgeHeader
        totalItems={totalItems}
        isLoading={headerLoading}
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        typeFilter={typeFilter}
        onTypeFilterChange={setTypeFilter}
        selectedTags={tagFilter}
        availableTags={availableTags}
        onTagsChange={setTagFilter}
        viewMode={viewMode}
        onViewModeChange={setViewMode}
        onAddKnowledge={handleAddKnowledge}
      />
      {selectionMode && (
        <KnowledgeSelectionBar
          count={selectionCount}
          isDeleting={bulkDeleteMutation.isPending}
          onClear={clearSelection}
          onDelete={() => {
            void handleBulkDelete();
          }}
        />
      )}

      {/* Main Content */}
      <div className="flex-1 overflow-auto px-6 pb-6">
        {/* Active Operations - Show at top when present */}
        {hasActiveOperations && (
          <div className="mb-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-semibold text-white/90">Active Operations ({activeOperations.length})</h3>
              <div className="flex items-center gap-2 text-sm text-gray-400">
                <div className="w-2 h-2 bg-cyan-400 dark:bg-cyan-400 rounded-full animate-pulse" />
                Live Updates
              </div>
            </div>
            <CrawlingProgress onSwitchToBrowse={() => {}} />
          </div>
        )}

        {/* Knowledge Items List */}
        <KnowledgeList
          items={knowledgeItems}
          viewMode={viewMode}
          isLoading={initialLoading}
          error={(error as Error) ?? null}
          onRetry={() => {
            void refetch();
          }}
          onViewDocument={handleViewDocument}
          onViewCodeExamples={handleViewCodeExamples}
          onDeleteSuccess={handleDeleteSuccess}
          activeOperations={activeOperations}
          onRefreshStarted={(progressId) => {
            // Add the progress ID to track it
            setActiveCrawlIds((prev) => [...prev, progressId]);
          }}
          selectedIds={selectedSourceIds}
          selectionMode={selectionMode}
          onSelectionChange={handleSelectionChange}
        />
        {hasNextPage && (
          <div className="flex justify-center mt-8">
            <Button onClick={handleLoadMore} disabled={isFetchingNextPage} variant="outline">
              {isFetchingNextPage ? "Loading..." : "Load more"}
            </Button>
          </div>
        )}
        {!hasNextPage && knowledgeItems.length > 0 && (
          <p className="text-center text-sm text-gray-400 mt-6">All {totalItems} knowledge items loaded.</p>
        )}
      </div>

      {/* Dialogs */}
      <AddKnowledgeDialog
        open={isAddDialogOpen}
        onOpenChange={setIsAddDialogOpen}
        onSuccess={() => {
          setIsAddDialogOpen(false);
          refetch();
        }}
        onCrawlStarted={(progressId) => {
          // Add the progress ID to track it
          setActiveCrawlIds((prev) => [...prev, progressId]);
        }}
      />

      {/* Knowledge Inspector Modal */}
      {inspectorItem && (
        <KnowledgeInspector
          item={inspectorItem}
          open={!!inspectorItem}
          onOpenChange={(open) => {
            if (!open) setInspectorItem(null);
          }}
          initialTab={inspectorInitialTab}
        />
      )}
    </div>
  );
};
