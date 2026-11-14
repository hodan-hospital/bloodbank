// Blood Stock Dashboard — Hodan Hospital Blood Bank
// Xogta: bloodbank.dashboard.get_dashboard_data  (60 ilbiriqsi kasta ayuu is-cusboonaysiiyaa)

frappe.pages["blood-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Blood Bank", single_column: true });
	const dash = new BBDashboard(page.main.get(0), () =>
		new Promise((resolve) =>
			frappe.call({ method: "bloodbank.dashboard.get_dashboard_data", callback: (r) => resolve(r.message) })
		)
	);
	dash.start();
};

const BB_CAPACITY = 10; // unug intaas ka badan = buuxa (100%)
const BB_LOW = 3;       // ka yar = Low
const BB_CRITICAL = 1;  // ka yar ama le'eg = Critical

const BB_ICONS = {
	drop: '<path d="M12 2.7S5 10 5 14.5a7 7 0 0 0 14 0C19 10 12 2.7 12 2.7z"/>',
	clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
	check: '<path d="M20 6 9 17l-5-5"/>',
	send: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
	heart: '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8z"/>',
	refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
	up: '<path d="m6 15 6-6 6 6"/>',
	down: '<path d="m6 9 6 6 6-6"/>',
	activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
};
const bbIcon = (n, size = 20) =>
	`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
		stroke-linecap="round" stroke-linejoin="round">${BB_ICONS[n] || ""}</svg>`;
const bbEsc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const BB_STATUS = {
	"Completed": "#10b981", "Issued": "#8b5cf6", "Ready to Issue": "#3b82f6", "Crossmatching": "#6366f1",
	"Lab Testing": "#14b8a6", "Payment Received": "#0ea5e9", "Awaiting Payment": "#f59e0b",
	"Awaiting Donor": "#f97316", "Checking Availability": "#eab308", "Pending Review": "#94a3b8",
	"Rejected": "#ef4444", "Cancelled": "#ef4444",
};
const bbColor = (s) => BB_STATUS[s] || "#94a3b8";

class BBDashboard {
	constructor(root, fetcher) {
		this.root = root;
		this.fetcher = fetcher;
		this.injectCss();
		this.root.innerHTML = `<div class="bb">${this.skeleton()}</div>`;
		this.el = this.root.querySelector(".bb");
		this.el.querySelector(".bb-refresh").addEventListener("click", () => this.load(true));
	}

	start() {
		this.load();
		this.timer = setInterval(() => {
			if (!document.body.contains(this.root)) return clearInterval(this.timer);
			this.load();
		}, 60000);
	}

	async load(spin) {
		const btn = this.el.querySelector(".bb-refresh");
		if (spin) btn.classList.add("spin");
		try {
			const d = await this.fetcher();
			if (d) this.render(d);
		} finally {
			setTimeout(() => btn.classList.remove("spin"), 600);
		}
	}

	// ------------------------------------------------------------------ render
	render(d) {
		this.el.classList.add("ready");
		this.el.querySelector(".bb-updated").textContent = `Updated ${d.updated}`;

		const trend = d.trend.map((t) => t.count);
		const thisWeek = trend.slice(7).reduce((a, b) => a + b, 0);
		const lastWeek = trend.slice(0, 7).reduce((a, b) => a + b, 0);
		const change = lastWeek ? Math.round(((thisWeek - lastWeek) / lastWeek) * 100) : (thisWeek ? 100 : 0);
		const low = Object.values(d.stock).filter((u) => u < BB_LOW).length;

		this.renderKpis([
			{ label: "Units in Stock", value: d.total_units, icon: "drop", tone: "rose",
			  foot: low ? `<span class="bb-warn">${low} group${low > 1 ? "s" : ""} low</span>` : `<span class="bb-ok">All groups OK</span>` },
			{ label: "Requests this week", value: thisWeek, icon: "activity", tone: "blue", spark: trend.slice(7),
			  foot: this.delta(change) },
			{ label: "Pending Requests", value: d.kpis.pending, icon: "clock", tone: "amber",
			  foot: `<span>${d.kpis.ready} ready to issue</span>` },
			{ label: "Transfusions", value: d.kpis.transfusions, icon: "heart", tone: "emerald",
			  foot: `<span>${d.kpis.issued_today} issued today</span>` },
		]);
		this.renderGroups(d.stock);
		this.renderArea(d.trend);
		this.renderDonut(d.status);
		this.renderBars(d.components);
		this.renderActivity(d.recent);
	}

