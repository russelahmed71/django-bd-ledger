from datetime import date
from django.core.management.base import BaseCommand
from bd_ledger.models import Entity, FiscalYear, Account


DEFAULT_BD_ACCOUNTS = [
    # Assets (1000-1999)
    ("1010", "Cash in Hand (Petty Cash)", Account.AccountType.ASSET),
    ("1020", "bKash Merchant Account", Account.AccountType.ASSET),
    ("1030", "Nagad Merchant Account", Account.AccountType.ASSET),
    ("1040", "Bank Account (Main BDT)", Account.AccountType.ASSET),
    ("1100", "Accounts Receivable", Account.AccountType.ASSET),
    ("1110", "VDS Receivable (Mushak 6.6 Credit)", Account.AccountType.ASSET),
    ("1120", "AIT Receivable (Advance Income Tax Credit)", Account.AccountType.ASSET),
    ("1200", "Inventory / Stock", Account.AccountType.ASSET),

    # Liabilities (2000-2999)
    ("2010", "Accounts Payable", Account.AccountType.LIABILITY),
    ("2100", "NBR VAT Payable (Output VAT)", Account.AccountType.LIABILITY),
    ("2110", "VDS Payable (VAT Deducted at Source)", Account.AccountType.LIABILITY),
    ("2120", "AIT Payable (Advance Income Tax)", Account.AccountType.LIABILITY),

    # Equity (3000-3999)
    ("3010", "Owner's Capital", Account.AccountType.EQUITY),
    ("3020", "Retained Earnings", Account.AccountType.EQUITY),

    # Income (4000-4999)
    ("4010", "Sales Revenue", Account.AccountType.INCOME),
    ("4020", "Service Revenue", Account.AccountType.INCOME),

    # Expenses (5000-5999)
    ("5010", "Cost of Goods Sold (COGS)", Account.AccountType.EXPENSE),
    ("5020", "Office & Shop Rent", Account.AccountType.EXPENSE),
    ("5030", "Salaries & Allowances", Account.AccountType.EXPENSE),
    ("5040", "Internet & Utilities", Account.AccountType.EXPENSE),
    ("5050", "MFS & Payment Gateway Charges (bKash/SSL)", Account.AccountType.EXPENSE),
    ("5060", "Delivery & Courier Charges (Pathao/Steadfast)", Account.AccountType.EXPENSE),
]


class Command(BaseCommand):
    help = "Seeds a demo Bangladeshi business with FY 2026-2027 and standard BD Chart of Accounts"

    def handle(self, *args, **options):
        entity, created = Entity.objects.get_or_create(
            name="Dhaka Tech Demo Ltd.",
            defaults={"bin_number": "001234567-0101", "currency": "BDT"},
        )

        # Standard Bangladesh Fiscal Year: July 1, 2026 to June 30, 2027
        FiscalYear.objects.get_or_create(
            entity=entity,
            name="FY 2026-2027",
            defaults={
                "start_date": date(2026, 7, 1),
                "end_date": date(2027, 6, 30),
                "is_closed": False,
            },
        )

        created_count = 0
        for code, name, acc_type in DEFAULT_BD_ACCOUNTS:
            _, acc_created = Account.objects.get_or_create(
                entity=entity,
                code=code,
                defaults={"name": name, "account_type": acc_type},
            )
            if acc_created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Done! Seeded '{entity.name}' with FY 2026-2027 and {created_count} BD accounts."
            )
        )
