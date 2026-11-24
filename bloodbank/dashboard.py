"""Blood Bank: Dashboard (Page /app/blood-dashboard), Workbench (/app/blood-workbench),
Workspace "Blood Bank Workflow" iyo tile-ka launcher-ka /app.
"""

import json

import frappe

MODULE = "Bloodbank"
WORKSPACE = "Blood Bank Workflow"

PENDING = ["Pending Review", "Checking Availability", "Awaiting Donor", "Awaiting Payment",
           "Payment Received", "Lab Testing", "Crossmatching"]


# Dashboard-kii hore (Frappe) ee la tirtiray -> remove_old_dashboard
OLD_DASHBOARD = "Blood Bank"
OLD_CARDS = ["Pending Blood Requests", "Ready to Issue", "Units in Stock", "Blood Issued",
             "Transfusions Completed", "Completed Requests"]
OLD_CHARTS = ["Blood Stock by Group", "Blood Stock by Component", "Blood Requests by Status",
              "Blood Requests Trend", "Transfusions per Month"]


def remove_old_dashboard():
    """Hal mar: tirtir Dashboard 'Blood Bank' + Number Cards + Charts-kiisa.
    Wad: bench --site erp.hodanhospital execute bloodbank.dashboard.remove_old_dashboard"""
    removed = []
    # 1. Workspace-ka ka saar tixraacyada (haddii ay ku jiraan)
    if frappe.db.exists("Workspace", WORKSPACE):
        ws = frappe.get_doc("Workspace", WORKSPACE)
        ws.set("number_cards", [r for r in ws.get("number_cards") or [] if r.number_card_name not in OLD_CARDS])
        ws.set("charts", [r for r in ws.get("charts") or [] if r.chart_name not in OLD_CHARTS])
        content = json.loads(ws.content or "[]")
        content = [b for b in content
                   if b.get("type") not in ("number_card", "chart")
                   and "Blood Bank Overview" not in str(b.get("data", {}).get("text", ""))]
        ws.content = json.dumps(content)
        ws.flags.ignore_permissions = True
        ws.save()
    # 2. Dashboard, kadib cards + charts
    for doctype, names in (("Dashboard", [OLD_DASHBOARD]), ("Number Card", OLD_CARDS),
                           ("Dashboard Chart", OLD_CHARTS)):
        for n in names:
            if frappe.db.exists(doctype, n):
                frappe.delete_doc(doctype, n, ignore_permissions=True, force=True)
                removed.append(f"{doctype}: {n}")
    frappe.db.commit()
    print(f"OK -> {len(removed)} la tirtiray")
    for r in removed:
        print("   -", r)


# ================================================================
# Blood Stock Dashboard (Page) -> xogta
# ================================================================

GROUPS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
LONG = {"A POSITIVE": "A+", "A NEGATIVE": "A-", "B POSITIVE": "B+", "B NEGATIVE": "B-",
        "AB POSITIVE": "AB+", "AB NEGATIVE": "AB-", "O POSITIVE": "O+", "O NEGATIVE": "O-"}
ALLOWED = ["System Manager", "Blood Bank User", "Blood Bank Manager"]


def norm_group(value):
    v = str(value or "").replace(",", "").strip().upper()
    return LONG.get(v, v)


def safe_count(doctype, filters):
    try:
        return frappe.db.count(doctype, filters)
    except Exception:
        return 0