	delta(pct) {
		const up = pct >= 0;
		return `<span class="bb-delta ${up ? "up" : "down"}">${bbIcon(up ? "up" : "down", 12)} ${Math.abs(pct)}%</span>
			<span>vs last week</span>`;
	}

	renderKpis(items) {
		const box = this.el.querySelector(".bb-kpis");
		box.innerHTML = items.map((k, i) => `
			<div class="bb-kpi tone-${k.tone}" style="animation-delay:${i * 70}ms">
				<div class="bb-kpi-top">
					<div class="bb-kpi-icon">${bbIcon(k.icon, 20)}</div>
					${k.spark ? this.sparkline(k.spark) : ""}
				</div>
				<div class="bb-kpi-value" data-to="${k.value}">0</div>
				<div class="bb-kpi-label">${k.label}</div>
				<div class="bb-kpi-foot">${k.foot || ""}</div>
			</div>`).join("");
		box.querySelectorAll("[data-to]").forEach((n) => this.countUp(n, +n.dataset.to));
	}

	sparkline(values) {
		const w = 90, h = 32, max = Math.max(1, ...values);
		const pts = values.map((v, i) => [(i / (values.length - 1 || 1)) * w, h - (v / max) * (h - 4) - 2]);
		const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
		return `<svg class="bb-spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">
			<path d="${line} L${w},${h} L0,${h} Z" class="bb-spark-fill"/>
			<path d="${line}" class="bb-spark-line" pathLength="1"/></svg>`;
	}

	renderGroups(stock) {
		const box = this.el.querySelector(".bb-groups");
		box.innerHTML = Object.entries(stock).map(([g, u], i) => {
			const level = u <= BB_CRITICAL ? "critical" : u < BB_LOW ? "low" : "good";
			const label = { critical: "Critical", low: "Low", good: "Good" }[level];
			const pct = Math.min(100, (u / BB_CAPACITY) * 100);
			return `
			<div class="bb-group lvl-${level}" style="animation-delay:${i * 50}ms">
				<div class="bb-group-head">
					<div class="bb-drop"><svg viewBox="3 1 18 22" width="44" height="54">
						<path d="M12 1.8S4 10.3 4 15.2a8 8 0 0 0 16 0C20 10.3 12 1.8 12 1.8z"/></svg><span>${bbEsc(g)}</span></div>
					<span class="bb-chip">${label}</span>
				</div>
				<div class="bb-group-units"><b data-to="${u}">0</b> units</div>
				<div class="bb-progress"><i style="--w:${pct}%"></i></div>
			</div>`;
		}).join("");
		box.querySelectorAll("[data-to]").forEach((n) => this.countUp(n, +n.dataset.to));
		requestAnimationFrame(() => box.classList.add("go"));
	}

