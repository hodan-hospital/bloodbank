"""Move the blood-bank changes made on other apps' doctypes into the bloodbank app.

- Lab Result: `for_patient` / `blood_request_id` were added to the DocType JSON of `his`
  -> now Custom Fields owned by Bloodbank (bloodbank/setup.py).
- One link field everywhere: `blood_request_id` (the duplicate `blood_request` is dropped).
- Server / Client Scripts on Lab Result and Sales Invoice -> code in bloodbank/lab.py and
  bloodbank/public/js; the scripts are disabled (not deleted).
- Typos in Select options of the blood bank's own (custom) doctypes.

Safe to run more than once:
    bench --site <site> execute bloodbank.patches.move_lab_integration.execute
"""

import frappe

from bloodbank.setup import ensure_custom_fields

GROUPS = "A+\nA-\nB+\nB-\nAB+\nAB-\nO+\nO-"
COMPONENTS = "\nWhole Blood\nPacked Red Blood Cells (PRBC)\nPlatelets\nFresh Frozen Plasma (FFP)\nCryoprecipitate"

SERVER_SCRIPTS = [
    "create and fill Cross_Matching",          # Lab Result / After Submit   -> lab.on_lab_result_submit
    "Sales Invoice - Awaiting Payment",        # Sales Invoice / After Save  -> lab.on_sales_invoice_update
    "Sales Invoice - Update Blood Request",    # Sales Invoice / After Submit-> lab.on_sales_invoice_submit
]
CLIENT_SCRIPTS = [
    "open the new Cross_Matching form",        # Lab Result    -> public/js/lab_result.js
    "fetch_item_details",                      # Sales Invoice -> public/js/sales_invoice.js
]
DUPLICATE_FIELDS = ["Lab Result-blood_request", "Sample Collection-blood_request"]

# (doctype, fieldname, wrong options, right options) — only custom (DB) doctypes are touched
SELECT_FIXES = [
    ("Allocated Blood Units", "blood_group", "A+\nA-\nB+,\nB-\nAB+\nAB-\nO+\nO-", GROUPS),
    ("Cross_Matching", "blood_group", "\nA+\nA-\nO\nO+\nO-\nAB+\nB", "\n" + GROUPS),
    ("Blood Availability Check", "blood_component",
     "\nWhole Blood\nPacked Red Blood Cells (PRBC)\nPlatelets\nPlatelets\nCryoprecipitate", COMPONENTS),
    ("Blood Issue", "issue_status", "Draft,\nPending,\nIssued,\nCancelled", "Draft\nPending\nIssued\nCancelled"),
    ("Blood Issue", "issue_type", "Routine\nand Emergency", "Routine\nUrgent\nEmergency"),
]
# (doctype, fieldname, old value, new value)
VALUE_FIXES = [
    ("Blood Issue", "issue_status", "Draft,", "Draft"),
    ("Blood Issue", "issue_status", "Pending,", "Pending"),
    ("Blood Issue", "issue_status", "Issued,", "Issued"),
    ("Blood Issue", "issue_type", "and Emergency", "Emergency"),
    ("Allocated Blood Units", "blood_group", "B+,", "B+"),
]


def execute():
    move_lab_result_fields()
    merge_duplicate_links()
    ensure_custom_fields()
    disable_scripts()
    fix_select_options()
    frappe.clear_cache()


def move_lab_result_fields():
    """for_patient / blood_request_id leave the Lab Result DocType (his) -> Custom Fields."""
    frappe.db.delete("DocField", {"parent": "Lab Result", "fieldname": ["in", ["for_patient", "blood_request_id"]]})
    frappe.clear_cache(doctype="Lab Result")


def merge_duplicate_links():
    for dt in ("Lab Result", "Sample Collection"):
        columns = frappe.db.get_table_columns(dt)
        if "blood_request" in columns and "blood_request_id" in columns:
            frappe.db.sql(f"""UPDATE `tab{dt}` SET blood_request_id = blood_request
                              WHERE IFNULL(blood_request_id, '') = '' AND IFNULL(blood_request, '') != ''""")
    for name in DUPLICATE_FIELDS:
        if frappe.db.exists("Custom Field", name):
            frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)


def disable_scripts():
    for name in SERVER_SCRIPTS:
        if frappe.db.exists("Server Script", name) and not frappe.db.get_value("Server Script", name, "disabled"):
            frappe.db.set_value("Server Script", name, "disabled", 1)
    for name in CLIENT_SCRIPTS:
        if frappe.db.exists("Client Script", name) and frappe.db.get_value("Client Script", name, "enabled"):
            frappe.db.set_value("Client Script", name, "enabled", 0)
    frappe.cache().delete_value("server_script_map")


def fix_select_options():
    for dt, field, wrong, right in SELECT_FIXES:
        if not frappe.db.get_value("DocType", dt, "custom"):
            continue
        name = frappe.db.get_value("DocField", {"parent": dt, "fieldname": field, "options": wrong})
        if name:
            frappe.db.set_value("DocField", name, "options", right, update_modified=False)
            frappe.clear_cache(doctype=dt)
    for dt, field, old, new in VALUE_FIXES:
        if frappe.db.exists("DocType", dt) and field in frappe.db.get_table_columns(dt):
            frappe.db.sql(f"UPDATE `tab{dt}` SET `{field}` = %s WHERE `{field}` = %s", (new, old))
