from datetime import date as dt_date
from decimal import Decimal
from typing import List, Dict, Any
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import Entity, FiscalYear, Account, JournalEntry, TransactionLine, Invoice


@transaction.atomic
def create_journal_entry(
    *,
    entity: Entity,
    date,
    description: str,
    lines: List[Dict[str, Any]],
    reference: str = "",
) -> JournalEntry:
    """
    Atomically creates a balanced double-entry JournalEntry.
    """
    if not (len(lines) >= 2):
        raise ValidationError("A journal entry must have at least 2 transaction lines.")

    fiscal_year = FiscalYear.objects.filter(
        entity=entity,
        start_date__lte=date,
        end_date__gte=date,
    ).first()

    if not fiscal_year:
        raise ValidationError(f"No Fiscal Year configured for {entity.name} covering date {date}.")

    if fiscal_year.is_closed:
        raise ValidationError(f"Cannot post to closed fiscal year: {fiscal_year.name}.")

    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    line_objects = []

    for line in lines:
        account = line["account"]
        entry_type = line["entry_type"]
        amount = Decimal(str(line["amount"]))

        if account.entity_id != entity.id:
            raise ValidationError(f"Account '{account}' does not belong to entity '{entity.name}'.")

        if not account.is_active:
            raise ValidationError(f"Account '{account}' is inactive.")

        if not (amount > Decimal("0.00")):
            raise ValidationError("Transaction line amount must be greater than 0.00 BDT.")

        if entry_type == TransactionLine.EntryType.DEBIT:
            total_debit += amount
        elif entry_type == TransactionLine.EntryType.CREDIT:
            total_credit += amount
        else:
            raise ValidationError(f"Invalid entry_type '{entry_type}'. Must be DEBIT or CREDIT.")

        line_objects.append(
            TransactionLine(
                account=account,
                entry_type=entry_type,
                amount=amount,
                note=line.get("note", ""),
            )
        )

    if total_debit != total_credit:
        raise ValidationError(
            f"Unbalanced entry: Total Debits ({total_debit} BDT) != Total Credits ({total_credit} BDT)."
        )

    journal_entry = JournalEntry.objects.create(
        entity=entity,
        fiscal_year=fiscal_year,
        date=date,
        description=description,
        reference=reference,
    )

    for obj in line_objects:
        obj.journal_entry = journal_entry

    TransactionLine.objects.bulk_create(line_objects)
    return journal_entry


def create_bd_sale_with_vat(
    *,
    entity: Entity,
    date,
    description: str,
    payment_account: Account,
    revenue_account: Account,
    base_amount: Decimal,
    vat_rate: Decimal = Decimal("15.00"),
    reference: str = "",
) -> JournalEntry:
    """
    Records a Bangladeshi sale and automatically splits NBR Output VAT.
    """
    base_amount = Decimal(str(base_amount))
    vat_rate = Decimal(str(vat_rate))

    if not (vat_rate >= Decimal("0.00")):
        raise ValidationError("VAT rate cannot be negative.")

    vat_amount = (base_amount * vat_rate / Decimal("100.00")).quantize(Decimal("0.01"))
    total_received = base_amount + vat_amount

    lines = [
        {
            "account": payment_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": total_received,
            "note": f"Total received incl. {vat_rate}% VAT",
        },
        {
            "account": revenue_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": base_amount,
            "note": "Net sales revenue",
        },
    ]

    if vat_amount > Decimal("0.00"):
        vat_account = Account.objects.filter(entity=entity, code="2100").first()
        if not vat_account:
            raise ValidationError("Account '2100 - NBR VAT Payable' is missing for this entity.")

        lines.append({
            "account": vat_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": vat_amount,
            "note": f"NBR Output VAT @ {vat_rate}%",
        })

    return create_journal_entry(
        entity=entity,
        date=date,
        description=description,
        reference=reference,
        lines=lines,
    )
