"""Let AP Managers read what AP Users read: purchase invoices, purchase orders and suppliers (rule AC-08).

A payment reads each document it pays again when it is saved or approved. With no read
on Purchase Invoice, an AP Manager could not approve a supplier payment. They get read
and export only, never create or write.
"""

import frappe
from frappe.permissions import add_permission, update_permission_property

ROLE = "AP Manager"
READS = {
	"Purchase Invoice": ("read", "export"),
	"Purchase Order": ("read", "select", "export"),
	"Supplier": ("read", "export"),
}


def execute():
	if not frappe.db.exists("Role", ROLE):
		return
	for doctype, rights in READS.items():
		add_permission(doctype, ROLE, 0)
		for right in rights:
			update_permission_property(doctype, ROLE, 0, right, 1)
