from decimal import Decimal
from django.db.models import Sum, Q
from django.db.models.functions import Coalesce
from .models import Entity, Account


def get_trial_balance(*, entity: Entity, date_from=None, date_to=None):
    """
    Calculates total Debits, total Credits, and net balance for every account.
    In double-entry accounting, overall total_debit MUST equal total_credit.
    """
    date_filter = Q(transactions__journal_entry__is_posted=True)
    if date_from:
        date_filter &= Q(transactions__journal_entry__date__gte=date_from)
    if date_to:
        date_filter &= Q(transactions__journal_entry__date__lte=date_to)

    accounts = Account.objects.filter(entity=entity).annotate(
        total_debit=Coalesce(
            Sum("transactions__amount", filter=date_filter & Q(transactions__entry_type="DEBIT")),
            Decimal("0.00"),
        ),
        total_credit=Coalesce(
            Sum("transactions__amount", filter=date_filter & Q(transactions__entry_type="CREDIT")),
            Decimal("0.00"),
        ),
    )

    rows = []
    grand_debit = Decimal("0.00")
    grand_credit = Decimal("0.00")

    for acc in accounts:
        # Assets & Expenses normally have Debit balances; Liabilities, Equity & Income have Credit balances
        if acc.account_type in (Account.AccountType.ASSET, Account.AccountType.EXPENSE):
            net_balance = acc.total_debit - acc.total_credit
        else:
            net_balance = acc.total_credit - acc.total_debit

        grand_debit += acc.total_debit
        grand_credit += acc.total_credit

        rows.append({
            "code": acc.code,
            "name": acc.name,
            "account_type": acc.account_type,
            "total_debit": acc.total_debit,
            "total_credit": acc.total_credit,
            "net_balance": net_balance,
        })

    return {
        "rows": rows,
        "grand_debit": grand_debit,
        "grand_credit": grand_credit,
        "is_balanced": grand_debit == grand_credit,
    }


def get_profit_and_loss(*, entity: Entity, date_from=None, date_to=None):
    """Calculates Total Income, Total Expenses, and Net Profit/Loss in BDT."""
    tb = get_trial_balance(entity=entity, date_from=date_from, date_to=date_to)

    income_rows = [r for r in tb["rows"] if r["account_type"] == Account.AccountType.INCOME and r["net_balance"] != 0]
    expense_rows = [r for r in tb["rows"] if r["account_type"] == Account.AccountType.EXPENSE and r["net_balance"] != 0]

    total_income = sum((r["net_balance"] for r in income_rows), Decimal("0.00"))
    total_expense = sum((r["net_balance"] for r in expense_rows), Decimal("0.00"))
    net_profit = total_income - total_expense

    return {
        "income": income_rows,
        "expenses": expense_rows,
        "total_income": total_income,
        "total_expense": total_expense,
        "net_profit": net_profit,
    }
def get_balance_sheet(*, entity: Entity, as_of_date=None):
    """
    Calculates Assets, Liabilities, and Equity (including Current Year Net Profit).
    Must always satisfy: Total Assets == Total Liabilities + Total Equity.
    """
    tb = get_trial_balance(entity=entity, date_to=as_of_date)
    pnl = get_profit_and_loss(entity=entity, date_to=as_of_date)

    assets = [r for r in tb["rows"] if r["account_type"] == Account.AccountType.ASSET and r["net_balance"] != 0]
    liabilities = [r for r in tb["rows"] if r["account_type"] == Account.AccountType.LIABILITY and r["net_balance"] != 0]
    equity = [r for r in tb["rows"] if r["account_type"] == Account.AccountType.EQUITY and r["net_balance"] != 0]

    total_assets = sum((r["net_balance"] for r in assets), Decimal("0.00"))
    total_liabilities = sum((r["net_balance"] for r in liabilities), Decimal("0.00"))
    total_equity = sum((r["net_balance"] for r in equity), Decimal("0.00")) + pnl["net_profit"]

    return {
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "current_net_profit": pnl["net_profit"],
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "total_liabilities_and_equity": total_liabilities + total_equity,
        "is_balanced": total_assets == (total_liabilities + total_equity),
    }
