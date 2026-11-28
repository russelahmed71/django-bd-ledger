import json
from datetime import date
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
from .models import Entity, Account, JournalEntry, Customer, Invoice, InvoiceItem
from .services import (
    create_journal_entry,
    create_bd_sale_with_vat,
    reverse_journal_entry,
    mark_invoice_paid,
    reconcile_mfs_payment,
)
from .selectors import get_trial_balance, get_profit_and_loss, get_balance_sheet
from django.shortcuts import render
from .models import Entity, JournalEntry
from .selectors import get_trial_balance, get_profit_and_loss, get_balance_sheet



def dashboard(request):
    entity = Entity.objects.first()
    if not entity:
        return render(request, "bd_ledger/empty.html")

    accounts = Account.objects.filter(entity=entity, is_active=True)

    if request.method == "POST":
        try:
            debit_account = get_object_or_404(Account, id=request.POST.get("debit_account"), entity=entity)
            credit_account = get_object_or_404(Account, id=request.POST.get("credit_account"), entity=entity)
            amount = Decimal(request.POST.get("amount", "0"))
            vat_rate = Decimal(request.POST.get("vat_rate", "0"))
            description = request.POST.get("description", "").strip()
            reference = request.POST.get("reference", "").strip()
            tx_date = request.POST.get("date") or date.today()

            if vat_rate > Decimal("0.00") and credit_account.account_type == Account.AccountType.INCOME:
                create_bd_sale_with_vat(
                    entity=entity,
                    date=tx_date,
                    description=description,
                    payment_account=debit_account,
                    revenue_account=credit_account,
                    base_amount=amount,
                    vat_rate=vat_rate,
                    reference=reference,
                )
            else:
                create_journal_entry(
                    entity=entity,
                    date=tx_date,
                    description=description,
                    reference=reference,
                    lines=[
                        {"account": debit_account, "entry_type": "DEBIT", "amount": amount},
                        {"account": credit_account, "entry_type": "CREDIT", "amount": amount},
                    ],
                )

            messages.success(request, "Balanced entry posted successfully!")
            return redirect("dashboard")
        except (ValidationError, Exception) as e:
            messages.error(request, f"Error: {e}")

    trial_balance = get_trial_balance(entity=entity)
    pnl = get_profit_and_loss(entity=entity)
    balance_sheet = get_balance_sheet(entity=entity)
    recent_entries = JournalEntry.objects.filter(entity=entity).prefetch_related("lines__account")[:10]

    return render(request, "bd_ledger/dashboard.html", {
        "entity": entity,
        "accounts": accounts,
        "trial_balance": trial_balance,
        "pnl": pnl,
        "balance_sheet": balance_sheet,
        "recent_entries": recent_entries,
        "today": date.today().isoformat(),
    })


@require_POST
def reverse_entry_view(request, entry_id):
    entity = Entity.objects.first()
    entry = get_object_or_404(JournalEntry, id=entry_id, entity=entity)
    try:
        reverse_journal_entry(journal_entry=entry)
        messages.success(request, f"Reversed entry '{entry.description}' safely!")
    except ValidationError as e:
        messages.error(request, f"Cannot reverse: {e}")
    return redirect("dashboard")
def invoice_list_create(request):
    entity = Entity.objects.first()
    payment_accounts = Account.objects.filter(
        entity=entity, code__in=["1010", "1020", "1030", "1040"], is_active=True
    )

    if request.method == "POST":
        try:
            customer_name = request.POST.get("customer_name", "").strip()
            customer_phone = request.POST.get("customer_phone", "").strip()
            customer_bin = request.POST.get("customer_bin", "").strip()
            customer_address = request.POST.get("customer_address", "").strip()

            customer, _ = Customer.objects.get_or_create(
                entity=entity,
                name=customer_name,
                defaults={
                    "phone": customer_phone,
                    "bin_number": customer_bin,
                    "address": customer_address,
                },
            )

            count = Invoice.objects.filter(entity=entity).count() + 1
            inv_number = f"INV-{date.today().year}-{count:04d}"

            invoice = Invoice.objects.create(
                entity=entity,
                customer=customer,
                invoice_number=inv_number,
                issue_date=request.POST.get("issue_date") or date.today(),
            )

            InvoiceItem.objects.create(
                invoice=invoice,
                description=request.POST.get("item_description", "Product / Service"),
                quantity=Decimal(request.POST.get("quantity", "1")),
                unit_price=Decimal(request.POST.get("unit_price", "0")),
                vat_rate=Decimal(request.POST.get("vat_rate", "15")),
            )

            pay_acc_id = request.POST.get("payment_account")
            if pay_acc_id:
                pay_acc = get_object_or_404(Account, id=pay_acc_id, entity=entity)
                mark_invoice_paid(invoice=invoice, payment_account=pay_acc)

            messages.success(request, f"Invoice {inv_number} created and posted to ledger!")
            return redirect("mushak_63", invoice_id=invoice.id)
        except Exception as e:
            messages.error(request, f"Error creating invoice: {e}")

    invoices = Invoice.objects.filter(entity=entity).select_related("customer").prefetch_related("items")
    return render(request, "bd_ledger/invoices.html", {
        "entity": entity,
        "invoices": invoices,
        "payment_accounts": payment_accounts,
        "today": date.today().isoformat(),
    })


def mushak_63_view(request, invoice_id):
    entity = Entity.objects.first()
    invoice = get_object_or_404(Invoice, id=invoice_id, entity=entity)
    return render(request, "bd_ledger/mushak_63.html", {
        "entity": entity,
        "invoice": invoice,
    })


@csrf_exempt
@require_POST
def mfs_webhook_api(request):
    """
    JSON Webhook endpoint for bKash, Nagad, and SSLCommerz payment notifications.
    """
    entity = Entity.objects.first()
    if not entity:
        return JsonResponse({"ok": False, "error": "No entity configured."}, status=400)

    try:
        payload = json.loads(request.body.decode("utf-8"))
        entry = reconcile_mfs_payment(
            entity=entity,
            provider=payload.get("provider", "bkash"),
            trx_id=payload.get("trx_id", ""),
            gross_amount=Decimal(str(payload.get("amount", "0"))),
            gateway_fee_percent=Decimal(str(payload.get("fee_percent", "1.50"))),
            vat_rate=Decimal(str(payload.get("vat_rate", "0.00"))),
            customer_note=payload.get("note", ""),
        )
        return JsonResponse({
            "ok": True,
            "journal_entry_id": str(entry.id),
            "reference": entry.reference,
            "description": entry.description,
        }, status=201)
    except (ValidationError, json.JSONDecodeError, Exception) as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=400)
def demo_dashboard(request):
    entity = Entity.objects.first()
    if not entity:
        return render(request, "bd_ledger/dashboard.html", {"entity": None})

    context = {
        "entity": entity,
        "trial_balance": get_trial_balance(entity=entity),
        "pnl": get_profit_and_loss(entity=entity),
        "balance_sheet": get_balance_sheet(entity=entity),
        "recent_entries": JournalEntry.objects.filter(entity=entity).prefetch_related("lines__account")[:10],
    }
    return render(request, "bd_ledger/dashboard.html", context)
