import frappe
from frappe.utils import now_datetime, flt

STANDARD = {"name", "owner", "creation", "modified", "modified_by", "docstatus",
            "idx", "parent", "parentfield", "parenttype", "doctype"}


def resolve_link(doctype, value):
    """Link: haddii qiimuhu aanu ahayn ID, ku raadi magaca (tusaale magaca dhakhtarka)."""
    if frappe.db.exists(doctype, value):
        return value
    meta = frappe.get_meta(doctype)
    for f in [meta.title_field, "component_name", "practitioner_name", "full_name", "first_name"]:
        if f and meta.has_field(f):
            name = frappe.db.get_value(doctype, {f: str(value).strip()})
            if name:
                return name
    return None


def set_safe(doc, meta, field, value):
    """Field-ka buuxi kaliya haddii uu jiro (Select: option sax ah, Link: record jira)."""
    df = meta.get_field(field)
    if not df or value in (None, ""):
        return
    if df.fieldtype == "Select" and value not in (df.options or "").split("\n"):
        return
    if df.fieldtype == "Link" and df.options:
        value = resolve_link(df.options, value)
        if not value:
            return  # lama helin -> ka bood, error ha keenin
    doc.set(field, value)


def clean_row(child_meta, data):
    """Safka child: Link -> record jira (ama magac ku raadi), Select -> option sax ah."""
    clean = {}
    for field, value in data.items():
        df = child_meta.get_field(field)
        if not df:
            continue
        if df.fieldtype == "Link" and df.options:
            value = resolve_link(df.options, value)
            if not value:
                continue  # lama helin -> ka bood, error ha keenin
        if df.fieldtype == "Select" and value not in (df.options or "").split("\n"):
            continue
        clean[field] = value
    return clean


def request_doctor(cm):
    """Dhakhtarka Blood Request-ka (Link sax ah); haddii kale kan Cross_Matching."""
    if cm.blood_request_id and frappe.get_meta("Blood Request").has_field("practitioner"):
        doctor = frappe.db.get_value("Blood Request", cm.blood_request_id, "practitioner")
        if doctor:
            return doctor
    return cm.requesting_doctor


def build_allocation(cm, matched_rows):
    """Blood Allocation cusub oo xogta Cross_Matching laga buuxiyay."""
    ba = frappe.new_doc("Blood Allocation")
    meta = frappe.get_meta("Blood Allocation")

    values = {
        "blood_request": cm.blood_request_id,
        "cross_matching": cm.name,
        "patient": cm.patient,
        "patient_name": cm.patient_name,
        "blood_group": cm.blood_group,
        "inpatient_record": cm.inpatient_record,
        "ward_bed": cm.ward_bed,
        # Dhakhtarka: marka hore Blood Request-ka (Link sax ah), haddii kale Cross_Matching
        "requesting_doctor": request_doctor(cm),
        # Server Script-ka Blood Allocation wuxuu rabaa: required_units == tirada unugyada
        "required_units": len(matched_rows),
        "allocation_notes": "Cross Matching {0}: {1} unug Matched ah (la codsaday: {2})".format(
            cm.name, len(matched_rows), cm.required_units or "-"),
        "allocation_id": cm.patient,  # field-kan wuxuu ku xiran yahay Patient (REQ)
        "allocation_date_time": now_datetime(),
        "required_date_time": (frappe.db.get_value("Blood Request", cm.blood_request_id, "required_by")
                               if cm.blood_request_id else None) or now_datetime(),
        "allocated_by": frappe.session.user,
        "allocation_type": "New Allocation",
        "priority": "Routine",
        "status": "Allocated",
        "crossmatch_result": "Compatible",
        "test_datetime": cm.crossmatch_datetime,
        "performed_by": cm.performed_by,
    }
    for field, value in values.items():
        set_safe(ba, meta, field, value)

    # Unugyada Matched -> table-ka Blood Allocation
    target = next((f for f in meta.fields if f.fieldtype == "Table"), None)
    if target:
        target_fields = {f.fieldname for f in frappe.get_meta(target.options).fields} - STANDARD
        for row in matched_rows:
            data = {}
            # Haddii Blood Unit la doortay: xogtiisa (barcode, expiry...) soo qaado
            if row.blood_unit and frappe.db.exists("Blood Unit", row.blood_unit):
                unit = frappe.db.get_value("Blood Unit", row.blood_unit, "*", as_dict=True) or {}
                data.update({k: v for k, v in unit.items() if k in target_fields and v not in (None, "")})
            # Xogta safka Cross Matching
            data.update({k: v for k, v in row.as_dict().items() if k in target_fields and v not in (None, "")})
            data = clean_row(frappe.get_meta(target.options), data)
            if data:
                ba.append(target.fieldname, data)
    return ba


