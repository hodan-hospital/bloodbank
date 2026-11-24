// Blood Bank Workbench — Frappe Page "blood-workbench"
// Server methods live in blood_workbench.py in this same folder.
// If your module folder is not "bloodbank", change BBW_METHOD below.
const BBW_METHOD = "bloodbank.bloodbank.page.blood_workbench.blood_workbench";
// Logo file: apps/bloodbank/bloodbank/public/images/hodan_hospital_logo.png
const BBW_LOGO = "/assets/bloodbank/images/hodan_hospital_logo.png";

const BBW_ICONS = {
	home: "M3 11 12 3l9 8M5 10v10h5v-6h4v6h5V10",
	req: "M9 4h6v3H9zM7 5H5v16h14V5h-2M8 12h8M8 16h6",
	donor: "M16 20v-1a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v1M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 20v-1a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8",
	pay: "M2 6h20v12H2zM2 10h20M6 15h4",
	sample: "M9 3h6M10 3v14a2 2 0 0 0 4 0V3M10 11h4",
	lab: "M9 3h6M10 3v6L4 19a1.5 1.5 0 0 0 1.3 2h13.4a1.5 1.5 0 0 0 1.3-2L14 9V3M7 15h10",
	cross: "M4 7h14l-3-3M20 17H6l3 3",
	ready: "M3 7l9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4M12 11v10",
	issued: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
	done: "M22 11.1V12a10 10 0 1 1-5.9-9.1M22 4 12 14l-3-3",
	inv: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01",
	drop: "M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z",
	report: "M4 5h16M4 10h16M4 15h10M4 20h7",
	search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-3.5-3.5",
	plus: "M12 5v14M5 12h14",
	arrow: "M5 12h14M13 6l6 6-6 6",
	clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
	alarm: "M7 18v-6a5 5 0 0 1 10 0v6M5 21h14M12 3v2M4.2 6.2l1.4 1.4M19.8 6.2l-1.4 1.4",
	refresh: "M21 12a9 9 0 1 1-2.6-6.4M21 4v5h-5",
	bolt: "M13 2 4 14h7l-1 8 9-12h-7z",
	grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
};

const BBW_STAGE_STYLE = {
	requested:         { icon: "req",    fg: "#1d4ed8", tile: "#dbeafe", tint: "#f3f7ff", edge: "#d6e3fb", dot: "#3b82f6", action: __("Check stock"),       empty: __("No new requests") },
	awaiting_donor:    { icon: "donor",  fg: "#c2410c", tile: "#ffedd5", tint: "#fff8f1", edge: "#fde3c8", dot: "#ea580c", action: __("Add donor"),         empty: __("No requests waiting for a donor") },
	awaiting_payment:  { icon: "pay",    fg: "#15803d", tile: "#dcfce7", tint: "#f3fcf6", edge: "#cdeed8", dot: "#16a34a", action: __("Collect payment"),   empty: __("No pending payments") },
	sample_collection: { icon: "sample", fg: "#7e22ce", tile: "#f3e8ff", tint: "#faf6ff", edge: "#e8d9fb", dot: "#9333ea", action: __("Collect sample"),    empty: __("No samples to collect") },
	lab_testing:       { icon: "lab",    fg: "#0f766e", tile: "#ccfbf1", tint: "#f1fcfa", edge: "#c8efe8", dot: "#0d9488", action: __("Enter results"),     empty: __("No pending lab tests") },
	crossmatching:     { icon: "cross",  fg: "#4338ca", tile: "#e0e7ff", tint: "#f5f6ff", edge: "#d9defb", dot: "#6366f1", action: __("Record crossmatch"), empty: __("No crossmatches pending") },
	ready_to_issue:    { icon: "ready",  fg: "#0369a1", tile: "#e0f2fe", tint: "#f2f9ff", edge: "#cfe7f8", dot: "#0284c7", action: __("Issue blood"),       empty: __("Nothing ready to issue") },
	issued:            { icon: "issued", fg: "#be185d", tile: "#fce7f3", tint: "#fdf5f9", edge: "#f6d5e6", dot: "#db2777", action: __("Start transfusion"), empty: __("No units out on the wards") },
	completed:         { icon: "done",   fg: "#047857", tile: "#d1fae5", tint: "#f1fbf6", edge: "#c9eedc", dot: "#059669", action: __("View"),              empty: __("No completed requests this week") },
};

