import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Html, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

/* ----------------------------- helpers ----------------------------- */

function hasWebGL() {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
      (canvas.getContext("webgl2") || canvas.getContext("webgl"))
    );
  } catch {
    return false;
  }
}

const PALETTES = {
  light: {
    canvas: "#FBF8F3",
    grid: ["#DDD0BF", "#EBE2D6"],
    ambient: 1.0,
    keyLight: "#FFF6E8",
    fillLight: "#D8BFA6",
    health: {
      healthy: "#6E8B6E",
      degraded: "#C4954F",
      anomalous: "#B98258",
      failed: "#A6544A",
      unknown: "#9C9184",
    },
    edge: { observed: "#B98258", declared: "#8E8173", inferred: "#C9A15E" },
    rootRing: "#A6544A",
    selectedRing: "#302820",
    pulse: "#B98258",
    svgText: "#302820",
    svgMuted: "#8B7E70",
  },
  dark: {
    canvas: "#211F1C",
    grid: ["#3B3630", "#2C2925"],
    ambient: 0.8,
    keyLight: "#FFE9CE",
    fillLight: "#8A6F56",
    health: {
      healthy: "#8FB08D",
      degraded: "#D8B072",
      anomalous: "#D39A6E",
      failed: "#E08A7E",
      unknown: "#A99E91",
    },
    edge: { observed: "#D39A6E", declared: "#B3A594", inferred: "#D8B072" },
    rootRing: "#E08A7E",
    selectedRing: "#EAE1D5",
    pulse: "#D39A6E",
    svgText: "#F2EADF",
    svgMuted: "#B4A797",
  },
};

function edgeFlags(edge) {
  const types = edge.evidence_types || [];
  const evidence = edge.evidence || "";
  const observed =
    edge.observed === true ||
    types.some((t) => t.startsWith("observed")) ||
    evidence.includes("observed");
  const declared =
    edge.declared === true ||
    types.includes("declared_dependency") ||
    evidence.includes("declared");
  const inferred =
    edge.inferred === true ||
    types.includes("inferred") ||
    evidence.includes("inferred");
  return { observed, declared, inferred };
}

function layoutGraph(nodes, edges) {
  const names = nodes.map((n) => n.service);
  const nameSet = new Set(names);
  const incoming = new Map(names.map((n) => [n, 0]));
  const outgoing = new Map(names.map((n) => [n, []]));

  edges.forEach((edge) => {
    if (nameSet.has(edge.source) && nameSet.has(edge.target)) {
      outgoing.get(edge.source).push(edge.target);
      incoming.set(edge.target, (incoming.get(edge.target) || 0) + 1);
    }
  });

  const depth = new Map();
  const roots = names.filter((n) => (incoming.get(n) || 0) === 0);
  const queue = roots.length ? [...roots] : names.slice(0, 1);
  queue.forEach((r) => depth.set(r, 0));

  while (queue.length) {
    const current = queue.shift();
    const currentDepth = depth.get(current) ?? 0;
    for (const next of outgoing.get(current) || []) {
      const candidate = currentDepth + 1;
      if (!depth.has(next) || candidate < depth.get(next)) {
        depth.set(next, candidate);
        queue.push(next);
      }
    }
  }

  names.forEach((n) => {
    if (!depth.has(n)) depth.set(n, 0);
  });

  const layers = new Map();
  names.forEach((n) => {
    const d = depth.get(n);
    if (!layers.has(d)) layers.set(d, []);
    layers.get(d).push(n);
  });

  const maxDepth = Math.max(0, ...depth.values());
  const positions = {};

  [...layers.entries()].forEach(([d, group]) => {
    const x = (d - maxDepth / 2) * 3.4;
    const radius = group.length > 1 ? 1.7 + group.length * 0.22 : 0;
    group.forEach((name, index) => {
      const angle = (index / group.length) * Math.PI * 2;
      positions[name] = [
        x,
        Math.cos(angle) * radius,
        Math.sin(angle) * radius,
      ];
    });
  });

  return positions;
}