def find_allocation(cm):
    return frappe.db.get_value("Blood Allocation",
                               {"blood_request": cm.blood_request_id, "docstatus": ["<", 2]})


def on_cross_matching_update(doc, method=None):
    """Cross_Matching Save -> haddii unug Matched ah jiro, Blood Allocation samee (hal mar)."""
    matched = [r for r in (doc.get("cross_matching_detailes") or []) if r.result == "Matched"]
    if not matched:
        return  # Unmatched / madhan -> waxba ha samayn

    if not doc.blood_request_id:
        frappe.msgprint("Buuxi <b>Blood Request ID</b> si Blood Allocation loo sameeyo.", indicator="orange")
        return

    set_request_status(doc.blood_request_id, 0)

    if find_allocation(doc):
        return  # horay ayaa loo sameeyay

    ba = build_allocation(doc, matched)
    ba.flags.ignore_permissions = True
    ba.flags.ignore_mandatory = True
    frappe.db.savepoint("blood_allocation")
    try:
        ba.insert()
    except Exception as e:
        # Cross_Matching ha joojin; Blood Allocation-ka kaliya dib u celi, sababtana sheeg
        frappe.db.rollback(save_point="blood_allocation")
        frappe.log_error(frappe.get_traceback(), "Blood Allocation auto-create")
        frappe.msgprint(f"Blood Allocation lama samayn karin: {e}", indicator="red")
        return

    set_request_status(doc.blood_request_id, 1)
    link = frappe.utils.get_link_to_form("Blood Allocation", ba.name)
    frappe.msgprint(f"Blood Allocation {link} waa la sameeyay ({len(matched)} unug Matched ah).", indicator="green")


@frappe.whitelist()
def make_blood_allocation(source_name):
    """Badhankii hore (tabs hore oo JS-kii hore wata)."""
    cm = frappe.get_doc("Cross_Matching", source_name)
    matched = [r for r in (cm.get("cross_matching_detailes") or []) if r.result == "Matched"]
    if not matched:
        frappe.throw("Ma jiro unug Matched ah.")
    if not cm.blood_request_id:
        frappe.throw("Buuxi Blood Request ID.")
    existing = find_allocation(cm)
    if existing:
        frappe.throw("Blood Allocation horay ayaa loo sameeyay: "
                     + frappe.utils.get_link_to_form("Blood Allocation", existing))
    return build_allocation(cm, matched)


# ================================================================
# Blood Allocation -> Blood Issue (automatic)
# Marka "Issue Date & Time" la buuxiyo + Save -> Blood Issue (Submit) -> Inventory -1
# ================================================================

def issue_exists(ba):
    return frappe.db.get_value("Blood Issue",
                               {"remarks": ["like", f"%{ba.name}%"], "docstatus": ["<", 2]}, "name")


def request_item(blood_request):
    """Safka ugu horreeya ee Blood Request-ka (request_reference = Link Blood Request Item)."""
    table = next((f for f in frappe.get_meta("Blood Request").fields
                  if f.fieldtype == "Table" and f.fieldname == "items"), None)
    if not table or not blood_request:
        return None
    return frappe.db.get_value(table.options, {"parent": blood_request}, "name", order_by="idx asc")


def build_issue(ba):
    bi = frappe.new_doc("Blood Issue")
    meta = bi.meta
    br = frappe.get_doc("Blood Request", ba.blood_request) if ba.blood_request else frappe._dict()
    issued = frappe.utils.get_datetime(ba.issue_date_time)

    values = {
        "patient_id": ba.patient,
        "patient_name": ba.patient_name or br.get("patient_name"),
        "age": br.get("age"),
        "gender": br.get("gender"),
        "blood_group": br.get("blood_group"),
        "inpatient_record_no": ba.inpatient_record or br.get("inpatient_record"),
        "ward_bed": ba.ward_bed or br.get("ward_bed"),
        "patient_encounter_no": br.get("patient_encounter"),
        "clinical_indication": br.get("clinical_indication"),
        "request_reference": request_item(ba.blood_request),
        "request_date": br.get("request_date"),
        "requested_by": br.get("requested_by"),
        "department": br.get("department"),
        "issue_date": issued.date(),
        "issue_time": issued.time(),
        "issued_by": frappe.session.user,
        "issue_type": ba.priority,
        "issue_status": "Issued",
        "remarks": f"Auto: Blood Allocation {ba.name}",
    }
    for field, value in values.items():
        set_safe(bi, meta, field, value)

    # Unugyada: Allocated Blood Units -> Blood Issue Items
    table = next((f for f in meta.fields if f.fieldtype == "Table" and f.fieldname == "blood_issue_items"), None)
    total = 0
    if table:
        child_meta = frappe.get_meta(table.options)
        # Blood Inventory records-ka Allocation-kan (+1) -> safka kasta mid
        inventories = frappe.get_all("Blood Inventory Allocation Detail",
                                     filters={"blood_allocation": ba.name},
                                     pluck="parent", order_by="creation asc") or []
        if not inventories and ba.get("blood_inventory"):
            inventories = [ba.blood_inventory]
        for i, row in enumerate(ba.get("allocated_blood_units") or []):
            r = row.as_dict()
            data = {
                "blood_inventory": inventories[i] if i < len(inventories) else (inventories[-1] if inventories else None),
                "blood_unit": r.get("blood_unit"),
                "blood_unit_id": r.get("blood_unit"),
                "barcode": r.get("barcode"),
                "blood_group": r.get("blood_group") or br.get("blood_group"),
                "blood_component": r.get("component") or r.get("blood_component"),
                "component": r.get("component") or r.get("blood_component"),
                "issue_quantity": 1,
                "units": 1,
                "quantity": 1,
                "expiry_date": r.get("expiry_date"),
            }
            data = clean_row(child_meta, {k: v for k, v in data.items() if v not in (None, "")})
            if data:
                bi.append(table.fieldname, data)
                total += 1
    set_safe(bi, meta, "total_units_issued", str(total))
    return bi