const BBW_HIGH_PRIORITY = ["emergency", "urgent", "stat", "critical"];

frappe.pages["blood-workbench"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({ parent: wrapper, title: __("Blood Bank Workbench"), single_column: true });
	$(wrapper).addClass("bbw-page");
	wrapper.bbw = new BloodWorkbench(wrapper);
};

frappe.pages["blood-workbench"].on_page_show = function (wrapper) {
	if (wrapper.bbw && wrapper.bbw.loaded) wrapper.bbw.refresh(true);
};

class BloodWorkbench {
	constructor(wrapper) {
		this.wrapper = wrapper;
		this.loaded = false;
		this.state = { stage: "all", search: "", emergency: false };
		this.data = { stages: [], cards: [], links: {}, bg_options: [] };
		this.$root = $('<div class="bbw"></div>').appendTo($(wrapper).find(".layout-main-section"));
		this.render_shell();
		this.bind_events();
		this.refresh();
		this.timer = setInterval(() => {
			if (frappe.get_route_str() === "blood-workbench" && !document.hidden) this.refresh(true);
		}, 60000);
	}

	// ---------- helpers ----------
	esc(v) {
		return frappe.utils.escape_html(v == null ? "" : String(v));
	}

	icon(name, size = 20, color = "currentColor", width = 2) {
		return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${BBW_ICONS[name] || ""}"/></svg>`;
	}

	style(key) {
		return BBW_STAGE_STYLE[key] || BBW_STAGE_STYLE.requested;
	}

	is_high(card) {
		return BBW_HIGH_PRIORITY.includes((card.priority || "").toLowerCase());
	}

	ago(dt) {
		try {
			return frappe.datetime.prettyDate(dt);
		} catch (e) {
			return frappe.datetime.str_to_user(dt);
		}
	}

	// ---------- data ----------
	refresh(silent) {
		frappe.call({
			method: `${BBW_METHOD}.get_workbench_data`,
			freeze: !silent && !this.loaded,
			callback: (r) => {
				if (!r.message) return;
				this.data = r.message;
				this.loaded = true;
				if (this.data.unmapped && this.data.unmapped.length) {
					console.warn("Blood Workbench: statuses not mapped to any step:", this.data.unmapped);
				}
				this.render();
			},
		});
	}

	filtered_cards() {
		const q = this.state.search.trim().toLowerCase();
		return (this.data.cards || []).filter((c) => {
			if (this.state.emergency && !this.is_high(c)) return false;
			if (!q) return true;
			return [c.name, c.patient_name, c.patient, c.blood_group, c.donor_name, c.donor, (c.components || []).join(" ")]
				.join(" ")
				.toLowerCase()
				.includes(q);
		});
	}

	counts() {
		const counts = {};
		(this.data.stages || []).forEach((s) => (counts[s.key] = 0));
		(this.data.cards || []).forEach((c) => (counts[c.stage] = (counts[c.stage] || 0) + 1));
		return counts;
	}

