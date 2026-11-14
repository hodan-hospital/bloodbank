// ================= Blood Request — Client Script (hal file) =================

const BG = {
	"A Positive": "A+", "A Negative": "A-", "B Positive": "B+", "B Negative": "B-",
	"AB Positive": "AB+", "AB Negative": "AB-", "O Positive": "O+", "O Negative": "O-",
};
const CASHIER_ROLES = ["Cashier", "Main Cashier", "Cashiers"];
const LAB_ROLES = ["Lab", "Laboratory User", "LabTest Approver"];

frappe.ui.form.on("Blood Request", {
	refresh(frm) {
		if (frm.is_new()) return;

		// Cashier: Ku dar Donor + Sales Invoice
		if (frappe.user.has_role(CASHIER_ROLES)) {
			add_donor_button(frm);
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
				blood_group: "", allergies: "", inpatient_record: "",
				ward_bed: "", patient_encounter: "",
			});
			return;
		}

		// 1. Xogta bukaanka
		frappe.db.get_value("Patient", frm.doc.patient,
			["patient_name", "dob", "sex", "blood_group", "allergies", "inpatient_record", "mobile"]
		).then((r) => {
			const p = r.message || {};
			frm.set_value({
				patient_name: p.patient_name,
				date_of_birth: p.dob,
				age: p.dob ? moment().diff(p.dob, "years") : "",
				gender: p.sex,
				blood_group: p.blood_group,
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

// Sales Invoice: item-ka kaliya Blood Donor Screening
frappe.ui.form.on("Sales Invoice", {
	setup(frm) {
		frm.set_query("item_code", "items", function () {
			return { filters: { item_code: "BLOOD DONOR SCREENING" } };
		});
	},
});

// ---------------- Cashier: Ku dar Donor ----------------
function add_donor_button(frm) {
	frm.add_custom_button("Ku dar Donor", () => {
		const d = new frappe.ui.Dialog({
			title: "Ku dar Donor",
			fields: [
				{
					label: "Donor (Patient)", fieldname: "donor", fieldtype: "Link", options: "Patient", reqd: 1,
					description: "Raadi donor-ka. Haddii aanu jirin, liiska ka dooro '+ Create a new Patient'",
					onchange() {
						const id = d.get_value("donor");
						if (!id) return;
						frappe.db.get_value("Patient", id, ["patient_name", "blood_group", "mobile"]).then((r) => {
							const p = r.message || {};
							d.set_values({
								donor_name: p.patient_name || "",
								blood_group: BG[p.blood_group] || p.blood_group || "",
								contact_no: p.mobile || "",
							});
						});
					},
				},
				{ label: "Donor Name", fieldname: "donor_name", fieldtype: "Data", read_only: 1 },
				{ label: "Blood Group", fieldname: "blood_group", fieldtype: "Data", read_only: 1 },
				{ label: "Contact No", fieldname: "contact_no", fieldtype: "Data", read_only: 1 },
				{ label: "Remarks", fieldname: "remarks", fieldtype: "Data" },
			],
			primary_action_label: "Ku dar",
			primary_action(v) {
				if (v.donor === frm.doc.patient) {
					frappe.msgprint("Donor-ku ma noqon karo bukaanka laftiisa.");
					return;
				}
				if ((frm.doc.donors || []).some((r) => r.donor === v.donor)) {
					frappe.msgprint("Donor-kan horay ayuu ugu jiray request-kan.");
					return;
				}
				frm.add_child("donors", {
					donor: v.donor, donor_name: v.donor_name,
					blood_group: v.blood_group, contact_no: v.contact_no, remarks: v.remarks,
				});
				frm.refresh_field("donors");
				d.hide();
				frm.save().then(() => {
					if (!frm.is_dirty()) frappe.show_alert({ message: v.donor_name + " waa la daray", indicator: "green" });
				});
			},
		});
		d.show();
	}, "Donor");
}

// ---------------- Cashier: Create > Sales Invoice ----------------
function add_invoice_button(frm) {
	frm.add_custom_button(__("Sales Invoice"), async function () {
		if (!frm.doc.patient) { frappe.msgprint(__("Please select a Patient first.")); return; }
		if (!frm.doc.company) { frappe.msgprint(__("Please select a Company first.")); return; }

		const donors = frm.doc.donors || [];
		if (!donors.length) {
			frappe.msgprint("Marka hore ku dar donor: <b>Donor ▾ → Ku dar Donor</b>.");
			return;
		}

		// Customer-ka bukaanka (isagaa lacagta bixinaya)
		const rp = (await frappe.db.get_value("Patient", frm.doc.patient, ["customer"])).message || {};
		if (!rp.customer) {
			frappe.msgprint("Bukaankan <b>Customer</b> laguma xirin. Fur Patient-ka oo ku xir Customer.");
			return;
		}

		const make = (donor) => {
			frappe.model.with_doctype("Sales Invoice", function () {
				const si = frappe.model.get_new_doc("Sales Invoice");

				si.patient = donor.donor;                 // bidix = donor
				si.patient_name = donor.donor_name;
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
						if (cur_frm.doc.customer !== rp.customer) cur_frm.set_value("customer", rp.customer);
					}
				}, 1000);
			});
		};

		pick_donor(donors, make, "Samee Invoice");
	}, __("Create"));
}

// ---------------- Lab: Create > Sample Collection ----------------
function add_sample_collection_button(frm) {
	if (!["Payment Received", "Lab Testing"].includes(frm.doc.status)) return;

	const donors = frm.doc.donors || [];
	if (!donors.length) return;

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
				sc.blood_request = frm.doc.name;
				sc.company = frm.doc.company;
				sc.practitioner = frm.doc.practitioner || "";
				if (inv.length) sc.ref_invoice = inv[0].name;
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