/* ----------------------------- 3D scene ----------------------------- */

function FocusController({ controlsRef, focusPosition, resetToken }) {
  const { camera } = useThree();

  useEffect(() => {
    if (!controlsRef.current) return;
    if (focusPosition) {
      controlsRef.current.target.set(...focusPosition);
      camera.position.set(
        focusPosition[0] + 4.5,
        focusPosition[1] + 2.4,
        focusPosition[2] + 4.5
      );
      controlsRef.current.update();
    } else {
      controlsRef.current.target.set(0, 0, 0);
      camera.position.set(7.2, 4.4, 9.2);
      controlsRef.current.update();
    }
  }, [focusPosition, resetToken, camera, controlsRef]);

  return null;
}

function Pulse({ start, end, color }) {
  const ref = useRef();
  const progress = useRef(Math.random());

  useFrame((_, delta) => {
    if (!ref.current) return;
    progress.current = (progress.current + delta * 0.55) % 1;
    const t = progress.current;
    ref.current.position.set(
      start[0] + (end[0] - start[0]) * t,
      start[1] + (end[1] - start[1]) * t,
      start[2] + (end[2] - start[2]) * t
    );
  });

  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.11, 12, 12]} />
      <meshBasicMaterial color={color} />
    </mesh>
  );
}

function ServiceNode({
  node,
  position,
  selected,
  dimmed,
  isRoot,
  palette,
  onSelect,
  onHover,
}) {
  const [hovered, setHovered] = useState(false);
  const meshRef = useRef();
  const ringRef = useRef();
  const color = palette.health[node.health] || palette.health.unknown;
  const radius = isRoot ? 0.5 : 0.38;

  useFrame((state, delta) => {
    if (ringRef.current) {
      ringRef.current.rotation.z += delta * 0.7;
      ringRef.current.rotation.x += delta * 0.25;
    }
    if (meshRef.current && (hovered || selected)) {
      meshRef.current.rotation.y += delta * 0.4;
    } else if (meshRef.current) {
      meshRef.current.rotation.y += delta * 0.08;
    }
  });

  return (
    <group position={position}>
      <mesh
        ref={meshRef}
        scale={hovered || selected ? 1.15 : 1}
        onClick={(event) => {
          event.stopPropagation();
          onSelect?.(node.service);
        }}
        onPointerOver={(event) => {
          event.stopPropagation();
          document.body.style.cursor = "pointer";
          setHovered(true);
          onHover?.(node, event.clientX, event.clientY);
        }}
        onPointerOut={() => {
          document.body.style.cursor = "auto";
          setHovered(false);
          onHover?.(null);
        }}
      >
        <icosahedronGeometry args={[radius, 1]} />
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={isRoot ? 0.85 : hovered ? 0.6 : 0.32}
          roughness={0.32}
          metalness={0.45}
          transparent
          opacity={dimmed ? 0.25 : 1}
        />
      </mesh>

      {isRoot && (
        <mesh ref={ringRef} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.78, 0.03, 12, 48]} />
          <meshBasicMaterial color={palette.rootRing} />
        </mesh>
      )}

      {selected && (
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.66, 0.02, 10, 40]} />
          <meshBasicMaterial color={palette.selectedRing} />
        </mesh>
      )}

      <Html
        center
        position={[0, radius + 0.34, 0]}
        distanceFactor={9}
        style={{ pointerEvents: "none" }}
      >
        <div className={`topo-label ${isRoot ? "root" : ""} ${dimmed ? "dim" : ""}`}>
          <span>{node.service}</span>
          <small>{node.health || "unknown"}</small>
        </div>
      </Html>
    </group>
  );
}

