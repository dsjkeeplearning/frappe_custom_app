import frappe
from frappe import _

# The state a claim must have reached before it is paid.
CLAIM_PAYABLE_STATE = "Finance Approved"


def validate(doc, method):
    # Apply only for Employee payments
    if doc.party_type == "Employee":
        # payment references child table
        if not doc.references or len(doc.references) == 0:
            frappe.throw(
                _("At least one Payment Reference is required for Employee Payment Entry")
            )

    validate_claims_are_finance_approved(doc)
    
    if doc.party_type == "Supplier":
        # Ensure that all references are there
        if not doc.references or len(doc.references) == 0:
            frappe.throw(
                _("At least one Payment Reference is required for Supplier Payment Entry")
            )
        if doc.unallocated_amount > 0:
            frappe.throw(
                _("Unallocated Amount must be zero for Supplier Payment Entry with References")
            )
def before_save(doc, method):
    doc.custom_creator = frappe.session.user
    doc.custom_creation_date_time = frappe.utils.now_datetime()

def before_submit(doc, method):
    doc.custom_approver = frappe.session.user
    doc.custom_approval_date_time = frappe.utils.now_datetime()


def validate_claims_are_finance_approved(doc):
    """An expense claim is paid only after finance has approved it.

    A claim the manager has approved is already submitted, so ERPNext would let
    it be paid. While the Expense Claim workflow is active, a payment that
    names a claim not yet Finance Approved is refused, on save and on approval.
    """
    claims = [
        row
        for row in doc.get("references") or []
        if row.reference_doctype == "Expense Claim" and row.reference_name
    ]
    if not claims or not claim_workflow_is_active():
        return

    for row in claims:
        state = frappe.db.get_value("Expense Claim", row.reference_name, "workflow_state")
        if state != CLAIM_PAYABLE_STATE:
            frappe.throw(
                _("Row {0}: Expense Claim {1} is {2}. A claim can be paid only after it is {3}.").format(
                    row.idx,
                    frappe.bold(row.reference_name),
                    frappe.bold(_(state or "Draft")),
                    frappe.bold(_(CLAIM_PAYABLE_STATE)),
                ),
                title=_("Claim Not Finance Approved"),
            )


def claim_workflow_is_active():
    return bool(frappe.db.get_value("Workflow", {"document_type": "Expense Claim", "is_active": 1}, "name"))
