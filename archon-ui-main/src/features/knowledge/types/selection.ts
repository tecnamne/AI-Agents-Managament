export interface SelectionChangeOptions {
  shiftKey?: boolean;
}

export type KnowledgeSelectionChangeHandler = (
  sourceId: string,
  selected: boolean,
  options?: SelectionChangeOptions,
) => void;
