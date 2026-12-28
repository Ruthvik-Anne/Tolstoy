export interface TelemetryStatus {
  asked: boolean;
  enabled: boolean;
  hard_disabled: boolean;
  endpoint: string;
  needs_reconsent: boolean;
}

export interface ProgramStatus {
  answered: boolean;
  joined: boolean;
  contributor_code: string;
  credit_name: string;
  statement: string;
  perks: string[];
}

export interface TrainingRecord {
  id: string;
  type: "written" | "edit";
  text?: string;
  before?: string;
  after?: string;
  saved_on: string;
  exported: boolean;
}

export interface TrainingStatus {
  novel_id: string;
  paused: boolean;
  enabled: boolean;
  granted_on: string | null;
  statement: string;
  records: TrainingRecord[];
}

export const TELEMETRY_SUMMARY =
  "Which features ran, whether AI calls worked, how long they took, token counts, your OS and " +
  "Python version, and which days you used the app. Never your story, prompts, keys, file paths " +
  "or model names.";