@frappe.whitelist()
def get_dashboard_data():
    frappe.only_for(DASHBOARD_ROLES)  # isla roles-ka Page-ka blood-dashboard
    today = frappe.utils.today()

    # Haraaga koox kasta: units XOR ah oo keliya
    # (Submitted · units > 0 · Not Allocated · Not Issued · aan expired ahayn)
    stock = {g: 0 for g in GROUPS}
    components = {}
    meta = frappe.get_meta("Blood Inventory")
    fields = ["blood_group", "blood_component", "units"]
    for f in ("allocation_status", "issue_status", "expiry_date"):
        if meta.has_field(f):
            fields.append(f)
    today_d = frappe.utils.getdate(today)
    for r in frappe.get_all("Blood Inventory", filters={"docstatus": 1}, fields=fields):
        units = frappe.utils.flt(r.units)
        if units <= 0:
            continue                                   # 0 ama taban -> lama tiriyo
        if (r.get("allocation_status") or "Not Allocated") != "Not Allocated":
            continue                                   # Reserved / Allocated
        if (r.get("issue_status") or "Not Issued") != "Not Issued":
            continue                                   # Issued
        if r.get("expiry_date") and frappe.utils.getdate(r.expiry_date) < today_d:
            continue                                   # expired
        g = norm_group(r.blood_group)
        if g in stock:
            stock[g] += units
        comp = r.blood_component or "Unknown"
        components[comp] = components.get(comp, 0) + units

    # Component name (hash -> magaca)
    comp_named = {}
    for k, v in components.items():
        name = frappe.db.get_value("Blood Component", k, "component_name") if frappe.db.exists("Blood Component", k) else k
        comp_named[name] = comp_named.get(name, 0) + v

    # Trend: Blood Requests 14-kii maalmood ee la soo dhaafay
    start = frappe.utils.add_days(today, -13)
    trend_rows = frappe.db.sql("""
        SELECT DATE(creation) d, COUNT(*) c FROM `tabBlood Request`
        WHERE DATE(creation) >= %s GROUP BY DATE(creation)""", start, as_dict=True)
    by_day = {str(r.d): r.c for r in trend_rows}
    trend = [{"date": frappe.utils.formatdate(frappe.utils.add_days(start, i), "dd MMM"),
              "count": by_day.get(str(frappe.utils.add_days(start, i)), 0)} for i in range(14)]

    status_rows = frappe.db.sql("""SELECT status, COUNT(*) c FROM `tabBlood Request`
                                   GROUP BY status ORDER BY c DESC""", as_dict=True)

    recent = frappe.get_all("Blood Request", fields=["name", "patient_name", "status", "modified"],
                            order_by="modified desc", limit=8)

    return {
        "stock": stock,
        "components": comp_named,
        "total_units": sum(stock.values()),
        "kpis": {
            "pending": safe_count("Blood Request", {"status": ["in", PENDING]}),
            "ready": safe_count("Blood Request", {"status": "Ready to Issue"}),
            "issued_today": safe_count("Blood Issue", {"workflow_state": "Issued", "issue_date": today}),
            "transfusions": safe_count("Blood Transfusion", {"docstatus": 1}),
            "completed": safe_count("Blood Request", {"status": "Completed"}),
        },
        "trend": trend,
        "status": [{"status": r.status or "—", "count": r.c} for r in status_rows],
        "recent": [{"name": r.name, "patient": r.patient_name, "status": r.status,
                    "ago": frappe.utils.pretty_date(r.modified)} for r in recent],
        "updated": frappe.utils.format_datetime(frappe.utils.now_datetime(), "HH:mm:ss"),
    }


def create_page():
    """Page record (hal mar). Wad: bench --site erp.hodanhospital execute bloodbank.dashboard.create_page"""
    name = "blood-dashboard"
    if not frappe.db.exists("Page", name):
        page = frappe.get_doc({
            "doctype": "Page", "page_name": name, "title": "Blood Bank Dashboard",
            "module": MODULE, "standard": "Yes",
            "roles": [{"role": r} for r in ALLOWED if frappe.db.exists("Role", r)],
        })
        page.flags.ignore_permissions = True
        dev = frappe.conf.get("developer_mode")
        frappe.conf.developer_mode = 1  # Page cusub waxay u baahan tahay (kaliya process-kan)
        try:
            page.insert()
        finally:
            frappe.conf.developer_mode = dev
        frappe.db.commit()
    print("OK -> /app/" + name)


