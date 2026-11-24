"""Validation rules of Blood Allocation and Blood Issue.

These replace the Server Scripts that used to sit on the two doctypes. Those scripts
were written for a different inventory design (they expected a `blood_inventory` link
in every row and pre-existing "Available" inventory records) and made Submit / Cancel
fail. Stock itself is handled in bloodbank/inventory.py:
    Blood Allocation (Allocated) -> Blood Inventory +1 per unit
    Blood Issue (Issued)         -> Blood Inventory -1 per unit
"""

import frappe
from frappe.utils import cint, getdate, nowdate


def _unit_expiry(row, unit_field):
    expiry = row.get("expiry_date")
    unit = row.get(unit_field)
    if not expiry and unit and frappe.db.exists("Blood Unit", unit):
        expiry = frappe.db.get_value("Blood Unit", unit, "expiry_date")
    return expiry


def _check_units(rows, unit_field, label):
    """Every row has a Blood Unit, no unit twice, none expired."""
    today, seen = getdate(nowdate()), set()
    for row in rows:
        unit = row.get(unit_field)
        if not unit:
            frappe.throw(f"Row {row.idx}: select the Blood Unit in {label}.")
        if unit in seen:
            frappe.throw(f"Row {row.idx}: Blood Unit {unit} is selected twice.")
        seen.add(unit)
        expiry = _unit_expiry(row, unit_field)
        if expiry and getdate(expiry) < today:
            frappe.throw(f"Row {row.idx}: Blood Unit {unit} has expired ({expiry}).")


# ---------------------------------------------------------------- Blood Allocation

def validate_allocation(doc, method=None):
    rows = doc.get("allocated_blood_units") or []
    if not rows:
        frappe.throw("Add at least one blood unit in Allocated Blood Units.")

    required = cint(doc.get("required_units"))
    if required and len(rows) != required:
        frappe.throw(f"Required Units is {required}, but you have added {len(rows)} blood unit(s).")

    started, completed = doc.get("transfusion_started"), doc.get("transfusion_completed")
    if completed and not started:
        frappe.throw("Enter Transfusion Started before Transfusion Completed.")
    if started and completed and frappe.utils.get_datetime(completed) < frappe.utils.get_datetime(started):
        frappe.throw("Transfusion Completed cannot be earlier than Transfusion Started.")

    # From "Allocated" on, the real units must be chosen (a Draft may still have empty rows)
    if doc.get("status") in ("Allocated", "Issued", "Completed"):
        _check_units(rows, "blood_unit", "Allocated Blood Units")


def before_allocation_submit(doc, method=None):
    if doc.get("status") not in ("Allocated", "Issued", "Completed"):
        frappe.throw("Set Status to <b>Allocated</b> before submitting.")
    _check_units(doc.get("allocated_blood_units") or [], "blood_unit", "Allocated Blood Units")


def before_allocation_cancel(doc, method=None):
    """Not allowed once the blood has been issued."""
    from bloodbank.api import issue_exists

    issue = issue_exists(doc)
    if issue:
        frappe.throw("Cannot cancel: a Blood Issue exists for this allocation ({0}). Cancel that first.".format(
            frappe.utils.get_link_to_form("Blood Issue", issue)))
    cm = frappe.db.get_value("Cross_Matching", {"blood_allocation": doc.name, "docstatus": 1}, "name")
    if cm:
        frappe.throw("Cannot cancel: Cross Matching {0} is submitted. Cancel that first.".format(
            frappe.utils.get_link_to_form("Cross_Matching", cm)))


def on_allocation_cancel(doc, method=None):
    """Cancel -> take its +1 stock back."""
    from bloodbank.inventory import on_allocation_trash

    on_allocation_trash(doc)
    # its Draft Cross Matching goes too
    for cm in frappe.get_all("Cross_Matching", filters={"blood_allocation": doc.name, "docstatus": 0}, pluck="name"):
        frappe.delete_doc("Cross_Matching", cm, ignore_permissions=True, force=True)
    if "Cancelled" in (doc.meta.get_field("status").options or ""):
        doc.db_set("status", "Cancelled", update_modified=False)
        for row in doc.get("allocated_blood_units") or []:
            if row.meta.has_field("allocation_status"):
                row.db_set("allocation_status", "Cancelled", update_modified=False)


# ---------------------------------------------------------------- Blood Issue

def before_issue_submit(doc, method=None):
    if not doc.get("patient_id") or not frappe.db.exists("Patient", doc.patient_id):
        frappe.throw("Select the patient before submitting.")
    rows = doc.get("blood_issue_items") or []
    if not rows:
        frappe.throw("Add the blood units before submitting.")
    _check_units(rows, "unit_number", "Blood Issue Items")


# ---------------------------------------------------------------- Blood Availability Check

MOVABLE_REQUEST = ("Pending Review", "Checking Availability", "Awaiting Donor", "Crossmatching")


def validate_availability_check(doc, method=None):
    """Result entered -> stamp who checked and when."""
    if doc.get("availability_status") and doc.availability_status != "Pending":
        doc.checked_by = frappe.session.user
        doc.checked_on = frappe.utils.now_datetime()


def on_availability_check_update(doc, method=None):
    """Blood Request status follows its checks; a request that already moved on is left alone."""
    br = doc.get("blood_request")
    if not br or not frappe.db.exists("Blood Request", br):
        return
    if frappe.db.get_value("Blood Request", br, "status") not in MOVABLE_REQUEST:
        return

    statuses = frappe.get_all("Blood Availability Check", filters={"blood_request": br},
                              pluck="availability_status")
    if "Pending" in statuses:
        status = "Checking Availability"
    elif "Not Available" in statuses:
        status = "Awaiting Donor"
    else:
        status = "Crossmatching"
    frappe.db.set_value("Blood Request", br, {
        "status": status,
        "availability_check": doc.name,
        "donor_required": 1 if status == "Awaiting Donor" else 0,
    })
