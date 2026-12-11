"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Edge,
  Handle,
  MiniMap,
  Node,
  NodeProps,
  Position,
  ReactFlow,
  ReactFlowInstance,
  useEdgesState,
  useNodesState,
} from "reactflow";
import "reactflow/dist/style.css";
import {
  Cpu,
  Database,
  Filter,
  Globe,
  Search,
  Server,
  ShieldAlert,
  Workflow,
  X,
} from "lucide-react";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api } from "@/lib/api";
import { GraphData, GraphNodeType, Project } from "@/lib/types";

interface FlowNodeData {
  label: string;
  nodeType: GraphNodeType;
  metadata: Record<string, unknown>;
}

const nodeIcons = { domain: Globe, host: Server, technology: Cpu };
const nodeLabels: Record<GraphNodeType, string> = { domain: "Domain", host: "Host", technology: "Technology" };
const nodeColors: Record<GraphNodeType, string> = { domain: "#3acade", host: "#7ca0ff", technology: "#b093ff" };
const graphLimit = 600;

function SurfaceNode({ data, selected }: NodeProps<FlowNodeData>) {
  const Icon = nodeIcons[data.nodeType];
  return (
    <div className={`surface-node surface-node--${data.nodeType} ${selected ? "surface-node--selected" : ""}`} aria-label={`${nodeLabels[data.nodeType]}: ${data.label}`}>
      <Handle type="target" position={Position.Left} />
      <div className="surface-node__icon"><Icon className="h-3.5 w-3.5" /></div>
      <div className="min-w-0">
        <div className="surface-node__type">{nodeLabels[data.nodeType]}</div>
        <div className="surface-node__label" title={data.label}>{data.label}</div>
      </div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { surface: SurfaceNode };

function layoutNodes(nodes: GraphData["nodes"]): Node<FlowNodeData>[] {
  const types: GraphNodeType[] = ["domain", "host", "technology"];
  const columns = new Map<GraphNodeType, number>(types.map((type, index) => [type, index]));
  const rowIndex: Record<GraphNodeType, number> = { domain: 0, host: 0, technology: 0 };
  return nodes.map((node) => {
    const row = rowIndex[node.type]++;
    return {
      id: node.id,
      type: "surface",
      position: { x: (columns.get(node.type) ?? 0) * 340, y: row * 104 },
      data: { label: node.label, nodeType: node.type, metadata: node.metadata },
    };
  });
}

function layoutEdges(edges: GraphData["edges"]): Edge[] {
  return edges.map((edge) => ({
    id: `${edge.source}-${edge.target}-${edge.relation}`,
    source: edge.source,
    target: edge.target,
    type: "smoothstep",
    animated: edge.relation === "observed_technology",
    label: undefined,
    style: { stroke: "#52617a", strokeWidth: 1.35 },
  }));
}

function Detail({ label, value }: { label: string; value: unknown }) {
  if (value === null || value === undefined || value === "") return null;
  const display = typeof value === "object" ? JSON.stringify(value) : String(value);
  return <div className="border-b border-border/70 py-2.5 last:border-0"><dt className="text-[10px] font-medium uppercase tracking-[0.1em] text-muted">{label}</dt><dd className="mt-1 break-words text-xs leading-5 text-ink">{display}</dd></div>;
}

function RecordBlock({ label, value }: { label: string; value: unknown }) {
  if (!value || (typeof value === "object" && Object.keys(value as object).length === 0)) return null;
  return <section className="mt-4"><h3 className="mb-2 text-[10px] font-semibold uppercase tracking-[0.13em] text-muted">{label}</h3><pre className="max-h-48 overflow-auto rounded-lg border border-border bg-panel-alt p-3 font-mono text-[10px] leading-4 text-ink">{JSON.stringify(value, null, 2)}</pre></section>;
}

export default function GraphPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [enabledTypes, setEnabledTypes] = useState<GraphNodeType[]>(["domain", "host", "technology"]);
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNodeData>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const requestId = useRef(0);
  const flowInstance = useRef<ReactFlowInstance<FlowNodeData> | null>(null);
  const lastFittedNodes = useRef("");

  useEffect(() => {
    let active = true;
    api.get<Project[]>("/projects")
      .then((response) => {
        if (!active) return;
        setProjects(response.data);
        setSelectedId(response.data[0]?.id ?? null);
      })
      .catch(() => { if (active) setError("Projects could not be loaded. Check your connection and project access."); })
      .finally(() => { if (active) setLoadingProjects(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (selectedId === null) {
      setGraphData(null);
      setSelectedNodeId(null);
      return;
    }
    const currentRequest = ++requestId.current;
    setLoadingGraph(true);
    setError("");
    setGraphData(null);
    setSelectedNodeId(null);
    api.get<GraphData>(`/projects/${selectedId}/graph/network?limit=${graphLimit}`)
      .then((response) => { if (currentRequest === requestId.current) setGraphData(response.data); })
      .catch(() => { if (currentRequest === requestId.current) setError("Surface relationships could not be loaded for this project."); })
      .finally(() => { if (currentRequest === requestId.current) setLoadingGraph(false); });
  }, [selectedId]);

  const visibleGraph = useMemo(() => {
    if (!graphData) return { nodes: [], edges: [] };
    const needle = search.trim().toLowerCase();
    const visibleNodes = graphData.nodes.filter((node) => (
      enabledTypes.includes(node.type) && (!needle || `${node.label} ${node.type}`.toLowerCase().includes(needle))
    ));
    const visibleIds = new Set(visibleNodes.map((node) => node.id));
    const visibleEdges = graphData.edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target));
    return { nodes: visibleNodes, edges: visibleEdges };
  }, [enabledTypes, graphData, search]);

  useEffect(() => {
    setNodes(layoutNodes(visibleGraph.nodes));
    setEdges(layoutEdges(visibleGraph.edges));
  }, [visibleGraph, setEdges, setNodes]);

  useEffect(() => {
    if (!graphData || visibleGraph.nodes.length === 0) return;
    const frame = window.requestAnimationFrame(() => {
      void flowInstance.current?.fitView({ padding: 0.2, maxZoom: 1.15 });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [graphData, visibleGraph.nodes]);

  const toggleType = useCallback((type: GraphNodeType) => {
    setEnabledTypes((current) => current.includes(type) ? current.filter((item) => item !== type) : [...current, type]);
  }, []);

  const selectedNode = graphData?.nodes.find((node) => node.id === selectedNodeId) ?? null;
  const graphHasData = Boolean(graphData && graphData.nodes.length > 0);

  return (
    <AuthenticatedShell>
      <main className="mx-auto flex w-full max-w-[1600px] flex-col gap-5 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <section className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-neon-purple/20 bg-neon-purple/5 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-neon-purple"><Workflow className="h-3 w-3" /> Relationship map</div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-[28px]">Attack surface graph</h1>
            <p className="mt-1.5 max-w-2xl text-sm text-muted">Explore only relationships stored in the project: domain hierarchy, host association, and observed technology links.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="graph-project" className="sr-only">Project</label>
            <select id="graph-project" value={selectedId ?? ""} onChange={(event) => setSelectedId(Number(event.target.value))} disabled={loadingProjects || projects.length === 0} className="h-10 min-w-[190px] rounded-lg border border-border bg-panel px-3 text-xs font-medium text-ink outline-none focus:border-neon-cyan">
              {loadingProjects && <option value="">Loading projects…</option>}
              {!loadingProjects && projects.length === 0 && <option value="">No projects</option>}
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
          </div>
        </section>

        {error && <div role="alert" className="rounded-lg border border-risk-critical/25 bg-risk-critical/5 px-4 py-3 text-xs text-risk-critical">{error}</div>}

        {loadingProjects ? <div className="skeleton h-[640px]" /> : projects.length === 0 ? (
          <section className="flex min-h-[420px] flex-col items-center justify-center rounded-xl border border-dashed border-border bg-panel px-8 text-center">
            <Workflow className="h-8 w-8 text-neon-cyan" /><h2 className="mt-4 text-base font-semibold text-ink">No accessible projects</h2><p className="mt-2 max-w-md text-sm text-muted">Create or join an authorized project with stored inventory to visualize its relationships.</p>
          </section>
        ) : (
          <>
            <section className="flex flex-col gap-3 rounded-xl border border-border bg-panel p-3.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="relative w-full sm:max-w-sm"><Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" /><label htmlFor="graph-search" className="sr-only">Search graph nodes</label><input id="graph-search" value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search nodes by name or category" className="h-10 w-full rounded-lg border border-border bg-panel-alt pl-9 pr-3 text-xs text-ink placeholder:text-muted/70" /></div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="mr-1 inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted"><Filter className="h-3 w-3" />Show</span>
                {(["domain", "host", "technology"] as GraphNodeType[]).map((type) => {
                  const enabled = enabledTypes.includes(type);
                  const Icon = nodeIcons[type];
                  return <button key={type} type="button" aria-pressed={enabled} onClick={() => toggleType(type)} className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-2 text-[10px] font-medium capitalize transition ${enabled ? "border-border bg-panel-alt text-ink" : "border-border/50 bg-transparent text-muted opacity-65"}`}><Icon className="h-3 w-3" style={{ color: nodeColors[type] }} />{type}<span className="ml-0.5 text-muted">{graphData?.total_counts[type] ?? 0}</span></button>;
                })}
              </div>
            </section>

            {graphData?.truncated && <div role="status" className="flex items-start gap-2 rounded-lg border border-risk-medium/20 bg-risk-medium/5 px-4 py-3 text-[11px] leading-5 text-muted"><ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-risk-medium" /><span>{graphData.nodes_truncated && <>This project exceeds the {graphData.limit.toLocaleString()}-node graph cap; only a bounded subset of inventory nodes is shown. </>}{graphData.edges_truncated && <>Some stored relationships exceed the {graphData.edge_limit.toLocaleString()}-edge display cap. </>}Use Asset inventory search to inspect all stored records.</span></div>}

            {!loadingGraph && !graphHasData ? (
              <section className="flex min-h-[480px] flex-col items-center justify-center rounded-xl border border-dashed border-border bg-panel px-8 text-center">
                <Database className="h-8 w-8 text-muted" /><h2 className="mt-4 text-base font-semibold text-ink">No relationship data yet</h2><p className="mt-2 max-w-md text-sm text-muted">Add domain, host, and technology records. GhostScan will draw only relationships represented in project data.</p>
              </section>
            ) : (
              <section className="grid min-h-[620px] grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_310px]">
                <div className="relative h-[620px] overflow-hidden rounded-xl border border-border bg-panel shadow-sm xl:h-[calc(100vh-355px)] xl:min-h-[620px]">
                  {loadingGraph && <div className="absolute inset-0 z-20 flex items-center justify-center bg-panel/75 backdrop-blur-sm"><span className="rounded-lg border border-border bg-panel px-4 py-2 text-xs text-muted">Loading project relationships…</span></div>}
                  <ReactFlow
                    onInit={(instance) => { flowInstance.current = instance; }}
                    nodes={nodes}
                    edges={edges}
                    nodeTypes={nodeTypes}
                    onNodesChange={onNodesChange}
                    onEdgesChange={onEdgesChange}
                    onNodeClick={(_, node) => setSelectedNodeId(node.id)}
                    onPaneClick={() => setSelectedNodeId(null)}
                    fitView
                    fitViewOptions={{ padding: 0.2, maxZoom: 1.15 }}
                    minZoom={0.15}
                    maxZoom={1.8}
                    proOptions={{ hideAttribution: true }}
                  >
                    <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="rgb(var(--line) / 0.75)" />
                    <Controls position="bottom-left" showInteractive={false} />
                    <MiniMap position="bottom-right" pannable zoomable nodeColor={(node) => nodeColors[(node.data as FlowNodeData)?.nodeType] || "#52617a"} maskColor="rgb(var(--canvas) / 0.72)" style={{ background: "rgb(var(--surface))" }} />
                  </ReactFlow>
                  {graphData && <div className="pointer-events-none absolute left-3 top-3 rounded-lg border border-border bg-panel/90 px-3 py-2 text-[10px] text-muted backdrop-blur"><span className="font-semibold text-ink">{visibleGraph.nodes.length}</span> visible nodes <span className="mx-1 text-border">·</span> <span className="font-semibold text-ink">{visibleGraph.edges.length}</span> stored links</div>}
                </div>

                <aside className="rounded-xl border border-border bg-panel" aria-label="Selected graph node details">
                  {!selectedNode ? (
                    <div className="flex min-h-[260px] flex-col items-center justify-center px-6 text-center xl:min-h-full"><div className="flex h-10 w-10 items-center justify-center rounded-xl bg-neon-cyan/10 text-neon-cyan"><Search className="h-4 w-4" /></div><h2 className="mt-3 text-sm font-semibold text-ink">Node details</h2><p className="mt-1.5 max-w-[220px] text-xs leading-5 text-muted">Select a graph node to inspect the metadata stored in this project.</p></div>
                  ) : (
                    <div className="p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div className="flex min-w-0 items-center gap-2.5"><span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" style={{ color: nodeColors[selectedNode.type], background: `${nodeColors[selectedNode.type]}15` }}>{(() => { const Icon = nodeIcons[selectedNode.type]; return <Icon className="h-4 w-4" />; })()}</span><div className="min-w-0"><div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">{nodeLabels[selectedNode.type]}</div><h2 className="mt-0.5 break-all text-xs font-semibold text-ink">{selectedNode.label}</h2></div></div>
                        <button type="button" onClick={() => setSelectedNodeId(null)} aria-label="Close node details" className="rounded-md p-1.5 text-muted hover:bg-panel-alt hover:text-ink"><X className="h-4 w-4" /></button>
                      </div>
                      <dl className="mt-4 divide-y divide-border/70">
                        {Object.entries(selectedNode.metadata).filter(([key, value]) => !["dns_records", "ssl_certificate", "http_headers", "open_ports"].includes(key) && value !== null && value !== undefined).map(([key, value]) => <Detail key={key} label={key.replaceAll("_", " ")} value={value} />)}
                      </dl>
                      {selectedNode.type === "domain" && <><RecordBlock label="DNS records" value={selectedNode.metadata.dns_records} /><RecordBlock label="TLS certificate metadata" value={selectedNode.metadata.ssl_certificate} /></>}
                      {selectedNode.type === "host" && <><RecordBlock label="Recorded open ports" value={selectedNode.metadata.open_ports} /><RecordBlock label="HTTP response headers" value={selectedNode.metadata.http_headers} /></>}
                      <div className="mt-4 rounded-lg border border-border bg-panel-alt/45 p-3 text-[10px] leading-4 text-muted">Links represent recorded foreign keys or technology associations only. No inferred hosting or ownership edges are shown.</div>
                    </div>
                  )}
                </aside>
              </section>
            )}
          </>
        )}
      </main>
    </AuthenticatedShell>
  );
}
