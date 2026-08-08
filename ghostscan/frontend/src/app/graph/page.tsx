"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import ReactFlow, {
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  useNodesState,
  useEdgesState,
} from "reactflow";
import "reactflow/dist/style.css";
import { AuthenticatedShell } from "@/components/authenticated-shell";
import { api } from "@/lib/api";
import { Project, GraphData } from "@/lib/types";

const TYPE_COLORS: Record<string, string> = {
  domain: "#00e5ff",
  host: "#39ff14",
  technology: "#a970ff",
};

function layoutNodes(graph: GraphData): Node[] {
  const grouped: Record<string, string[]> = { domain: [], host: [], technology: [] };
  graph.nodes.forEach((n) => grouped[n.type]?.push(n.id));

  const positions: Record<string, { x: number; y: number }> = {};
  const columns = ["domain", "host", "technology"];
  columns.forEach((type, colIdx) => {
    grouped[type].forEach((id, rowIdx) => {
      positions[id] = { x: colIdx * 280, y: rowIdx * 90 };
    });
  });

  return graph.nodes.map((n) => ({
    id: n.id,
    position: positions[n.id] || { x: 0, y: 0 },
    data: { label: n.label },
    style: {
      background: "#0b0f0e",
      border: `1px solid ${TYPE_COLORS[n.type]}`,
      color: TYPE_COLORS[n.type],
      fontFamily: "monospace",
      fontSize: 12,
      borderRadius: 8,
      padding: 8,
    },
  }));
}

export default function GraphPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], edges: [] });
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);

  useEffect(() => {
    api.get("/projects").then((res) => {
      setProjects(res.data);
      if (res.data.length > 0) setSelectedId(res.data[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    api.get(`/projects/${selectedId}/graph/network`).then((res) => setGraphData(res.data));
  }, [selectedId]);

  useEffect(() => {
    setNodes(layoutNodes(graphData));
    setEdges(
      graphData.edges.map((e, i) => ({
        id: `e-${i}`,
        source: e.source,
        target: e.target,
        style: { stroke: "#1f3d33" },
        animated: true,
      }))
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graphData]);

  return (
    <AuthenticatedShell>
      <main className="p-8 h-screen flex flex-col">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="font-mono text-2xl text-neon-green text-glow">Network Graph</h1>
            <p className="text-sm text-neon-green/50 font-mono mt-1">
              Domain → Host → Technology relationships.
            </p>
          </div>
          <select
            value={selectedId ?? ""}
            onChange={(e) => setSelectedId(Number(e.target.value))}
            className="bg-black/40 border border-border rounded-md px-3 py-2 text-sm text-neon-green font-mono focus:outline-none focus:border-neon-green"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex-1 glass rounded-xl overflow-hidden">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            fitView
            proOptions={{ hideAttribution: true }}
          >
            <Background color="#1f3d33" gap={24} />
            <Controls />
            <MiniMap
              nodeColor={(n) => (n.style?.border as string)?.split(" ")[2] || "#39ff14"}
              maskColor="rgba(5,7,10,0.8)"
              style={{ background: "#0b0f0e" }}
            />
          </ReactFlow>
        </div>
      </main>
    </AuthenticatedShell>
  );
}
