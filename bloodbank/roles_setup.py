"""Blood Bank: role-based access (roles, permissions, pages, workspace, workflow, launcher tile).

Wad (marar badan waa la wadi karaa, waxba ma labanlaabmaan):
    bench --site erp.hodanhospital execute bloodbank.roles_setup.setup
    bench --site erp.hodanhospital execute bloodbank.roles_setup.add_home_tile_users

Permissions-ka waxaa lagu qoraa Custom DocPerm (JSON-ka DocType-yada lama taabto).
"""

import frappe
from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
from frappe.permissions import setup_custom_perms

from bloodbank.dashboard import (DASHBOARD_ROLES, HOME_TILE, MANAGER_ROLES, ROLE_GROUPS, WORKBENCH_ROLES,
                                 WORKSPACE)

NEW_ROLES = ["Blood Bank User", "Blood Bank Manager"]

NURSE = ROLE_GROUPS["nurse"]
CASHIER = ROLE_GROUPS["cashier"]
LAB = ROLE_GROUPS["lab"]
BANK = ROLE_GROUPS["bank"]
MANAGER = MANAGER_ROLES

PTYPES = ["read", "write", "create", "submit", "cancel", "amend", "delete"]
LETTER = {"R": "read", "W": "write", "C": "create", "S": "submit", "X": "cancel", "A": "amend", "D": "delete"}
ALL = "RWCSXAD"  # submit / cancel / amend waa la iska tuurayaa haddii DocType-ku aanu submittable ahayn

# DocType -> permlevel -> [(roles, xarfaha)]
MATRIX = {
    "Blood Request": {
        0: [(NURSE, "RWC"), (CASHIER, "RW"), (LAB, "R"), (BANK, "RW"), (MANAGER, ALL)],
        # level 1: status, availability_check, donor_required, approved_by/on
        1: [(NURSE, "R"), (CASHIER, "R"), (LAB, "R"), (BANK, "R"), (MANAGER, "RW")],
        # level 2: donors, sales_invoice, billing_status (cashier)
        2: [(NURSE, "R"), (CASHIER, "RW"), (LAB, "R"), (BANK, "R"), (MANAGER, "RW")],
    },
    "Blood Availability Check": {
        0: [(NURSE, "R"), (CASHIER, "R"), (LAB, "RW"), (BANK, "RWC"), (MANAGER, ALL)],
    },
    "Cross_Matching": {
        0: [(NURSE, "R"), (LAB, "RWCS"), (BANK, "RWCS"), (MANAGER, ALL)],
    },
    "Blood Allocation": {
        0: [(NURSE, "R"), (LAB, "RWCS"), (BANK, "RWCS"), (MANAGER, ALL)],
    },
    "Blood Issue": {
        0: [(NURSE, "R"), (LAB, "RWCS"), (BANK, "RWCS"), (MANAGER, ALL)],
    },
    "Blood Inventory": {
        0: [(LAB, "R"), (BANK, "RWCS"), (MANAGER, ALL)],
    },
    "Blood Transfusion": {
        0: [(NURSE, "RWCS"), (LAB, "R"), (BANK, "R"), (MANAGER, ALL)],
    },
    "Blood Component": {
        0: [(NURSE, "R"), (CASHIER, "R"), (LAB, "R"), (BANK, "R"), (MANAGER, ALL)],
    },
    # Lab / Blood Bank waxay ka doortaan foomamka (Link)
    "Blood Unit": {
        0: [(LAB, "R"), (BANK, "R"), (MANAGER, ALL)],
    },
}

REPORT = "Blood Stock Balance"
REPORT_ROLES = LAB + BANK + MANAGER

PAGE_ROLES = {
    "blood-dashboard": DASHBOARD_ROLES,
    "blood-workbench": WORKBENCH_ROLES,
}

# Blood Issue Workflow
WORKFLOW = "Blood Issue Workflow"
OPERATORS = LAB + BANK + MANAGER
# (state, action, next_state) -> roles
TRANSITIONS = [
    (("Draft", "Send for Approval", "Pending"), OPERATORS),
    (("Pending", "Issue Blood", "Issued"), OPERATORS),
    (("Pending", "Reject", "Draft"), OPERATORS),
    (("Draft", "Cancel", "Cancelled"), MANAGER),
    (("Pending", "Cancel", "Cancelled"), MANAGER),
]
# "All" = qof kasta oo DocPerm write leh ayaa wax ka beddeli kara (DocPerm ayaa go'aaminaya)
STATE_EDIT = {"Draft": "All", "Pending": "All", "Issued": "Blood Bank Manager", "Cancelled": "Blood Bank Manager"}