# ================================================================
# Blood Bank Workbench (Page): pipeline / Kanban ee Blood Requests
# Wad hal mar: bench --site erp.hodanhospital execute bloodbank.dashboard.create_workbench
# ================================================================
STAGES_WB = [
    # key, title, statuses, action label, groups that SEE the column, (doctype, ptype) needed to ACT
    ("requested", "Requested", ["Pending Review", "Checking Availability"], "Check stock",
     "nurse lab bank", ("Blood Availability Check", "write")),
    ("donor", "Awaiting Donor", ["Awaiting Donor"], "Add donor", "cashier", "cashier"),
    ("payment", "Awaiting Payment", ["Awaiting Payment"], "Collect payment", "cashier", "cashier"),
    ("sample", "Sample Collection", ["Payment Received", "Lab Testing"], "Collect sample",
     "lab", ("Sample Collection", "create")),
    ("lab", "Lab Testing", ["Payment Received", "Lab Testing"], "Lab tests", "lab", ("Sample Collection", "write")),
    ("crossmatch", "Crossmatching", ["Crossmatching"], "Crossmatch", "lab", ("Cross_Matching", "write")),
    ("ready", "Ready to Issue", ["Ready to Issue"], "Issue blood", "lab bank", ("Blood Allocation", "write")),
    ("issued", "Issued", ["Issued"], "Transfusion", "nurse bank", ("Blood Transfusion", "write")),
    ("completed", "Completed", ["Completed"], "View", "nurse bank", None),
]

# Kooxaha role-ka (matrix-ka: bloodbank/roles_setup.py)
ROLE_GROUPS = {
    "nurse": ["Nursing User", "Nurse", "Physician"],
    "cashier": ["Cashier", "Main Cashier", "Cashiers"],
    "lab": ["Laboratory User", "Lab", "LabTest Approver"],
    "bank": ["Blood Bank User"],
}
MANAGER_ROLES = ["Blood Bank Manager", "System Manager"]
MANAGERS = MANAGER_ROLES + ["Administrator"]

# Roles-ka Pages-ka (roles_setup.py ayaa DB-ga ku qora; get_dashboard_data isla liiskan ayuu hubiyaa)
DASHBOARD_ROLES = ALLOWED
WORKBENCH_ROLES = [r for rs in ROLE_GROUPS.values() for r in rs] + MANAGER_ROLES


def user_groups():
    roles = set(frappe.get_roles())
    return {g for g, rs in ROLE_GROUPS.items() if roles & set(rs)}, bool(roles & set(MANAGERS))


def can_act(stage):
    """True haddii user-ku samayn karo tallaabada tiirkan (badhanka action-ka)."""
    need = stage[5]
    if need is None:
        return True  # "View"
    groups, manager = user_groups()
    if manager:
        return True
    if isinstance(need, str):
        return need in groups
    doctype, ptype = need
    return bool(frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, ptype))


def allowed_stages():
    groups, manager = user_groups()
    if manager:
        return [s[0] for s in STAGES_WB]
    return [s[0] for s in STAGES_WB if groups & set(s[4].split())]


def first_by(doctype, field, values, extra=None):
    """{value: name} doc-kii ugu dambeeyay ee value kasta."""
    if not values or not frappe.db.exists("DocType", doctype):
        return {}
    if not frappe.get_meta(doctype).has_field(field):
        return {}
    filters = {field: ["in", values], "docstatus": ["<", 2]}
    filters.update(extra or {})
    out = {}
    for r in frappe.get_all(doctype, filters=filters, fields=["name", field], order_by="creation asc"):
        out[r.get(field)] = r.name
    return out


