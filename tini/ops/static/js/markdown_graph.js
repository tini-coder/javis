// tini dashboard — markdown knowledge graph (Spec 030).
// Pure client-side folder traversal, link extraction, and interactive SVG force graph.
// Shared global scope (no modules). Order: static/README.md.

let activeVaultFiles = [];
let activeVaultGraph = null;
let selectedVaultNodeId = null;
let vaultFilterQuery = "";
let vaultZoomState = { x: 0, y: 0, k: 1 };
let vaultAnimationId = null;
let vaultZoomAnimationId = null;
let vaultBrainWaves = [];
let vaultActiveFolder = null;
let vaultFolderHues = new Map();
let vaultNextHue = 15;

// Exclude patterns for local folder traversal
const VAULT_EXCLUDE_DIR_NAMES = new Set([
  ".git", ".obsidian", ".trash", "node_modules", ".venv", "__pycache__", ".github", ".claude"
]);
const VAULT_MD_EXTS = [".md", ".markdown"];

function isMarkdownFilename(name) {
  const lower = (name || "").toLowerCase();
  return VAULT_MD_EXTS.some(ext => lower.endsWith(ext));
}

function getVaultFolderColor(folderStr) {
  if (!folderStr || folderStr === "root") {
    return {
      fill: "var(--surface)",
      stroke: "var(--line)",
      activeStroke: "var(--ink2)"
    };
  }
  const baseFolder = folderStr.split("/")[0];
  let hue = vaultFolderHues.get(baseFolder);
  if (hue === undefined) {
    hue = vaultNextHue;
    vaultFolderHues.set(baseFolder, hue);
    vaultNextHue = (vaultNextHue + 137.5) % 360;
  }
  return {
    fill: `hsl(${hue}, 70%, 55%)`,
    stroke: `hsl(${hue}, 70%, 40%)`,       // Darker tone for normal stroke
    activeStroke: `hsl(${hue}, 90%, 75%)`  // Brighter tone for neighbor/highlight
  };
}

