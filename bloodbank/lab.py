"""Blood Bank <-> Lab / Billing integration.

Everything the blood bank needs from doctypes that belong to OTHER apps
(Sales Invoice, Sample Collection, Lab Result) lives here and is wired through
bloodbank/hooks.py -> doc_events. Nothing blood-bank specific is kept inside
`his` / `healthcare` any more.

Flow (donor screening):
    Sales Invoice (blood_request_id)      -> Blood Request: Awaiting Payment / Payment Received
    Sample Collection (from that invoice) -> gets blood_request_id + for_patient (recipient)
    Sample Collection submit              -> Blood Request: Lab Testing
    Lab Result (from that sample)         -> gets blood_request_id + for_patient
    Lab Result submit                     -> Blood Allocation (DRAFT) for the recipient
"""

import frappe
from frappe.utils import cint, now_datetime

from bloodbank.api import clean_row, set_request_status, set_safe, short_bg

CLOSED_REQUEST = ("Completed", "Rejected", "Cancelled")
OPEN_ALLOCATION = ("Draft", "Pending", "Allocated")
MAX_ROWS = 20  # safety cap for placeholder unit rows

# donor group -> recipient groups that may receive it (ABO / Rh)
COMPATIBLE = {
    "O-": ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
    "O+": ["O+", "A+", "B+", "AB+"],
    "A-": ["A-", "A+", "AB-", "AB+"],
    "A+": ["A+", "AB+"],
    "B-": ["B-", "B+", "AB-", "AB+"],
    "B+": ["B+", "AB+"],
    "AB-": ["AB-", "AB+"],
    "AB+": ["AB+"],
}


def _value(doctype, name, fields):
    """get_value limited to the fields that really exist (custom fields may be missing)."""
    if not name or not frappe.db.exists(doctype, name):
        return frappe._dict()
    meta = frappe.get_meta(doctype)
    fields = [f for f in fields if meta.has_field(f)]
    if not fields:
        return frappe._dict()
    return frappe.db.get_value(doctype, name, fields, as_dict=True) or frappe._dict()


def _request(name):
    return name if name and frappe.db.exists("Blood Request", name) else None


# ---------------------------------------------------------------- Sales Invoice

def donor_remark(invoice):
    return f"Sales Invoice {invoice}"


def sync_donor(doc, br):
    """The patient of a blood-request invoice is the donor -> keep him in Blood Request > Donors.
    One row per invoice (found again through its remarks)."""
    donor = doc.get("patient")
    recipient = frappe.db.get_value("Blood Request", br, "patient")
    row = frappe.db.get_value("Blood Request Donor", {"parent": br, "remarks": donor_remark(doc.name)},
                              ["name", "donor"], as_dict=True)
    if not donor or donor == recipient:
        return
    info = _value("Patient", donor, ["patient_name", "mobile"])
    values = {"donor": donor, "donor_name": info.get("patient_name"), "contact_no": info.get("mobile")}
    if row:
        if row.donor != donor:  # the cashier changed the donor on the invoice
            frappe.db.set_value("Blood Request Donor", row.name, dict(values, blood_group=None))
        return
    other = frappe.db.get_value("Blood Request Donor", {"parent": br, "donor": donor}, "name")
    if other:  # donor already listed -> just tie the row to this invoice
        frappe.db.set_value("Blood Request Donor", other, "remarks", donor_remark(doc.name))
        return
    idx = (frappe.db.sql("select max(idx) from `tabBlood Request Donor` where parent=%s", br)[0][0] or 0) + 1
    frappe.get_doc(dict(values, doctype="Blood Request Donor", parent=br, parenttype="Blood Request",
                        parentfield="donors", idx=idx, remarks=donor_remark(doc.name))).db_insert()


def on_sales_invoice_remove(doc, method=None):
    """Invoice cancelled / deleted -> its donor leaves the Blood Request (unless a sample was taken)."""
    br = _request(doc.get("blood_request_id"))
    if not br:
        return
    for row in frappe.get_all("Blood Request Donor", filters={"parent": br, "remarks": donor_remark(doc.name)},
                              fields=["name", "donor"]):
        if not frappe.db.exists("Sample Collection", {"blood_request_id": br, "patient": row.donor, "docstatus": ["<", 2]}):
            frappe.db.delete("Blood Request Donor", {"name": row.name})


