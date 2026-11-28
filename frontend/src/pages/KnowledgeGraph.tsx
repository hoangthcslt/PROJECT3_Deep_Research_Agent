/**
 * KnowledgeGraph Page — Screen 4: Interactive Neo4j Graph Visualization (UC-09, W5-5)
 *
 * Features:
 * - Queries session-filtered subgraph from GET /api/v1/research/{sessionId}/graph
 * - Gracefully handles ENABLE_NEO4J=false ({enabled: false}) & 503 errors
 * - Node search, label filtering (safely drops dangling edges), zoom, and node detail drawer
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertTriangle, ArrowLeft, Info, Search, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../services/api";
import type { GraphData, GraphNode, GraphNodeDetail } from "../types/research";

type ForceGraphComponent = React.ComponentType<Record<string, unknown>>;

export default function KnowledgeGraph() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const [graphData, setGraphData] = useState<GraphData>({
    enabled: true,
    nodes: [],
    links: [],
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [nodeDetail, setNodeDetail] = useState<GraphNodeDetail | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState<string>("all");
  const [GraphComponent, setGraphComponent] = useState<ForceGraphComponent | null>(null);
  const graphRef = useRef<{ zoom?: (k: number, ms?: number) => void } | null>(null);

  useEffect(() => {
    void import("react-force-graph-2d").then((mod) => {
      setGraphComponent(() => mod.default as unknown as ForceGraphComponent);
    });
  }, []);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;

    const fetchGraph = async () => {
      setIsLoading(true);
      setError(null);
      try {
        const data = await api.getKnowledgeGraph(sessionId);
        if (!cancelled) {
          setGraphData(data);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Không thể kết nối Neo4j Knowledge Graph.");
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    };

    void fetchGraph();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  const handleNodeClick = useCallback(async (rawNode: unknown) => {
    const node = rawNode as GraphNode;
    setSelectedNode(node);
    setNodeDetail(null);
    if (!node?.id) return;
    try {
      const detail = await api.getGraphNodeDetail(node.id);
      if (detail.enabled && detail.node) {
        setNodeDetail(detail);
      }
    } catch {
      // Fallback gracefully to the properties already loaded in node
    }
  }, []);

  const getNodeColor = (rawNode: unknown) => {
    const node = rawNode as GraphNode;
    switch (node.label) {
      case "Source":
      case "Paper":
        return "#6366f1";
      case "Concept":
        return "#10b981";
      case "Author":
        return "#f59e0b";
      case "Finding":
        return "#ef4444";
      default:
        return "#94a3b8";
    }
  };

  // Filter nodes and keep only links whose endpoints are both visible
  const filteredData = useMemo(() => {
    const nodes = graphData.nodes.filter((n) => {
      const matchesSearch =
        !searchTerm ||
        JSON.stringify(n.properties).toLowerCase().includes(searchTerm.toLowerCase()) ||
        n.label.toLowerCase().includes(searchTerm.toLowerCase());
      const matchesFilter = filterType === "all" || n.label === filterType;
      return matchesSearch && matchesFilter;
    });
    const visibleIds = new Set(nodes.map((n) => n.id));
    const links = graphData.links.filter((l) => {
      const s = typeof l.source === "object" ? (l.source as { id: string }).id : l.source;
      const t = typeof l.target === "object" ? (l.target as { id: string }).id : l.target;
      return Boolean(s && t && visibleIds.has(s) && visibleIds.has(t));
    });
    return { nodes, links };
  }, [graphData, searchTerm, filterType]);

  return (
    <div className="knowledge-graph-page">
      {/* Toolbar */}
      <div className="graph-toolbar">
        {sessionId && (
          <Link to={`/report/${sessionId}`} className="btn-secondary-sm">
            <ArrowLeft size={14} /> Quay lại báo cáo
          </Link>
        )}

        <div className="search-box">
          <Search size={16} />
          <input
            type="text"
            placeholder="Tìm kiếm nút (khái niệm, tác giả, bài báo)..."
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
          />
        </div>

        <div className="filter-pills">
          {["all", "Source", "Concept", "Author", "Finding"].map((type) => (
            <button
              key={type}
              className={`filter-pill ${filterType === type ? "active" : ""}`}
              onClick={() => setFilterType(type)}
            >
              {type === "all" ? "Tất cả" : type}
            </button>
          ))}
        </div>

        <div className="zoom-controls">
          <button onClick={() => graphRef.current?.zoom?.(1.4, 300)} title="Phóng to">
            <ZoomIn size={16} />
          </button>
          <button onClick={() => graphRef.current?.zoom?.(0.7, 300)} title="Thu nhỏ">
            <ZoomOut size={16} />
          </button>
        </div>
      </div>

      {/* Graph Canvas or Disabled / Error State */}
      <div className="graph-canvas">
        {isLoading ? (
          <div className="graph-state-card">
            <p>Đang tải đồ thị tri thức từ Neo4j...</p>
          </div>
        ) : error ? (
          <div className="graph-state-card graph-error">
            <AlertTriangle size={28} />
            <h3>Không thể tải Đồ thị Tri thức</h3>
            <p>{error}</p>
            {sessionId && (
              <Link to={`/report/${sessionId}`} className="btn-primary-sm">
                Quay lại xem Báo cáo
              </Link>
            )}
          </div>
        ) : !graphData.enabled ? (
          <div className="graph-state-card">
            <Info size={28} />
            <h3>Đồ thị tri thức Neo4j đang tắt</h3>
            <p>
              Cấu hình <code>ENABLE_NEO4J=false</code> đang được bật. Báo cáo khảo sát và toàn bộ
              trích dẫn vẫn hoạt động đầy đủ theo kiến trúc pluggable.
            </p>
            {sessionId && (
              <Link to={`/report/${sessionId}`} className="btn-primary-sm">
                Xem Báo cáo khảo sát
              </Link>
            )}
          </div>
        ) : filteredData.nodes.length === 0 ? (
          <div className="graph-state-card">
            <Info size={28} />
            <h3>Chưa có nút nào trong đồ thị phiên này</h3>
            <p>Thử xóa bộ lọc tìm kiếm hoặc chạy phiên với ENABLE_NEO4J=true.</p>
          </div>
        ) : (
          GraphComponent && (
            <GraphComponent
              ref={graphRef}
              graphData={filteredData}
              nodeColor={getNodeColor}
              nodeLabel={(node: GraphNode) =>
                String(
                  node.properties?.title ||
                    node.properties?.name ||
                    node.properties?.claim ||
                    node.label
                )
              }
              onNodeClick={handleNodeClick}
              linkDirectionalArrowLength={4}
              linkDirectionalArrowRelPos={0.5}
              linkLabel={(link: { type?: string }) => link.type || ""}
              backgroundColor="#0f1117"
              linkColor={() => "rgba(148, 163, 184, 0.45)"}
            />
          )
        )}
      </div>

      {/* Node Detail Drawer */}
      {selectedNode && (
        <aside className="node-detail-drawer">
          <div className="drawer-header">
            <h3>{selectedNode.label}</h3>
            <button onClick={() => setSelectedNode(null)} className="btn-close">
              ×
            </button>
          </div>
          <div className="drawer-content">
            {Object.entries(selectedNode.properties || {}).map(([key, value]) => (
              <div key={key} className="property-row">
                <span className="property-key">{key}:</span>
                <span className="property-value">{String(value)}</span>
              </div>
            ))}

            {nodeDetail && nodeDetail.neighbors.length > 0 && (
              <div className="neighbors-section">
                <h4>Quan hệ liên kết ({nodeDetail.neighbors.length})</h4>
                {nodeDetail.neighbors.map((nb) => (
                  <div key={`${nb.id}-${nb.relationship}`} className="neighbor-item">
                    <span className="rel-tag">{nb.relationship}</span>
                    <span>
                      {String(
                        nb.properties?.title ||
                          nb.properties?.name ||
                          nb.properties?.claim ||
                          nb.label
                      )}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