// --- 1. Markdown Link Extraction ---
function extractMarkdownLinks(content) {
  if (!content) return [];
  // Strip fenced code blocks and inline code
  const stripped = content
    .replace(/```[\s\S]*?```/g, "")
    .replace(/~~~[\s\S]*?~~~/g, "")
    .replace(/`[^`\n]*`/g, "");
  const links = [];

  // Wiki-link: [[Target]] | [[Target|alias]] | [[Target#heading]] | [[Target#heading|alias]]
  const wikiRe = /\[\[([^\]|#]+?)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]/g;
  let m;
  while ((m = wikiRe.exec(stripped)) !== null) {
    const rawTarget = m[1].trim();
    if (rawTarget) {
      links.push({ kind: "wikilink", raw: m[0], target: rawTarget });
    }
  }

  // Markdown link: [text](url)
  const mdRe = /(!?)\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(([^)\s]+?)(?:\s+"[^"]*")?\)/g;
  while ((m = mdRe.exec(stripped)) !== null) {
    if (m[1] === "!") continue; // Skip images
    const url = m[3].trim();
    if (!url) continue;
    if (/^(?:https?:|mailto:|ftp:|file:|tel:|#)/i.test(url)) continue;
    const clean = url.split("#")[0].split("?")[0];
    if (!clean) continue;
    links.push({ kind: "mdlink", raw: m[0], target: clean });
  }

  return links;
}

// --- 2. Path Resolution ---
function buildMarkdownPathIndex(allPaths) {
  const exact = Object.create(null);
  const byBase = Object.create(null);
  const markdownByStem = Object.create(null);

  (allPaths || []).forEach(path => {
    const lower = path.toLowerCase();
    if (exact[lower] === undefined) exact[lower] = path;
    const base = lower.split("/").pop();
    if (byBase[base] === undefined) byBase[base] = path;
    const stemMatch = base.match(/^(.*)\.(?:md|markdown)$/);
    if (stemMatch && markdownByStem[stemMatch[1]] === undefined) {
      markdownByStem[stemMatch[1]] = path;
    }
  });

  return { exact, byBase, markdownByStem, allPaths };
}

function resolveMarkdownLink(rawTarget, fromPath, pathIndex, kind) {
  if (!rawTarget) return null;
  const exact = pathIndex.exact;
  const byBase = pathIndex.byBase;
  const byStem = pathIndex.markdownByStem;

  function findExact(candidate) {
    const c = candidate.toLowerCase();
    return exact[c] || null;
  }

  function findWithMd(candidate) {
    const hit = findExact(candidate);
    if (hit) return hit;
    if (!/\.(md|markdown)$/i.test(candidate)) {
      return findExact(candidate + ".md") || findExact(candidate + ".markdown");
    }
    return null;
  }

  // 1. For standard markdown links, resolve relative to fromPath first
  if (kind === "mdlink") {
    const cleanTarget = rawTarget.split("#")[0].split("?")[0];
    let resolved = "";
    if (cleanTarget.startsWith("/")) {
      resolved = cleanTarget.slice(1);
    } else {
      const fromDir = fromPath.includes("/")
        ? fromPath.split("/").slice(0, -1).join("/")
        : "";
      const parts = (fromDir ? fromDir.split("/") : []).concat(cleanTarget.split("/"));
      const out = [];
      for (const p of parts) {
        if (p === "" || p === ".") continue;
        if (p === "..") { out.pop(); continue; }
        out.push(p);
      }
      resolved = out.join("/");
    }
    const direct = findWithMd(resolved);
    if (direct) return direct;
  }

  // 2. Basename or stem fallback (both for wikilink and unresolved relative link)
  const baseName = rawTarget.split("#")[0].split("?")[0].split("/").pop().toLowerCase();
  if (!baseName) return null;

  if (byBase[baseName]) return byBase[baseName];
  if (byBase[baseName + ".md"]) return byBase[baseName + ".md"];
  if (byBase[baseName + ".markdown"]) return byBase[baseName + ".markdown"];
  if (byStem[baseName]) return byStem[baseName];

  return null;
}

// --- 3. Build Graph Model ---
function buildVaultGraphModel(files) {
  const mdFiles = files.filter(f => isMarkdownFilename(f.path));
  const allPaths = mdFiles.map(f => f.path);
  const pathIndex = buildMarkdownPathIndex(allPaths);

  const nodeMap = new Map();
  mdFiles.forEach(file => {
    const parts = file.path.split("/");
    const filename = parts.pop();
    const folder = parts.join("/") || "root";
    nodeMap.set(file.path, {
      id: file.path,
      name: filename,
      path: file.path,
      folder: folder,
      content: file.content || "",
      size: file.size || (file.content ? file.content.length : 0),
      inbound: [],
      outbound: [],
      dependencies: [],
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      degree: 0
    });
  });

  const links = [];
  const edgeSet = new Set();

  mdFiles.forEach(file => {
    const sourceNode = nodeMap.get(file.path);
    if (!sourceNode || !file.content) return;

    const rawLinks = extractMarkdownLinks(file.content);
    rawLinks.forEach(item => {
      const resolvedPath = resolveMarkdownLink(item.target, file.path, pathIndex, item.kind);
      sourceNode.dependencies.push({
        kind: item.kind,
        raw: item.raw,
        target: item.target,
        resolved: resolvedPath
      });

      if (resolvedPath && resolvedPath !== file.path && nodeMap.has(resolvedPath)) {
        const edgeKey = `${file.path}=>${resolvedPath}`;
        if (!edgeSet.has(edgeKey)) {
          edgeSet.add(edgeKey);
          links.push({
            source: file.path,
            target: resolvedPath,
            kind: item.kind,
            raw: item.raw
          });
          sourceNode.outbound.push(resolvedPath);
          const targetNode = nodeMap.get(resolvedPath);
          if (targetNode) targetNode.inbound.push(file.path);
        }
      }
    });
  });

  const nodes = Array.from(nodeMap.values());
  nodes.forEach(n => {
    n.degree = n.inbound.length + n.outbound.length;
  });

  return { nodes, links, pathIndex, count: nodes.length, linkCount: links.length };
}

// --- 4. Local Folder Traversal ---
async function readAllEntriesFromDirectory(dirHandle, pathPrefix = "") {
  const result = [];
  for await (const entry of dirHandle.values()) {
    if (VAULT_EXCLUDE_DIR_NAMES.has(entry.name)) continue;
    const itemPath = pathPrefix ? `${pathPrefix}/${entry.name}` : entry.name;
    if (entry.kind === "directory") {
      const children = await readAllEntriesFromDirectory(entry, itemPath);
      result.push(...children);
    } else if (entry.kind === "file") {
      if (isMarkdownFilename(entry.name)) {
        try {
          const file = await entry.getFile();
          if (file.size <= 2 * 1024 * 1024) { // Limit 2MB
            const content = await file.text();
            result.push({ path: itemPath, name: entry.name, content: content, size: file.size });
          }
        } catch (e) {
          console.warn("Failed to read file", itemPath, e);
        }
      }
    }
  }
  return result;
}

async function openLocalVaultFolder() {
  if (window.showDirectoryPicker) {
    try {
      const dirHandle = await window.showDirectoryPicker();
      await saveVaultDirectoryHandle(dirHandle);
      const files = await readAllEntriesFromDirectory(dirHandle);
      if (!files.length) {
        alert("No markdown files found in the chosen directory.");
        return;
      }
      activeVaultFiles = files;
      activeVaultGraph = buildVaultGraphModel(files);
      selectedVaultNodeId = null;
      knowledgeViewMode = "vault";
      const knowledgeContainer = document.getElementById("knowledge-sources-container");
      if (knowledgeContainer) knowledgeContainer.innerHTML = renderKnowledgeHTML();
      const overviewContainer = document.getElementById("crm-overview-container");
      if (overviewContainer) {
        overviewContainer.innerHTML = renderCrmOverviewHTML();
        if (typeof renderVaultGraphCanvas === "function") renderVaultGraphCanvas();
      }
    } catch (err) {
      if (err.name !== "AbortError") {
        console.error("Directory picker error:", err);
        alert("Unable to open folder: " + (err.message || err));
      }
    }
  } else {
    // Fallback: input file
    const input = document.getElementById("vault-folder-input");
    if (input) {
      input.value = "";
      input.click();
    }
  }
}

async function handleVaultFolderInput(event) {
  const fileList = event.target.files;
  if (!fileList || !fileList.length) return;

  const collected = [];
  for (let i = 0; i < fileList.length; i++) {
    const f = fileList[i];
    const path = f.webkitRelativePath || f.name;
    const parts = path.split("/");
    const isExcluded = parts.some(p => VAULT_EXCLUDE_DIR_NAMES.has(p));
    if (isExcluded) continue;
    if (isMarkdownFilename(f.name) && f.size <= 2 * 1024 * 1024) {
      try {
        const text = await f.text();
        collected.push({ path: path, name: f.name, content: text, size: f.size });
      } catch (e) {
        console.warn("Could not read file", path, e);
      }
    }
  }

  if (!collected.length) {
    alert("No markdown files found in the chosen directory.");
    return;
  }

  activeVaultFiles = collected;
  activeVaultGraph = buildVaultGraphModel(collected);
  selectedVaultNodeId = null;
  knowledgeViewMode = "vault";
  const knowledgeContainer = document.getElementById("knowledge-sources-container");
  if (knowledgeContainer) knowledgeContainer.innerHTML = renderKnowledgeHTML();
  const overviewContainer = document.getElementById("crm-overview-container");
  if (overviewContainer) {
    overviewContainer.innerHTML = renderCrmOverviewHTML();
    if (typeof renderVaultGraphCanvas === "function") renderVaultGraphCanvas();
  }
}

function setVaultFilter(query) {
  vaultFilterQuery = query || "";
  if (document.querySelector(".vault-svg")) {
    applyVaultFiltersAndSelection();
  } else {
    renderVaultGraphCanvas();
  }
}

function animateVaultZoomTo(targetX, targetY, targetK) {
  if (vaultZoomAnimationId) cancelAnimationFrame(vaultZoomAnimationId);
  const startX = vaultZoomState.x;
  const startY = vaultZoomState.y;
  const startK = vaultZoomState.k;
  const startTime = performance.now();
  const duration = 400; // ms

  function frame(time) {
    const elapsed = time - startTime;
    let t = elapsed / duration;
    if (t >= 1) {
      vaultZoomState.x = targetX;
      vaultZoomState.y = targetY;
      vaultZoomState.k = targetK;
      applyVaultTransform();
      vaultZoomAnimationId = null;
      return;
    }
    // Ease out cubic
    t = 1 - Math.pow(1 - t, 3);
    vaultZoomState.x = startX + (targetX - startX) * t;
    vaultZoomState.y = startY + (targetY - startY) * t;
    vaultZoomState.k = startK + (targetK - startK) * t;
    applyVaultTransform();
    vaultZoomAnimationId = requestAnimationFrame(frame);
  }
  vaultZoomAnimationId = requestAnimationFrame(frame);
}

function selectVaultNode(nodeId) {
  selectedVaultNodeId = nodeId;
  
  if (activeVaultGraph && nodeId) {
    const node = activeVaultGraph.nodes.find(n => n.id === nodeId);
    if (node) {
      const container = document.getElementById("vault-graph-svg-container");
      const cw = container ? (container.clientWidth || 900) : 900;
      const ch = 640;
      const targetK = 1.4; 
      const targetX = cw / 2 - node.x * targetK;
      const targetY = ch / 2 - node.y * targetK;
      animateVaultZoomTo(targetX, targetY, targetK);
    }
  }

  if (document.querySelector(".vault-svg")) {
    applyVaultFiltersAndSelection();
  } else {
    renderVaultGraphCanvas();
  }
  renderVaultDrawer();
}

function closeVaultDrawer() {
  selectedVaultNodeId = null;
  if (document.querySelector(".vault-svg")) {
    applyVaultFiltersAndSelection();
  } else {
    renderVaultGraphCanvas();
  }
  const drawer = document.getElementById("vault-inspector-drawer");
  if (drawer) drawer.style.display = "none";
}

async function importVaultNoteToKnowledge(nodeId) {
  if (!activeVaultGraph) return;
  const node = activeVaultGraph.nodes.find(n => n.id === nodeId);
  if (!node) return;

  const form = new FormData();
  const blob = new Blob([node.content], { type: "text/markdown" });
  form.append("file", blob, node.name);
  form.append("group_id", "");
  form.append("expires_at", "");

  const response = await fetch("/api/knowledge/sources", {
    method: "POST",
    body: form
  });
  const data = await response.json();
  if (!response.ok) {
    alert(data.error || "Failed to import note into knowledge");
    return;
  }
  alert(`Note "${node.name}" successfully imported into Tini Knowledge Sources.`);
  await loadKnowledgeData();
}

// --- 5. Interactive SVG Graph Layout & Simulation ---
function stepVaultSimulation(nodes, links, width, height, k, alpha = 1.0) {
  const nodeById = new Map(nodes.map(n => [n.id, n]));

  // 1. Repulsion between all node pairs
  for (let i = 0; i < nodes.length; i++) {
    for (let j = i + 1; j < nodes.length; j++) {
      const u = nodes[i];
      const v = nodes[j];
      let dx = v.x - u.x;
      let dy = v.y - u.y;
      let dist = Math.sqrt(dx * dx + dy * dy) || 1;
      if (dist < 15) dist = 15; // cap minimum distance to prevent explosion
      if (dist > 350) continue;
      const force = ((k * k) / dist) * alpha;
      const fx = (dx / dist) * force;
      const fy = (dy / dist) * force;
      u.vx -= fx;
      u.vy -= fy;
      v.vx += fx;
      v.vy += fy;
    }
  }

  // 2. Attraction along edges
  for (let i = 0; i < links.length; i++) {
    const link = links[i];
    const src = nodeById.get(link.source);
    const dst = nodeById.get(link.target);
    if (!src || !dst) continue;
    let dx = dst.x - src.x;
    let dy = dst.y - src.y;
    let dist = Math.sqrt(dx * dx + dy * dy) || 1;
    if (dist < 10) dist = 10;
    const force = ((dist * dist) / k) * alpha;
    const fx = (dx / dist) * force * 0.25;
    const fy = (dy / dist) * force * 0.25;
    src.vx += fx;
    src.vy += fy;
    dst.vx -= fx;
    dst.vy -= fy;
  }

  // 3. Center gravity & Galaxy Orbital Motion
  for (let i = 0; i < nodes.length; i++) {
    const u = nodes[i];
    
    // Freeze selected node or actively dragged node
    if (u.id === selectedVaultNodeId || u === draggedVaultNode) {
      u.vx = 0;
      u.vy = 0;
      continue;
    }

    const dx = width / 2 - u.x;
    const dy = height / 2 - u.y;
    
    // Gravity to center
    u.vx += dx * 0.03 * alpha;
    u.vy += dy * 0.03 * alpha;

    // Galaxy orbital force (tangential rotation) - much gentler for smooth, slow drift
    u.vx += dy * 0.0002;
    u.vy -= dx * 0.0002;

    // Dampen velocity and update position
    const damping = 0.75; // Even higher damping for smoother glide
    u.x += Math.max(-8, Math.min(8, u.vx * damping));
    u.y += Math.max(-8, Math.min(8, u.vy * damping));
    u.vx *= 0.1; // More friction
    u.vy *= 0.1;
  }
}

function runSimpleForceSimulation(nodes, links, width, height, iterations = 80) {
  const k = Math.sqrt((width * height) / Math.max(1, nodes.length)) * 0.75;
  const radius = Math.min(width, height) * 0.38;
  nodes.forEach((n, idx) => {
    if (!n.x && !n.y) {
      const angle = (idx / nodes.length) * 2 * Math.PI;
      n.x = width / 2 + radius * Math.cos(angle) + (Math.random() - 0.5) * 20;
      n.y = height / 2 + radius * Math.sin(angle) + (Math.random() - 0.5) * 20;
    }
  });

  for (let iter = 0; iter < iterations; iter++) {
    const alpha = 1.0 - (iter / iterations); // Simulated annealing: cool down over time
    stepVaultSimulation(nodes, links, width, height, k, Math.max(0.05, alpha));
  }
}

function startVaultGalaxyAnimation(width, height) {
  if (vaultAnimationId) cancelAnimationFrame(vaultAnimationId);
  const { nodes, links } = activeVaultGraph;
  const k = Math.sqrt((width * height) / Math.max(1, nodes.length)) * 0.75;
  
  function frame() {
    if (!document.getElementById("vault-graph-svg-container")) {
      vaultAnimationId = null;
      return;
    }

    if (!selectedVaultNodeId) {
      const now = performance.now();
      // Randomly spawn brain waves if under limit
      if (Math.random() < 0.04 && vaultBrainWaves.length < 5 && links.length > 0) {
        const randomLink = links[Math.floor(Math.random() * links.length)];
        const edgeKey = randomLink.source + "||" + randomLink.target;
        if (!vaultBrainWaves.find(w => w.key === edgeKey)) {
           vaultBrainWaves.push({ key: edgeKey, expires: now + 2000 + Math.random() * 2500 });
        }
      }
      vaultBrainWaves = vaultBrainWaves.filter(w => w.expires > now);
    } else {
      vaultBrainWaves = [];
    }

    // Very weak forces for idle galaxy movement, for super smooth drift
    stepVaultSimulation(nodes, links, width, height, k, 0.008);
    updateVaultGraphDOMPositions();
    vaultAnimationId = requestAnimationFrame(frame);
  }
  vaultAnimationId = requestAnimationFrame(frame);
}

function updateVaultGraphDOMPositions() {
  if (!activeVaultGraph) return;
  const nodeById = new Map(activeVaultGraph.nodes.map(n => [n.id, n]));

  const allEdges = document.querySelectorAll('.vault-edge, .vault-edge-flow');
  for (let i = 0; i < allEdges.length; i++) {
    const el = allEdges[i];
    const isFlow = el.classList.contains("vault-edge-flow");
    const srcId = el.getAttribute(isFlow ? 'data-flow-source' : 'data-source');
    const tgtId = el.getAttribute(isFlow ? 'data-flow-target' : 'data-target');
    const src = nodeById.get(srcId);
    const tgt = nodeById.get(tgtId);
    if (src && tgt) {
      el.setAttribute("x1", src.x.toFixed(1));
      el.setAttribute("y1", src.y.toFixed(1));
      el.setAttribute("x2", tgt.x.toFixed(1));
      el.setAttribute("y2", tgt.y.toFixed(1));

      if (isFlow && !selectedVaultNodeId) {
        const edgeKey = srcId + "||" + tgtId;
        const isWave = vaultBrainWaves.some(w => w.key === edgeKey);
        const currentOp = el.getAttribute("opacity");
        const targetOp = isWave ? "0.85" : "0";
        if (currentOp !== targetOp) {
          el.setAttribute("opacity", targetOp);
        }
      }
    }
  }

  const allNodes = document.querySelectorAll('.vault-node-group');
  for (let i = 0; i < allNodes.length; i++) {
    const el = allNodes[i];
    const n = nodeById.get(el.getAttribute('data-node-id'));
    if (n) {
      const circle = el.querySelector('circle');
      if (circle) {
        circle.setAttribute("cx", n.x.toFixed(1));
        circle.setAttribute("cy", n.y.toFixed(1));
      }
      const text = el.querySelector('text');
      if (text) {
        const r = parseFloat(circle ? circle.getAttribute("r") : 10) || 10;
        text.setAttribute("x", n.x.toFixed(1));
        text.setAttribute("y", (n.y + r + 12).toFixed(1));
      }
    }
  }
}

let isPanningVault = false;
let panStartPointer = { x: 0, y: 0 };
let panStartOffset = { x: 0, y: 0 };
let draggedVaultNode = null;
let draggedNodeStartPos = { x: 0, y: 0 };
let draggedPointerStart = { x: 0, y: 0 };
let hasDraggedNodeMoved = false;

function applyVaultTransform() {
  const g = document.getElementById("vault-viewport-group");
  if (g) {
    g.setAttribute("transform", `translate(${vaultZoomState.x.toFixed(1)},${vaultZoomState.y.toFixed(1)}) scale(${vaultZoomState.k.toFixed(3)})`);
  }
}

function resetVaultZoom() {
  vaultZoomState = { x: 0, y: 0, k: 1 };
  applyVaultTransform();
}

function zoomVaultAtPoint(factor, px, py) {
  const oldK = vaultZoomState.k;
  const newK = Math.max(0.15, Math.min(5.0, oldK * factor));
  const ratio = newK / oldK;
  vaultZoomState.x = px - (px - vaultZoomState.x) * ratio;
  vaultZoomState.y = py - (py - vaultZoomState.y) * ratio;
  vaultZoomState.k = newK;
  applyVaultTransform();
}

function zoomVaultGraph(factor) {
  const container = document.getElementById("vault-graph-svg-container");
  const cx = container ? (container.clientWidth || 900) / 2 : 450;
  const cy = container ? 270 : 270;
  zoomVaultAtPoint(factor, cx, cy);
}

function safeEscapeSelector(val) {
  return String(val || "").replace(/["\\]/g, "\\$&");
}

function applyVaultFiltersAndSelection() {
  if (!activeVaultGraph) return;
  const { nodes, links } = activeVaultGraph;
  const query = (vaultFilterQuery || "").trim().toLowerCase();
  
  const neighborSet = new Set();
  if (selectedVaultNodeId) {
    neighborSet.add(selectedVaultNodeId);
    links.forEach(l => {
      if (l.source === selectedVaultNodeId) neighborSet.add(l.target);
      if (l.target === selectedVaultNodeId) neighborSet.add(l.source);
    });
  }

  links.forEach(l => {
    const isConnected = selectedVaultNodeId &&
      (l.source === selectedVaultNodeId || l.target === selectedVaultNodeId);
    const isDimmed = selectedVaultNodeId && !isConnected;

    // Use source node's tone for active connections to make them look like energy flowing out
    const srcNode = activeVaultGraph.nodes.find(n => n.id === l.source);
    const edgeActiveColor = (srcNode && srcNode.folder !== "root") ? getVaultFolderColor(srcNode.folder).activeStroke : "var(--accent)";

    const strokeColor = isConnected ? edgeActiveColor : "var(--line)";
    const strokeWidth = isConnected ? 1.5 : 1;
    // Reduce opacity of the solid base line when active so the dots pop
    const opacity = isDimmed ? 0.05 : (isConnected ? 0.2 : 0.45);
    
    const flowColor = edgeActiveColor; // Always use bright tone for dots so brain waves are visible
    const flowWidth = isConnected ? 2.5 : 1.4;
    // Keep dots at full opacity 1 when active, otherwise 0
    const flowOpacity = isDimmed ? 0.05 : (isConnected ? 1 : 0);

    const edge = document.querySelector(`line.vault-edge[data-source="${safeEscapeSelector(l.source)}"][data-target="${safeEscapeSelector(l.target)}"]`);
    if (edge) {
      edge.setAttribute("stroke", strokeColor);
      edge.setAttribute("stroke-width", strokeWidth);
      edge.setAttribute("opacity", opacity);
      edge.setAttribute("marker-end", isConnected ? "" : "url(#vault-arrow)"); // Hide marker on active so dots are the only direction cue
    }
    const flow = document.querySelector(`line.vault-edge-flow[data-flow-source="${safeEscapeSelector(l.source)}"][data-flow-target="${safeEscapeSelector(l.target)}"]`);
    if (flow) {
      flow.setAttribute("stroke", flowColor);
      flow.setAttribute("stroke-width", flowWidth);
      flow.setAttribute("opacity", flowOpacity);
      flow.style.transition = "opacity 0.6s ease";
    }
  });

  nodes.forEach(n => {
    const isSelected = n.id === selectedVaultNodeId;
    const isNeighbor = neighborSet.has(n.id);
    const matchesQuery = !query || n.name.toLowerCase().includes(query) || n.path.toLowerCase().includes(query);
    const matchesFolder = !vaultActiveFolder || n.folder.split("/")[0] === vaultActiveFolder;

    let opacity = 1;
    if (selectedVaultNodeId && !isNeighbor && !isSelected) opacity = 0.2;
    if ((query && !matchesQuery) || !matchesFolder) opacity = 0.15;

    const colors = getVaultFolderColor(n.folder);
    const fillColor = isSelected ? colors.fill : (n.degree > 0 ? colors.fill : "var(--panel)");
    
    // Stroke uses the same tone: white if selected, bright tone if neighbor, dark tone if idle
    const strokeColor = isSelected ? "#fff" : (isNeighbor ? colors.activeStroke : colors.stroke);
    const strokeWidth = isSelected ? 2.5 : (isNeighbor ? 2 : 1);
    
    const nodeGroup = document.querySelector(`.vault-node-group[data-node-id="${safeEscapeSelector(n.id)}"]`);
    if (nodeGroup) {
      nodeGroup.style.opacity = opacity;
      const circle = nodeGroup.querySelector("circle");
      if (circle) {
        circle.setAttribute("fill", fillColor);
        circle.setAttribute("stroke", strokeColor);
        circle.setAttribute("stroke-width", strokeWidth);
      }
      const text = nodeGroup.querySelector("text");
      if (text) {
        text.setAttribute("font-weight", isSelected ? "bold" : "normal");
        const showLabel = n.degree > 1 || isSelected || isNeighbor || nodes.length < 30;
        text.style.display = showLabel ? "block" : "none";
      }
    }
  });
}

function toggleVaultActiveFolder(folder) {
  if (vaultActiveFolder === folder) {
    vaultActiveFolder = null;
  } else {
    vaultActiveFolder = folder;
  }
  const btns = document.querySelectorAll('.vault-folder-btn');
  btns.forEach(btn => {
    const btnFolder = btn.getAttribute('data-folder');
    if (btnFolder === vaultActiveFolder || (btnFolder === "" && vaultActiveFolder === null)) {
      btn.style.backgroundColor = btn.style.borderColor;
      btn.style.color = '#fff';
    } else {
      btn.style.backgroundColor = 'transparent';
      btn.style.color = btn.style.borderColor;
    }
  });

  if (document.querySelector(".vault-svg")) {
    applyVaultFiltersAndSelection();
  } else {
    renderVaultGraphCanvas();
  }

  if (vaultActiveFolder && activeVaultGraph) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    let found = false;
    activeVaultGraph.nodes.forEach(n => {
      if (n.folder && n.folder.split("/")[0] === vaultActiveFolder) {
        if (n.x < minX) minX = n.x;
        if (n.x > maxX) maxX = n.x;
        if (n.y < minY) minY = n.y;
        if (n.y > maxY) maxY = n.y;
        found = true;
      }
    });

    if (found) {
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      const w = maxX - minX;
      const h = maxY - minY;
      
      const container = document.getElementById("vault-graph-svg-container");
      const cw = container ? (container.clientWidth || 900) : 900;
      const ch = 640;
      
      // Calculate target scale to fit the bounding box with padding
      const pad = 120;
      let targetK = Math.min((cw - pad) / Math.max(1, w), (ch - pad) / Math.max(1, h));
      if (targetK > 1.8) targetK = 1.8;
      if (targetK < 0.2) targetK = 0.2;
      
      const targetX = cw / 2 - cx * targetK;
      const targetY = ch / 2 - cy * targetK;
      animateVaultZoomTo(targetX, targetY, targetK);
    }
  } else if (!vaultActiveFolder) {
    // optional: zoom out to fit all if untoggled
    const container = document.getElementById("vault-graph-svg-container");
    const cw = container ? (container.clientWidth || 900) : 900;
    const ch = 640;
    animateVaultZoomTo(cw / 2, ch / 2, 1.0); // Simple reset to center
  }
}

function attachVaultContainerEvents(container) {
  if (!container || container._hasVaultEvents) return;
  container._hasVaultEvents = true;

  // Trackpad pinch-to-zoom & mouse wheel zoom (with focal point zooming)
  container.addEventListener("wheel", function(e) {
    e.preventDefault();
    const rect = container.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;

    let factor = 1.0;
    if (e.ctrlKey) {
      // Trackpad pinch gesture
      factor = Math.exp(-e.deltaY * 0.015);
    } else {
      // Two-finger scroll or wheel
      factor = e.deltaY < 0 ? 1.08 : 0.92;
    }
    zoomVaultAtPoint(factor, px, py);
  }, { passive: false });

  // Pointer down (background pan or node drag)
  container.addEventListener("pointerdown", function(e) {
    const nodeEl = e.target.closest(".vault-node-group");
    if (nodeEl) {
      const nodeId = nodeEl.getAttribute("data-node-id");
      if (nodeId && activeVaultGraph) {
        const node = activeVaultGraph.nodes.find(n => n.id === nodeId);
        if (node) {
          draggedVaultNode = node;
          hasDraggedNodeMoved = false;
          draggedPointerStart = { x: e.clientX, y: e.clientY };
          draggedNodeStartPos = { x: node.x, y: node.y };
          container.classList.add("dragging-node");
          if (container.setPointerCapture) container.setPointerCapture(e.pointerId);
          return;
        }
      }
    }

    // Canvas panning
    isPanningVault = true;
    panStartPointer = { x: e.clientX, y: e.clientY };
    panStartOffset = { x: vaultZoomState.x, y: vaultZoomState.y };
    container.classList.add("grabbing");
    if (container.setPointerCapture) container.setPointerCapture(e.pointerId);
  });

  // Pointer move
  container.addEventListener("pointermove", function(e) {
    if (draggedVaultNode) {
      const dx = (e.clientX - draggedPointerStart.x) / vaultZoomState.k;
      const dy = (e.clientY - draggedPointerStart.y) / vaultZoomState.k;
      if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
        hasDraggedNodeMoved = true;
      }
      draggedVaultNode.x = draggedNodeStartPos.x + dx;
      draggedVaultNode.y = draggedNodeStartPos.y + dy;
      return;
    }

    if (isPanningVault) {
      const dx = e.clientX - panStartPointer.x;
      const dy = e.clientY - panStartPointer.y;
      vaultZoomState.x = panStartOffset.x + dx;
      vaultZoomState.y = panStartOffset.y + dy;
      applyVaultTransform();
    }
  });

  // Pointer up/cancel
  const endDrag = function(e) {
    if (draggedVaultNode) {
      if (!hasDraggedNodeMoved) {
        selectVaultNode(draggedVaultNode.id);
      }
      draggedVaultNode = null;
      container.classList.remove("dragging-node");
    }
    if (isPanningVault) {
      // Check if it was just a click without moving
      const dx = e.clientX - panStartPointer.x;
      const dy = e.clientY - panStartPointer.y;
      if (Math.abs(dx) < 3 && Math.abs(dy) < 3) {
        // Clicked on empty space: deselect
        if (selectedVaultNodeId) {
          selectedVaultNodeId = null;
          applyVaultFiltersAndSelection();
          renderVaultDrawer();
        }
      }
      isPanningVault = false;
      container.classList.remove("grabbing");
    }
  };

  container.addEventListener("pointerup", endDrag);
  container.addEventListener("pointercancel", endDrag);
}

function renderVaultGraphCanvas() {
  const container = document.getElementById("vault-graph-svg-container");
  if (!container || !activeVaultGraph) return;

  const width = container.clientWidth || 900;
  const height = 640;
  const { nodes, links } = activeVaultGraph;

  // If SVG already exists, we only update filters, because animation loop is active
  if (container.querySelector(".vault-svg")) {
    applyVaultFiltersAndSelection();
    return;
  }

  // Run initial relaxation
  runSimpleForceSimulation(nodes, links, width, height, 120);

  // Set initial zoom state for pop-out effect
  vaultZoomState.x = width / 2;
  vaultZoomState.y = height / 2;
  vaultZoomState.k = 0.01;

  const nodeById = new Map(nodes.map(n => [n.id, n]));

  // Render edges
  const edgeSvg = links.map(l => {
    const src = nodeById.get(l.source);
    const dst = nodeById.get(l.target);
    if (!src || !dst) return "";
    return `
      <g class="vault-edge-group">
        <line class="vault-edge" data-source="${esc(l.source)}" data-target="${esc(l.target)}"
          x1="${src.x.toFixed(1)}" y1="${src.y.toFixed(1)}"
          x2="${dst.x.toFixed(1)}" y2="${dst.y.toFixed(1)}"
          stroke="var(--line)" stroke-width="1" opacity="0.45"
          marker-end="url(#vault-arrow)"/>
        <line class="vault-edge-flow" data-flow-source="${esc(l.source)}" data-flow-target="${esc(l.target)}"
          x1="${src.x.toFixed(1)}" y1="${src.y.toFixed(1)}"
          x2="${dst.x.toFixed(1)}" y2="${dst.y.toFixed(1)}"
          stroke="var(--accent-soft)" stroke-width="1.4" opacity="0" style="transition: opacity 0.6s ease"/>
      </g>
    `;
  }).join("");

  // Render nodes
  const nodeSvg = nodes.map(n => {
    const r = Math.min(22, Math.max(6, 6 + n.degree * 2));
    const label = n.name.replace(/\.(md|markdown)$/i, "");
    const colors = getVaultFolderColor(n.folder);
    // initial state, real state will be set by applyVaultFiltersAndSelection
    return `<g class="vault-node-group" data-node-id="${esc(n.id)}" style="cursor:pointer;opacity:1">
      <circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="${r}"
        fill="${colors.fill}" stroke="${colors.stroke}" stroke-width="1"/>
      <text x="${n.x.toFixed(1)}" y="${(n.y + r + 12).toFixed(1)}"
        text-anchor="middle" font-size="11" fill="var(--fg)" font-weight="normal" style="display:none">${esc(label)}</text>
      <title>${esc(n.path)} (${n.inbound.length} in, ${n.outbound.length} out)</title>
    </g>`;
  }).join("");

  const transform = `translate(${vaultZoomState.x.toFixed(1)},${vaultZoomState.y.toFixed(1)}) scale(${vaultZoomState.k.toFixed(3)})`;

  container.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" class="vault-svg" style="width:100%;height:${height}px;background:var(--bg)">
      <defs>
        <marker id="vault-arrow" viewBox="0 0 10 10" refX="16" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0 1 L9 5 L0 9 z" fill="var(--line)"/>
        </marker>
        <marker id="vault-arrow-active" viewBox="0 0 10 10" refX="16" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M0 1 L9 5 L0 9 z" fill="var(--accent)"/>
        </marker>
      </defs>
      <g id="vault-viewport-group" transform="${transform}">
        ${edgeSvg}
        ${nodeSvg}
      </g>
    </svg>
  `;

  attachVaultContainerEvents(container);
  applyVaultFiltersAndSelection();
  startVaultGalaxyAnimation(width, height);
  
  // Trigger pop-out animation
  animateVaultZoomTo(0, 0, 1.0);
}