	// ---------- layout ----------
	render_shell() {
		const user = frappe.session.user_fullname || frappe.session.user;
		const initial = (user || "?").trim().charAt(0).toUpperCase();
		this.$root.html(`
			<div class="bbw-layout">
				<aside class="bbw-side">
					<div class="bbw-brand">
						<div class="bbw-logo-box"><img class="bbw-logo" src="${BBW_LOGO}" alt="Hodan Hospital"></div>
						<div class="bbw-brand-sub">${__("Blood Bank Management System")}</div>
					</div>
					<nav class="bbw-nav" aria-label="${__("Blood bank")}">
						<button class="bbw-nav-item bbw-nav-dash" data-stage="all">${this.icon("home")} ${__("Dashboard")}</button>
						<div class="bbw-nav-head">${__("WORKFLOW STEPS")}</div>
						<ol class="bbw-steps"></ol>
						<div class="bbw-nav-head">${__("MORE")}</div>
						<a class="bbw-nav-item" href="/app/blood-inventory">${this.icon("inv")} ${__("Blood Inventory")}</a>
						<a class="bbw-nav-item" href="/app/blood-transfusion">${this.icon("drop")} ${__("Blood Transfusion")}</a>
						<a class="bbw-nav-item" href="/app/blood-request/view/report">${this.icon("report")} ${__("Reports")}</a>
					</nav>
					<div class="bbw-side-foot">
						<svg width="190" height="70" viewBox="0 0 190 70" aria-hidden="true"><rect x="6" y="6" width="40" height="50" rx="9" fill="#e11d48"/><rect x="12" y="20" width="28" height="30" rx="5" fill="#9f1239"/><rect x="18" y="0" width="16" height="8" rx="3" fill="#cbd5e1"/><path d="M26 56v8" stroke="#cbd5e1" stroke-width="3"/><path d="M52 40h40l8-18 10 34 9-24 6 8h60" fill="none" stroke="#38bdf8" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/></svg>
						<div class="bbw-slogan">${__("Give Blood…")}<br>${__("Save Lives")}</div>
					</div>
				</aside>

				<div class="bbw-content">
					<header class="bbw-top">
						<label class="bbw-search">
							${this.icon("search", 18, "#334155", 2.2)}
							<input type="search" class="bbw-search-input" placeholder="${__("Search patient, BR, group…")}" aria-label="${__("Search")}">
						</label>
						<div class="bbw-top-right">
							<button class="bbw-emergency" aria-pressed="false">${this.icon("alarm", 18, "#fff", 2.2)} ${__("Emergency")}</button>
							<button class="bbw-icon-btn bbw-refresh" aria-label="${__("Refresh")}">${this.icon("refresh", 18, "#0f172a")}</button>
							<div class="bbw-user"><span class="bbw-avatar">${this.esc(initial)}</span><span>${this.esc(user)}</span></div>
						</div>
					</header>

					<main class="bbw-main">
						<section class="bbw-hero">
							<div class="bbw-hero-left">
								<svg width="56" height="68" viewBox="0 0 56 68" aria-hidden="true"><path d="M28 2S4 30 4 44a24 24 0 0 0 48 0C52 30 28 2 28 2z" fill="#e11d48"/><path d="M16 44a12 12 0 0 0 9 11" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round" opacity=".85"/></svg>
								<div>
									<h1>${__("Blood Bank Workbench")}</h1>
									<p>${__("Every blood request, step by step")} · ${__("Updated")}: <span class="bbw-updated">—</span></p>
								</div>
							</div>
							<div class="bbw-hero-right">
								<svg class="bbw-pulse" width="250" height="70" viewBox="0 0 250 70" aria-hidden="true"><path d="M20 22s-12 14-12 22a12 12 0 0 0 24 0c0-8-12-22-12-22z" fill="#e11d48"/><path d="M34 44h70l10-26 12 46 12-34 8 14h100" fill="none" stroke="#f43f5e" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" opacity=".75"/></svg>
								<button class="bbw-new">${this.icon("plus", 18, "#fff", 2.6)} ${__("New Request")}</button>
							</div>
						</section>

						<section class="bbw-kpis" aria-label="${__("Step totals")}"></section>
						<section class="bbw-tabs" role="tablist" aria-label="${__("Filter by step")}"></section>
						<section class="bbw-notice" hidden></section>
						<section class="bbw-board" aria-label="${__("Workflow board")}"></section>
					</main>
				</div>
			</div>
		`);
		// Sidebar sticks just under Frappe's navbar (or at the very top if it is hidden)
		const set_top = () => {
			const nav = document.querySelector("header.navbar, .navbar.sticky-top, nav.navbar");
			const h = nav && nav.offsetParent !== null ? nav.getBoundingClientRect().height : 0;
			this.$root[0].style.setProperty("--bbw-top", `${Math.round(h)}px`);
		};
		set_top();
		setTimeout(set_top, 500);
		$(window).on("resize", frappe.utils.debounce(set_top, 200));

		// If the logo file is missing, fall back to the site's app logo
		this.$root.find(".bbw-logo").on("error", function () {
			const fallback = (frappe.boot && frappe.boot.app_logo_url) || "";
			if (fallback && this.getAttribute("src") !== fallback) this.setAttribute("src", fallback);
		});
	}

