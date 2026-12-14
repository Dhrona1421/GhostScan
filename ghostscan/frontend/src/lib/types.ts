export interface Project {
  id: number;
  name: string;
  description: string | null;
  status: "active" | "archived" | "completed";
  authorization_confirmed: boolean;
  authorization_note: string | null;
  owner_id: number;
  organization_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface ProjectScope {
  id: number;
  project_id: number;
  hostname: string;
  authorization_reference: string;
  expires_at: string;
  created_by_id: number;
  created_at: string;
  revoked_at: string | null;
  revoked_by_id: number | null;
  revocation_reason: string | null;
  is_active: boolean;
}

export interface Domain {
  id: number;
  project_id: number;
  name: string;
  is_root: boolean;
  parent_domain_id: number | null;
  dns_records: Record<string, string[]> | null;
  ssl_certificate: Record<string, unknown> | null;
  discovered_at: string;
}

export interface Technology {
  id: number;
  name: string;
  category: string | null;
  version: string | null;
}

export interface Host {
  id: number;
  project_id: number;
  domain_id: number | null;
  ip_address: string;
  hostname: string | null;
  open_ports: { port: number; service: string }[] | null;
  http_headers: Record<string, string> | null;
  web_server: string | null;
  risk_level: "info" | "low" | "medium" | "high" | "critical";
  discovered_at: string;
  technologies: Technology[];
}

export interface Asset {
  id: number;
  project_id: number;
  asset_type: "domain" | "subdomain" | "ip_address" | "url" | "service";
  value: string;
  tags: string[] | null;
  notes: string | null;
  risk_level: "info" | "low" | "medium" | "high" | "critical";
  created_at: string;
}

export interface ScanJob {
  id: number;
  project_id: number;
  triggered_by_id: number;
  scan_type: "subdomain_enumeration" | "dns_lookup" | "ssl_inspection" | "http_fingerprint" | "full_recon";
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  target: string;
  progress: number;
  result_summary: Record<string, unknown> | null;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface AssetGrowthPoint {
  date: string;
  records_added: number;
  cumulative_records: number;
}

export interface AssetCategoryCount {
  category: string;
  count: number;
}

export interface TechnologySummary {
  name: string;
  category: string | null;
  version: string | null;
  host_count: number;
}

export interface DashboardActivity {
  id: string;
  event_type: "domain_discovered" | "host_discovered" | "scan_job";
  label: string;
  project_name: string;
  timestamp: string;
  status: string | null;
}

export interface DashboardStats {
  total_projects: number;
  total_assets: number;
  total_hosts: number;
  total_domains: number;
  total_subdomains: number;
  total_technologies: number;
  technology_summary: TechnologySummary[];
  risk_overview: Record<string, number>;
  asset_classification: AssetCategoryCount[];
  asset_growth: AssetGrowthPoint[];
  last_successful_sync: string | null;
  recent_activity: DashboardActivity[];
  recent_scan_jobs: ScanJob[];
}

export type GraphNodeType = "domain" | "host" | "technology";

export interface GraphNode {
  id: string;
  type: GraphNodeType;
  label: string;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  source: string;
  target: string;
  relation: string;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  truncated: boolean;
  nodes_truncated: boolean;
  edges_truncated: boolean;
  edge_limit: number;
  included_edge_count: number;
  total_counts: Record<GraphNodeType, number>;
  included_counts: Record<GraphNodeType, number>;
  limit: number;
}