function renderVaultDrawer() {
  const drawer = document.getElementById("vault-inspector-drawer");
  if (!drawer) return;
  
  if (!activeVaultGraph || !selectedVaultNodeId) {
    drawer.style.display = "none";
    return;
  }

  const node = activeVaultGraph.nodes.find(n => n.id === selectedVaultNodeId);
  if (!node) {
    drawer.style.display = "none";
    return;
  }

  drawer.style.display = "block";
  drawer.innerHTML = `
    <div class="vault-drawer-panel">
      <div class="connmodal-head">
        <div class="connmodal-title">
          <h3>${esc(node.name)}</h3>
          <div class="meta">${esc(node.path)} · ${(node.size / 1024).toFixed(1)} KB</div>
        </div>
        <button class="connmodal-close" type="button" onclick="closeVaultDrawer()" aria-label="Close">Close</button>
      </div>

      <div class="vault-drawer-content" style="margin-top: 16px">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px">
          <b style="font-size:14px;">Note Content</b>
          <button class="save" type="button" onclick="importVaultNoteToKnowledge('${esc(node.id)}')" style="padding: 6px 12px; font-size: 11px;">Import to Knowledge Base</button>
        </div>
        <pre class="vault-note-pre">${esc(node.content.slice(0, 3000))}${node.content.length > 3000 ? "\n\n... (truncated preview)" : ""}</pre>
      </div>
    </div>
  `;
}