	render() {
		const counts = this.counts();
		const stages = this.data.stages || [];
		const total = (this.data.cards || []).length;
		const active = this.state.stage;

		// updated time
		this.$root.find(".bbw-updated").text(frappe.datetime.str_to_user(this.data.updated || frappe.datetime.now_datetime()));

		// sidebar steps
		this.$root.find(".bbw-nav-dash").toggleClass("active", active === "all");
		this.$root.find(".bbw-steps").html(
			stages.map((s, i) => {
				const st = this.style(s.key);
				const n = counts[s.key] || 0;
				return `<li><button class="bbw-step ${active === s.key ? "active" : ""}" data-stage="${s.key}">
					<span class="bbw-step-num" style="background:${st.dot}">${i + 1}</span>
					<span class="bbw-step-label">${this.esc(__(s.label))}</span>
					${n ? `<span class="bbw-step-count">${n}</span>` : ""}
				</button></li>`;
			}).join("")
		);

		// KPI cards
		this.$root.find(".bbw-kpis").html(
			stages.map((s) => {
				const st = this.style(s.key);
				return `<button class="bbw-kpi" data-stage="${s.key}" style="background:${st.tint};border-color:${st.edge}">
					<span class="bbw-kpi-icon" style="background:${st.tile}">${this.icon(st.icon, 30, st.fg)}</span>
					<span class="bbw-kpi-text"><span class="bbw-kpi-num">${counts[s.key] || 0}</span><span class="bbw-kpi-label" style="color:${st.fg}">${this.esc(__(s.label))}</span></span>
				</button>`;
			}).join("")
		);

		// Tabs
		this.$root.find(".bbw-tabs").html(
			`<button role="tab" class="bbw-tab ${active === "all" ? "active" : ""}" data-stage="all" aria-selected="${active === "all"}">
				${this.icon("grid", 18)} ${__("All")} <span class="bbw-tab-count">${total}</span>
			</button>` +
			stages.map((s) => {
				const st = this.style(s.key);
				const on = active === s.key;
				return `<button role="tab" class="bbw-tab ${on ? "active" : ""}" data-stage="${s.key}" aria-selected="${on}">
					${this.icon(st.icon, 18, on ? "#fff" : st.fg, 2.2)} ${this.esc(__(s.label))}
					<span class="bbw-tab-count" style="${on ? "" : `background:${st.tile};color:${st.fg}`}">${counts[s.key] || 0}</span>
				</button>`;
			}).join("")
		);

		// Unmapped statuses notice (helps admins fix STAGES in blood_workbench.py)
		const unmapped = this.data.unmapped || [];
		const $notice = this.$root.find(".bbw-notice");
		if (unmapped.length && frappe.user.has_role("System Manager")) {
			$notice.prop("hidden", false).html(
				`${__("Some Blood Request statuses are not linked to a workflow step and are hidden")}: <strong>${unmapped.map((u) => this.esc(u)).join(", ")}</strong>. ${__("Add them to STAGES in blood_workbench.py.")}`
			);
		} else {
			$notice.prop("hidden", true).empty();
		}

		this.$root.find(".bbw-emergency").toggleClass("on", this.state.emergency).attr("aria-pressed", this.state.emergency);
		this.render_board();
	}