@frappe.whitelist()
def get_workbench_data():
    stages = allowed_stages()
    if not stages:
        return {"stages": [], "cards": [], "user": frappe.session.user}

    status_to_stage = {st: s[0] for s in STAGES_WB for st in s[2]}
    statuses = [st for s in STAGES_WB if s[0] in stages for st in s[2]]

    reqs = frappe.get_all(
        "Blood Request",
        filters={"status": ["in", statuses]},
        fields=["name", "patient", "patient_name", "status", "urgency", "creation", "modified"],
        order_by="modified desc", limit=300,
    )
    # Completed: kaliya 7-dii maalmood ee u dambeeyay
    week_ago = frappe.utils.add_days(frappe.utils.now_datetime(), -7)
    reqs = [r for r in reqs if r.status != "Completed" or r.modified >= week_ago]
    names = [r.name for r in reqs]

    # Unugyada la codsaday
    items = {}
    table = next((f for f in frappe.get_meta("Blood Request").fields
                  if f.fieldtype == "Table" and f.fieldname == "items"), None)
    if table and names:
        for it in frappe.get_all(table.options, filters={"parent": ["in", names]},
                                 fields=["parent", "blood_group", "blood_component", "units_requested"]):
            items.setdefault(it.parent, []).append(it)

    donors = {}
    dtable = next((f for f in frappe.get_meta("Blood Request").fields
                   if f.fieldtype == "Table" and f.fieldname == "donors"), None)
    if dtable and names:
        for d in frappe.get_all(dtable.options, filters={"parent": ["in", names]}, fields=["parent"]):
            donors[d.parent] = donors.get(d.parent, 0) + 1

    # Dukumentiyada la xiriira
    bac = first_by("Blood Availability Check", "blood_request", names)
    cm = first_by("Cross_Matching", "blood_request_id", names)
    ba = first_by("Blood Allocation", "blood_request", names)
    bt = first_by("Blood Transfusion", "blood_request", names)
    sc = first_by("Sample Collection", "blood_request_id", names)

    comp_names = {c.name: c.component_name for c in frappe.get_all("Blood Component",
                  fields=["name", "component_name"])} if frappe.db.exists("DocType", "Blood Component") else {}

    def link(stage, r):
        n = r.name
        target = {
            "requested": ("blood-availability-check", bac.get(n)),
            "lab": ("sample-collection", sc.get(n)),
            "crossmatch": ("cross_matching", cm.get(n)),
            "ready": ("blood-allocation", ba.get(n)),
            "issued": ("blood-transfusion", bt.get(n)),
        }.get(stage)
        if target and target[1]:
            return f"/app/{target[0]}/{target[1]}"
        return f"/app/blood-request/{n}"

    cards = []
    for r in reqs:
        stage = status_to_stage.get(r.status)
        # Lacagta waa la bixiyay: sample ma la qaaday? -> haddii kale "sample", haddii haa "lab"
        if stage in ("sample", "lab"):
            stage = "lab" if sc.get(r.name) else "sample"
        if stage not in stages:
            continue
        its = items.get(r.name, [])
        cards.append({
            "name": r.name,
            "patient": r.patient_name or r.patient,
            "status": r.status,
            "stage": stage,
            "urgency": r.urgency or "",
            "group": norm_group(its[0].blood_group) if its else "",
            "component": (comp_names.get(its[0].blood_component) or its[0].blood_component) if its else "",
            "units": sum(frappe.utils.flt(i.units_requested) for i in its),
            "donors": donors.get(r.name, 0),
            "ago": frappe.utils.pretty_date(r.modified),
            "link": link(stage, r),
            "request_link": f"/app/blood-request/{r.name}",
        })

    return {
        "stages": [{"key": s[0], "title": s[1], "action": s[3], "can_act": can_act(s)}
                   for s in STAGES_WB if s[0] in stages],
        "cards": cards,
        "can_create": frappe.has_permission("Blood Request", "create"),
        "updated": frappe.utils.format_datetime(frappe.utils.now_datetime(), "HH:mm:ss"),
    }


def create_workbench():
    name = "blood-workbench"
    if not frappe.db.exists("Page", name):
        page = frappe.get_doc({"doctype": "Page", "page_name": name, "title": "Blood Bank Workbench",
                               "module": MODULE, "standard": "Yes"})
        page.flags.ignore_permissions = True
        dev = frappe.conf.get("developer_mode")
        frappe.conf.developer_mode = 1
        try:
            page.insert()
        finally:
            frappe.conf.developer_mode = dev
        frappe.db.commit()
    print("OK -> /app/" + name)


# ================================================================
# Workspace "Blood Bank Workflow" (Public, roles) — hal mar
# Wad: bench --site erp.hodanhospital execute bloodbank.dashboard.create_workspace
# ================================================================

WS_SHORTCUTS = [
    ("Page", "blood-workbench", "Workbench", "Red"),
    ("Page", "blood-dashboard", "Dashboard", "Pink"),
    ("DocType", "Blood Request", "Blood Request", "Blue"),
    ("DocType", "Blood Availability Check", "Availability Check", "Yellow"),
    ("DocType", "Cross_Matching", "Cross Matching", "Purple"),
    ("DocType", "Blood Allocation", "Blood Allocation", "Cyan"),
    ("DocType", "Blood Issue", "Blood Issue", "Orange"),
    ("DocType", "Blood Inventory", "Blood Inventory", "Green"),
    ("DocType", "Blood Transfusion", "Blood Transfusion", "Red"),
    ("Report", "Blood Stock Balance", "Stock Balance", "Grey"),
]
WS_ROLES = WORKBENCH_ROLES