def on_allocation_update(doc, method=None):
    """Issue Date & Time la buuxiyay -> Blood Issue si toos ah (hal mar)."""
    if not doc.get("issue_date_time") or issue_exists(doc):
        return

    frappe.db.savepoint("blood_issue")
    try:
        bi = build_issue(doc)
        bi.flags.ignore_permissions = True
        bi.flags.ignore_mandatory = True
        bi.insert()
    except Exception as e:
        frappe.db.rollback(save_point="blood_issue")
        frappe.log_error(frappe.get_traceback(), "Blood Issue auto-create")
        frappe.msgprint(f"Blood Issue lama samayn karin: {e}", indicator="red")
        return

    link = frappe.utils.get_link_to_form("Blood Issue", bi.name)
    # Submit -> on_issue_submit -> Blood Inventory -1
    frappe.db.savepoint("blood_issue_submit")
    try:
        bi.submit()
        frappe.msgprint(f"Blood Issue {link} waa la sameeyay oo la submit gareeyay.", indicator="green")
    except Exception as e:
        frappe.db.rollback(save_point="blood_issue_submit")
        frappe.log_error(frappe.get_traceback(), "Blood Issue auto-submit")
        frappe.msgprint(f"Blood Issue {link} waa la sameeyay (Draft). Fur oo Submit garee. ({e})",
                        indicator="orange")

    # Status-ka Allocation -> Issued
    if doc.meta.get_field("status") and "Issued" in (doc.meta.get_field("status").options or ""):
        doc.db_set("status", "Issued", update_modified=False)


# ================================================================
# Blood Issue (Issued) -> Blood Transfusion (Draft, automatic)
# Nurse-ku wuxuu buuxinayaa: start/end time, vital signs, Outcome -> Submit
# ================================================================

BG_SHORT = {"A POSITIVE": "A+", "A NEGATIVE": "A-", "B POSITIVE": "B+", "B NEGATIVE": "B-",
            "AB POSITIVE": "AB+", "AB NEGATIVE": "AB-", "O POSITIVE": "O+", "O NEGATIVE": "O-"}


def short_bg(value):
    v = str(value or "").strip().upper()
    return BG_SHORT.get(v, v) or None


def allocation_of_issue(bi):
    """Blood Allocation-ka Blood Issue-kan (remarks 'Auto: Blood Allocation BA-..' ama Blood Request)."""
    remarks = bi.get("remarks") or ""
    if "Blood Allocation " in remarks:
        name = remarks.split("Blood Allocation ", 1)[1].split()[0].strip(".,")
        if frappe.db.exists("Blood Allocation", name):
            return frappe.get_doc("Blood Allocation", name)
    br = request_of_issue(bi)
    name = br and frappe.db.get_value("Blood Allocation",
                                      {"blood_request": br, "patient": bi.get("patient_id"), "docstatus": ["<", 2]})
    return frappe.get_doc("Blood Allocation", name) if name else None


def request_of_issue(bi):
    ref = bi.get("request_reference")
    if not ref:
        return None
    if frappe.db.exists("Blood Request", ref):
        return ref
    table = next((f for f in frappe.get_meta("Blood Request").fields
                  if f.fieldtype == "Table" and f.fieldname == "items"), None)
    return table and frappe.db.get_value(table.options, ref, "parent")


