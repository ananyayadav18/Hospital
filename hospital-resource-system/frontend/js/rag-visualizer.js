const RAG = (() => {
  const NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  // resources: [{name}], patients: [{name}], edges: [{from,to,type}],
  // deadlocked: Set of patient names to highlight red.
  function draw(svg, { resources, patients, edges, deadlocked }) {
    svg.innerHTML = "";
    deadlocked = deadlocked || new Set();

    const W = 900, H = 460;
    const resY = 90, patY = 370;
    const positions = {};

    const resSpacing = W / (resources.length + 1);
    resources.forEach((r, i) => {
      positions[r.name] = { x: resSpacing * (i + 1), y: resY, kind: "resource" };
    });
    const patSpacing = W / (patients.length + 1);
    patients.forEach((p, i) => {
      positions[p.name] = { x: patSpacing * (i + 1), y: patY, kind: "patient" };
    });

    // defs: arrowheads
    const defs = el("defs", {});
    ["assign", "request"].forEach(kind => {
      const marker = el("marker", {
        id: `arrow-${kind}`, markerWidth: 8, markerHeight: 8,
        refX: 7, refY: 4, orient: "auto",
      });
      const path = el("path", {
        d: "M0,0 L8,4 L0,8 Z",
        fill: kind === "assign" ? "#22C7A9" : "#E0A83E",
      });
      marker.appendChild(path);
      defs.appendChild(marker);
    });
    svg.appendChild(defs);

    // edges
    (edges || []).forEach(e => {
      const from = positions[e.from], to = positions[e.to];
      if (!from || !to) return;
      const isAssign = e.type === "assignment";
      const dx = to.x - from.x, dy = to.y - from.y;
      const len = Math.sqrt(dx * dx + dy * dy) || 1;
      const shrink = 26;
      const x1 = from.x + (dx / len) * shrink;
      const y1 = from.y + (dy / len) * shrink;
      const x2 = to.x - (dx / len) * shrink;
      const y2 = to.y - (dy / len) * shrink;

      const line = el("line", {
        x1, y1, x2, y2,
        stroke: isAssign ? "#22C7A9" : "#E0A83E",
        "stroke-width": 2,
        "stroke-dasharray": isAssign ? "0" : "5,4",
        "marker-end": `url(#arrow-${isAssign ? "assign" : "request"})`,
        opacity: 0.85,
      });
      svg.appendChild(line);
    });

    // resource nodes (rounded rect)
    resources.forEach(r => {
      const p = positions[r.name];
      const w = 108, h = 40;
      const g = el("g", {});
      g.appendChild(el("rect", {
        x: p.x - w / 2, y: p.y - h / 2, width: w, height: h, rx: 8,
        fill: "#1B140C", stroke: "#C99B5E", "stroke-width": 1.5,
      }));
      const label = el("text", {
        x: p.x, y: p.y + 4, "text-anchor": "middle",
        fill: "#E8D3AE", "font-family": "IBM Plex Mono, monospace", "font-size": "11",
      });
      label.textContent = r.name.length > 15 ? r.name.slice(0, 14) + "…" : r.name;
      g.appendChild(label);
      svg.appendChild(g);
    });

    // patient nodes (circle)
    patients.forEach(pt => {
      const p = positions[pt.name];
      const isDead = deadlocked.has(pt.name);
      const g = el("g", {});
      g.appendChild(el("circle", {
        cx: p.x, cy: p.y, r: 30,
        fill: isDead ? "#2A0E0C" : "#0E1D26",
        stroke: isDead ? "#E1554F" : "#4FA3D1",
        "stroke-width": isDead ? 2.5 : 1.5,
      }));
      const shortName = pt.name.split(" ")[0];
      const label = el("text", {
        x: p.x, y: p.y + 4, "text-anchor": "middle",
        fill: isDead ? "#F5B4B1" : "#BFE0F2",
        "font-family": "IBM Plex Mono, monospace", "font-size": "10.5",
      });
      label.textContent = shortName.length > 10 ? shortName.slice(0, 9) + "…" : shortName;
      g.appendChild(label);
      svg.appendChild(g);
    });
  }

  return { draw };
})();
