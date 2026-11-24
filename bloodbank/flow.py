"""Blood bank document chain after the Lab Result:

    Blood Allocation (Draft, from Lab Result)  -- pick units, Status = Allocated, Submit -->
    Cross_Matching   (Draft, one row per allocated unit) -- enter results, Submit -->
    Blood Issue      (Draft, the Matched units)  -- workflow: Pending -> Issued -->
    Blood Transfusion (Pending)                  -- see bloodbank/inventory.py + api.py
"""

import frappe
from frappe.utils import now_datetime

from bloodbank.api import build_issue, clean_row, set_request_status, set_safe, short_bg
from bloodbank.inventory import component_name


# ---------------------------------------------------------------- Blood Allocation -> Cross_Matching

def cross_matching_of(allocation):
    return frappe.db.get_value("Cross_Matching", {"blood_allocation": allocation, "docstatus": ["<", 2]}, "name")


def on_allocation_submit(doc, method=None):
    """Blood Allocation submitted -> Cross_Matching (Draft)."""
    frappe.db.savepoint("bb_cross_matching")
    try:
        name = make_cross_matching(doc)
    except Exception as e:
        frappe.db.rollback(save_point="bb_cross_matching")
        frappe.log_error(frappe.get_traceback(), "Cross Matching from Blood Allocation")
        frappe.msgprint(f"Cross Matching could not be created: {e}", indicator="red")
        return
    if name:
        frappe.msgprint("Cross Matching {0} created as <b>Draft</b>.".format(
            frappe.utils.get_link_to_form("Cross_Matching", name)), indicator="green")


def make_cross_matching(ba):
    if cross_matching_of(ba.name):
        return None  # already made

    br = frappe.get_doc("Blood Request", ba.blood_request) if ba.get("blood_request") else frappe._dict()
    recipient_bg = short_bg(br.get("blood_group") or next(
        (i.get("blood_group") for i in br.get("items") or [] if i.get("blood_group")), None))
    rows = ba.get("allocated_blood_units") or []

    cm = frappe.new_doc("Cross_Matching")
    meta = cm.meta
    values = {
        "patient": ba.get("patient"),
        "blood_group": recipient_bg,
        "inpatient_record": ba.get("inpatient_record") or br.get("inpatient_record"),
        "requesting_doctor": ba.get("requesting_doctor") or br.get("practitioner"),
        "request_datetime": br.get("request_date"),
        "required_units": len(rows),
        "crossmatch_datetime": now_datetime(),
        "blood_request_id": ba.get("blood_request"),
        "blood_allocation": ba.name,
    }
    for field, value in values.items():
        set_safe(cm, meta, field, value)

    child_meta = frappe.get_meta("Cross_Matching_Detailes")
    for row in rows:
        data = {
            "blood_unit": row.get("blood_unit"),
            "blood_group": short_bg(row.get("blood_group")),
            "component": component_name(row.get("component")),
        }
        cm.append("cross_matching_detailes", clean_row(child_meta, {k: v for k, v in data.items() if v}))

    cm.flags.ignore_permissions = True
    cm.flags.ignore_mandatory = True
    cm.insert()
    set_request_status(ba.get("blood_request"), 0)  # Blood Request -> Crossmatching
    return cm.name


# ---------------------------------------------------------------- Cross_Matching -> Blood Issue

def issue_of(cross_matching):
    return frappe.db.get_value("Blood Issue", {"cross_matching": cross_matching, "docstatus": ["<", 2]}, "name")


def before_cross_matching_submit(doc, method=None):
    rows = doc.get("cross_matching_detailes") or []
    if not rows:
        frappe.throw("Add the blood units in Cross Matching Details before submitting.")
    for row in rows:
        if not row.get("blood_unit"):
            frappe.throw(f"Row {row.idx}: select the Blood Unit.")
        if not row.get("result"):
            frappe.throw(f"Row {row.idx}: enter the Result (Matched / Unmatched) before submitting.")


def on_cross_matching_submit(doc, method=None):
    """Cross_Matching submitted -> Blood Issue (Draft) with the Matched units."""
    frappe.db.savepoint("bb_blood_issue")
    try:
        name = make_blood_issue(doc)
    except Exception as e:
        frappe.db.rollback(save_point="bb_blood_issue")
        frappe.log_error(frappe.get_traceback(), "Blood Issue from Cross Matching")
        frappe.msgprint(f"Blood Issue could not be created: {e}", indicator="red")
        return
    if name:
        frappe.msgprint("Blood Issue {0} created as <b>Draft</b>.".format(
            frappe.utils.get_link_to_form("Blood Issue", name)), indicator="green")


def make_blood_issue(cm):
    if issue_of(cm.name):
        return None  # already made

    matched = [r.blood_unit for r in cm.get("cross_matching_detailes") or [] if r.result == "Matched"]
    if not matched:
        frappe.msgprint("No unit is <b>Matched</b>: no Blood Issue was created.", indicator="orange")
        return None

    allocation = cm.get("blood_allocation") or frappe.db.get_value(
        "Blood Allocation", {"blood_request": cm.get("blood_request_id"), "docstatus": 1}, "name")
    if not allocation:
        frappe.msgprint("This Cross Matching has no submitted <b>Blood Allocation</b>: "
                        "no Blood Issue was created.", indicator="orange")
        return None

    ba = frappe.get_doc("Blood Allocation", allocation)
    bi = build_issue(ba, cross_matching=cm.name, units=matched)
    bi.flags.ignore_permissions = True
    bi.flags.ignore_mandatory = True
    bi.insert()  # docstatus 0; the Blood Issue workflow takes it to Issued
    set_request_status(ba.get("blood_request"), 1)  # Blood Request -> Ready to Issue
    return bi.name


def before_cross_matching_cancel(doc, method=None):
    issue = issue_of(doc.name)
    if not issue:
        return
    state = frappe.db.get_value("Blood Issue", issue, ["docstatus", "workflow_state"], as_dict=True)
    if state.docstatus == 1 or state.workflow_state == "Issued":
        frappe.throw("Cannot cancel: the blood was already issued in {0}.".format(
            frappe.utils.get_link_to_form("Blood Issue", issue)))


def on_cross_matching_cancel(doc, method=None):
    """Cancelled -> its Draft Blood Issue goes too."""
    issue = issue_of(doc.name)
    if issue:
        frappe.delete_doc("Blood Issue", issue, ignore_permissions=True, force=True)