def create_workspace():
    shortcuts = []
    for typ, link, label, color in WS_SHORTCUTS:
        if typ == "Page" and not frappe.db.exists("Page", link):
            continue
        if typ in ("DocType", "Report") and not frappe.db.exists(typ, link):
            continue
        shortcuts.append({"type": typ, "link_to": link, "label": label, "color": color})

    content = [{"id": frappe.generate_hash(length=10), "type": "header",
                "data": {"text": '<span class="h4"><b>Blood Bank</b></span>', "col": 12}}]
    content += [{"id": frappe.generate_hash(length=10), "type": "shortcut",
                 "data": {"shortcut_name": s["label"], "col": 3}} for s in shortcuts]

    values = {
        "label": WORKSPACE, "title": WORKSPACE, "module": MODULE, "public": 1, "is_hidden": 0,
        "icon": "heart", "content": json.dumps(content), "shortcuts": shortcuts,
        "roles": [{"role": r} for r in WS_ROLES if frappe.db.exists("Role", r)],
    }
    if frappe.db.exists("Workspace", WORKSPACE):
        ws = frappe.get_doc("Workspace", WORKSPACE)
        ws.set("shortcuts", [])
        ws.set("roles", [])
        ws.update(values)
        ws.flags.ignore_permissions = True
        ws.save()
    else:
        ws = frappe.get_doc(dict(doctype="Workspace", **values))
        ws.flags.ignore_permissions = True
        ws.insert()
    frappe.db.commit()
    print(f"OK -> /app/{frappe.scrub(WORKSPACE).replace('_', '-')}  ({len(shortcuts)} shortcuts)")


# Tile-ka launcher-ka /app (rasiin_design -> DocType "Home Page")
# Wad: bench --site erp.hodanhospital execute bloodbank.dashboard.create_home_tile
# ================================================================
HOME_TILE = "Blood Bank Workflow"
NAV_SKIP = ("Report", "Insights Dashboard", "Dashboard")   # JS-ku kuwan si gaar ah ayuu u furaa


def create_home_tile():
    """Tile + navbar (home_shortcut). Shortcut-ka 1aad (Workbench) ayaa furma marka la gujiyo."""
    child_field = frappe.get_meta("Home Page").get_field("home_shortcut")
    cmeta = frappe.get_meta(child_field.options)
    type_field = cmeta.get_field("type")
    type_opts = [o.strip() for o in (type_field.options or "").split("\n") if o.strip()] if type_field else []

    def pick_type(t):
        if not type_opts or t in type_opts:
            return t
        # Page ma jiro -> nooc kale oo JS-ku u furo set_route(link_to)
        return next((o for o in ("DocType", "Page", "URL") if o in type_opts),
                    next((o for o in type_opts if o not in NAV_SKIP), type_opts[0]))

    rows = []
    for typ, link, label, color in WS_SHORTCUTS:
        if typ == "Page" and not frappe.db.exists("Page", link):
            continue
        if typ in ("DocType", "Report") and not frappe.db.exists(typ, link):
            continue
        row = {"type": pick_type(typ), "link_to": link, "label": label, "color": color}
        rows.append({k: v for k, v in row.items() if cmeta.get_field(k)})

    is_new = not frappe.db.exists("Home Page", HOME_TILE)
    hp = frappe.new_doc("Home Page") if is_new else frappe.get_doc("Home Page", HOME_TILE)
    hp.label = HOME_TILE
    hp.module = MODULE
    hp.icon = "fa-tint"          # dhibic dhiig (Font Awesome)
    hp.set("home_shortcut", rows)
    hp.flags.ignore_permissions = True
    hp.flags.ignore_mandatory = True
    hp.flags.ignore_links = True
    if is_new:
        hp.insert(set_name=HOME_TILE)
    else:
        hp.save()

    # User Home: dadka arka "Blood Bank" -> sidoo kale arka tile-kan
    child = frappe.get_meta("User Home").get_field("allowed_modules").options
    users = set(frappe.get_all(child, filters={"parenttype": "User Home", "module": "Blood Bank"},
                               pluck="parent"))
    added = 0
    for u in users:
        if not frappe.db.exists(child, {"parent": u, "module": HOME_TILE}):
            uh = frappe.get_doc("User Home", u)
            uh.append("allowed_modules", {"module": HOME_TILE})
            uh.flags.ignore_permissions = True
            uh.save()
            added += 1

    frappe.db.commit()
    print(f"OK -> tile '{HOME_TILE}' | {len(rows)} shortcuts: {[r.get('type') + ':' + r.get('link_to') for r in rows]}")
    print(f"   {added} user(s) added (of {len(users)} who see Blood Bank)")


    