function Scene({
  nodes,
  edges,
  positions,
  selectedService,
  rootCandidate,
  affectedSet,
  showLayers,
  dimmedSet,
  palette,
  onSelectService,
  onHover,
  resetToken,
}) {
  const controlsRef = useRef();
  const focusPosition = selectedService ? positions[selectedService] : null;

  const visibleEdges = edges.filter((edge) => {
    if (!positions[edge.source] || !positions[edge.target]) return false;
    if (dimmedSet.has(edge.source) || dimmedSet.has(edge.target)) return false;
    const flags = edgeFlags(edge);
    return (
      (showLayers.declared && flags.declared) ||
      (showLayers.observed && flags.observed) ||
      (showLayers.inferred && flags.inferred)
    );
  });

  return (
    <>
      <color attach="background" args={[palette.canvas]} />
      <fog attach="fog" args={[palette.canvas, 13, 27]} />
      <ambientLight intensity={palette.ambient} />
      <pointLight position={[6, 6, 8]} intensity={38} color={palette.keyLight} />
      <pointLight position={[-7, -4, 5]} intensity={22} color={palette.fillLight} />

      <gridHelper args={[26, 26, palette.grid[0], palette.grid[1]]} position={[0, -3.2, 0]} />

      <OrbitControls
        ref={controlsRef}
        makeDefault
        enableDamping
        dampingFactor={0.08}
        minDistance={4}
        maxDistance={22}
      />
      <FocusController
        controlsRef={controlsRef}
        focusPosition={focusPosition}
        resetToken={resetToken}
      />

      {visibleEdges.map((edge, index) => {
        const start = positions[edge.source];
        const end = positions[edge.target];
        const flags = edgeFlags(edge);
        const color = flags.observed
          ? palette.edge.observed
          : flags.inferred
            ? palette.edge.inferred
            : palette.edge.declared;
        return (
          <Line
            key={`${edge.source}-${edge.target}-${index}`}
            points={[start, end]}
            color={color}
            lineWidth={flags.observed ? 1.8 : 1.3}
            dashed={!flags.observed}
            dashSize={0.22}
            gapSize={0.16}
            transparent
            opacity={0.78}
          />
        );
      })}

      {rootCandidate &&
        visibleEdges
          .filter(
            (edge) =>
              (edge.source === rootCandidate && affectedSet.has(edge.target)) ||
              (edge.target === rootCandidate && affectedSet.has(edge.source))
          )
          .map((edge, index) => {
            const other = edge.source === rootCandidate ? edge.target : edge.source;
            return (
              <Pulse
                key={`pulse-${index}`}
                start={positions[rootCandidate]}
                end={positions[other]}
                color={palette.pulse}
              />
            );
          })}

      {nodes.map((node) => {
        if (!positions[node.service]) return null;
        return (
          <ServiceNode
            key={node.service}
            node={node}
            position={positions[node.service]}
            selected={selectedService === node.service}
            dimmed={dimmedSet.has(node.service)}
            isRoot={rootCandidate === node.service}
            palette={palette}
            onSelect={(service) =>
              onSelectService(selectedService === service ? null : service)
            }
            onHover={onHover}
          />
        );
      })}
    </>
  );
}

/* ----------------------------- 2D fallback ----------------------------- */

