# Copyright (c) 2026, Hodan Hospital and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime, flt

BG = {"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
      "AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-"}
BG_LONG = {v: k for k, v in BG.items()}


def fit_select(doctype, field, value):
    """Qiimaha u beddel qaabka Select-ka (A+ <-> A Positive)."""
    df = frappe.get_meta(doctype).get_field(field)
    if not df or not value or df.fieldtype != "Select":
        return value
    options = (df.options or "").split("\n")
    for v in (value, BG.get(value), BG_LONG.get(value)):
        if v and v in options:
            return v
    return value


def units_in_stock(blood_group, component):
    """Haraaga Blood Inventory (SUM units) ee kooxdan + component-kan."""
    if not frappe.db.exists("DocType", "Blood Inventory"):
        return 0
    groups = [g for g in {blood_group, BG.get(blood_group), BG_LONG.get(blood_group)} if g]
    filters = {"blood_group": ["in", groups]}
    if component:
        filters["blood_component"] = component
    total = frappe.get_all("Blood Inventory", filters=filters, fields=["sum(units) as total"])
    return flt(total[0].total) if total else 0


def short_blood_group(doc, method=None):
    """Blood Availability Check (validate): Fetch From wuxuu Patient-ka ka keenaa magaca dheer
    ("A Negative"); Select-ku wuxuu aqbalaa kan gaaban ("A-") -> u beddel ka hor inta aan la hubin."""
    value = doc.get("blood_group")
    if value:
        doc.blood_group = fit_select(doc.doctype, "blood_group", value)


class BloodRequest(Document):

    # Server Script hore: "Blood Request - Create Availability Check" (After Insert)
    def after_insert(self):
        self.create_availability_checks()

    def create_availability_checks(self):
        # Nooc kasta oo dhiig ah oo request-ka ku jira -> hal Availability Check
        bac = "Blood Availability Check"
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
                "units_available": units_in_stock(blood_group, component),
                "request_date": self.request_date,
                "checked_on": now_datetime(),
                "availability_status": "Pending",
            }
            doc = frappe.new_doc(bac)
            for field, value in values.items():
                if meta.has_field(field) and value not in (None, ""):
                    doc.set(field, value)
            doc.insert(ignore_permissions=True)
            # Fetch From wuxuu madhiyaa (header-ka BR waa madhan) -> mar labaad toos u qor
            if values["blood_group"]:
                doc.db_set("blood_group", values["blood_group"], update_modified=False)

        self.db_set("status", "Checking Availability")