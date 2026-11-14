// Blood Bank Workbench — Hodan Hospital
// Pipeline-ka Blood Requests: qof kastaa wuxuu arkaa tiirarka role-kiisa oo kaliya.
// Xogta: bloodbank.dashboard.get_workbench_data  (30 ilbiriqsi kasta ayuu is-cusboonaysiiyaa)

frappe.pages["blood-workbench"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Blood Bank Workbench", single_column: true });
	const wb = new BBWorkbench(page.main.get(0), () =>
		new Promise((resolve) =>
			frappe.call({ method: "bloodbank.dashboard.get_workbench_data", callback: (r) => resolve(r.message) })
		)
	);
	wb.start();
};

const WB_STAGE = {
	requested:  { color: "#64748b", icon: "inbox" },
	donor:      { color: "#f97316", icon: "user" },
	payment:    { color: "#f59e0b", icon: "card" },
	sample:     { color: "#ec4899", icon: "drop" },
	lab:        { color: "#14b8a6", icon: "flask" },
	crossmatch: { color: "#6366f1", icon: "link" },
	ready:      { color: "#3b82f6", icon: "box" },
	issued:     { color: "#8b5cf6", icon: "send" },
	completed:  { color: "#10b981", icon: "check" },
};
const WB_ICONS = {
	drop: '<path d="M12 2.7S5 10 5 14.5a7 7 0 0 0 14 0C19 10 12 2.7 12 2.7z"/>',
	inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13l3.5 7v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z"/>',
	user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
	card: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/>',
	flask: '<path d="M9 2v6L4 18a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3L15 8V2"/><path d="M8 2h8"/><path d="M7 14h10"/>',
	link: '<path d="M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/>',
	box: '<path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5"/><path d="M12 13v8"/>',
	send: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
	check: '<path d="M20 6 9 17l-5-5"/>',
	search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
	plus: '<path d="M12 5v14M5 12h14"/>',
	refresh: '<path d="M21 12a9 9 0 1 1-2.6-6.4L21 8"/><path d="M21 3v5h-5"/>',
	arrow: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
	alert: '<path d="M12 9v4M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
	clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
const wbIcon = (n, s = 16) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
	stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${WB_ICONS[n] || ""}</svg>`;
const wbEsc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class BBWorkbench {
	constructor(root, fetcher) {
		this.root = root;
		this.fetcher = fetcher;
		this.filter = { q: "", urgent: false };
		this.injectCss();
		this.root.innerHTML = `<div class="wb">${this.skeleton()}</div>`;
		this.el = this.root.querySelector(".wb");
		this.el.querySelector(".wb-refresh").addEventListener("click", () => this.load(true));
		this.el.querySelector(".wb-search input").addEventListener("input", (e) => {
			this.filter.q = e.target.value.trim().toLowerCase();
			this.draw();
		});
		this.el.querySelector(".wb-urgent").addEventListener("click", (e) => {
			this.filter.urgent = !this.filter.urgent;
			e.currentTarget.classList.toggle("on", this.filter.urgent);
			this.draw();
		});
	}

	start() {
		this.load();
		this.timer = setInterval(() => {
			if (!document.body.contains(this.root)) return clearInterval(this.timer);
			this.load();
		}, 30000);
	}

	async load(spin) {
		const btn = this.el.querySelector(".wb-refresh");
		if (spin) btn.classList.add("spin");
		try {
			const d = await this.fetcher();
			if (d) { this.data = d; this.draw(true); }
		} finally {
			setTimeout(() => btn.classList.remove("spin"), 600);
		}
	}

	visibleCards() {
		const { q, urgent } = this.filter;
		return (this.data.cards || []).filter((c) =>
			(!urgent || this.isUrgent(c)) &&
			(!q || [c.patient, c.name, c.group, c.component, c.status].join(" ").toLowerCase().includes(q)));
	}

	isUrgent(c) { return /emerg|urgent|stat/i.test(c.urgency || ""); }

	draw(fresh) {
		const d = this.data;
		this.el.querySelector(".wb-updated").textContent = `Updated ${d.updated}`;
		const newBtn = this.el.querySelector(".wb-new");
		newBtn.style.display = d.can_create ? "" : "none";

		const board = this.el.querySelector(".wb-board");
		if (!d.stages.length) {
			board.innerHTML = `<div class="wb-noaccess">${wbIcon("alert", 28)}<b>No access</b>
				<span>Your role has no blood bank steps. Ask the system manager to add your role.</span></div>`;
			this.el.querySelector(".wb-summary").innerHTML = "";
			return;
		}

		const cards = this.visibleCards();
		const by = {};
		cards.forEach((c) => (by[c.stage] = by[c.stage] || []).push(c));

		// Summary chips
		this.el.querySelector(".wb-summary").innerHTML = d.stages.map((s) => {
			const n = (by[s.key] || []).length, m = WB_STAGE[s.key];
			return `<a class="wb-chip" href="#wb-col-${s.key}" style="--c:${m.color}">
				<i>${wbIcon(m.icon, 14)}</i><span>${wbEsc(s.title)}</span><b>${n}</b></a>`;
		}).join("");

		// Columns
		board.innerHTML = d.stages.map((s, ci) => {
			const list = by[s.key] || [], m = WB_STAGE[s.key];
			const body = list.length
				? list.map((c, i) => this.card(c, s, i)).join("")
				: `<div class="wb-empty">${wbIcon("check", 22)}<span>All clear</span></div>`;
			return `
			<section class="wb-col" id="wb-col-${s.key}" style="--c:${m.color}; animation-delay:${fresh ? ci * 60 : 0}ms">
				<header>
					<div class="wb-col-title"><i>${wbIcon(m.icon, 15)}</i>${wbEsc(s.title)}</div>
					<span class="wb-count">${list.length}</span>
				</header>
				<div class="wb-col-body">${body}</div>
			</section>`;
		}).join("");
	}

	card(c, s, i) {
		const urgent = this.isUrgent(c);
		return `
		<article class="wb-card ${urgent ? "urgent" : ""}" style="animation-delay:${i * 45}ms">
			<div class="wb-card-top">
				<div class="wb-drop"><svg viewBox="3 1 18 22" width="34" height="42">
					<path d="M12 1.8S4 10.3 4 15.2a8 8 0 0 0 16 0C20 10.3 12 1.8 12 1.8z"/></svg>
					<span>${wbEsc(c.group || "?")}</span></div>
				<div class="wb-who">
					<b title="${wbEsc(c.patient)}">${wbEsc(c.patient || "—")}</b>
					<a href="${c.request_link}">${wbEsc(c.name)}</a>
				</div>
			</div>
			<div class="wb-meta">
				${urgent ? `<span class="wb-urg">${wbIcon("alert", 12)}${wbEsc(c.urgency)}</span>` : ""}
				<span>${wbIcon("drop", 13)}${wbEsc(c.component || "—")}</span>
				<span><b>${c.units || 0}</b> unit${c.units == 1 ? "" : "s"}</span>
				${c.donors ? `<span>${wbIcon("user", 13)}${c.donors} donor${c.donors > 1 ? "s" : ""}</span>` : ""}
			</div>
			<div class="wb-foot">
				<span class="wb-ago">${wbIcon("clock", 12)}${wbEsc(c.ago)}</span>
				${s.can_act === false ? "" : `<a class="wb-act" href="${c.link}">${wbEsc(s.action)}${wbIcon("arrow", 14)}</a>`}
			</div>
		</article>`;
	}

	skeleton() {
		return `
		<div class="wb-header">
			<div class="wb-brand">
				<div class="wb-logo">${wbIcon("drop", 24)}</div>
				<div><h1>Blood Bank Workbench</h1><p>Every blood request, step by step · <span class="wb-updated">Loading…</span></p></div>
			</div>
			<div class="wb-actions">
				<label class="wb-search">${wbIcon("search", 15)}<input placeholder="Search patient, BR, group…"></label>
				<button class="wb-btn wb-urgent">${wbIcon("alert", 15)}<span>Emergency</span></button>
				<button class="wb-btn wb-refresh" title="Refresh">${wbIcon("refresh", 15)}</button>
				<a class="wb-btn wb-primary wb-new" href="/app/blood-request/new">${wbIcon("plus", 15)}<span>New Request</span></a>
			</div>
		</div>
		<nav class="wb-summary"></nav>
		<div class="wb-board">${'<section class="wb-col wb-ghost"><div class="wb-shimmer"></div></section>'.repeat(4)}</div>`;
	}

	injectCss() {
		if (document.getElementById("wb-css")) return;
		const s = document.createElement("style");
		s.id = "wb-css";
		s.textContent = `
		.wb { --bg:#f6f7fb; --card:#fff; --text:#0f172a; --muted:#64748b; --line:#eef0f5; --track:#f1f5f9; --rose:#e11d48;
			font-family:Inter,-apple-system,"Segoe UI",Roboto,sans-serif; color:var(--text); background:var(--bg);
			margin:0 -15px; padding:24px 24px 40px; border-radius:16px; }
		[data-theme="dark"] .wb { --bg:#0b1220; --card:#111a2e; --text:#e2e8f0; --muted:#94a3b8; --line:#1e293b; --track:#1e293b; }

		.wb-header { display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap; margin-bottom:18px; }
		.wb-brand { display:flex; align-items:center; gap:14px; }
		.wb-logo { width:50px; height:50px; border-radius:16px; display:grid; place-items:center; color:#fff;
			background:linear-gradient(135deg,#fb7185,#e11d48 55%,#9f1239); box-shadow:0 10px 24px -8px rgba(225,29,72,.6);
			animation:wbBeat 2.4s ease-in-out infinite; }
		.wb h1 { margin:0; font-size:22px; font-weight:750; letter-spacing:-.3px; color:var(--text); }
		.wb-brand p { margin:2px 0 0; color:var(--muted); font-size:13px; }
		.wb-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
		.wb-search { display:flex; align-items:center; gap:8px; background:var(--card); border:1px solid var(--line);
			border-radius:12px; padding:0 12px; height:38px; color:var(--muted); transition:border-color .2s, box-shadow .2s; }
		.wb-search:focus-within { border-color:#fda4af; box-shadow:0 0 0 4px rgba(225,29,72,.08); }
		.wb-search input { border:0; outline:0; background:transparent; color:var(--text); width:220px; font-size:13px; }
		.wb-btn { display:inline-flex; align-items:center; gap:7px; height:38px; padding:0 14px; border-radius:12px; cursor:pointer;
			border:1px solid var(--line); background:var(--card); color:var(--text) !important; font-size:13px; font-weight:600;
			text-decoration:none !important; transition:all .2s; }
		.wb-btn:hover { transform:translateY(-1px); border-color:#fecdd3; color:var(--rose) !important; }
		.wb-urgent.on { background:#fff1f2; border-color:#fda4af; color:var(--rose) !important; }
		.wb-refresh.spin svg { animation:wbSpin .7s linear infinite; }
		.wb-primary { border:0; color:#fff !important; background:linear-gradient(135deg,#fb7185,#e11d48);
			box-shadow:0 8px 18px -8px rgba(225,29,72,.7); }
		.wb-primary:hover { color:#fff !important; filter:brightness(1.05); }

		.wb-summary { display:flex; gap:8px; overflow-x:auto; padding:2px 2px 14px; scrollbar-width:none; }
		.wb-chip { display:inline-flex; align-items:center; gap:8px; flex:none; padding:7px 12px 7px 8px; border-radius:999px;
			background:var(--card); border:1px solid var(--line); color:var(--text) !important; text-decoration:none !important;
			font-size:12.5px; font-weight:600; transition:transform .2s, box-shadow .2s; animation:wbUp .4s ease both; }
		.wb-chip:hover { transform:translateY(-2px); box-shadow:0 8px 18px -12px var(--c); }
		.wb-chip i { width:24px; height:24px; border-radius:50%; display:grid; place-items:center; color:var(--c);
			background:color-mix(in srgb, var(--c) 14%, transparent); }
		.wb-chip b { min-width:22px; text-align:center; padding:1px 7px; border-radius:999px; color:#fff; background:var(--c); font-size:11.5px; }

		.wb-board { display:grid; grid-auto-flow:column; grid-auto-columns:minmax(290px,1fr); gap:16px; overflow-x:auto;
			padding-bottom:10px; align-items:start; scroll-snap-type:x proximity; }
		.wb-col { background:color-mix(in srgb, var(--c, #94a3b8) 5%, var(--card)); border:1px solid var(--line); border-radius:20px;
			padding:12px; min-height:200px; scroll-snap-align:start; animation:wbUp .55s cubic-bezier(.2,.8,.2,1) both; }
		.wb-col > header { display:flex; justify-content:space-between; align-items:center; padding:4px 6px 12px;
			border-bottom:2px solid color-mix(in srgb, var(--c) 30%, transparent); margin-bottom:12px; }
		.wb-col-title { display:flex; align-items:center; gap:8px; font-weight:700; font-size:14px; }
		.wb-col-title i { width:28px; height:28px; border-radius:9px; display:grid; place-items:center; color:#fff; background:var(--c);
			box-shadow:0 6px 14px -6px var(--c); }
		.wb-count { font-size:12px; font-weight:700; color:var(--c); background:color-mix(in srgb, var(--c) 12%, transparent);
			padding:2px 10px; border-radius:999px; }
		.wb-col-body { display:grid; gap:10px; max-height:calc(100vh - 300px); overflow-y:auto; padding:2px; }

		.wb-card { position:relative; background:var(--card); border:1px solid var(--line); border-radius:16px; padding:14px;
			box-shadow:0 1px 2px rgba(15,23,42,.04), 0 6px 18px -12px rgba(15,23,42,.18);
			animation:wbPop .45s cubic-bezier(.2,1.2,.4,1) both; transition:transform .2s, box-shadow .2s; overflow:hidden; }
		.wb-card::before { content:""; position:absolute; left:0; top:12px; bottom:12px; width:3px; border-radius:0 3px 3px 0; background:var(--c); }
		.wb-card:hover { transform:translateY(-3px); box-shadow:0 16px 30px -18px rgba(15,23,42,.45); }
		.wb-card.urgent { border-color:#fda4af; animation:wbPop .45s cubic-bezier(.2,1.2,.4,1) both, wbPulse 2s 0.5s infinite; }
		.wb-card.urgent::before { background:var(--rose); }
		.wb-card-top { display:flex; align-items:center; gap:10px; }
		.wb-drop { position:relative; width:34px; height:42px; flex:none; }
		.wb-drop svg { display:block; filter:drop-shadow(0 5px 6px rgba(190,18,60,.3)); } .wb-drop path { fill:#e11d48; }
		.wb-drop span { position:absolute; left:0; right:0; top:64%; transform:translateY(-50%); text-align:center; color:#fff;
			font-weight:800; font-size:11px; letter-spacing:-.3px; }
		.wb-who { flex:1; min-width:0; display:flex; flex-direction:column; }
		.wb-who b { font-size:14px; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
		.wb-who a { font-size:12px; color:var(--muted) !important; text-decoration:none !important; }
		.wb-who a:hover { color:var(--rose) !important; }
		.wb-meta .wb-urg { color:var(--rose); background:#fff1f2; font-weight:700; font-size:11px; text-transform:uppercase;
			letter-spacing:.3px; animation:wbBlink 1.6s ease-in-out infinite; }
		.wb-meta .wb-urg svg { color:var(--rose); }
		.wb-meta { display:flex; flex-wrap:wrap; gap:6px; margin:12px 0; }
		.wb-meta span { display:inline-flex; align-items:center; gap:5px; font-size:12px; color:var(--muted);
			background:var(--track); padding:4px 9px; border-radius:8px; }
		.wb-meta span svg { color:var(--rose); } .wb-meta b { color:var(--text); }
		.wb-foot { display:flex; justify-content:space-between; align-items:center; gap:8px; padding-top:10px; border-top:1px dashed var(--line); }
		.wb-ago { display:inline-flex; align-items:center; gap:5px; font-size:11.5px; color:var(--muted); white-space:nowrap;
			overflow:hidden; text-overflow:ellipsis; min-width:0; }
		.wb-act { display:inline-flex; align-items:center; gap:5px; font-size:12.5px; font-weight:700; color:var(--c) !important;
			text-decoration:none !important; padding:6px 10px; border-radius:10px; white-space:nowrap; flex:none;
			background:color-mix(in srgb, var(--c) 10%, transparent); transition:all .2s; }
		.wb-act:hover { background:var(--c); color:#fff !important; }
		.wb-act:hover svg { transform:translateX(3px); } .wb-act svg { transition:transform .2s; }

		.wb-empty { display:flex; flex-direction:column; align-items:center; gap:6px; padding:28px 0; color:var(--muted); font-size:12.5px;
			border:1.5px dashed var(--line); border-radius:14px; }
		.wb-empty svg { color:var(--c); opacity:.7; }
		.wb-noaccess { grid-column:1/-1; display:flex; flex-direction:column; align-items:center; gap:8px; padding:60px 20px;
			color:var(--muted); background:var(--card); border-radius:20px; border:1px solid var(--line); text-align:center; }
		.wb-noaccess svg { color:#f59e0b; } .wb-noaccess b { color:var(--text); font-size:16px; }
		.wb-ghost { min-height:320px; }
		.wb-shimmer { height:290px; border-radius:14px; background:linear-gradient(90deg,var(--track) 0%,var(--line) 40%,var(--track) 80%);
			background-size:200% 100%; animation:wbShimmer 1.3s linear infinite; }

		@keyframes wbUp { from { opacity:0; transform:translateY(14px); } to { opacity:1; transform:none; } }
		@keyframes wbPop { from { opacity:0; transform:translateY(8px) scale(.97); } to { opacity:1; transform:none; } }
		@keyframes wbPulse { 0%,100% { box-shadow:0 0 0 0 rgba(225,29,72,.35); } 50% { box-shadow:0 0 0 6px rgba(225,29,72,0); } }
		@keyframes wbBeat { 0%,100% { transform:scale(1); } 10% { transform:scale(1.08); } 20% { transform:scale(1); } 30% { transform:scale(1.05); } }
		@keyframes wbBlink { 50% { opacity:.55; } }
		@keyframes wbSpin { to { transform:rotate(360deg); } }
		@keyframes wbShimmer { to { background-position:-200% 0; } }
		@media (max-width:700px) { .wb { padding:16px; } .wb-search input { width:140px; } .wb-board { grid-auto-columns:85%; } }
		@media (prefers-reduced-motion:reduce) { .wb *, .wb *::before { animation:none !important; transition:none !important; } }
		`;
		document.head.appendChild(s);
	}
}