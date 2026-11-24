// Copyright (c) 2026, hodan and contributors
// For license information, please see license.txt

frappe.ui.form.on("Blood Issue", {
	// Patient -> name, age, gender (the blood group is entered on this document)
	patient_id(frm) {
		if (!frm.doc.patient_id) {
			frm.set_value({ patient_name: "", age: "", gender: "" });
			return;
		}
		frappe.db.get_value("Patient", frm.doc.patient_id, ["patient_name", "p_age", "sex"]).then((r) => {
			const p = r.message || {};
			frm.set_value({
				patient_name: p.patient_name || "",
				age: parseInt(p.p_age) || "",
				gender: p.sex || "",
			});
		});
	},

	validate(frm) {
		// Required information
		if (!frm.doc.patient_id) frappe.throw(__("Please select a Patient ID."));
		if (!frm.doc.issue_type) frappe.throw(__("Please select an Issue Type."));
		if (!frm.doc.issued_by) frappe.throw(__("Please select who issued the blood."));
		const rows = frm.doc.blood_issue_items || [];
		if (!rows.length) frappe.throw(__("Please add at least one row in Blood Issue Items."));

		// Total units issued (one row = one unit unless a quantity is given)
		const total = rows.reduce((t, row) => t + (flt(row.issue_quantity) || 1), 0);
		frm.doc.total_units_issued = String(total);
		frm.refresh_field("total_units_issued");
	},
});
