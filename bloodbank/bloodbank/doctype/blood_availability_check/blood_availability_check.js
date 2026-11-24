// Copyright (c) 2026, hodan and contributors
// For license information, please see license.txt

// Server side (bloodbank/rules.py): "Checked By / Checked On" are stamped when the status
// leaves Pending, and the Blood Request status follows the result of its checks.

const BAC_GROUPS = {
	"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
	"AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-",
};

frappe.ui.form.on("Blood Availability Check", {
	refresh(frm) {
		if (frm.is_new()) {
			if (!frm.doc.checked_by) frm.set_value("checked_by", frappe.session.user);
			if (!frm.doc.checked_on) frm.set_value("checked_on", frappe.datetime.now_datetime());
		} else if (frm.doc.blood_request) {
			frm.add_custom_button(__("Open Blood Request"), () => {
				frappe.set_route("Form", "Blood Request", frm.doc.blood_request);
			}, __("Actions"));
		}
	},

	// Blood Request selected -> load patient and request information
	blood_request(frm) {
		if (!frm.doc.blood_request) return;
		frappe.db.get_doc("Blood Request", frm.doc.blood_request).then((request) => {
			frm.set_value({
				patient: request.patient || "",
				patient_namee: request.patient_name || "",
				blood_group: BAC_GROUPS[request.blood_group] || request.blood_group || "",
				request_date: request.request_date || "",
				checked_by: frappe.session.user,
				checked_on: frappe.datetime.now_datetime(),
				availability_status: "Pending",
			});
			frappe.show_alert({ message: __("Patient and request information loaded"), indicator: "green" });
		}).catch(() => {
			frappe.msgprint(__("Could not load the selected Blood Request. Please check the linked record."));
		});
	},

	// Patient changed by hand -> refresh the patient details
	patient(frm) {
		if (!frm.doc.patient) return;
		frappe.db.get_value("Patient", frm.doc.patient, ["patient_name", "sex", "dob", "mobile"]).then((r) => {
			const p = r.message;
			if (!p) return;
			frm.set_value({
				patient_namee: p.patient_name || "", sex: p.sex || "", dob: p.dob || "", mobile: p.mobile || "",
			});
		});
	},

	blood_group: bac_stock_from_table,
	blood_component: bac_stock_from_table,
	units_requested: bac_stock_from_table,
	stock_information_remove: bac_stock_from_table,
});

frappe.ui.form.on("Stock Information", {
	blood_group: bac_stock_from_table,
	component: bac_stock_from_table,
	available_units: bac_stock_from_table,
	expiry_date: bac_stock_from_table,
});

// Stock typed by hand in the Stock Information table -> Units Available + status.
// With an empty table nothing is touched: Units Available then comes from Blood Inventory.
function bac_stock_from_table(frm) {
	const rows = frm.doc.stock_information || [];
	if (!rows.length) return;

	const today = frappe.datetime.get_today();
	const total = rows.reduce((t, row) => {
		const counts = row.blood_group === frm.doc.blood_group
			&& row.component === frm.doc.blood_component
			&& (!row.expiry_date || row.expiry_date >= today)
			&& Number(row.available_units) > 0;
		return counts ? t + Number(row.available_units) : t;
	}, 0);
	frm.set_value("units_available", total);

	const requested = Number(frm.doc.units_requested || 0);
	if (!frm.doc.blood_group || !frm.doc.blood_component || requested <= 0) {
		frm.set_value("availability_status", "Pending");
	} else {
		frm.set_value("availability_status", total >= requested ? "Available" : "Not Available");
	}
}
