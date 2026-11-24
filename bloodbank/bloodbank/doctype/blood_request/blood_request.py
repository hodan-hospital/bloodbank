import frappe
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, nowdate

BG_SHORT = {
	"A POSITIVE": "A+", "A NEGATIVE": "A-", "B POSITIVE": "B+", "B NEGATIVE": "B-",
	"AB POSITIVE": "AB+", "AB NEGATIVE": "AB-", "O POSITIVE": "O+", "O NEGATIVE": "O-",
}


BG_LONG = {v: k.split()[0] + " " + k.split()[1].title() for k, v in BG_SHORT.items()}  # "AB+" -> "AB Positive"


def fit_select(doctype, field, value):
	"""Qiimaha u beddel qaabka Select-ka (A+ <-> A Positive)."""
	df = frappe.get_meta(doctype).get_field(field)
	if not df or not value or df.fieldtype != "Select":
		return value
	options = (df.options or "").split("\n")
	for v in (value, _norm_bg(value), BG_LONG.get(_norm_bg(value))):
		if v and v in options:
			return v
	return value



def _norm_bg(v):
	if not v:
		return ""
	s = v.replace(",", "").strip().upper()  # "A+," -> "A+"
	return BG_SHORT.get(s, s.replace(" ", ""))


def _find_field(meta, names, labels):
	"""Field-ka ku raadi fieldname, haddii kale label."""
	for n in names:
		if meta.has_field(n):
			return n
	for df in meta.fields:
		if (df.label or "").strip().lower() in labels:
			return df.fieldname
	return None


def _resolve(meta, doctype, parenttype=None):
	units = _find_field(meta, ["available_units", "units", "qty", "quantity", "available_qty"],
		["available units", "units", "quantity", "available quantity"])
	bg = _find_field(meta, ["blood_group", "bloodgroup"], ["blood group"])
	comp = _find_field(meta, ["component", "blood_component"], ["component", "blood component"])
	if not (units and bg and comp):
		return None
	exp = _find_field(meta, ["expiry_date", "expiry", "expire_date"], ["expiry date", "expiry"])
	alloc = _find_field(meta, ["allocation_status"], ["allocation status"])
	issue = _find_field(meta, ["issue_status"], ["issue status"])
	return {"doctype": doctype, "parenttype": parenttype, "units": units, "bg": bg, "comp": comp,
		"exp": exp, "alloc": alloc, "issue": issue}


def _stock_sources():
	"""Meelaha stock-gu ku jiro: table-ka Stock Information IYO Blood Inventory laftiisa (field-yada sare)."""
	if not frappe.db.exists("DocType", "Blood Inventory"):
		return []
	meta = frappe.get_meta("Blood Inventory")
	sources = []
	for df in meta.get_table_fields():
		src = _resolve(frappe.get_meta(df.options), df.options, "Blood Inventory")
		if src:
			sources.append(src)
	own = _resolve(meta, "Blood Inventory")
	if own:
		sources.append(own)
	return sources


def _describe_inventory():
	"""Fariin sharaxaysa field-yada la helay (si loo saxo)."""
	if not frappe.db.exists("DocType", "Blood Inventory"):
		return "DocType 'Blood Inventory' ma jiro."
	parts = []
	for df in frappe.get_meta("Blood Inventory").get_table_fields():
		cm = frappe.get_meta(df.options)
		fields = ", ".join(f"{d.label} ({d.fieldname})" for d in cm.fields if d.fieldtype not in ("Section Break", "Column Break"))
		parts.append(f"<b>{df.options}</b>: {fields}")
	return "<br>".join(parts) or "Blood Inventory table ma laha."


