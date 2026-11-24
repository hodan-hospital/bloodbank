// Blood Bank on Lab Result (loaded through bloodbank/hooks.py -> doctype_js).
// After a blood-bank Lab Result is submitted, open the Draft Blood Allocation that
// bloodbank.lab.on_lab_result_submit created. Ordinary lab results are left alone.

frappe.ui.form.on("Lab Result", {
	after_submit(frm) {
		if (!frm.doc.blood_request_id && !frm.doc.for_patient) return;

		const filters = { docstatus: 0, status: ["in", ["Draft", "Pending", "Allocated"]] };
		if (frm.doc.blood_request_id) filters.blood_request = frm.doc.blood_request_id;
		else filters.patient = frm.doc.for_patient;

		frappe.db.get_list("Blood Allocation", {
			filters: filters, fields: ["name"], order_by: "creation desc", limit: 1,
		}).then((rows) => {
			if (rows && rows.length) frappe.set_route("Form", "Blood Allocation", rows[0].name);
		});
	},
});
