export type Dashboard = {
  traces: number;
  pending: number;
  approved: number;
  datasets: number;
  jobs: number;
  latest_job: Job | null;
};

export type Correction = {
  id: string;
  trace_id: string;
  input: string;
  output: string;
  feedback: string;
  model: string;
  created_at: string;
  corrected_output: string | null;
  reviewer: string | null;
  status: "pending" | "approved" | "rejected";
  tags: string[];
};

export type Dataset = {
  id: string;
  version: number;
  example_count: number;
  training_count: number;
  eval_count: number;
  status: string;
  created_at: string;
  examples?: { id: string; split: "train" | "eval"; messages: { role: string; content: string }[] }[];
};

export type Job = {
  id: string;
  dataset_id: string;
  dataset_version: number;
  provider: string;
  provider_job_id: string | null;
  raw_status: string | null;
  status: "queued" | "training" | "complete" | "failed";
  base_model: string;
  candidate_model_id: string | null;
  sanitized_error: string | null;
  simulated: boolean;
  created_at: string;
  updated_at: string;
};

export type EvalRun = {
  id: string;
  job_id: string;
  baseline_model: string;
  candidate_model: string;
  likely_improved: number;
  needs_review: number;
  likely_regression: number;
  eval_count: number;
  recommendation: string;
  recommendation_reason: string;
  simulated: boolean;
  results?: EvalResult[];
};

export type EvalResult = {
  id: string;
  input: string;
  reference_output: string;
  baseline_output: string;
  candidate_output: string;
  baseline_similarity: number;
  candidate_similarity: number;
  delta: number;
  bucket: string;
};

export type Credential = {
  provider: string;
  configured: boolean;
  last_used_at: string | null;
  updated_at: string;
};