def on_sales_invoice_update(doc, method=None):
    """Draft invoice for a blood request -> donor row + Blood Request: Awaiting Payment."""
    br = _request(doc.get("blood_request_id"))
    if not br:
        return
    sync_donor(doc, br)
    if doc.docstatus != 0:
        return
    if frappe.db.get_value("Blood Request", br, "status") in ("Pending Review", "Checking Availability"):
        return  # availability not decided yet
    if frappe.db.get_value("Blood Request", br, "status") == "Awaiting Donor":
        frappe.db.set_value("Blood Request", br, {"sales_invoice": doc.name, "status": "Awaiting Payment"})


def on_sales_invoice_submit(doc, method=None):
    """Submitted invoice -> billing status (+ Payment Received when fully paid)."""
    br = _request(doc.get("blood_request_id"))
    if not br:
        return
    paid = (doc.outstanding_amount or 0) <= 0
    values = {"sales_invoice": doc.name, "billing_status": "Paid" if paid else "Billed"}
    if frappe.db.get_value("Blood Request", br, "status") in ("Awaiting Donor", "Awaiting Payment"):
        values["status"] = "Payment Received" if paid else "Awaiting Payment"
    frappe.db.set_value("Blood Request", br, values)


# ---------------------------------------------------------------- Sample Collection

def on_sample_before_insert(doc, method=None):
    """Sample made from a blood-request invoice -> carry the request + the recipient."""
    if doc.get("reff_invoice") and not doc.get("blood_request_id"):
        si = _value("Sales Invoice", doc.reff_invoice, ["blood_request_id", "bill_to_patient"])
        br = _request(si.get("blood_request_id"))
        if br:
            doc.blood_request_id = br
            if not doc.get("for_patient"):
                doc.for_patient = si.get("bill_to_patient")

    br = _request(doc.get("blood_request_id"))
    if br and not doc.get("for_patient") and doc.meta.has_field("for_patient"):
        doc.for_patient = frappe.db.get_value("Blood Request", br, "patient")


def on_sample_submit(doc, method=None):
    """Sample collected -> Blood Request: Lab Testing."""
    br = _request(doc.get("blood_request_id"))
    if not br:
        return
    if frappe.db.get_value("Blood Request", br, "status") in ("Awaiting Donor", "Awaiting Payment", "Payment Received"):
        frappe.db.set_value("Blood Request", br, {"status": "Lab Testing", "sample_collection": doc.name})


# ---------------------------------------------------------------- Lab Result

def on_lab_result_before_insert(doc, method=None):
    """Lab Result made from a blood-bank sample -> carry the request + the recipient."""
    sample = _value("Sample Collection", doc.get("reff_collection") or doc.get("sample"),
                    ["blood_request_id", "for_patient"])
    for field in ("blood_request_id", "for_patient"):
        if sample.get(field) and doc.meta.has_field(field) and not doc.get(field):
            doc.set(field, sample.get(field))


def on_lab_result_submit(doc, method=None):
    """Lab Result submit -> Blood Allocation (Draft). Never blocks the Lab Result itself."""
    frappe.db.savepoint("bb_lab_allocation")
    try:
        make_draft_allocation(doc)
    except Exception as e:
        frappe.db.rollback(save_point="bb_lab_allocation")
        frappe.log_error(frappe.get_traceback(), "Blood Allocation from Lab Result")
        frappe.msgprint(f"Blood Allocation could not be created: {e}", indicator="red")


def find_request(recipient, donor):
    """Open Blood Request of the recipient; prefer the one that lists this donor."""
    names = frappe.get_all("Blood Request",
                           filters={"patient": recipient, "status": ["not in", CLOSED_REQUEST]},
                           pluck="name", order_by="creation desc")
    if not names:
        return None
    if donor:
        with_donor = frappe.get_all("Blood Request Donor",
                                    filters={"parent": ["in", names], "donor": donor}, pluck="parent")
        for n in names:
            if n in with_donor:
                return n
    return names[0]


def open_allocation(blood_request):
    """Allocation still in progress for the request: Draft or submitted, not yet issued."""
    return frappe.db.get_value("Blood Allocation", {
        "blood_request": blood_request, "docstatus": ["<", 2], "status": ["in", OPEN_ALLOCATION]},
        "name", order_by="creation desc")


