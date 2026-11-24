import frappe
from frappe import _
from frappe.utils import add_days, flt, get_datetime, now_datetime

# ----------------------------------------------------------------------
# WORKFLOW STEPS
# "statuses" = Blood Request.status values that belong to each step.
# Add / rename values here so they match your Blood Request statuses.
# ----------------------------------------------------------------------
STAGES = [
	{"key": "requested", "label": "Requested", "statuses": ["Requested", "Pending", "Open", "Draft", "Pending Review", "Checking Availability"]},
	{"key": "awaiting_donor", "label": "Awaiting Donor", "statuses": ["Awaiting Donor"]},
	{"key": "awaiting_payment", "label": "Awaiting Payment", "statuses": ["Awaiting Payment", "Pending Payment"]},
	{"key": "sample_collection", "label": "Sample Collection", "statuses": ["Payment Received", "Sample Collection"]},
	{"key": "lab_testing", "label": "Lab Testing", "statuses": ["Sample Collected", "Lab Testing"]},
	{"key": "crossmatching", "label": "Crossmatching", "statuses": ["Crossmatching", "Cross Matching"]},
	{"key": "ready_to_issue", "label": "Ready to Issue", "statuses": ["Ready to Issue", "Allocated"]},
	{"key": "issued", "label": "Issued", "statuses": ["Issued"]},
	{"key": "completed", "label": "Completed", "statuses": ["Completed", "Transfused"]},
]

# Completed requests older than this many days are hidden from the board
COMPLETED_DAYS = 7

# Steps where a missing donor blood group blocks the work
DONOR_BG_REQUIRED = ("sample_collection", "lab_testing", "crossmatching")

BG_SHORT = {
	"A POSITIVE": "A+", "A NEGATIVE": "A-",
	"B POSITIVE": "B+", "B NEGATIVE": "B-",
	"AB POSITIVE": "AB+", "AB NEGATIVE": "AB-",
	"O POSITIVE": "O+", "O NEGATIVE": "O-",
}

GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]

STANDARD_FIELDS = ("name", "creation", "modified", "parent", "idx", "docstatus")


def _short_bg(value):
	if not value:
		return ""
	return BG_SHORT.get(value.strip().upper(), value.strip())


def _fields(doctype, wanted):
	"""Only ask for fields that really exist on the doctype."""
	meta = frappe.get_meta(doctype)
	return [f for f in wanted if f in STANDARD_FIELDS or meta.has_field(f)]


def _first(row, keys):
	for k in keys:
		if row.get(k):
			return row.get(k)
	return None


