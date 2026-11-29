import frappe
from frappe import _
from frappe.utils import flt

def validate_po_items(doc, method):
    for row in doc.items:

        # 1️⃣ Material Request must be present
        if not row.material_request:
            frappe.throw(
                _("Row {0}: Material Request is mandatory.")
                .format(row.idx)
            )

        # 2️⃣ If Supplier Quotation is missing
        if not row.supplier_quotation:
            default_supplier = frappe.db.get_value(
                "Item Default",
                {
                    "parent": row.item_code,
                    "company": doc.company
                },
                "default_supplier"
            )

            # No default supplier found
            if not default_supplier:
                frappe.throw(
                    _("Row {0}: No Supplier Quotation and no Default Supplier set for Item {1} in Company {2}.")
                    .format(row.idx, row.item_code, doc.company)
                )

            # Default supplier mismatch
            if default_supplier != doc.supplier:
                frappe.throw(
                    _("Row {0}: Supplier Quotation missing and Default Supplier ({1}) "
                      "does not match Purchase Order Supplier ({2}).")
                    .format(row.idx, default_supplier, doc.supplier)
                )

        # 3️⃣ Expense Account must match the Material Request row's Expense Account
        if row.material_request_item:
            mr_expense_account = frappe.db.get_value(
                "Material Request Item",
                row.material_request_item,
                "expense_account"
            )

            if mr_expense_account and row.expense_account != mr_expense_account:
                frappe.throw(
                    _("Row {0}: Expense Account ({1}) does not match the Expense Account "
                      "({2}) set in Material Request {3}.")
                    .format(row.idx, row.expense_account, mr_expense_account, row.material_request)
                )

        row.cost_center = doc.cost_center


# Quantities are compared to this many decimals, so float noise never refuses an order.
QTY_PRECISION = 6


def validate_qty_against_request(doc, method=None):
    """An order may not order more of a request row than the row asks for.

    What other submitted orders have already ordered of the row is taken off
    first, and rows of this order on the same request row are added up.
    Quantities are compared in the stock unit, so an order in boxes is checked
    against a request in pieces. It runs on every save and again on approval,
    so two orders approved one after the other cannot together go past the
    request.
    """
    ordering = {}
    for row in doc.get("items") or []:
        request_row = get_request_row(row)
        if request_row:
            ordering.setdefault(request_row.name, (request_row, []))[1].append(row)

    for request_row, rows in ordering.values():
        this_order = sum(stock_qty(row) for row in rows)
        elsewhere = ordered_elsewhere(doc.name, request_row)
        left = flt(request_row.stock_qty) - elsewhere

        if flt(this_order, QTY_PRECISION) > flt(left, QTY_PRECISION):
            frappe.throw(
                _(
                    "Row {0}: this order asks for {1} of {2}, but Purchase Request {3} has only {4} of {5}"
                    " left to order. Other approved orders have already ordered {6}."
                ).format(
                    rows[0].idx,
                    show_qty(this_order),
                    frappe.bold(request_row.item_code),
                    frappe.bold(request_row.parent),
                    show_qty(max(left, 0)),
                    show_qty(request_row.stock_qty),
                    show_qty(elsewhere),
                ),
                title=_("More Than the Request"),
            )


def get_request_row(row):
    """The Material Request Item the order row comes from.

    Prefers the row link and falls back to the item within the request, as the
    quotation check does.
    """
    if not row.material_request:
        return None

    fields = ["name", "parent", "item_code", "stock_qty"]
    if row.material_request_item:
        found = frappe.db.get_value("Material Request Item", row.material_request_item, fields, as_dict=True)
        if found:
            return found

    return frappe.db.get_value(
        "Material Request Item",
        {"parent": row.material_request, "item_code": row.item_code},
        fields,
        as_dict=True,
    )


def show_qty(qty):
    """A quantity as people write it: 4, 2.5, never 4.0."""
    return format(flt(qty, QTY_PRECISION), "f").rstrip("0").rstrip(".") or "0"


def stock_qty(row):
    """The row's quantity in the stock unit."""
    if row.stock_qty is not None:
        return flt(row.stock_qty)
    return flt(row.qty) * (flt(row.conversion_factor) or 1)


def ordered_elsewhere(order, request_row):
    """What other submitted orders have ordered of the request row, in the stock unit."""
    return flt(
        frappe.db.sql(
            """
            select sum(poi.stock_qty)
            from `tabPurchase Order Item` poi
            inner join `tabPurchase Order` po on poi.parent = po.name
            where po.docstatus = 1
                and po.name != %(order)s
                and (
                    poi.material_request_item = %(row)s
                    or (
                        ifnull(poi.material_request_item, '') = ''
                        and poi.material_request = %(request)s
                        and poi.item_code = %(item_code)s
                    )
                )
            """,
            {
                "order": order or "",
                "row": request_row.name,
                "request": request_row.parent,
                "item_code": request_row.item_code,
            },
        )[0][0]
    )
