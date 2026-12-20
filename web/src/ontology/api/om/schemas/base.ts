export interface Success<T = unknown> {
  code?: string;
  data: T;
  msg?: string;
}

export interface SuccessExtra<T = unknown> extends Success<T> {
  page: number;
  page_size: number;
  total: number;
}

export interface OpenMetadataCsvExportResponse {
  data?: string;
  error?: string | null;
  jobId?: string;
  message?: string;
  progress?: number;
  status?: "COMPLETED" | "FAILED" | "IN_PROGRESS" | string;
  total?: number;
}

export interface BulkOperationResult {
  abortReason?: string;
  dryRun?: boolean;
  failedRequest?: BulkOperationResponse[];
  numberOfRowsFailed?: number;
  numberOfRowsPassed?: number;
  numberOfRowsProcessed?: number;
  status?: "aborted" | "failure" | "partialSuccess" | "running" | "success" | string;
  successRequest?: BulkOperationResponse[];
}

export interface BulkOperationResponse {
  message?: string;
  request?: unknown;
  status?: number;
}
