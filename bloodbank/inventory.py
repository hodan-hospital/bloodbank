"""Blood Inventory: xisaabta dhiigga (soo galay +1 / ka baxay -1).

Blood Allocation (la keydiyay)  ->  Blood Inventory  units = +1  (unug kasta)
Blood Issue      (la qaatay)    ->  Blood Inventory  units = -1  (unug kasta)
Haraaga = SUM(units)  (Blood Group + Component kasta)
"""

import frappe
from frappe.utils import now_datetime, cint

BG = {"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
      "AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-"}


# ---------------------------------------------------------------- helpers

def first(doc, fields):
    """Qiimaha ugu horreeya ee aan madhnayn (fieldnames kala duwan)."""
    for f in fields:
        v = doc.get(f)
        if v not in (None, ""):
            return v
    return None


def set_safe(doc, field, value):
    """Field-ka buuxi kaliya haddii uu jiro (Select: option sax ah, Link: record jira)."""
    df = doc.meta.get_field(field)
    if not df or value in (None, ""):
        return
    if df.fieldtype == "Select":
        options = (df.options or "").split("\n")
        value = value if value in options else BG.get(value, value)
        if value not in options:
            return
    if df.fieldtype == "Link" and df.options and not frappe.db.exists(df.options, value):
        return
    doc.set(field, value)


def pick(doctype, field, candidates):
    """Option-ka ugu horreeya ee ku jira Select-ka (magacyo kala duwan)."""
    df = frappe.get_meta(doctype).get_field(field)
    if not df or df.fieldtype != "Select":
        return candidates[0]
    options = (df.options or "").split("\n")
    for c in candidates:
        if c in options:
            return c
    return None


def child_table(doctype, child_doctype):
    """Magaca field-ka Table ee child doctype gaar ah."""
    for f in frappe.get_meta(doctype).fields:
        if f.fieldtype == "Table" and f.options == child_doctype:
            return f.fieldname
    return None


def component_name(value):
    """Blood Component ID (Link) -> magaca (Blood Inventory.blood_component waa Select magacyo ah)."""
    if value and frappe.db.exists("Blood Component", value):
        return frappe.db.get_value("Blood Component", value, "component_name") or value
    return value


def allocation_remark(name):
    return f"Auto: Blood Allocation {name}"


def allocation_entries(name):
    """Blood Inventory records-ka (+1) ee Blood Allocation-kan, kii hore ugu horreeya."""
    names = frappe.get_all("Blood Inventory", filters={"remarks": allocation_remark(name), "docstatus": ["<", 2]},
                           pluck="name", order_by="creation asc")
    detail = "Blood Inventory Allocation Detail"
    if child_table("Blood Inventory", detail):
        for parent in frappe.get_all(detail, filters={"blood_allocation": name, "parenttype": "Blood Inventory"},
                                     pluck="parent", order_by="creation asc"):
            if parent not in names:
                names.append(parent)
    return names


def make_entry(units, values, allocation_row=None):
    """Hal record Blood Inventory (units = +1 ama -1)."""
    inv = frappe.new_doc("Blood Inventory")
    if inv.meta.has_field("outcome"):
        inv.outcome = None  # default "Successful" ha noqon ka hor transfusion-ka
    set_safe(inv, "units", units)
    for field, value in values.items():
        set_safe(inv, field, value)

    if allocation_row:
        table = child_table("Blood Inventory", "Blood Inventory Allocation Detail")
        if table:
            inv.append(table, allocation_row)

    inv.flags.ignore_permissions = True
    inv.flags.ignore_mandatory = True
    inv.insert()
    inv.db_set("units", units)  # Units waa Read Only -> si toos ah u qor
    if inv.meta.is_submittable:
        inv.reload()
        inv.flags.ignore_permissions = True
        inv.flags.ignore_mandatory = True
        inv.submit()  # Draft ha ku harin
    return inv


def remove_entry(name):
    """Record Blood Inventory ka saar (Submitted -> marka hore Cancel)."""
    doc = frappe.get_doc("Blood Inventory", name)
    doc.flags.ignore_permissions = True
    if doc.docstatus == 1:
        doc.cancel()
    frappe.delete_doc("Blood Inventory", name, ignore_permissions=True, force=True)


def safe_run(fn, doc, title):
    """Inventory-gu waligiis ha joojin Blood Allocation / Blood Issue."""
    frappe.db.savepoint("blood_inventory")
    try:
        fn(doc)
    except Exception as e:
        frappe.db.rollback(save_point="blood_inventory")
        frappe.log_error(frappe.get_traceback(), title)
        frappe.msgprint(f"Blood Inventory lama cusboonaysiin karin: {e}", indicator="orange")


