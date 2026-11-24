// ================= Blood Request — blood_request.js =================

const BG = {
	"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
	"AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-",
};
const CASHIER_ROLES = ["Cashier", "Main Cashier", "Cashiers"];
const LAB_ROLES = ["Lab", "Laboratory User", "LabTest Approver"];

frappe.ui.form.on("Blood Request", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Check Availability"), () => frm.print_doc(), __("Actions"));

		// Donors are added by the cashier on the Sales Invoice (its Patient = the donor),
		// so the table here is filled automatically and cannot be added to by hand.
		const donors = frm.fields_dict.donors;
		if (donors && donors.grid) {
			donors.grid.cannot_add_rows = true;
			donors.grid.wrapper.find(".grid-add-row, .grid-add-multiple-rows").hide();
		}

		// Cashier: Sales Invoice (the donor is chosen there)
		if (frappe.user.has_role(CASHIER_ROLES)) {
			add_invoice_button(frm);
		}

		// Lab: Sample Collection
		if (frappe.user.has_role(LAB_ROLES)) {
			add_sample_collection_button(frm);
		}
	},

	patient(frm) {
		// Haddii patient la tirtiro, xogta madhi
		if (!frm.doc.patient) {
			frm.set_value({
				patient_name: "", date_of_birth: "", age: "", gender: "",
				allergies: "", inpatient_record: "",
				ward_bed: "", patient_encounter: "",
			});
			return;
		}

		// 1. Xogta bukaanka
		frappe.db.get_value("Patient", frm.doc.patient,
			["patient_name", "dob", "sex", "allergies", "inpatient_record", "mobile"]
		).then((r) => {
			const p = r.message || {};
			frm.set_value({
				patient_name: p.patient_name,
				date_of_birth: p.dob,
				age: p.dob ? moment().diff(p.dob, "years") : "",
				gender: p.sex,
				allergies: p.allergies || "No known allergies",
				inpatient_record: p.inpatient_record || "",
			});
			if (p.mobile && !frm.doc.contact_no) frm.set_value("contact_no", p.mobile);

			// 2. Ward / Bed (sariirta hadda la jiifo)
			if (p.inpatient_record) {
				frappe.db.get_doc("Inpatient Record", p.inpatient_record).then((ip) => {
					const bed = (ip.inpatient_occupancies || []).filter((o) => !o.left).pop();
					frm.set_value("ward_bed", bed ? bed.service_unit : "");
				});
			} else {
				frm.set_value("ward_bed", "");
			}
		});

		// 3. Encounter-kii ugu dambeeyay
		frappe.db.get_list("Patient Encounter", {
			filters: { patient: frm.doc.patient, docstatus: ["<", 2] },
			fields: ["name"],
			order_by: "encounter_date desc, creation desc",
			limit: 1,
		}).then((rows) => {
			frm.set_value("patient_encounter", rows.length ? rows[0].name : "");
		});
	},
});

// Sales Invoice (item-ka Blood Donor Screening): bloodbank/public/js/sales_invoice.js

// ---------------- Cashier: Create > Sales Invoice ----------------
// The cashier picks the donor as the Patient of the invoice; saving the invoice adds
// him to Donors here (bloodbank/lab.py -> sync_donor). The recipient pays.
function add_invoice_button(frm) {
	frm.add_custom_button(__("Sales Invoice"), async function () {
		if (!frm.doc.patient) { frappe.msgprint(__("Please select a Patient first.")); return; }
		if (!frm.doc.company) { frappe.msgprint(__("Please select a Company first.")); return; }

		// Customer-ka bukaanka (isagaa lacagta bixinaya)
		const rp = (await frappe.db.get_value("Patient", frm.doc.patient, ["customer"])).message || {};
		if (!rp.customer) {
			frappe.msgprint("Bukaankan <b>Customer</b> laguma xirin. Fur Patient-ka oo ku xir Customer.");
			return;
		}

		frappe.model.with_doctype("Sales Invoice", function () {
			const si = frappe.model.get_new_doc("Sales Invoice");

			si.customer = rp.customer;                // lacagta = bukaanka
			si.bill_to_patient = frm.doc.patient;     // midig = bukaanka
			si.is_inpatient = 1;
			si.blood_request_id = frm.doc.name;
			si.ref_practitioner = frm.doc.practitioner || "";
			si.medical_department = frm.doc.department || "";
			si.company = frm.doc.company;
			si.so_type = "Cashiers";
			si.cost_center = "Main - HH";

			frappe.model.add_child(si, "items");
			frappe.set_route("Form", "Sales Invoice", si.name);

			setTimeout(() => {
				if (cur_frm && cur_frm.doctype === "Sales Invoice") {
					const row = (cur_frm.doc.items || [])[0];
					if (row) frappe.model.set_value(row.doctype, row.name, "item_code", "Blood Donor Screening");
					frappe.show_alert({ message: __("Select the donor in the Patient field"), indicator: "blue" }, 8);
				}
			}, 1000);
		});
	}, __("Create"));
}

