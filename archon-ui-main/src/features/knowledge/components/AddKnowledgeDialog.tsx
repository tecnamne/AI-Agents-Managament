/**
 * Add Knowledge Dialog Component
 * Modal for crawling URLs or uploading documents
 */

import { Globe, Loader2, Upload } from "lucide-react";
import { useCallback, useId, useMemo, useRef, useState, type ChangeEvent } from "react";
import { useToast } from "@/features/shared/hooks/useToast";
import { Button, Input, Label } from "../../ui/primitives";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../../ui/primitives/dialog";
import { cn, glassCard } from "../../ui/primitives/styles";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../ui/primitives/tabs";
import { useCrawlUrl, useUploadDocument } from "../hooks";
import type { CrawlRequest, UploadMetadata } from "../types";
import { KnowledgeTypeSelector } from "./KnowledgeTypeSelector";
import { LevelSelector } from "./LevelSelector";
import { TagInput } from "./TagInput";

const FILE_PREVIEW_LIMIT = 8;

interface AddKnowledgeDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSuccess: () => void;
  onCrawlStarted?: (progressId: string) => void;
}

export const AddKnowledgeDialog: React.FC<AddKnowledgeDialogProps> = ({
  open,
  onOpenChange,
  onSuccess,
  onCrawlStarted,
}) => {
  const [activeTab, setActiveTab] = useState<"crawl" | "upload">("crawl");
  const { showToast } = useToast();
  const crawlMutation = useCrawlUrl();
  const uploadMutation = useUploadDocument();

  // Generate unique IDs for form elements
  const urlId = useId();
  const fileId = useId();

  // Crawl form state
  const [crawlUrl, setCrawlUrl] = useState("");
  const [crawlType, setCrawlType] = useState<"technical" | "business">("technical");
  const [maxDepth, setMaxDepth] = useState("2");
  const [tags, setTags] = useState<string[]>([]);

  // Upload form state
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadType, setUploadType] = useState<"technical" | "business">("technical");
  const [uploadTags, setUploadTags] = useState<string[]>([]);
  const [isBatchUploading, setIsBatchUploading] = useState(false);

  const getRelativePath = useCallback((file: File) => {
    const path = (file as File & { webkitRelativePath?: string }).webkitRelativePath;
    if (path && path.trim().length > 0) {
      return path;
    }
    return file.name;
  }, []);

  const getFileKey = useCallback(
    (file: File) => `${getRelativePath(file)}::${file.size}`,
    [getRelativePath],
  );

  const formatFileSize = useCallback((bytes: number) => {
    if (bytes >= 1024 * 1024) {
      return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    }
    if (bytes >= 1024) {
      return `${(bytes / 1024).toFixed(1)} KB`;
    }
    return `${bytes} B`;
  }, []);

  const compactPathLabel = useCallback((path: string) => {
    if (path.length <= 38) {
      return path;
    }
    const start = path.slice(0, 18);
    const end = path.slice(-16);
    return `${start}…${end}`;
  }, []);

  const totalSelectedSize = useMemo(() => selectedFiles.reduce((sum, file) => sum + file.size, 0), [selectedFiles]);
  const displayedFiles = useMemo(() => selectedFiles.slice(0, FILE_PREVIEW_LIMIT), [selectedFiles]);
  const remainingFiles = selectedFiles.length - displayedFiles.length;

  const handleFilesAdded = useCallback(
    (fileList: FileList | null) => {
      if (!fileList?.length) {
        return;
      }

      const incoming = Array.from(fileList).filter((file) => file.size > 0);
      if (!incoming.length) {
        return;
      }

      setSelectedFiles((prev) => {
        const existingKeys = new Set(prev.map((file) => getFileKey(file)));
        const next = [...prev];
        for (const file of incoming) {
          const key = getFileKey(file);
          if (!existingKeys.has(key)) {
            next.push(file);
            existingKeys.add(key);
          }
        }
        return next;
      });
    },
    [getFileKey],
  );

  const handleInputChange = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      handleFilesAdded(event.target.files);
      // Allow re-selecting the same file set by clearing the value
      event.target.value = "";
    },
    [handleFilesAdded],
  );

  const handleClearSelection = useCallback(() => {
    setSelectedFiles([]);
  }, []);

  const triggerFolderPicker = useCallback(() => {
    folderInputRef.current?.click();
  }, []);

  const resetForm = () => {
    setCrawlUrl("");
    setCrawlType("technical");
    setMaxDepth("2");
    setTags([]);
    setSelectedFiles([]);
    setUploadType("technical");
    setUploadTags([]);
  };

  const handleCrawl = async () => {
    if (!crawlUrl) {
      showToast("Please enter a URL to crawl", "error");
      return;
    }

    try {
      const request: CrawlRequest = {
        url: crawlUrl,
        knowledge_type: crawlType,
        max_depth: parseInt(maxDepth, 10),
        tags: tags.length > 0 ? tags : undefined,
      };

      const response = await crawlMutation.mutateAsync(request);

      // Notify parent about the new crawl operation
      if (response?.progressId && onCrawlStarted) {
        onCrawlStarted(response.progressId);
      }

      showToast("Crawl started successfully", "success");
      resetForm();
      onSuccess();
      onOpenChange(false);
    } catch (error) {
      // Display the actual error message from backend
      const message = error instanceof Error ? error.message : "Failed to start crawl";
      showToast(message, "error");
    }
  };

  const handleUpload = async () => {
    if (!selectedFiles.length) {
      showToast("Please select at least one document", "error");
      return;
    }

    const filesToUpload = [...selectedFiles];
    const generateBatchId = () => {
      if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
        return crypto.randomUUID();
      }
      return `batch-${Date.now()}-${Math.round(Math.random() * 1000)}`;
    };

    const batchId = filesToUpload.length > 1 ? generateBatchId() : undefined;
    const failureKeys = new Set<string>();
    const failedUploads: Array<{ file: File; message: string }> = [];
    let successCount = 0;

    setIsBatchUploading(true);

    try {
      for (const file of filesToUpload) {
        const relativePath = getRelativePath(file);
        const metadata: UploadMetadata = {
          knowledge_type: uploadType,
          tags: uploadTags.length > 0 ? uploadTags : undefined,
          relative_path: relativePath,
          batch_id: batchId,
        };

        try {
          const response = await uploadMutation.mutateAsync({ file, metadata });

          if (response?.progressId && onCrawlStarted) {
            onCrawlStarted(response.progressId);
          }
          successCount += 1;
        } catch (error) {
          failureKeys.add(getFileKey(file));
          const message = error instanceof Error ? error.message : "Failed to upload document";
          failedUploads.push({ file, message });
        }
      }

      if (successCount > 0) {
        const label = successCount === 1 ? "document" : "documents";
        showToast(`Upload started for ${successCount} ${label}. Processing in background...`, "info");
      }

      if (failedUploads.length > 0) {
        const failureLabel = failedUploads.length === 1 ? "upload" : "uploads";
        const firstFailure = failedUploads[0];
        const relativePath = getRelativePath(firstFailure.file);
        showToast(
          `${failedUploads.length} ${failureLabel} failed. First issue (${relativePath}): ${firstFailure.message}`,
          "error",
        );
      }

      if (failureKeys.size > 0) {
        setSelectedFiles((prev) => prev.filter((file) => failureKeys.has(getFileKey(file))));
      } else {
        resetForm();
        onOpenChange(false);
      }
    } catch (error) {
      // Display the actual error message from backend
      const message = error instanceof Error ? error.message : "Failed to upload document";
      showToast(message, "error");
    } finally {
      setIsBatchUploading(false);
    }
  };

  const isUploading = uploadMutation.isPending || isBatchUploading;
  const isProcessing = crawlMutation.isPending || isUploading;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[600px]">
        <DialogHeader>
          <DialogTitle>Add Knowledge</DialogTitle>
          <DialogDescription>Crawl websites or upload documents to expand your knowledge base.</DialogDescription>
        </DialogHeader>

        <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as "crawl" | "upload")}>
          <div className="flex justify-center">
            <TabsList>
              <TabsTrigger value="crawl" color="blue">
                <Globe className="w-4 h-4 mr-2" />
                Crawl Website
              </TabsTrigger>
              <TabsTrigger value="upload" color="purple">
                <Upload className="w-4 h-4 mr-2" />
                Upload Documents
              </TabsTrigger>
            </TabsList>
          </div>

          {/* Crawl Tab */}
          <TabsContent value="crawl" className="space-y-6 mt-6">
            {/* Enhanced URL Input Section */}
            <div className="space-y-3">
              <Label htmlFor={urlId} className="text-sm font-medium text-gray-900 dark:text-white/90">
                Website URL
              </Label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                  <Globe className="h-5 w-5" style={{ color: "#0891b2" }} />
                </div>
                <Input
                  id={urlId}
                  type="url"
                  placeholder="https://docs.example.com or https://github.com/..."
                  value={crawlUrl}
                  onChange={(e) => setCrawlUrl(e.target.value)}
                  disabled={isProcessing}
                  className={cn(
                    "pl-10 h-12",
                    glassCard.blur.md,
                    glassCard.transparency.medium,
                    "border-gray-300/60 dark:border-gray-600/60 focus:border-cyan-400/70",
                  )}
                />
              </div>
            </div>

            <div className="space-y-6">
              <KnowledgeTypeSelector value={crawlType} onValueChange={setCrawlType} disabled={isProcessing} />

              <LevelSelector value={maxDepth} onValueChange={setMaxDepth} disabled={isProcessing} />
            </div>

            <TagInput
              tags={tags}
              onTagsChange={setTags}
              disabled={isProcessing}
              placeholder="Add tags like 'api', 'documentation', 'guide'..."
            />

            <Button
              onClick={handleCrawl}
              disabled={isProcessing || !crawlUrl}
              className={[
                "w-full bg-gradient-to-r from-cyan-500 to-cyan-600",
                "hover:from-cyan-600 hover:to-cyan-700",
                "backdrop-blur-md border border-cyan-400/50",
                "shadow-[0_0_20px_rgba(6,182,212,0.25)] hover:shadow-[0_0_30px_rgba(6,182,212,0.35)]",
                "transition-all duration-200",
              ].join(" ")}
            >
              {crawlMutation.isPending ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Starting Crawl...
                </>
              ) : (
                <>
                  <Globe className="w-4 h-4 mr-2" />
                  Start Crawling
                </>
              )}
            </Button>
          </TabsContent>

          {/* Upload Tab */}
          <TabsContent value="upload" className="space-y-6 mt-6">
            {/* Enhanced File Input Section */}
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <Label htmlFor={fileId} className="text-sm font-medium text-gray-900 dark:text-white/90">
                  Document Files
                </Label>
                <button
                  type="button"
                  onClick={handleClearSelection}
                  disabled={!selectedFiles.length || isProcessing}
                  className={cn(
                    "text-xs font-medium",
                    !selectedFiles.length || isProcessing
                      ? "text-gray-400 dark:text-gray-600 cursor-not-allowed"
                      : "text-purple-600 hover:text-purple-500 dark:text-purple-300",
                  )}
                >
                  Clear selection
                </button>
              </div>

              {/* Custom File Upload Area */}
              <div className="relative">
                <input
                  ref={fileInputRef}
                  id={fileId}
                  type="file"
                  accept=".txt,.md,.pdf,.doc,.docx,.html,.htm"
                  multiple
                  onChange={handleInputChange}
                  disabled={isProcessing}
                  className="absolute inset-0 w-full h-full opacity-0 cursor-pointer disabled:cursor-not-allowed z-10"
                />
                <div
                  className={cn(
                    "relative h-20 rounded-xl border-2 border-dashed transition-all duration-200",
                    "flex flex-col items-center justify-center gap-2 text-center p-4",
                    glassCard.blur.md,
                    selectedFiles.length ? glassCard.tints.purple.light : glassCard.transparency.medium,
                    selectedFiles.length ? "border-purple-400/70" : "border-gray-300/60 dark:border-gray-600/60",
                    !selectedFiles.length && "hover:border-purple-400/50",
                    isProcessing && "opacity-50 cursor-not-allowed",
                  )}
                >
                  <Upload
                    className={cn(
                      "w-6 h-6",
                      selectedFiles.length ? "text-purple-500" : "text-gray-400 dark:text-gray-500",
                    )}
                  />
                  <div className="text-sm">
                    {selectedFiles.length ? (
                      <div className="space-y-1 text-left">
                        <p className="font-medium text-purple-700 dark:text-purple-400">
                          {selectedFiles.length} file{selectedFiles.length === 1 ? "" : "s"} ready
                        </p>
                        <div className="text-xs text-purple-600 dark:text-purple-400">
                          <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto border border-purple-200/30 dark:border-purple-800/40 rounded-md p-2 bg-white/40 dark:bg-purple-950/20">
                            {displayedFiles.map((file) => (
                              <span
                                key={getFileKey(file)}
                                className="px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-700 dark:text-purple-200 border border-purple-400/30 text-[11px] truncate"
                                title={getRelativePath(file)}
                              >
                                {compactPathLabel(getRelativePath(file))}
                              </span>
                            ))}
                            {remainingFiles > 0 && (
                              <span className="px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-700 dark:text-purple-200 border border-dashed border-purple-400/40 text-[11px]">
                                +{remainingFiles} more
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-[11px]">
                            Total size: {formatFileSize(totalSelectedSize)}
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="space-y-1">
                        <p className="font-medium text-gray-700 dark:text-gray-300">Click to browse or drag & drop</p>
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          Select multiple PDFs, DOCX, TXT, or Markdown files. Use “Select Folder” below for bulk import.
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500 dark:text-gray-400">
                <span>Maintains folder paths when supported by your browser.</span>
                <button
                  type="button"
                  onClick={triggerFolderPicker}
                  disabled={isProcessing}
                  className={cn(
                    "font-medium",
                    isProcessing ? "text-gray-400 dark:text-gray-600" : "text-purple-600 hover:text-purple-500",
                  )}
                >
                  Select Folder
                </button>
              </div>

              <input
                ref={folderInputRef}
                type="file"
                className="hidden"
                multiple
                accept=".txt,.md,.pdf,.doc,.docx,.html,.htm"
                onChange={handleInputChange}
                aria-hidden="true"
                disabled={isProcessing}
                // @ts-expect-error: Non-standard attribute required for Chromium folder selection
                webkitdirectory="true"
                // @ts-expect-error: Firefox directory selection attribute
                directory="true"
              />
            </div>

            <KnowledgeTypeSelector value={uploadType} onValueChange={setUploadType} disabled={isProcessing} />

            <TagInput
              tags={uploadTags}
              onTagsChange={setUploadTags}
              disabled={isProcessing}
              placeholder="Add tags like 'manual', 'reference', 'guide'..."
            />

            <Button
              onClick={handleUpload}
              disabled={isProcessing || !selectedFiles.length}
              className={[
                "w-full bg-gradient-to-r from-purple-500 to-purple-600",
                "hover:from-purple-600 hover:to-purple-700",
                "backdrop-blur-md border border-purple-400/50",
                "shadow-[0_0_20px_rgba(147,51,234,0.25)] hover:shadow-[0_0_30px_rgba(147,51,234,0.35)]",
                "transition-all duration-200",
              ].join(" ")}
            >
              {isUploading ? (
                <>
                  <Loader2 className="w-4 h-4 mr-2 animate-spin" />
                  Uploading...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4 mr-2" />
                  Upload Documents
                </>
              )}
            </Button>
          </TabsContent>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
};