function renderVaultViewHTML() {
  if (!activeVaultGraph || !activeVaultGraph.nodes.length) {
    return `
      <div class="card empty" style="padding:48px 24px;text-align:center;border:none;background:transparent;box-shadow:none;">
        <h3 style="margin:0 0 8px">No folder selected</h3>
        <p class="meta" style="margin-bottom:16px">Open a local markdown folder or Obsidian vault to view its inter-connected note graph.</p>
        <div style="display:flex;gap:12px;justify-content:center;">
          <button class="save" type="button" onclick="openLocalVaultFolder()" style="display:inline-flex;align-items:center;">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin-right:6px"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg>
            Select Folder
          </button>
          <button class="save ghost" type="button" id="vault-restore-btn" onclick="restoreVaultFolderWithPrompt()" style="display:none;align-items:center;">
            Restore Previous
          </button>
        </div>
      </div>
    `;
  }

  const { count, linkCount, nodes } = activeVaultGraph;
  
  const folderCounts = new Map();
  nodes.forEach(n => {
    if (n.folder && n.folder !== "root") {
      const top = n.folder.split("/")[0];
      folderCounts.set(top, (folderCounts.get(top) || 0) + 1);
    }
  });

  const folderBtns = Array.from(folderCounts.keys()).sort().map(folder => {
    const count = folderCounts.get(folder);
    const color = getVaultFolderColor(folder).stroke;
    const isActive = folder === vaultActiveFolder;
    const bg = isActive ? color : "transparent";
    const fg = isActive ? "#fff" : color;
    return `<button class="vault-folder-btn" data-folder="${esc(folder)}" onclick="toggleVaultActiveFolder('${esc(folder)}')" style="background:${bg}; border: 1px solid ${color}; color: ${fg}; border-radius: 6px; padding: 2px 10px; font-size: 11px; font-weight: 600; cursor: pointer; transition: all 0.2s;">${esc(folder)} <span style="opacity:0.8; margin-left:4px; font-size:10px;">${count}</span></button>`;
  });
  
  const isAllActive = !vaultActiveFolder;
  const allColor = "#4b5563"; // neutral dark gray for 'All'
  const allBg = isAllActive ? allColor : "transparent";
  const allFg = isAllActive ? "#fff" : allColor;
  folderBtns.unshift(`<button class="vault-folder-btn" data-folder="" onclick="toggleVaultActiveFolder(null)" style="background:${allBg}; border: 1px solid ${allColor}; color: ${allFg}; border-radius: 6px; padding: 2px 10px; font-size: 11px; font-weight: 600; cursor: pointer; transition: all 0.2s;">All <span style="opacity:0.8; margin-left:4px; font-size:10px;">${nodes.length}</span></button>`);

  const folderBtnsHtml = folderBtns.join("");

  return `
    <div class="vault-shell" style="border: none; background: transparent; overflow: visible;">
      <div style="position: absolute; right: 16px; top: 16px; left: 16px; z-index: 10; display: flex; justify-content: space-between; pointer-events: none;">
        <div style="display: flex; gap: 8px; flex-wrap: wrap; pointer-events: auto; align-items: flex-start; margin-right: 40px;">
          ${folderBtnsHtml}
        </div>
        <div style="pointer-events: auto;">
          <button type="button" onclick="openLocalVaultFolder()" style="background:transparent; border:none; cursor:pointer; padding: 4px; display: flex; align-items: center; justify-content: center; border-radius: 6px; transition: background 0.2s; color: #6b7280;" title="Settings">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="3"></circle>
              <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path>
            </svg>
          </button>
        </div>
      </div>

      <div id="vault-graph-svg-container" class="vault-graph-container"></div>
      <div id="vault-inspector-drawer" class="vault-inspector-drawer" style="display:none"></div>
    </div>
  `;
}