	renderArea(trend) {
		const box = this.el.querySelector(".bb-area");
		const W = 640, H = 220, P = { l: 34, r: 12, t: 14, b: 28 };
		const vals = trend.map((t) => t.count), max = Math.max(4, ...vals);
		const step = Math.ceil(max / 4), top = step * 4;
		const x = (i) => P.l + (i / (vals.length - 1 || 1)) * (W - P.l - P.r);
		const y = (v) => P.t + (1 - v / top) * (H - P.t - P.b);
		const pts = vals.map((v, i) => [x(i), y(v)]);
		// Smooth curve
		let d = `M${pts[0][0]},${pts[0][1]}`;
		for (let i = 1; i < pts.length; i++) {
			const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], cx = (x0 + x1) / 2;
			d += ` C${cx},${y0} ${cx},${y1} ${x1},${y1}`;
		}
		const grid = [0, 1, 2, 3, 4].map((k) => {
			const v = step * k, yy = y(v);
			return `<line x1="${P.l}" x2="${W - P.r}" y1="${yy}" y2="${yy}" class="bb-gridline"/>
				<text x="${P.l - 8}" y="${yy + 4}" class="bb-axis" text-anchor="end">${v}</text>`;
		}).join("");
		const labels = trend.map((t, i) => (i % 2 === 0 || i === trend.length - 1)
			? `<text x="${x(i)}" y="${H - 8}" class="bb-axis" text-anchor="middle">${bbEsc(t.date)}</text>` : "").join("");
		const dots = pts.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="3.5" class="bb-dot" style="animation-delay:${600 + i * 40}ms">
			<title>${bbEsc(trend[i].date)}: ${vals[i]}</title></circle>`).join("");
		box.innerHTML = `
			<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" class="bb-area-svg">
				<defs><linearGradient id="bbAreaGrad" x1="0" x2="0" y1="0" y2="1">
					<stop offset="0%" stop-color="#e11d48" stop-opacity=".28"/>
					<stop offset="100%" stop-color="#e11d48" stop-opacity="0"/></linearGradient></defs>
				${grid}
				<path d="${d} L${x(vals.length - 1)},${y(0)} L${x(0)},${y(0)} Z" fill="url(#bbAreaGrad)" class="bb-area-fill"/>
				<path d="${d}" class="bb-area-line" pathLength="1"/>
				${dots}${labels}
			</svg>`;
		this.el.querySelector(".bb-area-total").textContent = vals.reduce((a, b) => a + b, 0);
	}

	renderDonut(status) {
		const box = this.el.querySelector(".bb-donut");
		const total = status.reduce((a, s) => a + s.count, 0);
		if (!total) { box.innerHTML = `<div class="bb-empty">No requests yet</div>`; return; }
		const R = 62, C = 2 * Math.PI * R;
		let off = 0;
		const arcs = status.map((s, i) => {
			const len = (s.count / total) * C;
			const arc = `<circle r="${R}" cx="80" cy="80" fill="none" stroke="${bbColor(s.status)}" stroke-width="18"
				stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-off}" class="bb-arc"
				style="animation-delay:${i * 90}ms"><title>${bbEsc(s.status)}: ${s.count}</title></circle>`;
			off += len;
			return arc;
		}).join("");
		const legend = status.slice(0, 7).map((s) => `
			<div class="bb-leg"><i style="background:${bbColor(s.status)}"></i>
				<span>${bbEsc(s.status)}</span><b>${s.count}</b></div>`).join("");
		box.innerHTML = `
			<div class="bb-donut-wrap">
				<svg viewBox="0 0 160 160" width="160" height="160" class="bb-donut-svg">
					<circle r="${R}" cx="80" cy="80" fill="none" stroke="var(--bb-track)" stroke-width="18"/>
					<g transform="rotate(-90 80 80)">${arcs}</g>
				</svg>
				<div class="bb-donut-center"><b data-to="${total}">0</b><span>Requests</span></div>
			</div>
			<div class="bb-legend">${legend}</div>`;
		box.querySelectorAll("[data-to]").forEach((n) => this.countUp(n, +n.dataset.to));
	}

	renderBars(components) {
		const box = this.el.querySelector(".bb-bars");
		const items = Object.entries(components).sort((a, b) => b[1] - a[1]);
		if (!items.length) { box.innerHTML = `<div class="bb-empty">No stock yet</div>`; return; }
		const max = Math.max(1, ...items.map((i) => i[1]));
		box.innerHTML = items.map(([name, u], i) => `
			<div class="bb-bar" style="animation-delay:${i * 70}ms">
				<div class="bb-bar-head"><span>${bbEsc(name)}</span><b>${u} units</b></div>
				<div class="bb-bar-track"><i style="--w:${Math.max(3, (u / max) * 100)}%"></i></div>
			</div>`).join("");
		requestAnimationFrame(() => box.classList.add("go"));
	}

	renderActivity(recent) {
		const box = this.el.querySelector(".bb-activity");
		if (!recent.length) { box.innerHTML = `<div class="bb-empty">No requests yet</div>`; return; }
		box.innerHTML = recent.map((r, i) => {
			const name = r.patient || r.name;
			const initials = name.split(/\s+/).slice(0, 2).map((w) => w[0] || "").join("").toUpperCase();
			const c = bbColor(r.status);
			return `
			<a class="bb-row" href="/app/blood-request/${encodeURIComponent(r.name)}" style="animation-delay:${i * 50}ms">
				<span class="bb-avatar" style="--c:${c}">${bbEsc(initials)}</span>
				<span class="bb-row-main"><b>${bbEsc(name)}</b><small>${bbEsc(r.name)} · ${bbEsc(r.ago)}</small></span>
				<span class="bb-pill" style="--c:${c}">${bbEsc(r.status || "—")}</span>
			</a>`;
		}).join("");
	}

	countUp(node, target) {
		const t0 = performance.now(), dur = 1200;
		const tick = (now) => {
			const p = Math.min(1, (now - t0) / dur);
			node.textContent = Math.round(target * (1 - Math.pow(1 - p, 3))).toLocaleString();
			if (p < 1) requestAnimationFrame(tick);
		};
		requestAnimationFrame(tick);
	}

	// ------------------------------------------------------------------ layout
	skeleton() {
		const today = new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
		const card = (cls, title, sub, extra = "") => `
			<section class="bb-card ${cls}-card">
				<header><div><h3>${title}</h3><p>${sub}</p></div>${extra}</header>
				<div class="${cls}"><div class="bb-shimmer"></div></div>
			</section>`;
		return `
		<div class="bb-header">
			<div class="bb-brand">
				<div class="bb-logo">${bbIcon("drop", 26)}</div>
				<div><h1>Blood Bank Overview</h1><p>${today} · <span class="bb-updated">Loading…</span></p></div>
			</div>
			<div class="bb-actions">
				<span class="bb-live"><i></i>Live</span>
				<button class="bb-refresh" title="Refresh">${bbIcon("refresh", 16)}<span>Refresh</span></button>
			</div>
		</div>

		<div class="bb-kpis">${'<div class="bb-kpi bb-ghost"><div class="bb-shimmer"></div></div>'.repeat(4)}</div>

		${card("bb-groups", "Blood Group Inventory", "Available units per blood group",
			`<div class="bb-key"><span class="k-good">Good</span><span class="k-low">Low</span><span class="k-critical">Critical</span></div>`)}

		<div class="bb-two">
			${card("bb-area", "Blood Requests", "Last 14 days",
				`<div class="bb-stat"><b class="bb-area-total">0</b><span>total</span></div>`)}
			${card("bb-donut", "Request Status", "All blood requests")}
		</div>

		<div class="bb-two">
			${card("bb-bars", "Stock by Component", "Units per blood component")}
			${card("bb-activity", "Recent Activity", "Latest blood requests")}
		</div>`;
	}

	injectCss() {
		if (document.getElementById("bb-css")) return;
		const s = document.createElement("style");
		s.id = "bb-css";
		s.textContent = `
		.bb { --bb-bg:#f6f7fb; --bb-card:#fff; --bb-text:#0f172a; --bb-muted:#64748b; --bb-line:#eef0f5; --bb-track:#f1f5f9;
			--bb-rose:#e11d48; font-family:Inter,-apple-system,"Segoe UI",Roboto,sans-serif; color:var(--bb-text);
			background:var(--bb-bg); margin:0 -15px; padding:24px 24px 48px; border-radius:16px; }
		[data-theme="dark"] .bb { --bb-bg:#0b1220; --bb-card:#111a2e; --bb-text:#e2e8f0; --bb-muted:#94a3b8; --bb-line:#1e293b; --bb-track:#1e293b; }

		.bb-header { display:flex; justify-content:space-between; align-items:center; gap:16px; margin-bottom:22px; flex-wrap:wrap; }
		.bb-brand { display:flex; align-items:center; gap:14px; }
		.bb-logo { width:52px; height:52px; border-radius:16px; display:grid; place-items:center; color:#fff;
			background:linear-gradient(135deg,#fb7185,#e11d48 55%,#9f1239); box-shadow:0 10px 24px -8px rgba(225,29,72,.6);
			animation:bbBeat 2.4s ease-in-out infinite; }
		.bb h1 { font-size:22px; font-weight:750; margin:0; letter-spacing:-.3px; color:var(--bb-text); }
		.bb-brand p { margin:2px 0 0; color:var(--bb-muted); font-size:13px; }
		.bb-actions { display:flex; align-items:center; gap:10px; }
		.bb-live { display:inline-flex; align-items:center; gap:7px; font-size:12px; font-weight:600; color:#059669;
			background:#ecfdf5; padding:6px 12px; border-radius:999px; }
		.bb-live i { width:7px; height:7px; border-radius:50%; background:#10b981; animation:bbPing 1.8s infinite; }
		.bb-refresh { display:inline-flex; align-items:center; gap:7px; border:1px solid var(--bb-line); background:var(--bb-card);
			color:var(--bb-text); font-weight:600; font-size:13px; padding:8px 14px; border-radius:12px; cursor:pointer;
			box-shadow:0 1px 2px rgba(15,23,42,.06); transition:all .2s; }
		.bb-refresh:hover { border-color:#fecdd3; color:var(--bb-rose); transform:translateY(-1px); }
		.bb-refresh.spin svg { animation:bbSpin .7s linear infinite; }

		.bb-kpis { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:18px; margin-bottom:18px; }
		.bb-kpi { position:relative; background:var(--bb-card); border-radius:20px; padding:20px 20px 16px; overflow:hidden;
			box-shadow:0 1px 2px rgba(15,23,42,.04), 0 8px 24px -12px rgba(15,23,42,.12); border:1px solid var(--bb-line);
			animation:bbUp .6s cubic-bezier(.2,.8,.2,1) both; transition:transform .25s, box-shadow .25s; min-height:150px; }
		.bb-kpi:hover { transform:translateY(-4px); box-shadow:0 18px 36px -16px rgba(15,23,42,.25); }
		.bb-kpi::before { content:""; position:absolute; inset:0 0 auto 0; height:3px; background:var(--g); }
		.bb-kpi::after { content:""; position:absolute; width:140px; height:140px; right:-50px; bottom:-60px; border-radius:50%;
			background:var(--g); opacity:.07; }
		.tone-rose { --g:linear-gradient(135deg,#fb7185,#e11d48); --c:#e11d48; --soft:#fff1f2; }
		.tone-blue { --g:linear-gradient(135deg,#60a5fa,#2563eb); --c:#2563eb; --soft:#eff6ff; }
		.tone-amber { --g:linear-gradient(135deg,#fbbf24,#d97706); --c:#d97706; --soft:#fffbeb; }
		.tone-emerald { --g:linear-gradient(135deg,#34d399,#059669); --c:#059669; --soft:#ecfdf5; }
		[data-theme="dark"] .bb-kpi { --soft:rgba(255,255,255,.06); }
		.bb-kpi-top { display:flex; justify-content:space-between; align-items:flex-start; }
		.bb-kpi-icon { width:44px; height:44px; border-radius:14px; display:grid; place-items:center; color:#fff; background:var(--g);
			box-shadow:0 8px 18px -8px var(--c); }
		.bb-kpi-value { font-size:34px; font-weight:800; letter-spacing:-1px; margin-top:14px; line-height:1; }
		.bb-kpi-label { color:var(--bb-muted); font-size:13px; font-weight:500; margin-top:6px; }
		.bb-kpi-foot { display:flex; align-items:center; gap:6px; margin-top:12px; padding-top:10px; border-top:1px dashed var(--bb-line);
			font-size:12px; color:var(--bb-muted); }
		.bb-delta { display:inline-flex; align-items:center; gap:2px; font-weight:700; padding:2px 7px; border-radius:999px; }
		.bb-delta.up { color:#059669; background:#ecfdf5; } .bb-delta.down { color:#e11d48; background:#fff1f2; }
		.bb-warn { color:#e11d48; font-weight:600; } .bb-ok { color:#059669; font-weight:600; }
		.bb-spark-line { fill:none; stroke:var(--c); stroke-width:2; stroke-dasharray:1; stroke-dashoffset:1; animation:bbDraw 1.4s .3s ease forwards; }
		.bb-spark-fill { fill:var(--c); opacity:.10; }

		.bb-card { background:var(--bb-card); border:1px solid var(--bb-line); border-radius:20px; padding:20px 22px;
			box-shadow:0 1px 2px rgba(15,23,42,.04), 0 8px 24px -14px rgba(15,23,42,.12); margin-bottom:18px;
			animation:bbUp .7s cubic-bezier(.2,.8,.2,1) both; }
		.bb-card > header { display:flex; justify-content:space-between; align-items:flex-start; gap:12px; margin-bottom:16px; }
		.bb-card h3 { font-size:16px; font-weight:700; margin:0; color:var(--bb-text); }
		.bb-card header p { margin:3px 0 0; font-size:12.5px; color:var(--bb-muted); }
		.bb-two { display:grid; grid-template-columns:1.4fr 1fr; gap:18px; }
		.bb-two .bb-card { margin-bottom:18px; }
		.bb-stat { text-align:right; } .bb-stat b { font-size:22px; font-weight:800; display:block; line-height:1; }
		.bb-stat span { font-size:12px; color:var(--bb-muted); }
		.bb-key { display:flex; gap:12px; font-size:12px; color:var(--bb-muted); }
		.bb-key span::before { content:""; display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; }
		.k-good::before { background:#10b981; } .k-low::before { background:#f59e0b; } .k-critical::before { background:#e11d48; }

		.bb-groups { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; }
		.bb-group { border:1px solid var(--bb-line); border-radius:16px; padding:14px 16px; background:var(--bb-card);
			animation:bbPop .55s cubic-bezier(.2,1.3,.4,1) both; transition:transform .2s, box-shadow .2s, border-color .2s; }
		.bb-group:hover { transform:translateY(-3px); box-shadow:0 12px 28px -16px rgba(15,23,42,.35); }
		.lvl-good { --lv:#10b981; --lvs:#ecfdf5; } .lvl-low { --lv:#f59e0b; --lvs:#fffbeb; } .lvl-critical { --lv:#e11d48; --lvs:#fff1f2; }
		[data-theme="dark"] .bb-group { --lvs:rgba(255,255,255,.06); }
		.bb-group-head { display:flex; justify-content:space-between; align-items:center; }
		.bb-drop { position:relative; width:44px; height:54px; transition:transform .3s cubic-bezier(.2,1.4,.4,1); }
		.bb-group:hover .bb-drop { transform:scale(1.1) rotate(-6deg); }
		.bb-drop svg { display:block; filter:drop-shadow(0 6px 8px rgba(190,18,60,.35)); }
		.bb-drop svg path { fill:#e11d48; } .bb-drop svg path.shine { fill:none; stroke:rgba(255,255,255,.55); stroke-width:1.4; stroke-linecap:round; }
		.lvl-critical .bb-drop svg path:first-child { fill:#be123c; }
		.bb-drop span { position:absolute; left:0; right:0; top:64%; transform:translateY(-50%); text-align:center;
			color:#fff; font-weight:800; font-size:14px; letter-spacing:-.3px; }
		.bb-chip { font-size:11px; font-weight:700; color:var(--lv); background:var(--lvs); padding:3px 9px; border-radius:999px; }
		.lvl-critical .bb-chip { animation:bbBlink 1.4s ease-in-out infinite; }
		.lvl-critical { border-color:#fecdd3; }
		.bb-group-units { margin-top:12px; color:var(--bb-muted); font-size:12.5px; }
		.bb-group-units b { font-size:24px; font-weight:800; color:var(--bb-text); margin-right:3px; letter-spacing:-.5px; }
		.bb-progress { height:7px; border-radius:999px; background:var(--bb-track); overflow:hidden; margin-top:10px; }
		.bb-progress i { display:block; height:100%; width:0; border-radius:inherit; background:var(--lv);
			transition:width 1.3s cubic-bezier(.2,.8,.2,1); }
		.bb-groups.go .bb-progress i { width:var(--w); }

		.bb-area-svg { width:100%; height:240px; display:block; overflow:visible; }
		.bb-gridline { stroke:var(--bb-line); stroke-dasharray:4 4; }
		.bb-axis { fill:var(--bb-muted); font-size:10.5px; }
		.bb-area-line { fill:none; stroke:#e11d48; stroke-width:3; stroke-linecap:round; stroke-dasharray:1; stroke-dashoffset:1;
			animation:bbDraw 1.6s ease forwards; vector-effect:non-scaling-stroke; }
		.bb-area-fill { opacity:0; animation:bbFade 1s .6s ease forwards; }
		.bb-dot { fill:var(--bb-card); stroke:#e11d48; stroke-width:2.5; opacity:0; animation:bbFade .3s ease forwards;
			vector-effect:non-scaling-stroke; }

		.bb-donut { display:flex; align-items:center; gap:22px; flex-wrap:wrap; }
		.bb-donut-wrap { position:relative; width:160px; height:160px; flex:none; }
		.bb-arc { opacity:0; animation:bbFade .6s ease forwards; transition:stroke-width .2s; }
		.bb-arc:hover { stroke-width:22; }
		.bb-donut-svg { animation:bbSpinIn 1s cubic-bezier(.2,.8,.2,1); }
		.bb-donut-center { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; }
		.bb-donut-center b { font-size:28px; font-weight:800; line-height:1; } .bb-donut-center span { font-size:12px; color:var(--bb-muted); }
		.bb-legend { flex:1; min-width:150px; display:grid; gap:8px; }
		.bb-leg { display:flex; align-items:center; gap:8px; font-size:13px; }
		.bb-leg i { width:10px; height:10px; border-radius:3px; flex:none; }
		.bb-leg span { flex:1; color:var(--bb-muted); } .bb-leg b { font-weight:700; }

		.bb-bars { display:grid; gap:16px; }
		.bb-bar { animation:bbUp .5s ease both; }
		.bb-bar-head { display:flex; justify-content:space-between; font-size:13px; margin-bottom:7px; }
		.bb-bar-head span { font-weight:600; } .bb-bar-head b { color:var(--bb-muted); font-weight:600; }
		.bb-bar-track { height:10px; border-radius:999px; background:var(--bb-track); overflow:hidden; }
		.bb-bar-track i { display:block; height:100%; width:0; border-radius:inherit;
			background:linear-gradient(90deg,#fb7185,#e11d48); transition:width 1.3s cubic-bezier(.2,.8,.2,1); }
		.bb-bars.go .bb-bar-track i { width:var(--w); }

		.bb-activity { display:grid; gap:4px; }
		.bb-row { display:flex; align-items:center; gap:12px; padding:9px 10px; border-radius:14px; color:inherit !important;
			text-decoration:none !important; animation:bbSlide .45s ease both; transition:background .15s, transform .15s; }
		.bb-row:hover { background:var(--bb-bg); transform:translateX(3px); }
		.bb-avatar { width:38px; height:38px; border-radius:12px; flex:none; display:grid; place-items:center; font-size:13px; font-weight:700;
			color:var(--c); background:color-mix(in srgb, var(--c) 14%, transparent); }
		.bb-row-main { flex:1; min-width:0; display:flex; flex-direction:column; }
		.bb-row-main b { font-size:13.5px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
		.bb-row-main small { color:var(--bb-muted); font-size:12px; }
		.bb-pill { font-size:11.5px; font-weight:600; padding:4px 10px; border-radius:999px; white-space:nowrap;
			color:var(--c); background:color-mix(in srgb, var(--c) 12%, transparent); }
		.bb-empty { color:var(--bb-muted); text-align:center; padding:40px 0; font-size:13px; }

		.bb-ghost { min-height:150px; }
		.bb-shimmer { height:100%; min-height:120px; border-radius:12px;
			background:linear-gradient(90deg,var(--bb-track) 0%,var(--bb-line) 40%,var(--bb-track) 80%); background-size:200% 100%;
			animation:bbShimmer 1.3s linear infinite; }

		@keyframes bbUp { from { opacity:0; transform:translateY(16px); } to { opacity:1; transform:none; } }
		@keyframes bbPop { from { opacity:0; transform:scale(.92); } to { opacity:1; transform:none; } }
		@keyframes bbSlide { from { opacity:0; transform:translateX(-10px); } to { opacity:1; transform:none; } }
		@keyframes bbFade { to { opacity:1; } }
		@keyframes bbDraw { to { stroke-dashoffset:0; } }
		@keyframes bbSpinIn { from { transform:rotate(-90deg) scale(.85); opacity:0; } to { transform:none; opacity:1; } }
		@keyframes bbSpin { to { transform:rotate(360deg); } }
		@keyframes bbBeat { 0%,100% { transform:scale(1); } 10% { transform:scale(1.08); } 20% { transform:scale(1); } 30% { transform:scale(1.05); } }
		@keyframes bbPing { 0% { box-shadow:0 0 0 0 rgba(16,185,129,.6); } 100% { box-shadow:0 0 0 8px rgba(16,185,129,0); } }
		@keyframes bbBlink { 50% { opacity:.45; } }
		@keyframes bbShimmer { to { background-position:-200% 0; } }

		@media (max-width:1100px) { .bb-kpis, .bb-groups { grid-template-columns:repeat(2,minmax(0,1fr)); } .bb-two { grid-template-columns:1fr; } }
		@media (max-width:560px) { .bb { padding:16px; } .bb-kpis, .bb-groups { grid-template-columns:1fr 1fr; gap:10px; } }
		@media (prefers-reduced-motion:reduce) { .bb *, .bb *::before, .bb *::after { animation:none !important; transition:none !important; }
			.bb-area-line, .bb-spark-line { stroke-dashoffset:0; } .bb-area-fill, .bb-dot, .bb-arc { opacity:1; } }
		`;
		document.head.appendChild(s);
	}
}