@transaction.atomic
def reverse_journal_entry(*, journal_entry: JournalEntry, reversal_date=None) -> JournalEntry:
    """
    Safely cancels out a posted entry by creating an exact opposite JournalEntry.
    """
    if journal_entry.description.startswith("[REVERSAL]"):
        raise ValidationError("Cannot reverse an entry that is already a reversal.")

    already_reversed = JournalEntry.objects.filter(
        entity=journal_entry.entity,
        reference=f"REV-{journal_entry.id}",
    ).exists()
    if already_reversed:
        raise ValidationError("This journal entry has already been reversed.")

    reversed_lines = []
    for line in journal_entry.lines.all():
        opposite_type = (
            TransactionLine.EntryType.CREDIT
            if line.entry_type == TransactionLine.EntryType.DEBIT
            else TransactionLine.EntryType.DEBIT
        )
        reversed_lines.append({
            "account": line.account,
            "entry_type": opposite_type,
            "amount": line.amount,
            "note": f"Reversal of line #{line.id}",
        })

    return create_journal_entry(
        entity=journal_entry.entity,
        date=reversal_date or dt_date.today(),
        description=f"[REVERSAL] {journal_entry.description}",
        reference=f"REV-{journal_entry.id}",
        lines=reversed_lines,
    )


@transaction.atomic
def mark_invoice_paid(*, invoice: Invoice, payment_account: Account) -> Invoice:
    """
    Marks an invoice as PAID and automatically posts a balanced double-entry transaction.
    """
    if invoice.status == Invoice.Status.PAID:
        raise ValidationError(f"Invoice {invoice.invoice_number} is already paid.")

    if not invoice.items.exists():
        raise ValidationError("Cannot finalize an invoice with zero items.")

    sales_account = Account.objects.filter(entity=invoice.entity, code="4010").first()
    vat_account = Account.objects.filter(entity=invoice.entity, code="2100").first()

    if not sales_account or not vat_account:
        raise ValidationError("Missing '4010 - Sales Revenue' or '2100 - NBR VAT Payable' account.")

    lines = [
        {
            "account": payment_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": invoice.grand_total,
            "note": f"Payment for {invoice.invoice_number}",
        },
        {
            "account": sales_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": invoice.subtotal,
            "note": f"Sales revenue ({invoice.invoice_number})",
        },
    ]

    if invoice.total_vat > Decimal("0.00"):
        lines.append({
            "account": vat_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": invoice.total_vat,
            "note": f"Mushak 6.3 Output VAT ({invoice.invoice_number})",
        })

    entry = create_journal_entry(
        entity=invoice.entity,
        date=invoice.issue_date,
        description=f"Invoice {invoice.invoice_number} — {invoice.customer.name}",
        reference=invoice.invoice_number,
        lines=lines,
    )

    invoice.status = Invoice.Status.PAID
    invoice.journal_entry = entry
    invoice.save(update_fields=["status", "journal_entry"])
    return invoice


