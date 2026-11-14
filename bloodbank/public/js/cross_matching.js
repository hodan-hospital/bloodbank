// Field-ka buuxi kaliya haddii uu jiro (Select: kaliya option sax ah)
function set_if_valid(frm, field, value) {
    const f = frm.fields_dict[field];
    if (!f || value === undefined || value === null || value === "") return;
    if (f.df.fieldtype === "Select" && !(f.df.options || "").split("\n").includes(value)) return;
    frm.set_value(field, value);
}

// Qiimaha ugu horreeya ee aan madhnayn
function first(obj, fields) {
    for (const f of fields) if (obj[f]) return obj[f];
    return "";
}

// Dhakhtarka Blood Request-ka (ama Patient Encounter-ka ku xiran)
async function get_doctor(br) {
    let doctor = first(br, ["practitioner", "ref_practitioner", "requesting_doctor",
                            "requesting_practitioner", "doctor", "healthcare_practitioner"]);
    if (!doctor && br.patient_encounter) {
        const r = await frappe.db.get_value("Patient Encounter", br.patient_encounter, "practitioner");
        doctor = (r.message && r.message.practitioner) || "";
    }
    return doctor;
}

frappe.ui.form.on("Cross_Matching", {
    // Blood Request ID la geliyay -> xogta si toos ah u buuxi
    async blood_request_id(frm) {
        if (!frm.doc.blood_request_id) return;
        const br = await frappe.db.get_doc("Blood Request", frm.doc.blood_request_id);

        // Dhakhtarka: Link field -> ID; Data field -> magaca
        let doctor = await get_doctor(br);
        const df = frm.fields_dict.requesting_doctor && frm.fields_dict.requesting_doctor.df;
        if (doctor && df && df.fieldtype !== "Link") {
            const r = await frappe.db.get_value("Healthcare Practitioner", doctor, "practitioner_name");
            doctor = (r.message && r.message.practitioner_name) || doctor;
        }

        const units = (br.items || []).reduce((t, i) => t + (i.units_requested || 0), 0);

        set_if_valid(frm, "requesting_doctor", doctor);
        set_if_valid(frm, "patient", br.patient);
        set_if_valid(frm, "patient_name", br.patient_name);
        set_if_valid(frm, "age", br.age);
        set_if_valid(frm, "gender", br.gender);
        set_if_valid(frm, "blood_group", br.blood_group);
        set_if_valid(frm, "inpatient_record", br.inpatient_record);
        set_if_valid(frm, "ward_bed", br.ward_bed);
        set_if_valid(frm, "required_units", units);
        set_if_valid(frm, "request_datetime", first(br, ["request_date", "request_datetime", "creation"]));

        if (!doctor) {
            frappe.show_alert({ message: "Blood Request-kan dhakhtar laguma qorin. Gacanta ku geli.", indicator: "orange" });
        }
    },

    // Save kadib: haddii unug Matched ah jiro -> u gudub Blood Allocation
    async after_save(frm) {
        const matched = (frm.doc.cross_matching_detailes || []).filter((r) => r.result === "Matched");
        if (!matched.length || !frm.doc.blood_request_id) return;
        const r = await frappe.db.get_value("Blood Allocation",
            { blood_request: frm.doc.blood_request_id, docstatus: ["<", 2] }, "name");
        const name = r.message && r.message.name;
        if (name) frappe.set_route("Form", "Blood Allocation", name);
    },
});