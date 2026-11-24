from . import __version__ as app_version

app_name = "bloodbank"
app_title = "Bloodbank"
app_publisher = "hodan"
app_description = "Hodan Hospial blood bank app"
app_email = "his@hodanhospital.com"
app_license = "MIT"

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/bloodbank/css/bloodbank.css"
# app_include_js = "/assets/bloodbank/js/bloodbank.js"

# include js, css files in header of web template
# web_include_css = "/assets/bloodbank/css/bloodbank.css"
# web_include_js = "/assets/bloodbank/js/bloodbank.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "bloodbank/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# Blood bank behaviour on doctypes that belong to other apps
doctype_js = {
	"Lab Result": "public/js/lab_result.js",
	"Sales Invoice": "public/js/sales_invoice.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
#	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
#	"methods": "bloodbank.utils.jinja_methods",
#	"filters": "bloodbank.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "bloodbank.install.before_install"
# after_install = "bloodbank.install.after_install"
after_install = "bloodbank.setup.after_migrate"
after_migrate = "bloodbank.setup.after_migrate"

# Uninstallation
# ------------

# before_uninstall = "bloodbank.uninstall.before_uninstall"
# after_uninstall = "bloodbank.uninstall.after_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "bloodbank.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
#	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
#	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
#	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
#	"*": {
#		"on_update": "method",
#		"on_cancel": "method",
#		"on_trash": "method"
#	}
# }

doc_events = {
	"Blood Availability Check": {
		# "A Negative" (Patient) -> "A-" (Select-ka Availability Check)
		"validate": "bloodbank.rules.validate_availability_check",
		"on_update": "bloodbank.rules.on_availability_check_update",
	},
	"Cross_Matching": {
		"before_submit": "bloodbank.flow.before_cross_matching_submit",
		"on_submit": "bloodbank.flow.on_cross_matching_submit",
		"before_cancel": "bloodbank.flow.before_cross_matching_cancel",
		"on_cancel": "bloodbank.flow.on_cross_matching_cancel",
	},
	"Blood Allocation": {
		"validate": "bloodbank.rules.validate_allocation",
		"before_submit": "bloodbank.rules.before_allocation_submit",
		"on_submit": "bloodbank.flow.on_allocation_submit",
		"before_cancel": "bloodbank.rules.before_allocation_cancel",
		"on_cancel": "bloodbank.rules.on_allocation_cancel",
		"after_insert": "bloodbank.inventory.on_allocation_insert",
		"on_trash": "bloodbank.inventory.on_allocation_trash",
		"on_update": "bloodbank.api.on_allocation_update",
		"on_update_after_submit": "bloodbank.api.on_allocation_update",
	},
	"Blood Issue": {
		"before_submit": "bloodbank.rules.before_issue_submit",
		"on_submit": "bloodbank.inventory.on_issue_submit",
		"on_cancel": "bloodbank.inventory.on_issue_cancel",
		"on_update": "bloodbank.inventory.on_issue_update",
	},
	"Blood Transfusion": {
		"on_submit": "bloodbank.api.on_transfusion_submit",
	},
	# ---- doctypes of other apps (his / healthcare / erpnext): see bloodbank/lab.py
	"Sales Invoice": {
		"on_update": "bloodbank.lab.on_sales_invoice_update",
		"on_submit": "bloodbank.lab.on_sales_invoice_submit",
		"on_cancel": "bloodbank.lab.on_sales_invoice_remove",
		"on_trash": "bloodbank.lab.on_sales_invoice_remove",
	},
	"Sample Collection": {
		"before_insert": "bloodbank.lab.on_sample_before_insert",
		"on_submit": "bloodbank.lab.on_sample_submit",
	},
	"Lab Result": {
		"before_insert": "bloodbank.lab.on_lab_result_before_insert",
		"on_submit": "bloodbank.lab.on_lab_result_submit",
	},
}

# Scheduled Tasks
# ---------------

# scheduler_events = {
#	"all": [
#		"bloodbank.tasks.all"
#	],
#	"daily": [
#		"bloodbank.tasks.daily"
#	],
#	"hourly": [
#		"bloodbank.tasks.hourly"
#	],
#	"weekly": [
#		"bloodbank.tasks.weekly"
#	],
#	"monthly": [
#		"bloodbank.tasks.monthly"
#	],
# }

# Testing
# -------

# before_tests = "bloodbank.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
#	"frappe.desk.doctype.event.event.get_events": "bloodbank.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
#	"Task": "bloodbank.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["bloodbank.utils.before_request"]
# after_request = ["bloodbank.utils.after_request"]

# Job Events
# ----------
# before_job = ["bloodbank.utils.before_job"]
# after_job = ["bloodbank.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
#	{
#		"doctype": "{doctype_1}",
#		"filter_by": "{filter_by}",
#		"redact_fields": ["{field_1}", "{field_2}"],
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_2}",
#		"filter_by": "{filter_by}",
#		"partial": 1,
#	},
#	{
#		"doctype": "{doctype_3}",
#		"strict": False,
#	},
#	{
#		"doctype": "{doctype_4}"
#	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
#	"bloodbank.auth.validate"
# ]