@transaction.atomic
def reconcile_mfs_payment(
    *,
    entity: Entity,
    provider: str,
    trx_id: str,
    gross_amount: Decimal,
    gateway_fee_percent: Decimal = Decimal("1.50"),
    vat_rate: Decimal = Decimal("0.00"),
    tx_date=None,
    customer_note: str = "",
) -> JournalEntry:
    """
    Reconciles a bKash, Nagad, or SSLCommerz payment webhook into a balanced JournalEntry.
    """
    trx_id = trx_id.strip()
    if not trx_id:
        raise ValidationError("Transaction ID (trx_id) is required.")

    if JournalEntry.objects.filter(entity=entity, reference=trx_id).exists():
        raise ValidationError(f"Duplicate transaction: TrxID '{trx_id}' is already reconciled.")

    gross_amount = Decimal(str(gross_amount))
    gateway_fee_percent = Decimal(str(gateway_fee_percent))
    vat_rate = Decimal(str(vat_rate))

    if not (gross_amount > Decimal("0.00")):
        raise ValidationError("Gross amount must be greater than 0.00 BDT.")

    provider_map = {
        "bkash": "1020",
        "nagad": "1030",
        "sslcommerz": "1040",
        "bank": "1040",
    }
    acc_code = provider_map.get(provider.lower().strip())
    if not acc_code:
        raise ValidationError(f"Unsupported provider '{provider}'. Use bkash, nagad, or sslcommerz.")

    merchant_account = Account.objects.filter(entity=entity, code=acc_code).first()
    fee_account = Account.objects.filter(entity=entity, code="5050").first()
    sales_account = Account.objects.filter(entity=entity, code="4010").first()

    if not all([merchant_account, fee_account, sales_account]):
        raise ValidationError("Missing required BD accounts (1020/1030/1040, 5050, or 4010).")

    fee_amount = (gross_amount * gateway_fee_percent / Decimal("100.00")).quantize(Decimal("0.01"))
    net_deposit = gross_amount - fee_amount

    if vat_rate > Decimal("0.00"):
        divisor = Decimal("1.00") + (vat_rate / Decimal("100.00"))
        net_sales = (gross_amount / divisor).quantize(Decimal("0.01"))
        vat_amount = gross_amount - net_sales
    else:
        net_sales = gross_amount
        vat_amount = Decimal("0.00")

    lines = [
        {
            "account": merchant_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": net_deposit,
            "note": f"{provider.upper()} net settlement ({trx_id})",
        },
        {
            "account": sales_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": net_sales,
            "note": f"{provider.upper()} order revenue",
        },
    ]

    if fee_amount > Decimal("0.00"):
        lines.append({
            "account": fee_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": fee_amount,
            "note": f"{provider.upper()} fee @ {gateway_fee_percent}%",
        })

    if vat_amount > Decimal("0.00"):
        vat_account = Account.objects.filter(entity=entity, code="2100").first()
        if not vat_account:
            raise ValidationError("Account '2100 - NBR VAT Payable' is missing.")
        lines.append({
            "account": vat_account,
            "entry_type": TransactionLine.EntryType.CREDIT,
            "amount": vat_amount,
            "note": f"Output VAT ({vat_rate}%)",
        })

    desc = f"{provider.upper()} Payment ({trx_id})"
    if customer_note:
        desc += f" — {customer_note}"

    return create_journal_entry(
        entity=entity,
        date=tx_date or dt_date.today(),
        description=desc,
        reference=trx_id,
        lines=lines,
    )
@transaction.atomic
def record_b2b_payment_with_vds_ait(
    *,
    entity: Entity,
    date,
    total_invoice_amount: Decimal,
    vds_deducted: Decimal = Decimal("0.00"),
    ait_deducted: Decimal = Decimal("0.00"),
    bank_account: Account,
    ar_account: Account,
    vds_receivable_account: Account = None,
    ait_receivable_account: Account = None,
    reference: str = "",
    description: str = "B2B Invoice Payment with VDS/AIT",
) -> JournalEntry:
    """
    Records a corporate B2B customer payment in Bangladesh where the client
    deducts VDS (VAT at Source) and/or AIT (Advance Income Tax) before paying.
    """
    total_invoice_amount = Decimal(str(total_invoice_amount))
    vds_deducted = Decimal(str(vds_deducted))
    ait_deducted = Decimal(str(ait_deducted))

    if vds_deducted < Decimal("0.00") or ait_deducted < Decimal("0.00"):
        raise ValidationError("VDS and AIT deductions cannot be negative.")

    net_cash_received = total_invoice_amount - vds_deducted - ait_deducted
    if net_cash_received < Decimal("0.00"):
        raise ValidationError("Total VDS and AIT deductions cannot exceed the invoice amount.")

    lines = []

    if net_cash_received > Decimal("0.00"):
        lines.append({
            "account": bank_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": net_cash_received,
            "note": "Net cash/bank received after VDS & AIT",
        })

    if vds_deducted > Decimal("0.00"):
        if not vds_receivable_account:
            raise ValidationError("vds_receivable_account is required when vds_deducted > 0.")
        lines.append({
            "account": vds_receivable_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": vds_deducted,
            "note": "VDS deducted by client (awaiting Mushak 6.6)",
        })

    if ait_deducted > Decimal("0.00"):
        if not ait_receivable_account:
            raise ValidationError("ait_receivable_account is required when ait_deducted > 0.")
        lines.append({
            "account": ait_receivable_account,
            "entry_type": TransactionLine.EntryType.DEBIT,
            "amount": ait_deducted,
            "note": "AIT deducted at source by client",
        })

    lines.append({
        "account": ar_account,
        "entry_type": TransactionLine.EntryType.CREDIT,
        "amount": total_invoice_amount,
        "note": "Full invoice settled",
    })

    return create_journal_entry(
        entity=entity,
        date=date,
        description=description,
        reference=reference,
        lines=lines,
    )
