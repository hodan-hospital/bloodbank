// Blood Bank on Sales Invoice (loaded through bloodbank/hooks.py -> doctype_js).
// Only invoices created from a Blood Request (blood_request_id) are affected.

const BB_SCREENING_ITEM = "BLOOD DONOR SCREENING";

frappe.ui.form.on("Sales Invoice", {
	onload_post_render(frm) {
		// Donor invoice: the only item is the donor screening. Other invoices keep their own query.
		const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
		const field = grid && grid.get_field("item_code");
		if (!field || field.__bb_wrapped) return;
		const original = field.get_query;
		field.get_query = function (doc, cdt, cdn) {
			if (frm.doc.blood_request_id) return { filters: { item_code: BB_SCREENING_ITEM } };
			return original ? original.apply(this, arguments) : undefined;
		};
		field.__bb_wrapped = true;
	},

	patient(frm) {
		if (!frm.doc.blood_request_id) return;

		// Blood request invoice: Patient = the DONOR, the recipient (Bill To) pays
		if (frm.doc.patient && frm.doc.patient === frm.doc.bill_to_patient) {
			frappe.msgprint(__("The donor cannot be the patient who receives the blood. Select the donor."));
			frm.set_value("patient", "");
			return;
		}
		if (frm.doc.bill_to_patient) {
			frappe.db.get_value("Patient", frm.doc.bill_to_patient, "customer").then((r) => {
				const customer = r.message && r.message.customer;
				// other scripts may switch the customer to the donor's -> put the payer back
				setTimeout(() => {
					if (customer && frm.doc.customer !== customer) frm.set_value("customer", customer);
				}, 1200);
			});
		}

		// Item details were never fetched when the invoice was opened from the Blood Request
		if (!frm.doc.customer) return;
		(frm.doc.items || []).forEach((row) => {
			if (row.item_code && !row.item_name) {
				frm.script_manager.trigger("item_code", row.doctype, row.name);
				setTimeout(() => frappe.model.set_value(row.doctype, row.name, "rate", 0), 800);
			}
		});
	},
});