// ---------------- Lab: Create > Sample Collection ----------------
function add_sample_collection_button(frm) {
	if (!["Payment Received", "Lab Testing"].includes(frm.doc.status)) return;

	const donors = frm.doc.donors || [];
	if (!donors.length) return; // no donor invoice yet

	frm.add_custom_button("Sample Collection", () => {
		const make = async (donor) => {
			// Invoice-ka donor-kan (si loogu xiro)
			const inv = await frappe.db.get_list("Sales Invoice", {
				filters: { blood_request_id: frm.doc.name, patient: donor.donor, docstatus: 1 },
				fields: ["name"],
				limit: 1,
			});

			frappe.model.with_doctype("Sample Collection", () => {
				const sc = frappe.model.get_new_doc("Sample Collection");
				sc.blood_request_id = frm.doc.name;
				sc.for_patient = frm.doc.patient; // recipient (bukaanka dhiigga loo doonayo)
				sc.company = frm.doc.company;
				sc.practitioner = frm.doc.practitioner || "";
				if (inv.length) sc.reff_invoice = inv[0].name;
				frappe.set_route("Form", "Sample Collection", sc.name);

				// Patient = donor (si age, gender iwm. si toos ah u soo baxaan)
				setTimeout(() => {
					if (cur_frm && cur_frm.doctype === "Sample Collection") cur_frm.set_value("patient", donor.donor);
				}, 1000);
			});
		};

		pick_donor(donors, make, "Samee Sample");
	}, "Create");
}

// ---------------- Helper: hal donor → toos; dhowr → dooro ----------------
function pick_donor(donors, callback, action_label) {
	if (donors.length === 1) return callback(donors[0]);
	frappe.prompt(
		{
			label: "Donor", fieldname: "d", fieldtype: "Select", reqd: 1,
			options: donors.map((x) => x.donor + " — " + x.donor_name).join("\n"),
		},
		(v) => callback(donors.find((x) => v.d.startsWith(x.donor + " "))),
		"Dooro Donor-ka",
		action_label
	);
}


// ---------------- Stock: Blood Inventory-ga ka akhri inta yaalla ----------------
const BR_ITEM = "Blood Request Item"; // <- magaca child doctype-ka items-ka (hubi)

function bb_fetch_stock(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const bg = row.blood_group || frm.doc.blood_group;
	if (!bg || !row.blood_component) {
		frappe.model.set_value(cdt, cdn, "available_units", 0);
		return;
	}
	frappe.call({
		method: "bloodbank.bloodbank.doctype.blood_request.blood_request.get_available_units",
		args: { blood_group: bg, component: row.blood_component },
	}).then((r) => {
		const n = r.message || 0;
		frappe.model.set_value(cdt, cdn, "available_units", n);
		if (n <= 0) {
			frappe.show_alert({ message: `${bg} ${row.blood_component}: stock ma jiro (0)`, indicator: "red" });
		} else if (row.units_requested && n < row.units_requested) {
			frappe.show_alert({ message: `${n} unit keliya ayaa yaalla, ${row.units_requested} ayaa la dalbaday`, indicator: "orange" });
		} else {
			frappe.show_alert({ message: `Stock: ${n} units ayaa yaalla`, indicator: "green" });
		}
	});
}

frappe.ui.form.on(BR_ITEM, {
	blood_component: bb_fetch_stock,
	blood_group: bb_fetch_stock,
	units_requested: bb_fetch_stock,
});

frappe.ui.form.on("Blood Request", {
	// Kooxda bukaanka marka la beddelo -> saf kasta dib u xisaabi
	blood_group(frm) {
		(frm.doc.items || []).forEach((r) => bb_fetch_stock(frm, r.doctype, r.name));
	},
});