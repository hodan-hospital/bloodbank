"""Server Scripts on Blood Allocation / Blood Issue / Blood Inventory -> app code.

They expected fields that do not exist (`blood_inventory` in every row) and a different
stock design, so Submit and Cancel always failed. The rules that still apply are now in
bloodbank/rules.py; stock is handled by bloodbank/inventory.py. Scripts are disabled, not deleted.

    bench --site <site> execute bloodbank.patches.disable_conflicting_scripts.execute
"""

import frappe

DOCTYPES = ["Blood Allocation", "Blood Issue", "Blood Inventory"]


def execute():
    names = frappe.get_all("Server Script", pluck="name", filters={
        "script_type": "DocType Event", "reference_doctype": ["in", DOCTYPES], "disabled": 0})
    for name in names:
        frappe.db.set_value("Server Script", name, "disabled", 1)
    frappe.cache().delete_value("server_script_map")
    return names
