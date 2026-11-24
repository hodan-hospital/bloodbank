// Copyright (c) 2026, hodan and contributors
// For license information, please see license.txt

// Validation (rows, required units, transfusion times) is done on the server:
// bloodbank/rules.py -> validate_allocation

frappe.ui.form.on("Blood Allocation", {
	refresh(frm) {
		if (frm.is_new() || !frm.doc.status) return;
		const colors = {
			Draft: "grey", Pending: "orange", Allocated: "blue", Reserved: "orange", Issued: "purple",
			Transfused: "green", Completed: "green", Cancelled: "red", Expired: "red", Returned: "grey",
		};
		frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "blue");
	},

	// After Submit: the Draft Cross Matching was created (bloodbank/flow.py) -> open it
	after_submit(frm) {
		frappe.db.get_value("Cross_Matching", { blood_allocation: frm.doc.name, docstatus: ["<", 2] }, "name").then((r) => {
			const name = r.message && r.message.name;
			if (name) frappe.set_route("Form", "Cross_Matching", name);
		});
	},
});
