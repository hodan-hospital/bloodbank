"""Blood Bank setup: the fields the blood bank adds to doctypes of OTHER apps are
defined here (Custom Fields owned by the Bloodbank module), not inside those apps.

Runs on install and after every `bench migrate`. Manual run:
    bench --site <site> execute bloodbank.setup.after_migrate
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MODULE = "Bloodbank"

CUSTOM_FIELDS = {
    "Sales Invoice": [
        {"fieldname": "blood_request_id", "label": "Blood Request ID", "fieldtype": "Data",
         "insert_after": "is_debit_note", "read_only": 1, "no_copy": 1,
         "depends_on": "eval:doc.blood_request_id", "module": MODULE},
    ],
    "Sample Collection": [
        {"fieldname": "blood_request_id", "label": "Blood Request ID", "fieldtype": "Link",
         "options": "Blood Request", "insert_after": "blood_donar", "no_copy": 1,
         "depends_on": "eval:doc.blood_request_id", "module": MODULE},
    ],
    "Lab Result": [
        {"fieldname": "for_patient", "label": "For Patient", "fieldtype": "Link",
         "options": "Patient", "insert_after": "mobile_no", "no_copy": 1, "module": MODULE},
        {"fieldname": "blood_request_id", "label": "Blood Request ID", "fieldtype": "Link",
         "options": "Blood Request", "insert_after": "for_patient", "no_copy": 1,
         "depends_on": "eval:doc.blood_request_id", "module": MODULE},
    ],
}


def ensure_custom_fields():
    fields = {dt: rows for dt, rows in CUSTOM_FIELDS.items() if frappe.db.exists("DocType", dt)}
    # a field with the same name defined in the DocType itself would clash -> skip it
    for dt, rows in list(fields.items()):
        standard = set(frappe.get_all("DocField", filters={"parent": dt}, pluck="fieldname"))
        fields[dt] = [r for r in rows if r["fieldname"] not in standard]
    create_custom_fields(fields, update=True)


def after_migrate():
    ensure_custom_fields()