	render_board() {
		const stages = this.data.stages || [];
		const order = {};
		stages.forEach((st, i) => (order[st.key] = i));
		const label = {};
		stages.forEach((st) => (label[st.key] = st.label));

		const rows = this.filtered_cards()
			.filter((c) => this.state.stage === "all" || c.stage === this.state.stage)
			.sort((a, b) =>
				(order[a.stage] - order[b.stage]) ||
				((this.is_high(b) ? 1 : 0) - (this.is_high(a) ? 1 : 0)) ||
				String(b.creation).localeCompare(String(a.creation))
			);

		const title = this.state.stage === "all" ? __("All requests") : __(label[this.state.stage] || "");
		const body = rows.length
			? rows.map((c, i) => this.row_html(c, i + 1)).join("")
			: `<tr><td colspan="9"><div class="bbw-empty">
					<div class="bbw-empty-title">${__("All clear!")}</div>
					<div class="bbw-empty-sub">${__("No requests in this step")}</div>
				</div></td></tr>`;

		this.$root.find(".bbw-board").html(`
			<div class="bbw-table-card">
				<div class="bbw-table-head">
					<h2>${this.esc(title)}</h2>
					<span class="bbw-table-count">${rows.length} ${rows.length === 1 ? __("request") : __("requests")}</span>
				</div>
				<div class="bbw-table-wrap">
					<table class="bbw-table">
						<thead>
							<tr>
								<th>#</th>
								<th>${__("Patient")}</th>
								<th>${__("Component")}</th>
								<th>${__("Units")}</th>
								<th>${__("Priority")}</th>
								<th>${__("Donor")}</th>
								<th>${__("Step")}</th>
								<th>${__("Requested")}</th>
								<th><span class="sr-only">${__("Action")}</span></th>
							</tr>
						</thead>
						<tbody>${body}</tbody>
					</table>
				</div>
			</div>
		`);
	}

	row_html(c, n) {
		const st = this.style(c.stage);
		const step_no = (this.data.stages || []).findIndex((x) => x.key === c.stage) + 1;
		const step_label = ((this.data.stages || []).find((x) => x.key === c.stage) || {}).label || c.stage;

		const comps = (c.components || []).length
			? c.components.map((x) => `<span class="bbw-chip bbw-chip-comp">${this.esc(x)}</span>`).join(" ")
			: `<span class="bbw-muted">—</span>`;
		const units = c.units ? `<strong>${this.esc(c.units)}</strong>` : `<span class="bbw-muted">—</span>`;
		const prio = c.priority
			? (this.is_high(c)
				? `<span class="bbw-chip bbw-chip-red bbw-chip-strong"><svg width="12" height="12" viewBox="0 0 24 24" fill="#be123c" aria-hidden="true"><path d="${BBW_ICONS.bolt}"/></svg>${this.esc(c.priority)}</span>`
				: `<span class="bbw-chip">${this.esc(c.priority)}</span>`)
			: `<span class="bbw-muted">—</span>`;

		let donor = `<span class="bbw-muted">—</span>`;
		if (c.donor) {
			donor = `<div class="bbw-donor-cell">
				<span class="bbw-donor-name">${this.esc(c.donor_name || c.donor)}</span>
				${c.donor_bg ? `<span class="bbw-donor-bg">${this.esc(c.donor_bg)}</span>` : ""}
				${c.donor_bg_missing ? `<button class="bbw-set-bg" data-name="${this.esc(c.name)}">${__("Set group")}</button>` : ""}
			</div>`;
		} else if (c.donors) {
			donor = `<span class="bbw-chip bbw-chip-red">${this.esc(c.donors)} ${c.donors == 1 ? __("donor") : __("donors")}</span>`;
		}

		return `<tr class="bbw-row" data-name="${this.esc(c.name)}" tabindex="0" style="--bbw-row:${st.fg}">
			<td class="bbw-num">${n}</td>
			<td>
				<div class="bbw-patient">
					<span class="bbw-drop">
						<svg width="32" height="40" viewBox="0 0 36 44" aria-hidden="true"><path d="M18 1S2 20 2 29a16 16 0 0 0 32 0C34 20 18 1 18 1z" fill="#e11d48"/></svg>
						<span>${this.esc(c.blood_group || "?")}</span>
					</span>
					<div class="bbw-patient-text">
						<div class="bbw-patient-name" title="${this.esc(c.patient_name)}">${this.esc(c.patient_name)}</div>
						<div class="bbw-patient-br">${this.esc(c.name)}</div>
					</div>
				</div>
			</td>
			<td>${comps}</td>
			<td>${units}</td>
			<td>${prio}</td>
			<td>${donor}</td>
			<td><span class="bbw-step-pill" style="color:${st.fg};background:${st.tile}"><span class="bbw-step-pill-num" style="background:${st.fg}">${step_no}</span>${this.esc(__(step_label))}</span></td>
			<td class="bbw-ago-cell">${this.icon("clock", 14, "#475569")} ${this.esc(this.ago(c.creation))}</td>
			<td class="bbw-action-cell"><button class="bbw-action" data-name="${this.esc(c.name)}" style="color:${st.fg};background:${st.tile}">${this.esc(st.action)} ${this.icon("arrow", 14, "currentColor", 2.5)}</button></td>
		</tr>`;
	}

