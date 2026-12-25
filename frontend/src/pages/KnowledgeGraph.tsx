/**
 * KnowledgeGraph Page — Screen 4: Interactive Neo4j Graph Visualization (UC-09)
 *
 * Features:
 * - Light-theme accessible node colors + distinct geometric shapes (colorblind-safe)
 * - Degree-scaled node sizing & smart labels on zoom/hover/selection
 * - Dim non-neighbors and highlight 1-hop neighborhood on node selection
 * - Fit-to-screen / Zoom controls + shape/color legend
 * - Right detail panel matching viewport height, clean Vietnamese property labels,
 *   proper word-wrap (`overflow-wrap: anywhere` ONLY on long URL/DOI), and grouped
 *   Vietnamese relations with explanatory tooltips.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ExternalLink,
  Info,
  Maximize2,
  Network,
  Search,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge, Button, Icon } from "../components/ui";
import { api } from "../services/api";
import type { GraphData, GraphNode, GraphNodeDetail } from "../types/research";
import {
  getGraphNodeTypeLabel,
  getGraphRelationMeta,
  getSourceTypeLabel,
} from "../utils/labels";

type ForceGraphComponent = React.ComponentType<Record<string, unknown>>;

interface ForceGraphHandle {
  zoom?: (k?: number, ms?: number) => number;
  zoomToFit?: (ms?: number, px?: number) => void;
  centerAt?: (x?: number, y?: number, ms?: number) => void;
  d3Force?: (name: string) => { strength?: (v: number) => unknown; distance?: (v: number) => unknown } | undefined;
}

interface PositionedNode extends GraphNode {
  x?: number;
  y?: number;
}

type NodeKind = "Concept" | "Source" | "Author" | "Finding";

const NODE_STYLE_MAP: Record<NodeKind, { color: string; label: string }> = {
  Concept: { color: "#0F766E", label: "Khái niệm" },
  Source: { color: "#2563EB", label: "Nguồn" },
  Author: { color: "#D97706", label: "Tác giả" },
  Finding: { color: "#BE185D", label: "Phát hiện" },
};

const FILTER_OPTIONS: readonly { id: string; label: string }[] = [
  { id: "all", label: "Tất cả" },
  { id: "Source", label: "Nguồn" },
  { id: "Concept", label: "Khái niệm" },
  { id: "Author", label: "Tác giả" },
  { id: "Finding", label: "Phát hiện" },
] as const;

function normalizeNodeKind(label: string): NodeKind {
  if (label === "Paper" || label === "Source") return "Source";
  if (label === "Concept") return "Concept";
  if (label === "Author") return "Author";
  if (label === "Finding") return "Finding";
  return "Concept";
}

function getNodeDisplayTitle(node: GraphNode): string {
  const props = node.properties || {};
  const candidate = props.title || props.name || props.claim || props.ref_id || node.label;
  return String(candidate);
}

function getNodeDescription(node: GraphNode): string | null {
  const props = node.properties || {};
  if (typeof props.description === "string" && props.description.trim()) {
    return props.description.trim();
  }
  if (node.label === "Finding" && typeof props.evidence === "string" && props.evidence.trim()) {
    return props.evidence.trim();
  }
  return null;
}

function endpointId(ep: unknown): string {
  if (typeof ep === "string") return ep;
  if (ep && typeof ep === "object" && "id" in ep) {
    return String((ep as { id: unknown }).id);
  }
  return "";
}

function ShapeGlyph({ kind, size = 12 }: { kind: NodeKind; size?: number }) {
  const color = NODE_STYLE_MAP[kind].color;
  return (
    <svg width={size} height={size} viewBox="0 0 14 14" aria-hidden="true">
      {kind === "Concept" && <circle cx="7" cy="7" r="5" fill={color} />}
      {kind === "Source" && <rect x="2" y="2" width="10" height="10" rx="2.5" fill={color} />}
      {kind === "Author" && <polygon points="7,1.5 12.5,7 7,12.5 1.5,7" fill={color} />}
      {kind === "Finding" && (
        <circle cx="7" cy="7" r="4.5" fill="#FFFFFF" stroke={color} strokeWidth="2.4" />
      )}
    </svg>
  );
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r);
  ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r);
  ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y);
  ctx.closePath();
}

export default function KnowledgeGraph() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const stageRef = useRef<HTMLDivElement | null>(null);
  const graphRef = useRef<ForceGraphHandle | null>(null);
  const didAutoFitRef = useRef(false);

  const [stageSize, setStageSize] = useState<{ width: number; height: number }>({
    width: 800,
    height: 520,
  });
  const [graphData, setGraphData] = useState<GraphData>({
    enabled: true,
    nodes: [],
    links: [],
  });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [hoveredNodeId, setHoveredNodeId] = useState<string | null>(null);
  const [nodeDetail, setNodeDetail] = useState<GraphNodeDetail | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [filterType, setFilterType] = useState<string>("all");
  const [GraphComponent, setGraphComponent] = useState<ForceGraphComponent | null>(null);

  useEffect(() => {
    void import("react-force-graph-2d").then((mod) => {
      setGraphComponent(() => mod.default as unknown as ForceGraphComponent);
    });
  }, []);

  // Measure canvas stage container dynamically (works cleanly from 360px to 1440px+)
  useEffect(() => {
    const el = stageRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setStageSize({ width: Math.floor(rect.width), height: Math.floor(rect.height) });
      }
    };
    updateSize();
    const observer = new ResizeObserver(updateSize);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;
    didAutoFitRef.current = false;

    const fetchGraph = async () => {
      setIsLoading(true);
      setError(null);
      setSelectedNode(null);
      setNodeDetail(null);
      try {
        const data = await api.getKnowledgeGraph(sessionId);
        if (!cancelled) {
          setGraphData(data);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Không thể kết nối Neo4j Knowledge Graph."
          );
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

  // Filter nodes & retain only valid links between visible endpoints
  const filteredData = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    const nodes = graphData.nodes.filter((n) => {
      const normalized = normalizeNodeKind(n.label);
      const matchesFilter = filterType === "all" || normalized === filterType;
      if (!matchesFilter) return false;
      if (!q) return true;
      const hay = `${getNodeDisplayTitle(n)} ${getGraphNodeTypeLabel(n.label)} ${JSON.stringify(
        n.properties || {}
      )}`.toLowerCase();
      return hay.includes(q);
    });
    const visibleIds = new Set(nodes.map((n) => n.id));
    const links = graphData.links
      .map((l) => ({
        source: endpointId(l.source),
        target: endpointId(l.target),
        type: l.type,
      }))
      .filter((l) => l.source && l.target && visibleIds.has(l.source) && visibleIds.has(l.target));
    return { nodes, links };
  }, [graphData, searchTerm, filterType]);

  // Precompute degree & 1-hop adjacency for sizing + focus dimming
  const { degreeById, adjacencyById, nodeById } = useMemo(() => {
    const deg = new Map<string, number>();
    const adj = new Map<string, Set<string>>();
    const byId = new Map<string, GraphNode>();

    for (const n of filteredData.nodes) {
      deg.set(n.id, 0);
      adj.set(n.id, new Set([n.id]));
      byId.set(n.id, n);
    }
    for (const l of filteredData.links) {
      deg.set(l.source, (deg.get(l.source) ?? 0) + 1);
      deg.set(l.target, (deg.get(l.target) ?? 0) + 1);
      adj.get(l.source)?.add(l.target);
      adj.get(l.target)?.add(l.source);
    }
    return { degreeById: deg, adjacencyById: adj, nodeById: byId };
  }, [filteredData]);

  const countsByKind = useMemo(() => {
    const counts: Record<NodeKind, number> = { Concept: 0, Source: 0, Author: 0, Finding: 0 };
    for (const n of filteredData.nodes) {
      counts[normalizeNodeKind(n.label)] += 1;
    }
    return counts;
  }, [filteredData.nodes]);

  const selectNodeByObject = useCallback(async (node: GraphNode) => {
    setSelectedNode(node);
    setNodeDetail(null);
    if (!node?.id) return;
    try {
      const detail = await api.getGraphNodeDetail(node.id, sessionId);
      if (detail.enabled && detail.node) {
        setNodeDetail(detail);
      }
    } catch {
      // Fall back smoothly to client-side neighborhood computed from graphData
    }
  }, [sessionId]);

  const handleNodeClick = useCallback(
    (rawNode: unknown) => {
      const node = rawNode as PositionedNode;
      void selectNodeByObject(node);
    },
    [selectNodeByObject]
  );

  const handleFitView = useCallback(() => {
    graphRef.current?.zoomToFit?.(350, 56);
  }, []);

  const handleZoomBy = useCallback((factor: number) => {
    const current = graphRef.current?.zoom?.();
    const next = typeof current === "number" && current > 0 ? current * factor : factor;
    graphRef.current?.zoom?.(Math.max(0.3, Math.min(8, next)), 240);
  }, []);

  // Tune repulsion and link distance so components stay well-proportioned without flying apart
  useEffect(() => {
    const fg = graphRef.current;
    if (!fg?.d3Force || filteredData.nodes.length === 0) return;
    const charge = fg.d3Force("charge");
    charge?.strength?.(-150);
    const link = fg.d3Force("link");
    link?.distance?.(56);
    const timer = window.setTimeout(() => {
      graphRef.current?.zoomToFit?.(240, 64);
    }, 550);
    return () => window.clearTimeout(timer);
  }, [GraphComponent, filteredData]);

  const activeFocusId = selectedNode?.id ?? hoveredNodeId;
  const activeNeighborhood = activeFocusId ? adjacencyById.get(activeFocusId) : null;

  const getNodeRadius = useCallback(
    (id: string) => {
      const deg = degreeById.get(id) ?? 0;
      return 3.8 + Math.min(4.2, Math.sqrt(deg) * 1.45);
    },
    [degreeById]
  );

  // Custom canvas renderer: colorblind-safe shapes, degree sizing, dimming, crisp screen-space labels
  const renderNodeCanvas = useCallback(
    (rawNode: unknown, ctx: CanvasRenderingContext2D, globalScale: number) => {
      const node = rawNode as PositionedNode;
      if (typeof node.x !== "number" || typeof node.y !== "number") return;

      const kind = normalizeNodeKind(node.label);
      const color = NODE_STYLE_MAP[kind].color;
      const radius = getNodeRadius(node.id);
      const isSelected = selectedNode?.id === node.id;
      const isHovered = hoveredNodeId === node.id;
      const isNeighbor = Boolean(activeNeighborhood && activeNeighborhood.has(node.id));
      const isDimmed = Boolean(activeNeighborhood && !isNeighbor);
      const scale = Math.max(0.4, globalScale);

      ctx.save();
      ctx.globalAlpha = isDimmed ? 0.16 : 1;

      // Subtle selection ring
      if (isSelected) {
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius + 3.5 / scale, 0, 2 * Math.PI);
        ctx.fillStyle = "rgba(15, 118, 110, 0.16)";
        ctx.fill();
      }

      // Draw distinct geometric shape per node type
      if (kind === "Concept") {
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI);
        ctx.fillStyle = color;
        ctx.fill();
      } else if (kind === "Source") {
        const size = radius * 1.75;
        drawRoundedRect(ctx, node.x - size / 2, node.y - size / 2, size, size, 1.8);
        ctx.fillStyle = color;
        ctx.fill();
      } else if (kind === "Author") {
        const r = radius * 1.2;
        ctx.beginPath();
        ctx.moveTo(node.x, node.y - r);
        ctx.lineTo(node.x + r, node.y);
        ctx.lineTo(node.x, node.y + r);
        ctx.lineTo(node.x - r, node.y);
        ctx.closePath();
        ctx.fillStyle = color;
        ctx.fill();
      } else {
        // Finding: hollow ring
        ctx.beginPath();
        ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI);
        ctx.fillStyle = "#FFFFFF";
        ctx.fill();
        ctx.lineWidth = Math.max(1.2, 2.2 / scale);
        ctx.strokeStyle = color;
        ctx.stroke();
      }

      // Render crisp screen-space label ONLY when zoomed in enough, hovered, or selected (never overlapping!)
      const showLabel =
        isSelected ||
        isHovered ||
        (!activeNeighborhood && scale >= 1.55) ||
        (activeNeighborhood && isNeighbor && scale >= 1.9);

      if (showLabel && !isDimmed) {
        const rawTitle = getNodeDisplayTitle(node);
        const label = rawTitle.length > 26 ? `${rawTitle.slice(0, 25)}…` : rawTitle;
        const screenPx = isSelected || isHovered ? 12.5 : 11;
        const fontSize = screenPx / scale;
        ctx.font = `${isSelected || isHovered ? 600 : 500} ${fontSize}px "Inter Variable", system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "bottom";

        const labelY = node.y - radius - 4 / scale;
        ctx.lineWidth = 3 / scale;
        ctx.lineJoin = "round";
        ctx.strokeStyle = "rgba(255, 255, 255, 0.94)";
        ctx.strokeText(label, node.x, labelY);
        ctx.fillStyle = isSelected || isHovered ? "#1C1917" : "#57534E";
        ctx.fillText(label, node.x, labelY);
      }

      ctx.restore();
    },
    [activeNeighborhood, getNodeRadius, hoveredNodeId, selectedNode]
  );

  const renderPointerArea = useCallback(
    (rawNode: unknown, paintColor: string, ctx: CanvasRenderingContext2D) => {
      const node = rawNode as PositionedNode;
      if (typeof node.x !== "number" || typeof node.y !== "number") return;
      const radius = getNodeRadius(node.id) + 5;
      ctx.fillStyle = paintColor;
      ctx.beginPath();
      ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI);
      ctx.fill();
    },
    [getNodeRadius]
  );

  const getLinkColor = useCallback(
    (rawLink: unknown) => {
      const link = rawLink as { source: unknown; target: unknown };
      if (!activeFocusId) return "rgba(120, 113, 108, 0.35)";
      const s = endpointId(link.source);
      const t = endpointId(link.target);
      if (s === activeFocusId || t === activeFocusId) {
        return "rgba(68, 64, 60, 0.85)";
      }
      return "rgba(168, 162, 158, 0.14)";
    },
    [activeFocusId]
  );

  const getLinkWidth = useCallback(
    (rawLink: unknown) => {
      const link = rawLink as { source: unknown; target: unknown };
      if (!activeFocusId) return 1.1;
      const s = endpointId(link.source);
      const t = endpointId(link.target);
      return s === activeFocusId || t === activeFocusId ? 1.8 : 0.8;
    },
    [activeFocusId]
  );

  // Build grouped neighbor relations (using live Neo4j detail if loaded, else local graph fallback)
  const groupedNeighbors = useMemo(() => {
    if (!selectedNode) return [];

    type NeighborEntry = { id: string; label: string; relationship: string; title: string };
    const entries: NeighborEntry[] = [];

    if (nodeDetail && nodeDetail.neighbors.length > 0) {
      for (const nb of nodeDetail.neighbors) {
        entries.push({
          id: nb.id,
          label: nb.label,
          relationship: nb.relationship,
          title: String(
            nb.properties?.title || nb.properties?.name || nb.properties?.claim || nb.label
          ),
        });
      }
    } else {
      for (const l of graphData.links) {
        const s = endpointId(l.source);
        const t = endpointId(l.target);
        if (s === selectedNode.id || t === selectedNode.id) {
          const otherId = s === selectedNode.id ? t : s;
          const other = graphData.nodes.find((n) => n.id === otherId);
          if (other) {
            entries.push({
              id: other.id,
              label: other.label,
              relationship: l.type,
              title: getNodeDisplayTitle(other),
            });
          }
        }
      }
    }

    const byRel = new Map<string, NeighborEntry[]>();
    for (const item of entries) {
      const list = byRel.get(item.relationship) || [];
      if (!list.some((x) => x.id === item.id)) {
        list.push(item);
        byRel.set(item.relationship, list);
      }
    }

    return Array.from(byRel.entries()).map(([relType, items]) => ({
      relType,
      meta: getGraphRelationMeta(relType),
      items,
    }));
  }, [graphData.links, graphData.nodes, nodeDetail, selectedNode]);

  const totalNeighborCount = useMemo(
    () => groupedNeighbors.reduce((sum, g) => sum + g.items.length, 0),
    [groupedNeighbors]
  );

  // Clean Vietnamese metadata entries for the selected node (excluding noisy internal IDs)
  const selectedNodeMetaRows = useMemo(() => {
    if (!selectedNode) return [];
    const props = selectedNode.properties || {};
    const rows: { key: string; label: string; value: string; isUrl?: boolean; isMono?: boolean }[] =
      [];

    if (props.ref_id) {
      rows.push({ key: "ref_id", label: "Mã trích dẫn", value: String(props.ref_id), isMono: true });
    }
    if (props.source_type) {
      rows.push({
        key: "source_type",
        label: "Loại nguồn",
        value: getSourceTypeLabel(String(props.source_type)),
      });
    }
    if (props.year) {
      rows.push({ key: "year", label: "Năm xuất bản", value: String(props.year), isMono: true });
    }
    if (typeof props.citation_count === "number") {
      rows.push({
        key: "citation_count",
        label: "Số trích dẫn",
        value: props.citation_count.toLocaleString("vi-VN"),
        isMono: true,
      });
    }
    if (typeof props.confidence === "number") {
      rows.push({
        key: "confidence",
        label: "Độ tin cậy",
        value: `${Math.round(props.confidence * 100)}%`,
        isMono: true,
      });
    }
    if (typeof props.doi === "string" && props.doi.trim()) {
      rows.push({ key: "doi", label: "DOI", value: props.doi.trim(), isMono: true });
    }
    if (typeof props.url === "string" && props.url.trim()) {
      rows.push({ key: "url", label: "Nguồn gốc", value: props.url.trim(), isUrl: true });
    }
    return rows;
  }, [selectedNode]);

  const selectedKind = selectedNode ? normalizeNodeKind(selectedNode.label) : null;
  const selectedDescription = selectedNode ? getNodeDescription(selectedNode) : null;
  const hasActiveFilters = filterType !== "all" || searchTerm.trim() !== "";

  return (
    <div className="knowledge-graph-page mws-graph-page">
      {/* Header + Filter Pills + Search */}
      <header className="mws-graph-header">
        <div className="mws-graph-heading">
          <div className="mws-graph-title-row">
            <h1 className="mws-graph-title">Đồ thị tri thức</h1>
            {sessionId && (
              <Link
                to={`/report/${sessionId}`}
                className="mws-btn mws-btn--ghost mws-btn--sm"
              >
                <Icon icon={ArrowLeft} size={14} />
                Quay lại báo cáo
              </Link>
            )}
          </div>
          <p className="mws-graph-subtitle">
            Bấm vào một nút để xem chi tiết thuộc tính và các liên kết liên quan.
          </p>
        </div>

        <div className="mws-graph-controls">
          <div className="mws-graph-search">
            <span className="mws-graph-search-icon">
              <Icon icon={Search} size={14} />
            </span>
            <input
              type="text"
              placeholder="Tìm kiếm nút (khái niệm, tác giả, bài báo)..."
              aria-label="Tìm kiếm nút trên đồ thị"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="mws-graph-search-input"
            />
          </div>

          <div className="mws-graph-filters" role="group" aria-label="Lọc loại nút">
            {FILTER_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`mws-filter-chip ${filterType === opt.id ? "is-active" : ""}`}
                aria-pressed={filterType === opt.id}
                onClick={() => setFilterType(opt.id)}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* 2-Column Viewport Workspace: Canvas Card + Detail Panel */}
      <div className="mws-graph-workspace">
        <section className="mws-graph-canvas-card" aria-label="Vùng hiển thị đồ thị tri thức">
          <div className="graph-canvas mws-graph-stage" ref={stageRef}>
            {isLoading ? (
              <div className="mws-graph-state">
                <Icon icon={Network} size={24} />
                <h2>Đang tải đồ thị tri thức</h2>
                <p>Đang đồng bộ các thực thể và quan hệ từ phiên khảo sát…</p>
              </div>
            ) : error ? (
              <div className="mws-graph-state graph-error" role="alert">
                <Icon icon={AlertTriangle} size={24} />
                <h2>Không thể tải Đồ thị Tri thức</h2>
                <p>{error}</p>
                {sessionId && (
                  <Link
                    to={`/report/${sessionId}`}
                    className="mws-btn mws-btn--primary mws-btn--sm"
                  >
                    Quay lại xem Báo cáo
                  </Link>
                )}
              </div>
            ) : !graphData.enabled ? (
              <div className="mws-graph-state">
                <Icon icon={Info} size={24} />
                <h2>Đồ thị tri thức Neo4j đang tắt</h2>
                <p>
                  Cấu hình <code>ENABLE_NEO4J=false</code> đang được bật. Báo cáo khảo sát và toàn
                  bộ trích dẫn vẫn hoạt động đầy đủ theo kiến trúc pluggable.
                </p>
                {sessionId && (
                  <Link
                    to={`/report/${sessionId}`}
                    className="mws-btn mws-btn--primary mws-btn--sm"
                  >
                    Xem Báo cáo khảo sát
                  </Link>
                )}
              </div>
            ) : filteredData.nodes.length === 0 ? (
              <div className="mws-graph-state">
                <Icon icon={Info} size={24} />
                <h2>
                  {hasActiveFilters
                    ? "Không tìm thấy nút khớp bộ lọc"
                    : "Chưa có nút nào trong đồ thị phiên này"}
                </h2>
                <p>
                  {hasActiveFilters
                    ? "Thử xóa từ khóa tìm kiếm hoặc chọn lại bộ lọc Tất cả."
                    : "Chạy phiên với Neo4j được bật để xem các mối liên kết giữa nguồn và khái niệm."}
                </p>
                {hasActiveFilters && (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setSearchTerm("");
                      setFilterType("all");
                    }}
                  >
                    Xóa bộ lọc
                  </Button>
                )}
              </div>
            ) : (
              <>
                <div className="mws-graph-zoom-controls" aria-label="Điều khiển thu phóng đồ thị">
                  <Button
                    variant="ghost"
                    size="sm"
                    iconOnly
                    onClick={() => handleZoomBy(1.35)}
                    title="Phóng to"
                    aria-label="Phóng to"
                  >
                    <Icon icon={ZoomIn} size={15} />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    iconOnly
                    onClick={() => handleZoomBy(0.74)}
                    title="Thu nhỏ"
                    aria-label="Thu nhỏ"
                  >
                    <Icon icon={ZoomOut} size={15} />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    iconOnly
                    onClick={handleFitView}
                    title="Căn giữa toàn đồ thị"
                    aria-label="Căn giữa toàn đồ thị"
                  >
                    <Icon icon={Maximize2} size={14} />
                  </Button>
                </div>

                {GraphComponent && (
                  <GraphComponent
                    ref={graphRef}
                    width={stageSize.width}
                    height={stageSize.height}
                    graphData={filteredData}
                    backgroundColor="#FFFFFF"
                    nodeCanvasObject={renderNodeCanvas}
                    nodePointerAreaPaint={renderPointerArea}
                    nodeLabel={(node: GraphNode) =>
                      `${getGraphNodeTypeLabel(node.label)}: ${getNodeDisplayTitle(node)}`
                    }
                    onNodeClick={handleNodeClick}
                    onNodeHover={(node: GraphNode | null) => setHoveredNodeId(node?.id ?? null)}
                    onBackgroundClick={() => {
                      setSelectedNode(null);
                      setNodeDetail(null);
                    }}
                    linkColor={getLinkColor}
                    linkWidth={getLinkWidth}
                    linkDirectionalArrowLength={4}
                    linkDirectionalArrowRelPos={0.78}
                    linkLabel={(link: { type?: string }) =>
                      link.type ? getGraphRelationMeta(link.type).label : ""
                    }
                    cooldownTicks={60}
                    onEngineStop={() => {
                      if (!didAutoFitRef.current) {
                        didAutoFitRef.current = true;
                        graphRef.current?.zoomToFit?.(240, 64);
                      }
                    }}
                  />
                )}
              </>
            )}
          </div>

          {/* Bottom Shape + Color Legend */}
          <footer className="mws-graph-legend" aria-label="Chú giải loại nút">
            <div className="mws-graph-legend-items">
              {(["Concept", "Source", "Author", "Finding"] as const).map((kind) => (
                <span key={kind} className="mws-legend-item">
                  <ShapeGlyph kind={kind} size={12} />
                  <span>{NODE_STYLE_MAP[kind].label}</span>
                </span>
              ))}
            </div>
            <span className="mws-graph-legend-stats">
              {filteredData.nodes.length} nút · {filteredData.links.length} liên kết
            </span>
          </footer>
        </section>

        {/* Right Detail Panel */}
        <aside className="mws-graph-detail" aria-label="Chi tiết nút đồ thị">
          {selectedNode && selectedKind ? (
            <>
              <header className="mws-detail-head">
                <span className="mws-detail-type-pill">
                  <ShapeGlyph kind={selectedKind} size={11} />
                  <span>{NODE_STYLE_MAP[selectedKind].label}</span>
                </span>
                <Button
                  variant="ghost"
                  size="sm"
                  iconOnly
                  onClick={() => {
                    setSelectedNode(null);
                    setNodeDetail(null);
                  }}
                  aria-label="Đóng chi tiết nút"
                >
                  <Icon icon={X} size={14} />
                </Button>
              </header>

              <div className="mws-detail-scroll">
                <h2 className="mws-detail-title">{getNodeDisplayTitle(selectedNode)}</h2>

                {selectedDescription && (
                  <p className="mws-detail-desc">{selectedDescription}</p>
                )}

                {selectedNodeMetaRows.length > 0 && (
                  <div className="mws-detail-props">
                    {selectedNodeMetaRows.map((row) => (
                      <div key={row.key} className="mws-detail-prop-row">
                        <span className="mws-detail-prop-key">{row.label}</span>
                        {row.isUrl ? (
                          <a
                            href={row.value}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="mws-detail-url"
                          >
                            <span>{row.value}</span>
                            <Icon icon={ExternalLink} size={12} />
                          </a>
                        ) : (
                          <span
                            className={`mws-detail-prop-val ${
                              row.isMono ? "mws-detail-prop-val--mono" : ""
                            }`}
                          >
                            {row.value}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                <section className="mws-relations-section">
                  <h3 className="mws-relations-heading">Liên kết ({totalNeighborCount})</h3>

                  {groupedNeighbors.length === 0 ? (
                    <p className="mws-detail-desc">
                      Nút này chưa có liên kết trực tiếp nào trong đồ thị phiên.
                    </p>
                  ) : (
                    groupedNeighbors.map((group) => (
                      <div key={group.relType} className="mws-rel-group">
                        <span className="mws-rel-group-label" title={group.meta.tooltip}>
                          {group.meta.label} ({group.items.length})
                        </span>
                        <ul className="mws-rel-list">
                          {group.items.map((nb) => {
                            const targetNode =
                              nodeById.get(nb.id) ||
                              graphData.nodes.find((n) => n.id === nb.id);
                            return (
                              <li key={`${group.relType}-${nb.id}`} className="mws-rel-item">
                                <button
                                  type="button"
                                  className="mws-rel-btn"
                                  onClick={() => {
                                    if (targetNode) {
                                      void selectNodeByObject(targetNode);
                                    }
                                  }}
                                >
                                  <span className="mws-rel-target">{nb.title}</span>
                                  <Badge tone="neutral" title={group.meta.tooltip}>
                                    {group.meta.label}
                                  </Badge>
                                </button>
                              </li>
                            );
                          })}
                        </ul>
                      </div>
                    ))
                  )}
                </section>
              </div>
            </>
          ) : (
            <div className="mws-detail-idle">
              <div className="mws-detail-idle-head">
                <span className="mws-detail-idle-title">Tổng quan đồ thị</span>
                <p className="mws-detail-idle-sub">
                  Bấm vào một nút trên đồ thị hoặc chọn bên dưới để xem chi tiết thuộc tính và các
                  mối liên kết.
                </p>
              </div>

              {filteredData.nodes.length > 0 && (
                <>
                  <div className="mws-detail-breakdown">
                    {(["Concept", "Source", "Author", "Finding"] as const).map((kind) => (
                      <button
                        key={kind}
                        type="button"
                        className={`mws-breakdown-cell ${filterType === kind ? "is-active" : ""}`}
                        onClick={() =>
                          setFilterType((prev) => (prev === kind ? "all" : kind))
                        }
                      >
                        <span className="mws-legend-item">
                          <ShapeGlyph kind={kind} size={11} />
                          <span>{NODE_STYLE_MAP[kind].label}</span>
                        </span>
                        <strong>{countsByKind[kind]}</strong>
                      </button>
                    ))}
                  </div>

                  <div className="mws-quick-nodes">
                    <span className="mws-rel-group-label">
                      Thực thể nổi bật ({filteredData.nodes.length})
                    </span>
                    <ul className="mws-rel-list">
                      {[...filteredData.nodes]
                        .sort((a, b) => (degreeById.get(b.id) ?? 0) - (degreeById.get(a.id) ?? 0))
                        .slice(0, 12)
                        .map((node) => {
                          const kind = normalizeNodeKind(node.label);
                          const deg = degreeById.get(node.id) ?? 0;
                          return (
                            <li key={node.id} className="mws-rel-item">
                              <button
                                type="button"
                                className="mws-rel-btn"
                                onClick={() => void selectNodeByObject(node)}
                              >
                                <span className="mws-quick-node-left">
                                  <ShapeGlyph kind={kind} size={11} />
                                  <span className="mws-rel-target">
                                    {getNodeDisplayTitle(node)}
                                  </span>
                                </span>
                                <span className="mws-quick-node-deg">{deg}</span>
                              </button>
                            </li>
                          );
                        })}
                    </ul>
                  </div>
                </>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
