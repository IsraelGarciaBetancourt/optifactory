export type PreviewTable = {
  sheet_name: string;
  source_table_name: string;
  physical_target_table: string;
  row_count: number;
  range: string;
  columns: { name: string; logical_type: string }[];
  sample_rows: Record<string, string | number | null>[];
};

export type DatasetPreview = {
  import_id: string;
  original_filename: string;
  file_size_bytes: number;
  sheets: string[];
  table_count: number;
  total_rows: number;
  formula_cell_count: number;
  tables: PreviewTable[];
  issues: { severity: string; message: string }[];
  can_confirm: boolean;
  is_duplicate: boolean;
  duplicates: { import_id: string; dataset_id: string; status: string; is_active: boolean; created_at: string }[];
};

export type ImportStatus = {
  status: string;
  phase: string;
  progress_rows: number;
  error_message: string | null;
};

export type QualityIssue = {
  id: string;
  severity: "info" | "warning" | "fatal";
  rule_code: string;
  source_row: number | null;
  source_column: string | null;
  source_table_name: string | null;
  sheet_name: string | null;
  raw_value: string | null;
  message: string;
};

export type QualitySummaryBreakdown = {
  sheet_name: string | null;
  source_table_name: string | null;
  source_column: string | null;
  raw_value: string | null;
  message: string;
  count: number;
  first_source_row: number | null;
  last_source_row: number | null;
};

export type QualitySummary = {
  severity: "info" | "warning" | "fatal";
  rule_code: string;
  message: string;
  count: number;
  breakdown: QualitySummaryBreakdown[];
};

export type QualityReport = {
  total: number;
  fatal_count: number;
  warning_count: number;
  info_count: number;
  summary: QualitySummary[];
  items: QualityIssue[];
};

export type EtlDataset = {
  id: string;
  source_import_id: string;
  original_filename: string;
  version: string;
  is_active: boolean;
  source_rows: number;
  normalized_rows: number;
  table_count: number;
  created_at: string;
};

export type EtlImport = {
  id: string;
  original_filename: string;
  status: string;
  phase: string;
  progress_rows: number;
  file_size_bytes: number;
  fatal_count: number;
  warning_count: number;
  info_count: number;
  dataset_id: string | null;
  dataset_is_active: boolean;
  created_at: string;
  finished_at: string | null;
};

export type EtlOverview = {
  active_dataset: EtlDataset | null;
  datasets: EtlDataset[];
  recent_imports: EtlImport[];
};