	// ---------- events ----------
	find_card(name) {
		return (this.data.cards || []).find((c) => c.name === name);
	}

	bind_events() {
		const $r = this.$root;

		$r.on("input", ".bbw-search-input", frappe.utils.debounce((e) => {
			this.state.search = e.target.value || "";
			this.render_board();
		}, 200));

		$r.on("click", "[data-stage]", (e) => {
			this.state.stage = $(e.currentTarget).attr("data-stage");
			this.render();
			$r.find(".bbw-board")[0].scrollIntoView({ behavior: "smooth", block: "start" });
		});

		$r.on("click", ".bbw-emergency", () => {
			this.state.emergency = !this.state.emergency;
			this.render();
		});

		$r.on("click", ".bbw-refresh", () => this.refresh());
		$r.on("click", ".bbw-new", () => frappe.new_doc("Blood Request"));

		$r.on("click", ".bbw-row", (e) => {
			if ($(e.target).closest("button").length) return;
			frappe.set_route("Form", "Blood Request", $(e.currentTarget).attr("data-name"));
		});
		$r.on("keydown", ".bbw-row", (e) => {
			if (e.key === "Enter" && e.target === e.currentTarget) {
				frappe.set_route("Form", "Blood Request", $(e.currentTarget).attr("data-name"));
			}
		});

		$r.on("click", ".bbw-action", (e) => {
			e.stopPropagation();
			const card = this.find_card($(e.currentTarget).attr("data-name"));
			if (card) this.do_action(card);
		});

		$r.on("click", ".bbw-set-bg", (e) => {
			e.stopPropagation();
			const card = this.find_card($(e.currentTarget).attr("data-name"));
			if (card) this.set_donor_bg(card);
		});
	}

	do_action(card) {
		const link = (this.data.links || {})[card.stage];
		if (link) {
			frappe.route_options = { [link[1]]: card.name };
			frappe.set_route("List", link[0]);
		} else {
			frappe.set_route("Form", "Blood Request", card.name);
		}
	}

	set_donor_bg(card) {
		const options = this.data.bg_options || [];
		const d = new frappe.ui.Dialog({
			title: __("Set donor blood group"),
			fields: [
				{ fieldtype: "HTML", options: `<p>${__("Donor")}: <strong>${this.esc(card.donor_name || card.donor)}</strong> (${this.esc(card.donor)})<br>${__("Request")}: ${this.esc(card.name)}</p>` },
				{ fieldname: "blood_group", fieldtype: "Select", label: __("Blood Group"), options: [""].concat(options), reqd: 1 },
			],
			primary_action_label: __("Save"),
			primary_action: (v) => {
				frappe.call({
					method: `${BBW_METHOD}.set_donor_blood_group`,
					args: { blood_request: card.name, donor: card.donor, blood_group: v.blood_group },
					freeze: true,
					callback: () => {
						d.hide();
						frappe.show_alert({ message: __("Donor blood group saved"), indicator: "green" });
						this.refresh(true);
					},
				});
			},
		});
		d.show();
	}
}