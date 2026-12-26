export interface Envelope<T> {
  data: T;
  request_id: string;
}

export interface ApiErrorBody {
  error: { code: string; message: string; details?: { field: string; message: string }[] };
  request_id: string;
}

export interface HealthStatus {
  status: string;
  app: string;
  environment: string;
}

export interface ReadyStatus {
  status: string;
  database: string;
  ai_tutor_enabled: boolean;
}

export type Difficulty = "beginner" | "intermediate" | "advanced";

export interface Lesson {
  slug: string;
  title: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  status: "planned" | "published";
}

export interface Module {
  slug: string;
  title: string;
  difficulty: Difficulty;
  lesson_count: number;
  lessons: Lesson[];
}

export interface Section {
  slug: string;
  title: string;
  description: string;
  module_count: number;
  lesson_count: number;
  modules: Module[];
}

export interface Syllabus {
  sections: Section[];
}

export interface MathBlock {
  title: string;
  latex: string;
  explanation: string;
}

export interface InterviewQuestion {
  level: Difficulty;
  q: string;
  a: string;
}

export interface QuizQuestion {
  q: string;
  options: string[];
  answer: number;
  explanation: string;
}

export interface LessonContent {
  summary: string;
  why: string;
  intuition: string;
  math: MathBlock[];
  steps: string[];
  assumptions: string[];
  advantages: string[];
  limitations: string[];
  use_cases: string[];
  example: string;
  code: string;
  mistakes: string[];
  visualizer: string | null;
  explorer: string | null;
  interview: InterviewQuestion[];
  quiz: QuizQuestion[];
  ai_generated: boolean;
}

export interface LessonDetail {
  slug: string;
  title: string;
  difficulty: Difficulty;
  estimated_minutes: number;
  status: "planned" | "published";
  section_slug: string;
  section_title: string;
  module_slug: string;
  module_title: string;
  content: LessonContent | null;
}

export interface InterviewItem {
  lesson_slug: string;
  lesson_title: string;
  section_slug: string;
  module_title: string;
  level: Difficulty;
  q: string;
  a: string;
}

export type Task = "regression" | "classification" | "clustering";

export interface ColumnInfo {
  name: string;
  kind: "numeric" | "categorical";
  missing: number;
  unique: number;
}

export interface DatasetSummary {
  id: string;
  name: string;
  rows: number;
  columns: ColumnInfo[];
  preview: Record<string, string | number | boolean | null>[];
  suggested_task: Task | null;
  suggested_target: string | null;
}

export interface SampleInfo {
  key: string;
  title: string;
  task: Task;
  description: string;
}

export interface ParamSpec {
  name: string;
  label: string;
  type: "int" | "float" | "choice";
  default: number | string;
  min: number | null;
  max: number | null;
  options: string[] | null;
  help: string;
}

export interface AlgorithmInfo {
  id: string;
  label: string;
  task: Task;
  description: string;
  params: ParamSpec[];
}

export interface InputField {
  name: string;
  kind: "numeric" | "categorical";
  default: number | string | null;
  min: number | null;
  max: number | null;
  options: string[] | null;
}

export interface Experiment {
  id: string;
  created_at: string;
  dataset_id: string;
  dataset_key: string;
  dataset_name: string;
  task: Task;
  algorithm: string;
  algorithm_label: string;
  target: string | null;
  features: string[];
  params: Record<string, number | string>;
  test_size: number | null;
  seed: number;
  missing_numeric: string;
  scale: boolean;
  n_train: number;
  n_test: number;
  duration_seconds: number;
  metrics: Record<string, number | null>;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  details: Record<string, any>;
  input_schema: InputField[];
  warnings: string[];
}

export interface ExperimentRequest {
  dataset_id: string;
  task: Task;
  algorithm: string;
  features: string[];
  target: string | null;
  params: Record<string, number | string>;
  test_size: number;
  seed: number;
  missing_numeric: "mean" | "median" | "drop";
  scale: boolean;
}

export interface PredictOut {
  prediction: number | string;
  probabilities: Record<string, number> | null;
}

export interface CompareOut {
  compatible: boolean;
  problems: string[];
  task: Task | null;
  metric_directions: Record<string, "higher" | "lower">;
  best: Record<string, string>;
  rows: {
    id: string;
    algorithm_label: string;
    params: Record<string, number | string>;
    metrics: Record<string, number | null>;
    duration_seconds: number;
  }[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatReply {
  reply: string;
  model: string;
  ai_generated: boolean;
}
export interface ExplorerInfo {
  id: string;
  label: string;
  kind: "classification" | "regression" | "clustering" | "projection";
  description: string;
  params: ParamSpec[];
  datasets: string[];
}

export interface ExplorerPoint {
  x: number;
  y: number;
  label?: number;
  split?: "train" | "test";
}

export interface ExplorerResult {
  algorithm: string;
  dataset: string;
  params: Record<string, number | string>;
  kind: ExplorerInfo["kind"];
  points: ExplorerPoint[];
  grid?: { x0: number; x1: number; y0: number; y1: number; nx: number; ny: number; labels: number[]; confidence: number[] | null };
  curve?: { x: number; y: number }[];
  truth?: { x: number; y: number }[];
  coefficients?: { name: string; value: number }[];
  centroids?: { x: number; y: number }[] | null;
  loadings?: { feature: string; pc1: number; pc2: number }[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  metrics: Record<string, any>;
}
export interface QuizItem extends QuizQuestion {
  lesson_slug: string;
  lesson_title: string;
  section_slug: string;
}
export interface AuthOut {
  token: string;
  user: { id: number; email: string; display_name: string };
}

export interface ProgressSync {
  completed: string[];
  quiz: Record<string, { best: number; total: number }>;
}

export interface SearchRequestBody extends ExperimentRequest {
  method: "grid" | "random";
  n_iter: number;
  cv: number;
}

export interface SearchOut {
  method: string;
  cv: number;
  metric: string;
  direction: "higher" | "lower";
  n_candidates: number;
  candidates: { rank: number; params: Record<string, number | string>; mean_score: number | null; std_score: number | null }[];
  best_params: Record<string, number | string>;
  default_score: number | null;
  experiment: Experiment;
  notes: string[];
}
export interface PublicConfig {
  captcha_enabled: boolean;
  captcha_provider: string;
  captcha_site_key: string;
}

export interface CaptchaVerifyOut {
  verified_token: string;
  expires_in: number;
}
