// Copyright (c) 2026, hodan and contributors
// For license information, please see license.txt

const CM_GROUPS = {
	"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
	"AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-",
};

// Set a field only if it exists and the value is valid for it (Select: a real option)
function cm_set(frm, field, value) {
	const f = frm.fields_dict[field];
	if (!f || value === undefined || value === null || value === "") return;
	if (f.df.fieldtype === "Select" && !(f.df.options || "").split("\n").includes(value)) return;
	frm.set_value(field, value);
}

// Doctor of the Blood Request (or of its Patient Encounter)
async function cm_doctor(br) {
	let doctor = br.practitioner || "";
	if (!doctor && br.patient_encounter) {
		const r = await frappe.db.get_value("Patient Encounter", br.patient_encounter, "practitioner");
		doctor = (r.message && r.message.practitioner) || "";
	}
	return doctor;
}

frappe.ui.form.on("Cross_Matching", {
	// Blood Request ID -> fill the request information
	async blood_request_id(frm) {
		if (!frm.doc.blood_request_id) return;
		const br = await frappe.db.get_doc("Blood Request", frm.doc.blood_request_id);

		const doctor = await cm_doctor(br); // Link -> Healthcare Practitioner
		const units = (br.items || []).reduce((t, i) => t + (i.units_requested || 0), 0);

		cm_set(frm, "patient", br.patient); // name, age and gender follow from the patient
		cm_set(frm, "requesting_doctor", doctor);
		cm_set(frm, "blood_group", CM_GROUPS[br.blood_group] || br.blood_group);
		cm_set(frm, "inpatient_record", br.inpatient_record);
		cm_set(frm, "required_units", units);
		cm_set(frm, "request_datetime", br.request_date || br.creation);

		if (!doctor) {
			frappe.show_alert({
				message: __("This Blood Request has no doctor. Enter the Requesting Doctor by hand."),
				indicator: "orange",
			});
		}
	},

	// After Submit: the Draft Blood Issue was created (bloodbank/flow.py) -> open it
	after_submit(frm) {
		frappe.db.get_value("Blood Issue", { cross_matching: frm.doc.name, docstatus: ["<", 2] }, "name").then((r) => {
			const name = r.message && r.message.name;
			if (name) frappe.set_route("Form", "Blood Issue", name);
		});
	},
});