@frappe.whitelist()
def get_workbench_data():
	frappe.has_permission("Blood Request", "read", throw=True)

	status_to_stage = {}
	for stage in STAGES:
		for status in stage["statuses"]:
			status_to_stage[status.lower()] = stage["key"]

	# 1. BLOOD REQUESTS
	fields = _fields("Blood Request", [
		"name", "creation", "modified", "status", "workflow_state",
		"patient", "patient_name", "blood_group", "priority", "urgency",
		"no_of_donors", "donors_required", "required_donors",
	])
	requests = frappe.get_all(
		"Blood Request",
		filters={"docstatus": ["<", 2]},
		fields=fields,
		order_by="creation desc",
		limit_page_length=500,
	)

	completed_after = add_days(now_datetime(), -COMPLETED_DAYS)
	unmapped = set()
	rows = []
	for r in requests:
		status = r.get("status") or r.get("workflow_state") or ""
		stage = status_to_stage.get(status.lower())
		if not stage:
			if status:
				unmapped.add(status)
			continue
		if stage == "completed" and get_datetime(r.modified) < completed_after:
			continue
		r.stage = stage
		r.status_label = status
		rows.append(r)

	names = [r.name for r in rows]

	# 2. REQUESTED COMPONENTS AND UNITS (child table)
	items_by_parent = {}
	meta = frappe.get_meta("Blood Request")
	table_fields = meta.get_table_fields()
	table = meta.get_field("items") or (table_fields[0] if table_fields else None)
	if table and names:
		child_fields = _fields(table.options, [
			"parent", "blood_group", "blood_component", "component", "units_requested", "quantity", "qty",
		])
		for item in frappe.get_all(
			table.options,
			filters={"parent": ["in", names], "parenttype": "Blood Request"},
			fields=child_fields,
			order_by="idx asc",
		):
			entry = items_by_parent.setdefault(item.parent, {"components": [], "units": 0, "group": ""})
			entry["group"] = entry["group"] or item.get("blood_group") or ""
			component = _first(item, ["blood_component", "component"])
			if component and component not in entry["components"]:
				entry["components"].append(component)
			entry["units"] += flt(_first(item, ["units_requested", "quantity", "qty"]) or 0)

	# 3. DONOR (Sample Collection.patient) AND DONOR BLOOD GROUP (Blood Request -> Donors table)
	sc_meta = frappe.get_meta("Sample Collection")
	sc_link = None
	for f in ("custom_blood_request", "blood_request_id"):
		if sc_meta.has_field(f):
			sc_link = f
			break

	donor_by_request = {}
	if sc_link and names:
		for sc in frappe.get_all(
			"Sample Collection",
			filters={sc_link: ["in", names], "docstatus": ["<", 2]},
			fields=["name", "patient", sc_link],
			order_by="creation desc",
		):
			donor_by_request.setdefault(sc.get(sc_link), sc.patient)

	patients = {}
	donor_ids = list({p for p in donor_by_request.values() if p})
	if donor_ids:
		for p in frappe.get_all(
			"Patient",
			filters={"name": ["in", donor_ids]},
			fields=["name", "patient_name"],
		):
			patients[p.name] = p

	# 3b. Blood groups come from the Blood Request itself, never from the Patient record:
	#     donor -> its row in the Donors table; recipient -> Blood Request, else its first item
	donor_groups = {}
	if names:
		for d in frappe.get_all(
			"Blood Request Donor",
			filters={"parent": ["in", names], "parenttype": "Blood Request"},
			fields=["parent", "donor", "blood_group"],
		):
			donor_groups[(d.parent, d.donor)] = d.blood_group

	# 4. CARDS
	cards = []
	for r in rows:
		items = items_by_parent.get(r.name, {"components": [], "units": 0, "group": ""})
		donor = donor_by_request.get(r.name)
		donor_doc = patients.get(donor) if donor else None
		donor_bg = _short_bg(donor_groups.get((r.name, donor))) if donor else ""

		cards.append({
			"name": r.name,
			"stage": r.stage,
			"status": r.status_label,
			"patient": r.get("patient"),
			"patient_name": r.get("patient_name") or r.get("patient") or r.name,
			"blood_group": _short_bg(r.get("blood_group") or items["group"]),
			"priority": r.get("priority") or r.get("urgency") or "",
			"components": items["components"],
			"units": items["units"],
			"donors": _first(r, ["no_of_donors", "donors_required", "required_donors"]) or 0,
			"donor": donor,
			"donor_name": donor_doc.patient_name if donor_doc else "",
			"donor_bg": donor_bg,
			"donor_bg_missing": bool(donor and not donor_bg and r.stage in DONOR_BG_REQUIRED),
			"creation": r.creation,
		})

	# 5. WHERE EACH STEP'S ACTION BUTTON GOES
	links = {}
	if sc_link:
		links["sample_collection"] = ["Sample Collection", sc_link]
	if frappe.db.exists("DocType", "Lab Result") and frappe.get_meta("Lab Result").has_field("blood_request_id"):
		links["lab_testing"] = ["Lab Result", "blood_request_id"]
	if frappe.db.exists("DocType", "Blood Allocation") and frappe.get_meta("Blood Allocation").has_field("blood_request"):
		# Lab Result submit -> Draft Blood Allocation: crossmatch + issue both happen there
		links["crossmatching"] = ["Blood Allocation", "blood_request"]
		links["ready_to_issue"] = ["Blood Allocation", "blood_request"]
	if frappe.db.exists("DocType", "Blood Issue") and frappe.get_meta("Blood Issue").has_field("blood_request"):
		links["ready_to_issue"] = ["Blood Issue", "blood_request"]  # made when Cross Matching is submitted
	elif frappe.db.exists("DocType", "Cross_Matching") and frappe.get_meta("Cross_Matching").has_field("blood_request_id"):
		links["crossmatching"] = ["Cross_Matching", "blood_request_id"]

	return {
		"stages": [{"key": s["key"], "label": s["label"]} for s in STAGES],
		"cards": cards,
		"links": links,
		"bg_options": GROUPS,
		"unmapped": sorted(unmapped),
		"updated": now_datetime(),
	}


@frappe.whitelist()
def set_donor_blood_group(blood_request, donor, blood_group):
	"""Donor blood group is kept on the Blood Request (Donors table), not on the Patient."""
	if not frappe.has_permission("Blood Request", "write", blood_request):
		frappe.throw(_("You are not allowed to update this Blood Request."), frappe.PermissionError)
	if blood_group not in GROUPS:
		frappe.throw(_("Invalid blood group: {0}").format(blood_group))

	doc = frappe.get_doc("Blood Request", blood_request)
	row = next((d for d in doc.get("donors") or [] if d.donor == donor), None)
	if row:
		row.db_set("blood_group", blood_group)
	else:
		doc.append("donors", {
			"donor": donor,
			"donor_name": frappe.db.get_value("Patient", donor, "patient_name"),
			"blood_group": blood_group,
		})
		doc.save(ignore_permissions=True)
	return blood_group