# Tile-ka launcher-ka: kooxahan oo kaliya (nurse/doctor MA aha -> Inpatient navbar)
TILE_ROLES = CASHIER + LAB + BANK + MANAGER

log = []


def note(text):
    log.append(text)


# ---------------------------------------------------------------- roles

def setup_roles():
    for role in NEW_ROLES:
        if not frappe.db.exists("Role", role):
            frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
            note(f"Role created: {role}")
        elif not frappe.db.get_value("Role", role, "desk_access"):
            frappe.db.set_value("Role", role, "desk_access", 1)
            note(f"Role desk access = 1: {role}")
    missing = [r for r in WORKBENCH_ROLES if not frappe.db.exists("Role", r)]
    if missing:
        frappe.throw("Roles-kan ma jiraan: " + ", ".join(missing))


# ---------------------------------------------------------------- permissions

def wanted_flags(letters, submittable):
    flags = {p: 0 for p in PTYPES}
    for ch in letters:
        flags[LETTER[ch]] = 1
    if not submittable:
        flags.update({"submit": 0, "cancel": 0, "amend": 0})
    # read-ka la socda
    flags.update({"report": 1, "print": 1, "email": 1, "share": 1})
    return flags


def setup_permissions():
    for doctype, levels in MATRIX.items():
        if not frappe.db.exists("DocType", doctype):
            note(f"SKIPPED (DocType ma jiro): {doctype}")
            continue
        if setup_custom_perms(doctype):
            note(f"{doctype}: standard DocPerm copied to Custom DocPerm")
        submittable = frappe.db.get_value("DocType", doctype, "is_submittable")
        changed = False

        for permlevel, rules in levels.items():
            for roles, letters in rules:
                flags = wanted_flags(letters, submittable)
                if permlevel:
                    flags = {k: v for k, v in flags.items() if k in ("read", "write")}
                for role in roles:
                    key = {"parent": doctype, "role": role, "permlevel": permlevel, "if_owner": 0}
                    name = frappe.db.get_value("Custom DocPerm", key)
                    if not name:
                        doc = frappe.get_doc(dict(doctype="Custom DocPerm", parenttype="DocType",
                                                  parentfield="permissions", export=0, **key))
                        doc.update(flags)
                        doc.insert(ignore_permissions=True)
                        note(f"{doctype} L{permlevel}: + {role} [{letters}]")
                        changed = True
                        continue
                    current = frappe.db.get_value("Custom DocPerm", name, list(flags), as_dict=True)
                    diff = {k: v for k, v in flags.items() if (current.get(k) or 0) != v}
                    if diff:
                        frappe.db.set_value("Custom DocPerm", name, dict(diff))
                        note(f"{doctype} L{permlevel}: ~ {role} [{letters}] ({', '.join(sorted(diff))})")
                        changed = True

        # Delete = managers oo kaliya
        managers = set(MANAGER)
        for row in frappe.get_all("Custom DocPerm", filters={"parent": doctype, "delete": 1},
                                  fields=["name", "role"]):
            if row.role not in managers:
                frappe.db.set_value("Custom DocPerm", row.name, "delete", 0)
                note(f"{doctype}: delete removed from {row.role}")
                changed = True

        if changed:
            validate_permissions_for_doctype(doctype)
        frappe.clear_cache(doctype=doctype)


# ---------------------------------------------------------------- Has Role (Page / Report / Workspace)

def set_has_roles(parenttype, parent, roles, remove_others=True):
    if not frappe.db.exists(parenttype, parent):
        note(f"SKIPPED ({parenttype} ma jiro): {parent}")
        return
    filters = {"parenttype": parenttype, "parent": parent, "parentfield": "roles"}
    rows = frappe.get_all("Has Role", filters=filters, fields=["name", "role"], order_by="idx asc")
    have = {}
    for r in rows:
        if r.role in have or (remove_others and r.role not in roles):
            frappe.db.delete("Has Role", {"name": r.name})  # nuqul / role aan liiska ku jirin
            note(f"{parenttype} {parent}: - {r.role}")
        else:
            have[r.role] = r.name
    idx = len(have)
    for role in roles:
        if role in have:
            continue
        idx += 1
        frappe.get_doc(dict(doctype="Has Role", role=role, idx=idx, **filters)).insert(ignore_permissions=True)
        note(f"{parenttype} {parent}: + {role}")
    frappe.clear_cache(doctype=parenttype)


# ---------------------------------------------------------------- Blood Issue Workflow