def make_draft_allocation(lab):
    sample = _value("Sample Collection", lab.get("reff_collection") or lab.get("sample"),
                    ["blood_request_id", "for_patient"])
    br_name = _request(lab.get("blood_request_id")) or _request(sample.get("blood_request_id"))
    recipient = lab.get("for_patient") or sample.get("for_patient")
    donor = lab.get("patient")

    if not br_name and not recipient:
        return  # ordinary lab result -> nothing to do

    if not br_name:
        br_name = find_request(recipient, donor)
    if not br_name:
        frappe.msgprint("Blood Allocation was not created: no open <b>Blood Request</b> was found "
                        "for this recipient.", indicator="orange")
        return

    br = frappe.get_doc("Blood Request", br_name)
    if br.status in CLOSED_REQUEST:
        return
    recipient = recipient or br.patient

    donor_info = _value("Patient", donor, ["patient_name", "first_name"])
    donor_name = donor_info.get("patient_name") or donor_info.get("first_name") or donor
    # Blood groups come from the Blood Request itself (never from the Patient record):
    # donor -> its row in the Donors table; recipient -> Blood Request, else its first item
    donor_bg = short_bg(next((d.get("blood_group") for d in br.get("donors") or [] if d.donor == donor), None))
    recipient_bg = short_bg(br.get("blood_group")
                            or next((i.get("blood_group") for i in br.get("items") or [] if i.get("blood_group")), None))

    if donor_bg in COMPATIBLE and recipient_bg:
        compatibility = ("Preliminary Compatible" if recipient_bg in COMPATIBLE[donor_bg]
                         else "PRELIMINARY INCOMPATIBLE")
    else:
        compatibility = "Not checked (blood group missing)"
    note = "Lab Result {0}: donor {1} ({2}), group {3} -> recipient group {4}. ABO/Rh: {5}.".format(
        lab.name, donor_name, donor, donor_bg or "?", recipient_bg or "?", compatibility)

    # One open allocation per Blood Request: later lab results of the same request only add a note
    existing = open_allocation(br_name)
    if existing:
        frappe.get_doc("Blood Allocation", existing).add_comment("Comment", note)
        set_request_status(br_name, 0)
        frappe.msgprint("Blood Allocation {0} already exists for this request.".format(
            frappe.utils.get_link_to_form("Blood Allocation", existing)), indicator="blue")
        return existing

    ba = frappe.new_doc("Blood Allocation")
    meta = ba.meta

    # One placeholder row per requested unit; the blood bank selects the Blood Unit in each row
    table = meta.get_field("allocated_blood_units")
    child_meta = frappe.get_meta(table.options) if table else None
    rows = []
    for item in br.get("items") or []:
        for _ in range(max(cint(item.get("units_requested")), 1)):
            rows.append({
                "blood_group": short_bg(item.get("blood_group")) or recipient_bg,
                "component": item.get("blood_component"),
                "allocation_status": "Draft",
            })
    rows = rows[:MAX_ROWS] or [{"blood_group": recipient_bg, "allocation_status": "Draft"}]

    values = {
        "allocation_id": recipient,
        "allocation_date_time": now_datetime(),
        "allocation_type": "New Allocation",
        "priority": br.get("urgency") or "Routine",
        "status": "Draft",
        "blood_request": br_name,
        "patient": recipient,
        "patient_name": _value("Patient", recipient, ["patient_name"]).get("patient_name") or br.get("patient_name"),
        "inpatient_record": br.get("inpatient_record"),
        "ward_bed": br.get("ward_bed"),
        "requesting_doctor": br.get("practitioner") or lab.get("practitioner"),
        "required_date_time": br.get("required_by") or now_datetime(),
        "required_units": len(rows),  # must equal the number of rows (Blood Allocation validation)
        "allocated_by": frappe.session.user,
        "allocation_notes": note + "\nSelect the Blood Unit in every row, then set Status = Allocated.",
        "bloodavailability_check": br.get("availability_check"),
    }
    for field, value in values.items():
        set_safe(ba, meta, field, value)
    if not ba.get("priority"):
        set_safe(ba, meta, "priority", "Routine")

    if table:
        for row in rows:
            ba.append(table.fieldname, clean_row(child_meta, {k: v for k, v in row.items() if v}) or {})

    ba.flags.ignore_permissions = True
    ba.flags.ignore_mandatory = True  # Blood Unit is chosen later by the blood bank
    ba.insert()                       # docstatus 0 = Draft

    set_request_status(br_name, 0)    # Blood Request -> Crossmatching
    indicator = "red" if compatibility == "PRELIMINARY INCOMPATIBLE" else "green"
    frappe.msgprint("Blood Allocation {0} created as <b>Draft</b>.<br>{1}".format(
        frappe.utils.get_link_to_form("Blood Allocation", ba.name), note), indicator=indicator)
    return ba.name
