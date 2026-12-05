export type InputMode =
  | "MODE_A_SITEMAP_URL"
  | "MODE_B_WEBSITE_URL"
  | "MODE_C_FRONTEND_REPO"
  | "MODE_D_FRONTEND_AND_BACKEND_REPOS"
  | "MODE_E_WEBSITE_AND_REPOS";

export type WorkflowStatus =
  | "pending"
  | "initializing"
  | "running"
  | "paused"
  | "awaiting_approval"
  | "completed"
  | "failed"
  | "cancelled";

export type ApprovalStatus =
  | "not_required"
  | "pending"
  | "approved"
  | "rejected"
  | "changes_requested";

export interface UserProfile {
  user_id: string;
  organization_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface OrganizationProfile {
  organization_id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
  organization: OrganizationProfile;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database_connected: boolean;
  database_name: string;
  database_latency_ms: number | null;
  timestamp: string;
}

export interface DeploymentPreferences {
  target_platform: string;
  region?: string | null;
  custom_domain?: string | null;
  use_hostinger_cdn: boolean;
}

export interface ProjectRecord {
  project_id: string;
  organization_id: string;
  user_id: string;
  name: string;
  description?: string | null;
  input_mode?: InputMode | null;
  website_url?: string | null;
  sitemap_url?: string | null;
  frontend_repository_url?: string | null;
  backend_repository_url?: string | null;
  deployment_preferences: Record<string, unknown>;
  latest_thread_id?: string | null;
  status: WorkflowStatus;
  created_at: string;
  updated_at: string;
}

export interface WorkflowStepRecord {
  step: string;
  status: string;
  timestamp: string;
  details: Record<string, unknown>;
}

export interface AgentThread {
  thread_id: string;
  project_id: string;
  user_id: string;
  organization_id: string;
  input_type?: InputMode | null;
  input_urls: Record<string, string | null>;
  repository_metadata: Record<string, unknown>;
  workflow_status: WorkflowStatus;
  current_step: string;
  approval_status: ApprovalStatus;
  pending_question?: string | null;
  iteration_count: number;
  errors: string[];
  checkpoint_id?: string | null;
  analysis_id?: string | null;
  site_model_id?: string | null;
  step_history: WorkflowStepRecord[];
  created_at: string;
  updated_at: string;
}

export interface WorkflowGeneratePayload {
  project_id?: string;
  project_name: string;
  website_url?: string;
  sitemap_url?: string;
  frontend_repository_url?: string;
  backend_repository_url?: string;
  github_access_reference?: string;
  deployment_preferences: DeploymentPreferences;
  require_approval: boolean;
  execute_analysis?: boolean;
}

export interface WorkflowGenerateResponse {
  thread_id: string;
  project_id: string;
  input_type: InputMode;
  workflow_status: WorkflowStatus;
  current_step: string;
  approval_status: ApprovalStatus;
  pending_question?: string | null;
  approval_id?: string | null;
  analysis_id?: string | null;
  site_model_id?: string | null;
}

export interface WorkflowArtifacts {
  thread_id: string;
  project_id: string;
  workflow_status: WorkflowStatus;
  site_model: Record<string, unknown> | null;
  cms_plan: Record<string, unknown> | null;
  generated_files: Array<Record<string, unknown>>;
  repository_metadata: Record<string, unknown>;
  analysis_manifest: Record<string, unknown>;
  analysis_id?: string | null;
  site_model_id?: string | null;
  checkpoints_count: number;
}

export type AnalysisStatus = "pending" | "running" | "partial" | "completed" | "failed";

export interface SitemapInfo {
  robots_txt_url?: string | null;
  robots_txt_found: boolean;
  disallowed_paths: string[];
  declared_sitemaps: string[];
  parsed_sitemaps: string[];
  sitemap_index_detected: boolean;
  discovered_url_count: number;
  errors: string[];
}

export interface AnalysisProgress {
  analysis_id: string;
  project_id: string;
  thread_id: string;
  organization_id: string;
  input_mode: InputMode;
  status: AnalysisStatus;
  current_stage: string;
  sitemap_info?: SitemapInfo | null;
  total_routes_discovered: number;
  routes_crawled: number;
  routes_failed: number;
  pages_classified: number;
  frontend_repo_analyzed: boolean;
  backend_repo_analyzed: boolean;
  site_model_id?: string | null;
  analysis_confidence: number;
  warnings: string[];
  errors: string[];
  retry_count: number;
  created_at: string;
  updated_at: string;
}

export interface DiscoveredRoute {
  route_id: string;
  analysis_id: string;
  url: string;
  canonical_url: string;
  path: string;
  source: string;
  depth: number;
  crawl_status: string;
  http_status?: number | null;
  error_message?: string | null;
  retry_count: number;
}

export interface PageAnalysis {
  page_id: string;
  analysis_id: string;
  url: string;
  canonical_url: string;
  route_path: string;
  title?: string | null;
  meta_description?: string | null;
  headings: Array<{ level: number; text: string }>;
  sections: Array<{ section_type: string; heading?: string | null; item_count: number }>;
  forms: Array<Record<string, unknown>>;
  media: Array<{ src: string; alt?: string | null; media_type: string }>;
  page_type: string;
  classification_confidence: number;
  classification_evidence: string[];
}

export interface RepositoryAnalysis {
  repo_analysis_id: string;
  analysis_id: string;
  role: "frontend" | "backend" | string;
  repository_url: string;
  default_branch?: string | null;
  language?: string | null;
  framework?: string | null;
  framework_version?: string | null;
  routing_architecture?: string | null;
  styling_system?: string | null;
  reusable_components: Array<{ name: string; source_path?: string; props?: Array<Record<string, unknown>> }>;
  discovered_endpoints: Array<{ method: string; path: string; source_file: string }>;
  data_models: Array<{ name: string; source_file: string }>;
  database_technology?: string | null;
  user_roles: string[];
  existing_cms_integrations: string[];
  files_inspected_count: number;
  warnings: string[];
}

export interface SiteModel {
  site_model_id: string;
  analysis_id: string;
  project_id: string;
  project_name: string;
  thread_id: string;
  source_type: InputMode;
  website_url?: string | null;
  framework_info: Record<string, unknown>;
  page_classifications: Record<string, number>;
  reusable_components: Array<{ name: string; source_path?: string | null }>;
  asset_references: Array<{ url: string; asset_type: string; hostinger_cdn_target: string }>;
  existing_apis: Array<{ method: string; path: string; source_file: string }>;
  existing_data_models: Array<{ name: string; source_file: string }>;
  cms_requirements: Record<string, unknown>;
  integration_constraints: string[];
  analysis_confidence: number;
  missing_information: string[];
  source_evidence: Array<{ source_kind: string; location: string; summary: string }>;
}

export interface CMSPlanComponentProp {
  name: string;
  prop_type: string;
  puck_field_type: "text" | "textarea" | "number" | "radio" | "select" | "array" | "object";
  editable: boolean;
  required: boolean;
  default_value?: unknown;
  options?: Array<{ label: string; value: string }>;
}

export interface CMSPlanComponentSpec {
  component_id: string;
  name: string;
  description: string;
  puck_component_type: string;
  props_schema: CMSPlanComponentProp[];
  editable_fields: string[];
  locked_fields: string[];
  default_props: Record<string, unknown>;
  rendering_implementation_ref: string;
}

export interface CMSPlanCollectionSpec {
  collection_name: string;
  display_name: string;
  description: string;
  slug_required: boolean;
  fields: Array<{
    name: string;
    field_type: string;
    required: boolean;
    unique?: boolean;
  }>;
}

export interface CMSPlan {
  cms_plan_id: string;
  project_id: string;
  project_name: string;
  organization_id: string;
  thread_id: string;
  analysis_id: string;
  site_model_id: string;
  plan_version: number;
  plan_hash: string;
  status: string;
  website_url?: string | null;
  existing_cms_strategy: string;
  pages: Array<{
    route: string;
    title: string;
    page_type: string;
    template_name: string;
    editable_sections_count: number;
    locked_sections_count: number;
    dynamic_collections: string[];
  }>;
  components: CMSPlanComponentSpec[];
  content_models: CMSPlanCollectionSpec[];
  mongodb_architecture: {
    database_name: string;
    collections: Array<{ collection_name: string; purpose: string }>;
  };
  api_architecture: Array<{
    method: string;
    path: string;
    summary: string;
    required_permission?: string | null;
  }>;
  auth_and_permissions: {
    auth_strategy: string;
    roles: Array<{ role: string; permissions: string[]; description: string }>;
  };
  media_architecture: {
    provider: string;
    configured: boolean;
    cdn_base_url?: string | null;
    upload_mode: string;
    status_note: string;
  };
  repository_change_plan: {
    scenario: string;
    files: Array<{ path: string; action: string; purpose: string }>;
    new_dependencies: string[];
    required_env_vars: string[];
  };
  risks_and_assumptions: string[];
  validation_report?: {
    deterministic_passed: boolean;
    semantic_passed: boolean;
    passed: boolean;
    repair_iterations: number;
    semantic_summary?: string | null;
    issues: Array<{ severity: string; code: string; message: string }>;
  } | null;
}

export interface CMSPageRecord {
  page_id: string;
  project_id: string;
  organization_id: string;
  cms_plan_id: string;
  route: string;
  title: string;
  page_type: string;
  template_name: string;
  status: "draft" | "published" | "archived";
  draft_data: { content: Array<{ type: string; props: Record<string, unknown> }>; root: Record<string, unknown> };
  published_data?: { content: Array<{ type: string; props: Record<string, unknown> }>; root: Record<string, unknown> } | null;
  current_version: number;
  published_version?: number | null;
  published_at?: string | null;
  updated_at: string;
}

export interface CMSPageVersion {
  version_id: string;
  page_id: string;
  version_number: number;
  title: string;
  change_note?: string | null;
  created_by: string;
  created_at: string;
}

export interface CMSCollectionItem {
  item_id: string;
  collection_name: string;
  slug?: string | null;
  status: "draft" | "published" | "archived";
  draft_data: Record<string, unknown>;
  published_data?: Record<string, unknown> | null;
  updated_at: string;
}

export interface CMSMediaItem {
  media_id: string;
  filename: string;
  mime_type: string;
  byte_size: number;
  cdn_url?: string | null;
  provider: string;
  upload_status: string;
  alt_text?: string | null;
  created_at: string;
}

export interface CMSGlobalSettings {
  settings_id: string;
  project_id: string;
  navigation: Array<{ label: string; href: string }>;
  footer_links: Array<{ label: string; href: string }>;
  branding: Record<string, unknown>;
  site_title?: string | null;
  updated_at: string;
}

export interface CMSWorkspaceSummary {
  project_id: string;
  organization_id: string;
  cms_plan_id?: string | null;
  plan_status?: string | null;
  plan_version?: number | null;
  total_pages: number;
  draft_pages: number;
  published_pages: number;
  total_collections: number;
  total_collection_items: number;
  total_media: number;
  media_provider_configured: boolean;
}

export interface ApprovalRecord {
  approval_id: string;
  thread_id: string;
  project_id: string;
  organization_id: string;
  requested_by: string;
  reviewed_by?: string | null;
  stage: string;
  title: string;
  description: string;
  status: ApprovalStatus;
  decision_comment?: string | null;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  decided_at?: string | null;
}

export interface ApiEnvelope<T> {
  success: boolean;
  message: string;
  data: T;
}