def _count(src, blood_group, component):
	fields = [src["bg"], src["units"]]
	for k in ("exp", "alloc", "issue"):
		if src.get(k):
			fields.append(src[k])
	filters = {src["comp"]: component}
	if src["parenttype"]:
		fields.append("parent")
		filters["parenttype"] = src["parenttype"]
	else:
		filters["docstatus"] = 1  # Submitted keliya

	rows = frappe.get_all(src["doctype"], filters=filters, fields=fields)

	# Table rows: Blood Inventory-ga SUBMITTED ah keliya (Draft iyo Cancelled lama tiriyo)
	submitted = None
	if src["parenttype"]:
		parents = list({r.parent for r in rows})
		submitted = set(frappe.get_all(
			"Blood Inventory", filters={"name": ["in", parents], "docstatus": 1}, pluck="name"
		)) if parents else set()

	today, want, total = getdate(nowdate()), _norm_bg(blood_group), 0
	for r in rows:
		if submitted is not None and r.get("parent") not in submitted:
			continue
		if _norm_bg(r.get(src["bg"])) != want:
			continue
		if src["exp"] and r.get(src["exp"]) and getdate(r.get(src["exp"])) < today:
			continue  # expired -> lama tiriyo
		if src.get("alloc") and (r.get(src["alloc"]) or "Not Allocated") != "Not Allocated":
			continue  # bukaan kale ayaa loo qoondeeyay -> xor ma aha
		if src.get("issue") and (r.get(src["issue"]) or "Not Issued") != "Not Issued":
			continue  # waa la bixiyay -> bakhaarka kama jiro
		total += flt(r.get(src["units"]))
	return total


def get_stock(blood_group, component):
	"""Inta units ah ee yaalla. None = stock-ga meeshiisa lama helin."""
	if not blood_group or not component:
		return 0
	sources = _stock_sources()
	if not sources:
		return None
	return sum(_count(src, blood_group, component) for src in sources)


@frappe.whitelist()
def get_available_units(blood_group, component):
	n = get_stock(blood_group, component)
	if n is None:
		frappe.msgprint(
			"Blood Inventory-ga lagama helin field-yada <b>Blood Group, Component, Available Units</b>.<br><br>"
			+ _describe_inventory(),
			title="Stock lama akhrin karo", indicator="orange",
		)
		return 0
	return n


class BloodRequest(Document):
	def validate(self):
		# Haddii class-kaagii hore uu lahaa code kale oo validate ah, halkan geli
		self.set_available_units()

	def after_insert(self):
		self.create_availability_checks()

	def create_availability_checks(self):
		"""Nooc kasta oo dhiig ah oo request-ka ku jira -> hal Blood Availability Check."""
		bac = "Blood Availability Check"
		if not frappe.db.exists("DocType", bac) or not self.get("items"):
			return
		meta = frappe.get_meta(bac)

		for item in self.items:
			# Kooxda dhiigga: safka request-ka, haddii kale kan bukaanka
			blood_group = item.get("blood_group") or self.get("blood_group")
			component = item.get("blood_component")
			values = {
				"blood_request": self.name,
				"patient": self.patient,
				"patient_namee": self.patient_name,
				"patient_name": self.patient_name,
				"sex": self.gender,
				"dob": self.date_of_birth,
				"mobile": self.contact_no,
				"blood_group": fit_select(bac, "blood_group", blood_group),
				"blood_component": component,
				"units_requested": item.get("units_requested"),
				"units_available": get_stock(blood_group, component) or 0,
				"request_date": self.request_date,
				"checked_on": now_datetime(),
				"availability_status": "Pending",
			}
			doc = frappe.new_doc(bac)
			for field, value in values.items():
				df = meta.get_field(field)
				if not df or value in (None, ""):
					continue
				if df.fieldtype == "Select" and value not in (df.options or "").split("\n"):
					continue
				doc.set(field, value)
			doc.insert(ignore_permissions=True)

		self.db_set("status", "Checking Availability")

	def set_available_units(self):
		for row in self.get("items") or []:
			bg = row.get("blood_group") or self.get("blood_group")
			row.available_units = get_stock(bg, row.get("blood_component")) or 0