def setup_workflow():
    if not frappe.db.exists("Workflow", WORKFLOW):
        note(f"SKIPPED (Workflow ma jiro): {WORKFLOW}")
        return
    wf = frappe.get_doc("Workflow", WORKFLOW)
    states = {s.state for s in wf.states}
    if wf.send_email_alert:
        # the alert attaches a PDF of the Blood Issue, which fails on every step -> off
        frappe.db.set_value("Workflow", WORKFLOW, "send_email_alert", 0)
        wf.send_email_alert = 0
        note(f"Workflow {WORKFLOW}: email alert turned off")

    wanted = []
    for (state, action, next_state), roles in TRANSITIONS:
        if state not in states or next_state not in states:
            note(f"Workflow: SKIPPED {state} -> {next_state} (state ma jiro)")
            continue
        for role in roles:
            wanted.append((state, action, next_state, role))
    current = [(t.state, t.action, t.next_state, t.allowed) for t in wf.transitions]

    changed = False
    if set(current) != set(wanted) or len(current) != len(wanted):
        # xafid condition / allow_self_approval-kii hore ee (state, action, next_state)
        old = {(t.state, t.action, t.next_state): t for t in wf.transitions}
        wf.set("transitions", [])
        for state, action, next_state, role in wanted:
            prev = old.get((state, action, next_state))
            wf.append("transitions", {
                "state": state, "action": action, "next_state": next_state, "allowed": role,
                "allow_self_approval": prev.allow_self_approval if prev else 1,
                "condition": prev.condition if prev else None,
            })
        note(f"Workflow {WORKFLOW}: transitions {len(current)} -> {len(wanted)} "
             f"(Issue / Reject / Send: Lab + Blood Bank User + managers; Cancel: managers)")
        changed = True

    for s in wf.states:
        role = STATE_EDIT.get(s.state)
        if role and s.allow_edit != role:
            note(f"Workflow {WORKFLOW}: state {s.state} allow_edit {s.allow_edit} -> {role}")
            s.allow_edit = role
            changed = True

    if changed:
        wf.flags.ignore_permissions = True
        wf.save()
        frappe.clear_cache(doctype=wf.document_type)


# ---------------------------------------------------------------- launcher tile

def add_home_tile_users():
    """Tile-ka "Blood Bank Workflow" ku dar User Home-ka qof kasta oo leh role cashier / lab /
    Blood Bank User / manager. Waxba kama saaro User Home."""
    standalone = not log
    if not frappe.db.exists("Home Page", HOME_TILE):
        note(f"SKIPPED (Home Page tile ma jiro): {HOME_TILE}")
        return
    child = frappe.get_meta("User Home").get_field("allowed_modules").options
    users = frappe.db.sql_list("""
        SELECT DISTINCT hr.parent FROM `tabHas Role` hr
        JOIN `tabUser` u ON u.name = hr.parent
        WHERE hr.parenttype = 'User' AND u.enabled = 1 AND u.name NOT IN ('Administrator', 'Guest')
          AND hr.role IN %(roles)s ORDER BY hr.parent""", {"roles": tuple(TILE_ROLES)})
    added, no_home = [], []
    for user in users:
        if not frappe.db.exists("User Home", user):
            no_home.append(user)
            continue
        if frappe.db.exists(child, {"parent": user, "parenttype": "User Home", "module": HOME_TILE}):
            continue
        idx = (frappe.db.sql("select max(idx) from `tab{0}` where parent=%s and parenttype='User Home'"
                             .format(child), user)[0][0] or 0) + 1
        frappe.get_doc({"doctype": child, "parent": user, "parenttype": "User Home",
                        "parentfield": "allowed_modules", "module": HOME_TILE, "idx": idx}
                       ).insert(ignore_permissions=True)
        added.append(user)
    note(f"Launcher tile '{HOME_TILE}': {len(users)} users with a role, +{len(added)} added, "
         f"{len(no_home)} skipped (no User Home record)")
    if no_home:
        note("   no User Home: " + ", ".join(no_home))
    if standalone:
        frappe.db.commit()
        finish()


# ---------------------------------------------------------------- main

def finish():
    print("\n".join(log) if log else "Nothing to change - everything is already set.")
    del log[:]


def setup():
    del log[:]
    note("== Blood Bank roles setup ==")
    setup_roles()
    setup_permissions()
    for page, roles in PAGE_ROLES.items():
        set_has_roles("Page", page, roles)
    set_has_roles("Workspace", WORKSPACE, WORKBENCH_ROLES)
    set_has_roles("Report", REPORT, REPORT_ROLES)
    setup_workflow()
    add_home_tile_users()
    frappe.db.commit()
    frappe.clear_cache()
    if len(log) == 1:
        del log[:]
    finish()
