app_name = "custom_app"
app_title = "Custom App"
app_publisher = "."
app_description = "Custom logic and overrides"
app_email = "a@b.c"
app_license = "mit"


override_doctype_class = {
    "Attendance": "custom_app.overrides.attendance.CustomAttendance",
    "Leave Application": "custom_app.overrides.leave_application.CustomLeaveApplication",
    "Expense Claim": "custom_app.overrides.expense_claim.CustomExpenseClaim",
    "Shift Request": "custom_app.overrides.shift_request.CustomShiftRequest",
    "Salary Slip": "custom_app.overrides.salary_slip.CustomSalarySlip",
    "Material Request": "custom_app.overrides.material_request.CustomMaterialRequest",
    # Files of EOMS Docs are downloaded only by System Managers (overrides/file.py).
    "File": "custom_app.overrides.file.CustomFile",
}

override_whitelisted_methods = {
    "erpnext.stock.doctype.material_request.material_request.make_supplier_quotation":
        "custom_app.overrides.material_request.make_supplier_quotation",
    "erpnext.stock.doctype.material_request.material_request.make_request_for_quotation":
        "custom_app.overrides.material_request.make_request_for_quotation",
    "erpnext.stock.doctype.material_request.material_request.make_purchase_order":
        "custom_app.overrides.material_request.make_purchase_order",
	"erpnext.buying.doctype.request_for_quotation.request_for_quotation.make_supplier_quotation_from_rfq":
	    "custom_app.overrides.rfq.make_supplier_quotation_from_rfq",
    "frappe.core.api.file.zip_files": "custom_app.overrides.file.zip_files",
}

doc_events = {
    "Communication": {
        "before_insert": "custom_app.api.email.set_company_email_account"
    },
    "Employee Checkin": {
        "before_insert": "custom_app.api.employee_checkin.before_insert_checkin"
    },
    "User": {
        "on_update": "custom_app.api.user_permission.manage_user_permissions"
    },
    "Material Request": {
        "before_save": [
            "custom_app.api.material_request.validate_request_verifier",
            "custom_app.api.material_request.update_item_cost_center",
            "custom_app.api.letter_head.set_letter_head"
        ],
        "validate": [
            "custom_app.overrides.material_request.sync_expense_account",
            "custom_app.api.budget_control.validate_material_request",
        ],
        "after_insert": (
            "custom_app.api.material_request.notify_approver_on_create"
        ),
        "on_update": (
            "custom_app.api.material_request"
            ".notify_employee_on_status_change"
        ),
    },
    "Supplier Quotation": {
        "before_insert": "custom_app.api.supplier_quotation.set_default_order_status",
        "before_save": "custom_app.api.supplier_quotation.update_item_cost_center",
        "validate": "custom_app.api.material_request.validate_quotation_against_material_request",
    },
    "Purchase Order": {
        "before_save": [
            "custom_app.api.purchase_order.validate_po_items",
            "custom_app.api.letter_head.set_letter_head"
        ],
        "validate": "custom_app.api.purchase_order.validate_qty_against_request",
        "on_submit": "custom_app.api.supplier_quotation.update_ordered_qty_on_po_submit",
        "on_cancel": "custom_app.api.supplier_quotation.update_ordered_qty_on_po_cancel"
    },
    "Purchase Receipt": {
        "before_save": "custom_app.api.letter_head.set_letter_head",
    },
    "Expense Claim": {
        # The cost center is set first, then the month's budget is checked.
        "before_save": [
            "custom_app.api.expense_claim.update_item_cost_center",
            "custom_app.api.budget_control.validate_expense_claim",
        ],
        "before_submit": "custom_app.api.budget_control.validate_expense_claim",
        "after_insert": (
            "custom_app.api.expense_claim.notify_approver_on_create"
        ),
        "on_update": (
            "custom_app.api.expense_claim.on_workflow_state_change"
        ),
        "on_update_after_submit": "custom_app.api.expense_claim.on_workflow_state_change"
    },
    "Payment Entry": {
        "validate": "custom_app.api.payment_entry.validate",
        "before_save": "custom_app.api.payment_entry.before_save",
        "before_submit": "custom_app.api.payment_entry.before_submit"
    },
    "Supplier": {
        "before_insert": "custom_app.api.supplier.set_vendor_code"
    },
    "Budget": {
        "before_submit": "custom_app.overrides.budget.validate_master_budget_limit"
    },
    "Purchase Invoice": {
        "before_save": "custom_app.api.letter_head.set_letter_head",
        "validate": "custom_app.api.purchase_invoice.validate_pi_items"
    },
    "Attendance Request": {
        "before_validate": "custom_app.api.attendance_request.set_shift",
        "before_submit": "custom_app.api.attendance_request.lock_shift_before_submit",
        "on_update": "custom_app.api.attendance_request.share_with_leave_approver"
    },
    "Salary Slip": {
        "before_save": "custom_app.api.letter_head.set_letter_head"
    }
}

