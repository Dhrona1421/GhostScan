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

export interface DashboardStats {
  total_projects: number;
  total_assets: number;
  total_hosts: number;
  total_domains: number;
  technology_summary: { name: string; count: number }[];
  risk_overview: Record<string, number>;
  recent_scan_jobs: ScanJob[];
}

export interface GraphData {
  nodes: { id: string; type: "domain" | "host" | "technology"; label: string }[];
  edges: { source: string; target: string }[];
}
