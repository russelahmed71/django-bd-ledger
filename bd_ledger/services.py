from decimal import Decimal
from typing import List, Dict, Any
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import Entity, FiscalYear, Account, JournalEntry, TransactionLine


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

    Expected `lines` format:
    [
        {"account": account_obj, "entry_type": "DEBIT", "amount": Decimal("1000.00"), "note": ""},
        {"account": account_obj, "entry_type": "CREDIT", "amount": Decimal("1000.00"), "note": ""},
    ]
    """
    if len(lines) < 2:
        raise ValidationError("A journal entry must have at least 2 transaction lines.")

    # 1. Automatically find the active Bangladesh Fiscal Year (July 1 - June 30)
    fiscal_year = FiscalYear.objects.filter(
        entity=entity,
        start_date__lte=date,
        end_date__gte=date,
    ).first()

    if not fiscal_year:
        raise ValidationError(f"No Fiscal Year configured for {entity.name} covering date {date}.")

    if fiscal_year.is_closed:
        raise ValidationError(f"Cannot post to closed fiscal year: {fiscal_year.name}.")

    # 2. Validate amounts, account ownership, and calculate totals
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

        if amount <= Decimal("0.00"):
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

    # 3. The Golden Rule of Accounting: Debits MUST equal Credits
    if total_debit != total_credit:
        raise ValidationError(
            f"Unbalanced entry: Total Debits ({total_debit} BDT) != Total Credits ({total_credit} BDT)."
        )

    # 4. Save JournalEntry and bulk-insert TransactionLines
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