permission_query_conditions = {
    "Material Request": "custom_app.permissions.material_request.material_request_permission_query",
    "Expense Claim": "custom_app.permissions.expense_claim.expense_claim_permission_query",
    "WB Task": "custom_app.permissions.wb_task.wb_task_permission_query",
    "Salary Slip": "custom_app.permissions.salary_slip.salary_slip_permission_query"
}

has_permission = {
    "Salary Slip": "custom_app.permissions.salary_slip.has_permission",
    "File": "custom_app.overrides.file.has_permission",
}

doctype_js = {
    "Employee": "public/js/academic_level_selection.js",
    "Material Request": "public/js/material_request.js",
    "Expense Claim": "public/js/expense_claim.js",
    "Supplier Quotation": "public/js/supplier_quotation.js",
    "Attendance Request": "public/js/attendance_request.js",
}

scheduler_events = {
    "daily": [
        "custom_app.tasks.end_probation.allocate_earned_leaves_on_probation_end",
        "custom_app.tasks.auto_cancel_material_request.cancel_unordered_material_requests"
    ],
    "cron": {
        "0 3 1 * *": [
            "custom_app.tasks.probation_reminder.send_probation_end_alerts"
        ],
        "0 4 1 * *": [
            "custom_app.tasks.employee_contract_expiry_alert.send_contract_expiry_alerts"
        ],
        # Hourly at :30, between HRMS's own hourly attendance runs: rebuild
        # attendance for biometric punches that arrived after the day was marked.
        "30 * * * *": [
            "custom_app.tasks.reprocess_late_checkins.run_hourly"
        ]
    }
}

# Business Rules on Home (business_rules/shortcut.py), and the app's sidebar entries:
# Business Rules below Config Email, EOMS Docs between HR and Vendor & Assets (sidebar.py).
after_migrate = [
    "custom_app.business_rules.shortcut.add_to_home",
    "custom_app.sidebar.add_entries",
]

fixtures = [
    {
        "doctype": "Workspace", 
        "filters": [["name", "in", ["Recruitment", "Config Email", "Expense & Request", "Procurement & Payment", "Budgeting", "Vendor & Assets", "Assets" , "Users", "HR","Payroll"]]]
    },
    {
        "doctype": "Workflow"
    },
    {
        "doctype": "Workflow State"
    },
    {
        "doctype": "Workflow Action Master"
    },
    {
        "doctype": "Role",
        "filters": [
            [
                "name", 
                "in", 
                [
                    "Procurement User", 
                    "Finance User", 
                    "Procurement Approver",
                    "Finance Approver",
                    "AP User",
                    "AP Manager",
                    "Auditor",
                    "Institution Head"
                ]
            ]
        ]
    }
]
app_include_js = [
    "https://cdn.jsdelivr.net/npm/chart.js"
]


# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "custom_app",
# 		"logo": "/assets/custom_app/logo.png",
# 		"title": "Custom App",
# 		"route": "/custom_app",
# 		"has_permission": "custom_app.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/custom_app/css/custom_app.css"
# app_include_js = "/assets/custom_app/js/custom_app.js"

# include js, css files in header of web template
# web_include_css = "/assets/custom_app/css/custom_app.css"
# web_include_js = "/assets/custom_app/js/custom_app.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "custom_app/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "custom_app/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "custom_app.utils.jinja_methods",
# 	"filters": "custom_app.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "custom_app.install.before_install"
# after_install = "custom_app.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "custom_app.uninstall.before_uninstall"
# after_uninstall = "custom_app.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "custom_app.utils.before_app_install"
# after_app_install = "custom_app.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "custom_app.utils.before_app_uninstall"
# after_app_uninstall = "custom_app.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "custom_app.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"custom_app.tasks.all"
# 	],
# 	"daily": [
# 		"custom_app.tasks.daily"
# 	],
# 	"hourly": [
# 		"custom_app.tasks.hourly"
# 	],
# 	"weekly": [
# 		"custom_app.tasks.weekly"
# 	],
# 	"monthly": [
# 		"custom_app.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "custom_app.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "custom_app.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "custom_app.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["custom_app.utils.before_request"]
# after_request = ["custom_app.utils.after_request"]

# Job Events
# ----------
# before_job = ["custom_app.utils.before_job"]
# after_job = ["custom_app.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"custom_app.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

