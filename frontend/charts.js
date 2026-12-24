/* ============================================================================
 * JalNetra — Zero-Dependency Interactive HiDPI SVG Chart Engine
 * Guarantees 100% offline reliability with crisp Power-BI-style tooltips.
 * ============================================================================ */

window.JalCharts = (function () {
  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs = {}, parent = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== null && v !== undefined) node.setAttribute(k, String(v));
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function showTip(evt, html) {
    const tip = document.getElementById("chart-tooltip");
    if (!tip) return;
    tip.innerHTML = html;
    tip.classList.remove("hidden");
    const pad = 12;
    let x = evt.clientX + pad;
    let y = evt.clientY + pad;
    if (x + 250 > window.innerWidth) x = evt.clientX - 240;
    if (y + 110 > window.innerHeight) y = evt.clientY - 100;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }

  function hideTip() {
    const tip = document.getElementById("chart-tooltip");
    if (tip) tip.classList.add("hidden");
  }

  function fmtNum(v) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "—";
    const n = Number(v);
    if (Math.abs(n) >= 1000) return n.toLocaleString("en-IN", { maximumFractionDigits: 1 });
    return n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  }

  function clearAndSvg(container, height = 250) {
    container.innerHTML = "";
    const width = Math.max(container.clientWidth || 540, 280);
    const svg = el("svg", {
      viewBox: `0 0 ${width} ${height}`,
      width: "100%",
      height: height,
      style: "display:block;overflow:visible",
    });
    container.appendChild(svg);
    return { svg, width, height };
  }

  function addLegend(container, items) {
    const row = document.createElement("div");
    row.className = "chart-legend";
    items.forEach((it) => {
      const span = document.createElement("span");
      span.className = "legend-item";
      span.innerHTML = `<span class="legend-swatch" style="background:${it.color}"></span>${it.label}`;
      row.appendChild(span);
    });
    container.appendChild(row);
  }

  /* 1. IWA Water Balance Waterfall */
  function waterfall(container, steps, opts = {}) {
    const h = opts.height || 245;
    const { svg, width } = clearAndSvg(container, h);
    const m = { t: 22, r: 16, b: 42, l: 48 };
    const iw = width - m.l - m.r;
    const ih = h - m.t - m.b;

    const maxVal = Math.max(...steps.map((s) => Math.abs(s.value)), 1) * 1.1;
    const y = (val) => m.t + ih - (val / maxVal) * ih;

    for (let i = 0; i <= 4; i++) {
      const v = (maxVal * i) / 4;
      const py = y(v);
      el("line", { x1: m.l, x2: width - m.r, y1: py, y2: py, stroke: "#E2E8F0", "stroke-dasharray": "3 3" }, svg);
      const t = el("text", { x: m.l - 6, y: py + 4, "text-anchor": "end", fill: "#64748B", "font-size": 10.5 }, svg);
      t.textContent = `${v.toFixed(0)}`;
    }

    const palette = { total: "#0B6E75", good: "#15996D", neutral: "#64748B", warn: "#D98218", bad_end: "#D94848" };
    const bw = (iw / steps.length) * 0.62;
    const gap = iw / steps.length;
    let running = 0;

    steps.forEach((s, idx) => {
      let y0, y1;
      if (s.type === "total" || s.type === "bad_end") {
        y0 = 0;
        y1 = s.value;
        running = s.value;
      } else {
        y0 = running + s.value;
        y1 = running;
        running = y0;
      }
      const x = m.l + idx * gap + (gap - bw) / 2;
      const top = Math.min(y(y0), y(y1));
      const bh = Math.max(Math.abs(y(y0) - y(y1)), 4);

      const rect = el("rect", {
        x, y: top, width: bw, height: bh, rx: 4,
        fill: palette[s.type] || "#0B6E75",
        style: "cursor:pointer;transition:opacity 0.15s",
      }, svg);
      rect.addEventListener("mousemove", (e) => showTip(e, `<strong>${s.label}</strong><br>${fmtNum(Math.abs(s.value))} ML`));
      rect.addEventListener("mouseleave", hideTip);

      // Value label
      const lbl = el("text", { x: x + bw / 2, y: top - 6, "text-anchor": "middle", fill: "#0F172A", "font-size": 11, "font-weight": 700 }, svg);
      lbl.textContent = `${Math.abs(s.value).toFixed(1)}`;

      // Connector line
      if (idx < steps.length - 1 && s.type !== "bad_end") {
        const nextX = m.l + (idx + 1) * gap + (gap - bw) / 2;
        el("line", { x1: x + bw, x2: nextX, y1: y(running), y2: y(running), stroke: "#94A3B8", "stroke-dasharray": "3 2" }, svg);
      }

      const xl = el("text", { x: x + bw / 2, y: h - 18, "text-anchor": "middle", fill: "#475569", "font-size": 10.5 }, svg);
      xl.textContent = s.label;
    });
    const unit = el("text", { x: 8, y: 12, fill: "#64748B", "font-size": 10 }, svg);
    unit.textContent = "ML";
  }

  /* 2. Multi-Line / Area Chart */
  function multiLine(container, labels, series, opts = {}) {
    const h = opts.height || 245;
    const { svg, width } = clearAndSvg(container, h);
    const m = { t: 18, r: 16, b: 36, l: 52 };
    const iw = width - m.l - m.r;
    const ih = h - m.t - m.b;

    const allVals = series.flatMap((s) => s.values.filter((v) => v !== null && v !== undefined));
    if (!allVals.length) {
      container.innerHTML = `<div class="muted" style="padding:36px;text-align:center">No time-series points available.</div>`;
      return;
    }
    const minV = opts.zeroMin ? 0 : Math.floor(Math.min(...allVals) * 0.9);
    const maxV = Math.ceil(Math.max(...allVals) * 1.08) || 1;
    const span = Math.max(maxV - minV, 1);
    const x = (i) => m.l + (labels.length <= 1 ? iw / 2 : (i / (labels.length - 1)) * iw);
    const y = (v) => m.t + ih - ((v - minV) / span) * ih;

    // Grid
    for (let i = 0; i <= 4; i++) {
      const val = minV + (span * i) / 4;
      const py = y(val);
      el("line", { x1: m.l, x2: width - m.r, y1: py, y2: py, stroke: "#E2E8F0", "stroke-dasharray": "3 3" }, svg);
      const t = el("text", { x: m.l - 7, y: py + 4, "text-anchor": "end", fill: "#64748B", "font-size": 10.2 }, svg);
      t.textContent = opts.yFmt ? opts.yFmt(val) : fmtNum(val);
    }

    // X labels
    const tickCount = Math.min(6, labels.length);
    for (let i = 0; i < tickCount; i++) {
      const idx = Math.round((i * (labels.length - 1)) / Math.max(tickCount - 1, 1));
      const tx = el("text", { x: x(idx), y: h - 14, "text-anchor": "middle", fill: "#64748B", "font-size": 10.2 }, svg);
      tx.textContent = String(labels[idx]).slice(-5);
    }

    // Area + Lines
    series.forEach((s) => {
      const pts = [];
      s.values.forEach((v, i) => {
        if (v !== null && v !== undefined) pts.push({ i, v, px: x(i), py: y(v) });
      });
      if (!pts.length) return;
      const dPath = pts.map((p, k) => `${k === 0 ? "M" : "L"}${p.px.toFixed(1)},${p.py.toFixed(1)}`).join(" ");
      if (s.area) {
        const areaD = `${dPath} L${pts[pts.length - 1].px.toFixed(1)},${(m.t + ih).toFixed(1)} L${pts[0].px.toFixed(1)},${(m.t + ih).toFixed(1)} Z`;
        el("path", { d: areaD, fill: s.color, "fill-opacity": "0.10" }, svg);
      }
      el("path", {
        d: dPath, fill: "none", stroke: s.color,
        "stroke-width": s.dashed ? 1.8 : 2.3,
        "stroke-dasharray": s.dashed ? "5 4" : null,
        "stroke-linejoin": "round",
      }, svg);
    });

    // Invisible hover strips
    const cross = el("line", { x1: 0, x2: 0, y1: m.t, y2: m.t + ih, stroke: "#94A3B8", "stroke-dasharray": "3 3", visibility: "hidden" }, svg);
    const hit = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent", style: "cursor:crosshair" }, svg);
    hit.addEventListener("mousemove", (e) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((e.clientX - rect.left) / rect.width) * width;
      const idx = Math.max(0, Math.min(labels.length - 1, Math.round(((relX - m.l) / iw) * (labels.length - 1))));
      cross.setAttribute("x1", x(idx));
      cross.setAttribute("x2", x(idx));
      cross.setAttribute("visibility", "visible");
      const lines = series.map((s) => `<span style="color:${s.color}">●</span> ${s.label}: <strong>${fmtNum(s.values[idx])}</strong>`).join("<br>");
      showTip(e, `<strong>${labels[idx]}</strong><br>${lines}`);
    });
    hit.addEventListener("mouseleave", () => {
      cross.setAttribute("visibility", "hidden");
      hideTip();
    });

    addLegend(container, series.map((s) => ({ label: s.label, color: s.color })));
  }

  /* 3. Stacked or Grouped Vertical Bar Chart */
  function barChart(container, labels, series, opts = {}) {
    const h = opts.height || 245;
    const { svg, width } = clearAndSvg(container, h);
    const m = { t: 18, r: 16, b: 44, l: 50 };
    const iw = width - m.l - m.r;
    const ih = h - m.t - m.b;
    const stacked = Boolean(opts.stacked);

    let maxV = 1;
    if (stacked) {
      maxV = Math.max(...labels.map((_, i) => series.reduce((a, s) => a + Math.max(0, Number(s.values[i] || 0)), 0)), 1);
    } else {
      maxV = Math.max(...series.flatMap((s) => s.values.map((v) => Math.max(0, Number(v || 0)))), 1);
    }
    maxV *= 1.12;
    const y = (v) => m.t + ih - (v / maxV) * ih;

    for (let i = 0; i <= 4; i++) {
      const val = (maxV * i) / 4;
      const py = y(val);
      el("line", { x1: m.l, x2: width - m.r, y1: py, y2: py, stroke: "#E2E8F0", "stroke-dasharray": "3 3" }, svg);
      const t = el("text", { x: m.l - 7, y: py + 4, "text-anchor": "end", fill: "#64748B", "font-size": 10.2 }, svg);
      t.textContent = fmtNum(val);
    }

    const slot = iw / Math.max(labels.length, 1);
    labels.forEach((lbl, i) => {
      if (stacked) {
        const bw = Math.min(48, slot * 0.62);
        const x = m.l + i * slot + (slot - bw) / 2;
        let base = 0;
        series.forEach((s) => {
          const val = Math.max(0, Number(s.values[i] || 0));
          const top = y(base + val);
          const bh = Math.max(y(base) - top, 0);
          const r = el("rect", { x, y: top, width: bw, height: bh, fill: s.color, rx: 1, style: "cursor:pointer" }, svg);
          r.addEventListener("mousemove", (e) => showTip(e, `<strong>${lbl}</strong><br>${s.label}: ${fmtNum(val)} ${opts.unit || ""}`));
          r.addEventListener("mouseleave", hideTip);
          base += val;
        });
      } else {
        const groupW = Math.min(54, slot * 0.72);
        const bw = Math.max(6, (groupW - (series.length - 1) * 3) / series.length);
        const xStart = m.l + i * slot + (slot - groupW) / 2;
        series.forEach((s, si) => {
          const val = Math.max(0, Number(s.values[i] || 0));
          const top = y(val);
          const bh = Math.max(m.t + ih - top, 0);
          const barColor = s.colors ? s.colors[i] : s.color;
          const r = el("rect", { x: xStart + si * (bw + 3), y: top, width: bw, height: bh, fill: barColor, rx: 3, style: "cursor:pointer" }, svg);
          r.addEventListener("mousemove", (e) => showTip(e, `<strong>${lbl}</strong><br>${s.label}: ${fmtNum(val)} ${opts.unit || ""}`));
          r.addEventListener("mouseleave", hideTip);
        });
      }
      const shortLbl = String(lbl).length > 12 ? String(lbl).slice(0, 11) + "…" : String(lbl);
      const tx = el("text", { x: m.l + i * slot + slot / 2, y: h - 22, "text-anchor": "middle", fill: "#475569", "font-size": 10.2 }, svg);
      tx.textContent = shortLbl;
    });

    if (series.length > 1) addLegend(container, series.map((s) => ({ label: s.label, color: s.color })));
  }

  /* 4. Horizontal Ranked Bar Chart */
  function hBar(container, items, opts = {}) {
    const rowH = 32;
    const h = Math.max(180, items.length * rowH + 26);
    const { svg, width } = clearAndSvg(container, h);
    const m = { t: 8, r: 62, b: 14, l: opts.leftMargin || 158 };
    const iw = Math.max(width - m.l - m.r, 80);
    const maxV = Math.max(...items.map((d) => d.value), 1);

    items.forEach((d, idx) => {
      const py = m.t + idx * rowH + 5;
      const bw = Math.max((d.value / maxV) * iw, 4);
      const lbl = el("text", { x: m.l - 9, y: py + 13, "text-anchor": "end", fill: "#334155", "font-size": 11, "font-weight": 600 }, svg);
      lbl.textContent = d.label.length > 23 ? d.label.slice(0, 22) + "…" : d.label;

      el("rect", { x: m.l, y: py, width: iw, height: 18, rx: 4, fill: "#F1F5F9" }, svg);
      const bar = el("rect", { x: m.l, y: py, width: bw, height: 18, rx: 4, fill: d.color || "#0B6E75", style: "cursor:pointer" }, svg);
      bar.addEventListener("mousemove", (e) => showTip(e, d.tip || `<strong>${d.label}</strong><br>${fmtNum(d.value)} ${opts.unit || ""}`));
      bar.addEventListener("mouseleave", hideTip);

      const val = el("text", { x: m.l + bw + 6, y: py + 13, fill: "#0F172A", "font-size": 11, "font-weight": 700 }, svg);
      val.textContent = `${fmtNum(d.value)}${opts.unit || ""}`;
    });
  }

  /* 5. Scatter Plot (MNF Excess % vs Night Pressure — spots Meter Drift instantly!) */
  function scatter(container, points, opts = {}) {
    const h = opts.height || 275;
    const { svg, width } = clearAndSvg(container, h);
    const m = { t: 22, r: 30, b: 46, l: 50 };
    const iw = width - m.l - m.r;
    const ih = h - m.t - m.b;

    const maxX = Math.max(...points.map((p) => p.x), 30) * 1.14;
    const minX = Math.min(0, ...points.map((p) => p.x));
    const maxY = Math.max(...points.map((p) => p.y), 3.0) + 0.25;
    const minY = Math.max(0, Math.min(...points.map((p) => p.y), 0.5) - 0.2);

    const x = (v) => m.l + ((v - minX) / Math.max(maxX - minX, 1)) * iw;
    const y = (v) => m.t + ih - ((v - minY) / Math.max(maxY - minY, 0.5)) * ih;

    // Horizontal grid + Y ticks
    for (let i = 0; i <= 4; i++) {
      const yv = minY + ((maxY - minY) * i) / 4;
      el("line", { x1: m.l, x2: width - m.r, y1: y(yv), y2: y(yv), stroke: "#E2E8F0", "stroke-dasharray": "3 3" }, svg);
      const t = el("text", { x: m.l - 7, y: y(yv) + 4, "text-anchor": "end", fill: "#64748B", "font-size": 10.2 }, svg);
      t.textContent = yv.toFixed(1);
    }
    // Vertical grid + X ticks
    for (let i = 0; i <= 5; i++) {
      const xv = minX + ((maxX - minX) * i) / 5;
      el("line", { x1: x(xv), x2: x(xv), y1: m.t, y2: m.t + ih, stroke: "#F1F5F9", "stroke-dasharray": "3 3" }, svg);
      const tx = el("text", { x: x(xv), y: m.t + ih + 15, "text-anchor": "middle", fill: "#64748B", "font-size": 10.2 }, svg);
      tx.textContent = `${Math.round(xv)}%`;
    }
    // Threshold danger zone: x > 24, y < 1.3
    el("rect", {
      x: x(24), y: y(1.3),
      width: Math.max(0, x(maxX) - x(24)),
      height: Math.max(0, y(minY) - y(1.3)),
      fill: "#FEE2E2", "fill-opacity": "0.45", rx: 4,
    }, svg);
    const zLbl = el("text", { x: x(maxX) - 6, y: y(minY) - 8, "text-anchor": "end", fill: "#B91C1C", "font-size": 9.8, "font-weight": 700 }, svg);
    zLbl.textContent = "Burst / Leak Danger Zone";

    // Axis labels
    const xl = el("text", { x: m.l + iw / 2, y: h - 8, "text-anchor": "middle", fill: "#475569", "font-size": 11 }, svg);
    xl.textContent = opts.xLabel || "MNF % Above Baseline";
    const yl = el("text", { x: 14, y: m.t + ih / 2, "text-anchor": "middle", fill: "#475569", "font-size": 11, transform: `rotate(-90 14 ${m.t + ih / 2})` }, svg);
    yl.textContent = opts.yLabel || "Night Pressure (bar)";

    const maxR = Math.max(...points.map((p) => p.r || 1), 1);
    const placedBoxes = [];
    const collides = (bx, by, bw, bh) => placedBoxes.some((b) => !(bx + bw < b.x || bx > b.x + b.w || by + bh < b.y || by > b.y + b.h));

    // Draw circles first so labels always sit cleanly above
    const circlesMeta = points.map((p) => {
      const rad = 6 + (Math.sqrt(Math.max(p.r || 1, 0)) / Math.sqrt(maxR)) * 12;
      const cx = x(p.x), cy = y(p.y);
      const c = el("circle", {
        cx, cy, r: rad,
        fill: p.color, "fill-opacity": "0.84", stroke: "#FFFFFF", "stroke-width": 1.6,
        style: "cursor:pointer",
      }, svg);
      c.addEventListener("mousemove", (e) => showTip(e, p.tip));
      c.addEventListener("mouseleave", hideTip);
      if (p.onClick) c.addEventListener("click", p.onClick);
      return { p, cx, cy, rad };
    });

    // Collision-aware label placement with subtle leader lines
    circlesMeta.filter((m0) => m0.p.showLabel).sort((a, b) => (b.p.r || 0) - (a.p.r || 0)).forEach(({ p, cx, cy, rad }) => {
      const lw = p.label.length * 6.5 + 8;
      const lh = 13;
      const candidates = [
        { lx: cx, ly: cy - rad - 5, anchor: "middle", ox: cx - lw / 2, oy: cy - rad - lh - 3 },
        { lx: cx, ly: cy + rad + 12, anchor: "middle", ox: cx - lw / 2, oy: cy + rad + 2 },
        { lx: cx + rad + 5, ly: cy + 3, anchor: "start", ox: cx + rad + 4, oy: cy - 7 },
        { lx: cx - rad - 5, ly: cy + 3, anchor: "end", ox: cx - rad - lw - 4, oy: cy - 7 },
        { lx: cx + rad + 12, ly: cy - rad - 10, anchor: "start", ox: cx + rad + 10, oy: cy - rad - 20 },
        { lx: cx - rad - 12, ly: cy + rad + 20, anchor: "end", ox: cx - rad - lw - 10, oy: cy + rad + 10 },
      ];
      let chosen = candidates[0];
      for (const cand of candidates) {
        if (cand.ox >= m.l - 4 && cand.ox + lw <= width - 4 && cand.oy >= 4 && cand.oy + lh <= m.t + ih + 2) {
          if (!collides(cand.ox, cand.oy, lw, lh)) { chosen = cand; break; }
        }
      }
      if (Math.abs(chosen.lx - cx) > rad + 8 || Math.abs(chosen.ly - cy) > rad + 14) {
        el("line", { x1: cx, y1: cy, x2: chosen.lx, y2: chosen.ly - 3, stroke: "#94A3B8", "stroke-width": 0.9 }, svg);
      }
      const lbl = el("text", { x: chosen.lx, y: chosen.ly, "text-anchor": chosen.anchor, fill: "#0F172A", "font-size": 9.8, "font-weight": 700, style: "paint-order:stroke;stroke:#FFFFFF;stroke-width:3px;stroke-linejoin:round" }, svg);
      lbl.textContent = p.label;
      placedBoxes.push({ x: chosen.ox, y: chosen.oy, w: lw, h: lh });
    });
  }

  return { waterfall, multiLine, barChart, hBar, scatter, fmtNum };
})();