# ================================================================
# Ku dar Blood Request + Workbench navbar-ka tile kale (tusaale: Inpatient)
# 1) bench --site erp.hodanhospital execute bloodbank.dashboard.find_tiles --kwargs "{'link': 'Doctor Plan'}"
# 2) bench --site erp.hodanhospital execute bloodbank.dashboard.add_to_tile_nav --kwargs "{'home_page': 'Inpatient'}"
# ================================================================
NAV_ADD = [
    ("DocType", "Blood Request", "Blood Request"),
    ("Page", "blood-workbench", "Blood Workbench"),
]


def _nav_child():
    return frappe.get_meta("Home Page").get_field("home_shortcut").options


def find_tiles(link="Doctor Plan"):
    rows = frappe.get_all(_nav_child(), filters={"parenttype": "Home Page", "link_to": link},
                          fields=["parent", "idx"])
    if not rows:
        print(f"Tile lagama helin navbar-ka ku jira '{link}'")
    for r in rows:
        print(f"- {r.parent}  (navbar-ka booska {r.idx})")


def add_to_tile_nav(home_page):
    if not frappe.db.exists("Home Page", home_page):
        print(f"Home Page '{home_page}' ma jiro. Wad find_tiles marka hore.")
        return
    cmeta = frappe.get_meta(_nav_child())
    type_field = cmeta.get_field("type")
    opts = [o.strip() for o in (type_field.options or "").split("\n") if o.strip()] if type_field else []

    hp = frappe.get_doc("Home Page", home_page)
    have = {r.link_to for r in hp.get("home_shortcut") or []}
    added = []
    for typ, link, label in NAV_ADD:
        if link in have:
            continue
        if opts and typ not in opts:
            typ = next((o for o in ("DocType", "Page", "URL") if o in opts), opts[0])
        row = {"type": typ, "link_to": link, "label": label}
        hp.append("home_shortcut", {k: v for k, v in row.items() if cmeta.get_field(k)})
        added.append(label)
    hp.flags.ignore_permissions = True
    hp.flags.ignore_links = True
    hp.flags.ignore_mandatory = True
    hp.save()
    frappe.db.commit()
    print(f"OK -> '{home_page}': lagu daray {added or 'waxba (horay ayay u jireen)'}")


    

def move_nav_front(home_page, pos=2):
    """Blood Request + Blood Workbench u wareeji booska `pos` (default 2: kadib shortcut-ka 1aad)."""
    hp = frappe.get_doc("Home Page", home_page)
    links = [l for _, l, _ in NAV_ADD]
    rows = list(hp.get("home_shortcut") or [])
    ours = [r for r in rows if r.link_to in links]
    if not ours:
        print(f"'{home_page}': Blood Request kuma jiro. Wad add_to_tile_nav marka hore.")
        return
    ours.sort(key=lambda r: links.index(r.link_to))
    rest = [r for r in rows if r.link_to not in links]
    i = max(0, min(pos - 1, len(rest)))
    new = rest[:i] + ours + rest[i:]
    for n, r in enumerate(new, 1):
        r.idx = n
    hp.set("home_shortcut", new)
    hp.flags.ignore_permissions = True
    hp.flags.ignore_links = True
    hp.flags.ignore_mandatory = True
    hp.save()
    frappe.db.commit()
    print(f"OK -> '{home_page}': " + ", ".join(f"{r.label or r.link_to} = booska {r.idx}" for r in ours))