function Topology2D({ nodes, edges, positions, selectedService, rootCandidate, dimmedSet, visibleEdgeFilter, palette, onSelectService }) {
  const width = 820;
  const height = 420;
  const coords = useMemo(() => {
    const result = {};
    const keys = Object.keys(positions);
    const maxX = Math.max(...keys.map((k) => positions[k][0]), 1);
    const minX = Math.min(...keys.map((k) => positions[k][0]), -1);
    keys.forEach((key) => {
      const [x, y] = positions[key];
      result[key] = {
        x: 90 + ((x - minX) / Math.max(maxX - minX, 1)) * (width - 180),
        y: height / 2 + y * 62,
      };
    });
    return result;
  }, [positions]);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="topology-svg" role="img" aria-label="2D service topology fallback">
      <defs>
        <marker id="topoArrow" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto">
          <path d="M0,0 L0,6 L8,3 z" fill={palette.edge.declared} />
        </marker>
      </defs>
      {edges.map((edge, index) => {
        if (!coords[edge.source] || !coords[edge.target]) return null;
        if (dimmedSet.has(edge.source) || dimmedSet.has(edge.target)) return null;
        if (!visibleEdgeFilter(edge)) return null;
        const a = coords[edge.source];
        const b = coords[edge.target];
        const flags = edgeFlags(edge);
        return (
          <line
            key={index}
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke={flags.observed ? palette.edge.observed : flags.inferred ? palette.edge.inferred : palette.edge.declared}
            strokeWidth={flags.observed ? 2.4 : 1.6}
            strokeDasharray={flags.observed ? undefined : "6 5"}
            markerEnd="url(#topoArrow)"
            opacity={0.8}
          />
        );
      })}
      {nodes.map((node) => {
        const point = coords[node.service];
        if (!point) return null;
        const color = palette.health[node.health] || palette.health.unknown;
        return (
          <g
            key={node.service}
            transform={`translate(${point.x}, ${point.y})`}
            onClick={() => onSelectService(node.service)}
            style={{ cursor: "pointer" }}
            opacity={dimmedSet.has(node.service) ? 0.3 : 1}
          >
            {rootCandidate === node.service && (
              <circle r="30" fill="none" stroke={palette.rootRing} strokeWidth="2" strokeDasharray="5 4" />
            )}
            <circle
              r={rootCandidate === node.service ? 20 : 16}
              fill={color}
              fillOpacity="0.24"
              stroke={selectedService === node.service ? palette.selectedRing : color}
              strokeWidth={selectedService === node.service ? 3 : 2}
            />
            <circle r="5" fill={color} />
            <text y="36" textAnchor="middle" fill={palette.svgText} fontSize="11" fontWeight="600">
              {node.service}
            </text>
            <text y="50" textAnchor="middle" fill={palette.svgMuted} fontSize="9">
              {node.health}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/* ----------------------------- inspector ----------------------------- */

function ServiceInspector({ service, node, nodes, edges, anomalies, candidates, incidentId, onClose }) {
  if (!service || !node) {
    return (
      <div className="topo-inspector topo-inspector-empty">
        <span className="eyebrow">SERVICE INSPECTOR</span>
        <p>Select a node to inspect service health, dependencies and evidence.</p>
      </div>
    );
  }

  const upstream = edges
    .filter((e) => e.target === service)
    .map((e) => ({ service: e.source, evidence: e.evidence }));
  const downstream = edges
    .filter((e) => e.source === service)
    .map((e) => ({ service: e.target, evidence: e.evidence }));
  const serviceAnomalies = (anomalies || []).filter((a) => a.service === service).slice(0, 5);
  const candidate = (candidates || []).find((c) => c.service === service);

  return (
    <div className="topo-inspector">
      <div className="topo-inspector-head">
        <div>
          <span className="eyebrow">SERVICE INSPECTOR</span>
          <h3>{service}</h3>
        </div>
        <button type="button" className="tiny-button" onClick={onClose}>Close</button>
      </div>

      <div className="inspector-meta">
        <span className={`health-chip health-${node.health}`}>{node.health || "unknown"}</span>
        <span className="muted-mini">{node.anomaly_count ?? 0} anomalies</span>
        {node.max_severity && <span className="muted-mini">max severity: {node.max_severity}</span>}
        {node.candidate_rank && <span className="muted-mini">candidate rank #{node.candidate_rank}</span>}
      </div>

      {incidentId && <div className="inspector-incident">Incident <code>{incidentId}</code></div>}

      {candidate && (
        <div className="inspector-block">
          <h4>Candidate evidence</h4>
          <p>{candidate.explanation || candidate.hypothesis}</p>
          <div className="score-inline">
            <span>Relative score</span>
            <strong>{candidate.score}</strong>
          </div>
          {(candidate.supporting_evidence || []).slice(0, 3).map((item, i) => (
            <div className="mini-evidence" key={i}>{item}</div>
          ))}
          {(candidate.contradictory_evidence || []).slice(0, 2).map((item, i) => (
            <div className="mini-evidence contradiction" key={i}>{item}</div>
          ))}
        </div>
      )}

      <div className="inspector-grid">
        <div>
          <h4>Upstream callers</h4>
          {upstream.length ? upstream.map((e) => (
            <div className="mini-link" key={`${e.service}-${e.evidence}`}>{e.service} <small>{e.evidence}</small></div>
          )) : <p className="muted-mini">None known</p>}
        </div>
        <div>
          <h4>Downstream dependencies</h4>
          {downstream.length ? downstream.map((e) => (
            <div className="mini-link" key={`${e.service}-${e.evidence}`}>{e.service} <small>{e.evidence}</small></div>
          )) : <p className="muted-mini">None known</p>}
        </div>
      </div>

      <div className="inspector-block">
        <h4>Recent anomalies</h4>
        {serviceAnomalies.length ? serviceAnomalies.map((a, i) => (
          <div className="mini-anomaly" key={i}>
            <span>{a.metric}</span>
            <strong>{a.anomaly_severity || "anomaly"}</strong>
            {typeof a.details?.mean === "number" && <small>mean {a.details.mean.toFixed(3)}</small>}
          </div>
        )) : <p className="muted-mini">No anomalies in the latest analysis.</p>}
      </div>
    </div>
  );
}

/* ----------------------------- main component ----------------------------- */

export default function Topology3D({
  nodes = [],
  edges = [],
  anomalies = [],
  candidates = [],
  incidentId = null,
  rootCandidate = null,
  selectedService: controlledSelected,
  onSelectService: onSelectExternal,
  height = 460,
  compact = false,
  theme = "light",
}) {
  const palette = PALETTES[theme] || PALETTES.light;
  const [webgl, setWebgl] = useState(true);
  const [selectedService, setSelectedService] = useState(controlledSelected || null);
  const [hoverInfo, setHoverInfo] = useState(null);
  const [search, setSearch] = useState("");
  const [healthFilter, setHealthFilter] = useState("all");
  const [showLayers, setShowLayers] = useState({ declared: true, observed: true, inferred: true });
  const [resetToken, setResetToken] = useState(0);
  const [visible, setVisible] = useState(true);
  const containerRef = useRef();

  useEffect(() => {
    setWebgl(hasWebGL());
  }, []);

  useEffect(() => {
    if (controlledSelected !== undefined) setSelectedService(controlledSelected);
  }, [controlledSelected]);

  useEffect(() => {
    if (!containerRef.current || typeof IntersectionObserver === "undefined") return undefined;
    const observer = new IntersectionObserver(
      (entries) => setVisible(entries[0]?.isIntersecting ?? true),
      { threshold: 0.05 }
    );
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  const normalizedNodes = nodes.map((node) => ({
    ...node,
    health: node.health || "unknown",
  }));

  const positions = useMemo(
    () => layoutGraph(normalizedNodes, edges),
    [normalizedNodes, edges]
  );

  const root = rootCandidate || candidates?.[0]?.service || null;
  const affectedSet = useMemo(() => {
    const set = new Set(normalizedNodes.filter((n) => n.health !== "healthy").map((n) => n.service));
    (candidates || []).forEach((c) => set.add(c.service));
    return set;
  }, [normalizedNodes, candidates]);

  const dimmedSet = useMemo(() => {
    const query = search.trim().toLowerCase();
    const dim = new Set();
    normalizedNodes.forEach((node) => {
      const matchesSearch = !query || node.service.toLowerCase().includes(query);
      const matchesHealth = healthFilter === "all" || node.health === healthFilter;
      if (!matchesSearch || !matchesHealth) dim.add(node.service);
    });
    return dim;
  }, [normalizedNodes, search, healthFilter]);

  const visibleEdgeFilter = (edge) => {
    const flags = edgeFlags(edge);
    return (
      (showLayers.declared && flags.declared) ||
      (showLayers.observed && flags.observed) ||
      (showLayers.inferred && flags.inferred)
    );
  };

  const selectService = (service) => {
    setSelectedService(service);
    onSelectExternal?.(service);
  };

  const selectedNode = normalizedNodes.find((n) => n.service === selectedService);

  if (!normalizedNodes.length) {
    return (
      <div className="topo-shell topo-empty">
        <span className="eyebrow">SERVICE TOPOLOGY</span>
        <p>No topology data is available from the backend for this application.</p>
      </div>
    );
  }

  return (
    <div className={`topo-shell ${compact ? "compact" : ""}`}>
      <div className="topo-toolbar">
        <div className="topo-filters">
          <input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search service…"
            aria-label="Search service"
          />
          <select
            value={healthFilter}
            onChange={(event) => setHealthFilter(event.target.value)}
            aria-label="Filter by health"
          >
            <option value="all">All health states</option>
            <option value="healthy">Healthy</option>
            <option value="degraded">Degraded</option>
            <option value="anomalous">Anomalous</option>
            <option value="failed">Failed</option>
            <option value="unknown">Unknown</option>
          </select>
        </div>

        <div className="topo-layer-toggles" role="group" aria-label="Dependency layers">
          {[
            ["declared", "Declared"],
            ["observed", "Observed"],
            ["inferred", "Inferred"],
          ].map(([key, label]) => (
            <button
              type="button"
              key={key}
              className={`layer-toggle ${showLayers[key] ? "on" : ""}`}
              onClick={() => setShowLayers((current) => ({ ...current, [key]: !current[key] }))}
            >
              <span className={`layer-dot ${key}`} />
              {label}
            </button>
          ))}
        </div>

        <div className="topo-actions">
          <button
            type="button"
            className="tiny-button"
            onClick={() => setResetToken((value) => value + 1)}
          >
            Reset camera
          </button>
          <button
            type="button"
            className="tiny-button"
            disabled={!selectedService}
            onClick={() => setResetToken((value) => value + 1)}
          >
            Focus selected
          </button>
        </div>
      </div>

      <div className="topo-body">
        <div className="topo-canvas-wrap" ref={containerRef} style={{ minHeight: height }}>
          {webgl ? (
            <Canvas
              camera={{ position: [7.2, 4.4, 9.2], fov: 45 }}
              frameloop={visible ? "always" : "demand"}
              dpr={[1, 1.75]}
              gl={{ antialias: true, alpha: false }}
              onPointerMissed={() => selectService(null)}
            >
              <Scene
                nodes={normalizedNodes}
                edges={edges}
                positions={positions}
                selectedService={selectedService}
                rootCandidate={root}
                affectedSet={affectedSet}
                showLayers={showLayers}
                dimmedSet={dimmedSet}
                palette={palette}
                onSelectService={selectService}
                onHover={(node, x, y) => setHoverInfo(node ? { node, x, y } : null)}
                resetToken={resetToken}
              />
            </Canvas>
          ) : (
            <Topology2D
              nodes={normalizedNodes}
              edges={edges}
              positions={positions}
              selectedService={selectedService}
              rootCandidate={root}
              dimmedSet={dimmedSet}
              visibleEdgeFilter={visibleEdgeFilter}
              palette={palette}
              onSelectService={selectService}
            />
          )}

          <div className="topo-legend">
            {Object.entries(palette.health).map(([state, color]) => (
              <span key={state}><i style={{ background: color }} />{state}</span>
            ))}
            <span><i className="legend-line observed" />observed</span>
            <span><i className="legend-line declared" />declared</span>
          </div>

          {!webgl && <div className="topo-fallback-note">WebGL unavailable — showing 2D fallback.</div>}

          {hoverInfo && (
            <div className="topo-hover" style={{ left: hoverInfo.x, top: hoverInfo.y }}>
              <strong>{hoverInfo.node.service}</strong>
              <span>{hoverInfo.node.health}</span>
            </div>
          )}

          {root && (
            <div className="topo-root-badge">
              Probable root cause: <strong>{root}</strong>
              {incidentId && <span> · {incidentId}</span>}
            </div>
          )}
        </div>

        <ServiceInspector
          service={selectedService}
          node={selectedNode}
          nodes={normalizedNodes}
          edges={edges}
          anomalies={anomalies}
          candidates={candidates}
          incidentId={incidentId}
          onClose={() => selectService(null)}
        />
      </div>
    </div>
  );
}