# ---------------------------------------------------------------- Blood Allocation -> +1

def _allocation_in(ba):
    if ba.get("status") == "Draft":
        return  # Draft (Lab Result): unugyada weli lama dooran -> xisaabi marka uu noqdo Allocated
    if allocation_entries(ba.name):
        return  # horay ayaa loo xisaabiyay

    rows = [r for r in (ba.get("allocated_blood_units") or []) if first(r, ["blood_unit", "barcode"])]
    for row in rows:
        values = {
            "blood_group": first(row, ["blood_group"]) or ba.get("blood_group"),
            "blood_component": component_name(first(row, ["component", "blood_component"])),
            "blood_unit_id": first(row, ["blood_unit", "barcode"]),
            "expiry_date": row.get("expiry_date"),
            "remarks": allocation_remark(ba.name),  # sidan ayaa lagu helaa records-ka Allocation-kan
            "blood_request": ba.get("blood_request"),
            "recipient": ba.get("patient"),
            "cross_matching": ba.get("cross_matching") or frappe.db.get_value(
                "Cross_Matching", {"blood_request_id": ba.get("blood_request")}, "name", order_by="creation desc"),
            "allocation_status": pick("Blood Inventory", "allocation_status", ["Allocated", "Reserved"]),
            "inventory_status": pick("Blood Inventory", "inventory_status", ["In Stock", "Available", "Stored", "Received"]),
            "transfusion_status": pick("Blood Inventory", "transfusion_status", ["Not Started"]),
            "outcome": None,
        }
        make_entry(+1, values, allocation_row={
            "blood_allocation": ba.name,
            "patient": ba.get("patient"),
            "allocated_quantity": 1,
            "allocation_date": now_datetime().date(),
            "allocation_status": "Allocated",
            "blood_unit": row.get("blood_unit"),
        })

    if rows:
        frappe.msgprint(f"Blood Inventory: +{len(rows)} unug ayaa la geliyay.", indicator="green")


def on_allocation_insert(doc, method=None):
    safe_run(_allocation_in, doc, "Blood Inventory: Allocation")


def on_allocation_trash(doc, method=None):
    """Blood Allocation la tirtiray -> +1-yadiisa ka saar."""
    for parent in allocation_entries(doc.name):
        remove_entry(parent)


# ---------------------------------------------------------------- Blood Issue -> -1

def _issue_out(bi):
    if frappe.db.exists("Blood Inventory", {"blood_issue": bi.name}):
        return  # horay ayaa loo xisaabiyay

    rows = bi.get("blood_issue_items") or []
    total = 0
    for row in rows:
        qty = cint(first(row, ["units", "quantity", "qty", "units_issued", "no_of_units"]) or 1)
        for _ in range(qty):
            make_entry(-1, {
                "blood_group": first(row, ["blood_group"]) or bi.get("blood_group"),
                "blood_component": component_name(first(row, ["blood_component", "component"])),
                "blood_unit_id": first(row, ["unit_number", "blood_unit", "blood_unit_id", "barcode"]),
                "recipient": bi.get("patient_id"),
                "blood_issue": bi.name,
                "issue_status": pick("Blood Inventory", "issue_status", ["Issued"]),
                "issue_date": bi.get("issue_date"),
                "issued_by": bi.get("issued_by"),
                "allocation_status": pick("Blood Inventory", "allocation_status", ["Issued", "Allocated", "Reserved"]),
                "inventory_status": pick("Blood Inventory", "inventory_status", ["Issued", "Dispatched", "Used"]),
            })
            total += 1

    if total:
        frappe.msgprint(f"Blood Inventory: -{total} unug ayaa laga jaray.", indicator="green")


def on_issue_submit(doc, method=None):
    safe_run(_issue_out, doc, "Blood Inventory: Issue")


def on_issue_cancel(doc, method=None):
    """Blood Issue la cancel gareeyay -> -1-yadiisa ka saar (dhiiggu wuu soo noqday)."""
    for name in frappe.get_all("Blood Inventory", filters={"blood_issue": doc.name}, pluck="name"):
        remove_entry(name)


def on_issue_update(doc, method=None):
    """Workflow: 'Issued' (docstatus 0) -> Inventory -1; Rejected/Cancelled -> ka noqo."""
    state = doc.get("workflow_state") or doc.get("issue_status")
    if state == "Issued":
        safe_run(_issue_out, doc, "Blood Inventory: Issue")
        # Blood Transfusion (Pending) si toos ah
        from bloodbank.api import create_transfusion
        safe_run(create_transfusion, doc, "Blood Transfusion auto-create")
    elif state in ("Rejected", "Cancelled"):
        on_issue_cancel(doc)