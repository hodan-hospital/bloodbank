"""The last Client / Server Scripts of the blood bank doctypes -> app code.

Client Scripts -> bloodbank/bloodbank/doctype/<doctype>/<doctype>.js
Server Scripts (Blood Availability Check) -> bloodbank/rules.py
The database scripts are disabled, not deleted.

    bench --site <site> execute bloodbank.patches.move_scripts_to_app.execute
"""

import frappe


def execute():
    doctypes = frappe.get_all("DocType", filters={"module": "Bloodbank"}, pluck="name")
    clients = frappe.get_all("Client Script", filters={"dt": ["in", doctypes], "enabled": 1}, pluck="name")
    for name in clients:
        frappe.db.set_value("Client Script", name, "enabled", 0)
    servers = frappe.get_all("Server Script", pluck="name", filters={
        "script_type": "DocType Event", "reference_doctype": ["in", doctypes], "disabled": 0})
    for name in servers:
        frappe.db.set_value("Server Script", name, "disabled", 1)
    frappe.cache().delete_value("server_script_map")
    frappe.clear_cache()
    return {"client": clients, "server": servers}