// --- IndexedDB for Vault Folder ---
async function getVaultDB() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("TiniVaultDB", 1);
    request.onupgradeneeded = e => {
      e.target.result.createObjectStore("handles");
    };
    request.onsuccess = e => resolve(e.target.result);
    request.onerror = () => reject(request.error);
  });
}

async function saveVaultDirectoryHandle(handle) {
  try {
    const db = await getVaultDB();
    const tx = db.transaction("handles", "readwrite");
    tx.objectStore("handles").put(handle, "vaultDirHandle");
    return new Promise(resolve => { tx.oncomplete = resolve; });
  } catch (e) { console.warn("Failed to save vault handle", e); }
}

async function loadVaultDirectoryHandle() {
  try {
    const db = await getVaultDB();
    return new Promise(resolve => {
      const tx = db.transaction("handles", "readonly");
      const req = tx.objectStore("handles").get("vaultDirHandle");
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    });
  } catch (e) { return null; }
}

async function tryRestoreVaultFolder() {
  if (!window.showDirectoryPicker) return;
  const handle = await loadVaultDirectoryHandle();
  if (handle) {
    try {
      const perms = await handle.queryPermission({ mode: 'read' });
      if (perms === 'granted') {
        const files = await readAllEntriesFromDirectory(handle);
        if (files.length) {
          activeVaultFiles = files;
          activeVaultGraph = buildVaultGraphModel(files);
          selectedVaultNodeId = null;
          knowledgeViewMode = "vault";
          const kC = document.getElementById("knowledge-sources-container");
          if (kC) kC.innerHTML = renderKnowledgeHTML();
          const oC = document.getElementById("crm-overview-container");
          if (oC) { oC.innerHTML = renderCrmOverviewHTML(); if (typeof renderVaultGraphCanvas==="function") renderVaultGraphCanvas(); }
        }
      } else {
        const btn = document.getElementById("vault-restore-btn");
        if (btn) btn.style.display = "inline-flex";
      }
    } catch(e) { console.warn("Failed to restore vault", e); }
  }
}

async function restoreVaultFolderWithPrompt() {
  const handle = await loadVaultDirectoryHandle();
  if (!handle) return;
  const perms = await handle.requestPermission({ mode: 'read' });
  if (perms === 'granted') {
    const files = await readAllEntriesFromDirectory(handle);
    if (files.length) {
      activeVaultFiles = files;
      activeVaultGraph = buildVaultGraphModel(files);
      selectedVaultNodeId = null;
      knowledgeViewMode = "vault";
      const kC = document.getElementById("knowledge-sources-container");
      if (kC) kC.innerHTML = renderKnowledgeHTML();
      const oC = document.getElementById("crm-overview-container");
      if (oC) { oC.innerHTML = renderCrmOverviewHTML(); if (typeof renderVaultGraphCanvas==="function") renderVaultGraphCanvas(); }
    }
  }
}

// Attempt silent restore on load
setTimeout(tryRestoreVaultFolder, 100);