def create_transfusion(bi):
    set_request_status(request_of_issue(bi), 2)  # Blood Request -> Issued
    if frappe.db.exists("Blood Transfusion", {"remarks": ["like", f"%{bi.name}%"], "docstatus": ["<", 2]}):
        return  # horay ayaa loo sameeyay

    ba = allocation_of_issue(bi)
    br_name = (ba and ba.blood_request) or request_of_issue(bi)
    br = frappe.get_doc("Blood Request", br_name) if br_name else frappe._dict()
    rows = bi.get("blood_issue_items") or []

    # Kooxda dhiigga: Blood Issue -> Patient -> safka unugga
    blood_group = short_bg(bi.get("blood_group")) or short_bg(
        frappe.db.get_value("Patient", bi.get("patient_id"), "blood_group"))
    if not blood_group and rows:
        blood_group = short_bg(rows[0].get("blood_group"))

    units = sum(flt(r.get("issue_quantity") or r.get("units") or r.get("quantity") or 1) for r in rows) or None

    bt = frappe.new_doc("Blood Transfusion")
    meta = bt.meta
    values = {
        "patient": bi.get("patient_id"),
        "patient_name": bi.get("patient_name"),
        "age": bi.get("age"),
        "blood_group": blood_group,
        "units": units,
        "ward_bed": bi.get("ward_bed") or (ba and ba.ward_bed),
        "date": bi.get("issue_date") or frappe.utils.today(),
        "blood_request": br_name,
        "transfusion_type": "Emergency" if (bi.get("issue_type") == "Emergency") else "Therapeutic",
        "clinical_indication": bi.get("clinical_indication") or br.get("clinical_indication"),
        "transfusion_status": "Pending",
        "requested_by": br.get("practitioner") or (ba and ba.requesting_doctor),
        "blood_allocation": ba and ba.name,
        "remarks": f"Auto: Blood Issue {bi.name}",
    }
    for field, value in values.items():
        set_safe(bt, meta, field, value)

    # Unugyada la bixiyay -> Transfusion Component
    table = next((f for f in meta.fields if f.fieldtype == "Table" and f.fieldname == "components"), None)
    if table:
        child_meta = frappe.get_meta(table.options)
        for r in rows:
            d = r.as_dict()
            inv = frappe.db.get_value("Blood Inventory", d.get("blood_inventory"),
                                      ["blood_unit_id", "blood_component", "volume_ml"], as_dict=True) \
                if d.get("blood_inventory") else None
            inv = inv or frappe._dict()
            data = {
                "unit_number": d.get("blood_unit") or inv.blood_unit_id or d.get("blood_inventory"),
                "blood_component": d.get("blood_component") or d.get("component") or inv.blood_component,
                "component": d.get("blood_component") or d.get("component"),
                "blood_group": short_bg(d.get("blood_group")) or blood_group,
                "blood_inventory": d.get("blood_inventory"),
                "blood_unit": d.get("blood_unit"),
                "units": d.get("issue_quantity") or 1,
                "quantity": d.get("issue_quantity") or 1,
                "volume": d.get("volume") or inv.volume_ml,
                "expiry_date": d.get("expiry_date"),
                "remarks": f"Auto: Blood Issue {bi.name}",
            }
            data = clean_row(child_meta, {k: v for k, v in data.items() if v not in (None, "")})
            if data:
                bt.append(table.fieldname, data)

    bt.flags.ignore_permissions = True
    bt.flags.ignore_mandatory = True
    bt.insert()
    link = frappe.utils.get_link_to_form("Blood Transfusion", bt.name)
    frappe.msgprint(f"Blood Transfusion {link} waa la sameeyay (Pending). Nurse-ku ha dhammaystiro.",
                    indicator="green")


# ================================================================
# Blood Request status: socodka la raacayo
# Cross Matching -> Allocated -> Issued -> Completed
# ================================================================

STAGES = [
    ["Crossmatching", "Cross Matching"],
    ["Ready to Issue", "Allocated", "Reserved"],
    ["Issued", "Blood Issued"],
    ["Completed", "Transfused", "Closed"],
]


def set_request_status(blood_request, stage):
    """Blood Request status u beddel marxaladda (stage 0..3); dib uma celiyo."""
    if not blood_request or not frappe.db.exists("Blood Request", blood_request):
        return
    df = frappe.get_meta("Blood Request").get_field("status")
    if not df:
        return
    options = (df.options or "").split("\n")
    current = frappe.db.get_value("Blood Request", blood_request, "status")
    if current in ("Cancelled", "Rejected"):
        return

    # Marxaladda hadda -> ha dib u celin
    current_stage = next((i for i, names in enumerate(STAGES) if current in names), -1)
    if stage <= current_stage:
        return

    new = next((s for s in STAGES[stage] if s in options), None)
    if new:
        frappe.db.set_value("Blood Request", blood_request, "status", new, update_modified=False)


def on_transfusion_submit(doc, method=None):
    """Blood Transfusion Submit -> Blood Request: Completed."""
    set_request_status(doc.get("blood_request"), 3)