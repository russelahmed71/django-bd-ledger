**Live Interactive Demo:** https://django-bd-ledger.onrender.com/  
**Admin Sandbox:** https://onrender.com (Username: `admin` | Password: `demo1234`)  
*(Note: Hosted on Render's free tier—the first load may take ~30 seconds to wake up.)*

# ৳ BD Ledger — Double-Entry Accounting & VAT Engine for Bangladesh (Django)

An open-source double-entry bookkeeping, NBR VAT (Mushak 6.3), and Mobile Financial Services (bKash / Nagad / SSLCommerz) reconciliation engine built on Django.

## Key Features
- **Strict Double-Entry Core:** Atomic `create_journal_entry` service enforcing `Total Debits == Total Credits` using `Decimal` precision (`BDT ৳`).
- **Bangladesh Fiscal Year Support:** Pre-configured for the standard **July 1 – June 30** fiscal cycle and Bangladeshi Chart of Accounts.
- **NBR VAT & Mushak 6.3 Invoicing:** Automatic VAT splitting (`15%`, `7.5%`, `5%`, `0%`) with printable **Mushak 6.3 (কর চালানপত্র)** tax invoices.
- **bKash / Nagad / SSLCommerz Webhook API:** Idempotent JSON webhook (`POST /api/webhooks/mfs/`) that auto-splits net merchant deposits, gateway fees, and VAT while blocking duplicate `trx_id` entries.
- **Audit-Safe Reversals & Live Reports:** Real-time **Profit & Loss**, **Balance Sheet**, **Trial Balance**, and one-click **Reversing Entries**.

## Quick Start
```bash
git clone https://github.com
cd django-bd-ledger
python -m venv env
env\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_bd_coa
python manage.py runserver
```
## Screenshots

### Live Double-Entry Dashboard & Balance Sheet (BDT)
![BD Ledger Dashboard](docs/Dashboard.jpeg)

### NBR Compliant Mushak-6.3 Tax Invoice (কর চালানপত্র)
![Mushak 6.3 Tax Challan](docs/Mushak-6-3.jpeg)

## License
MIT License
## Roadmap (Next Milestones)
- [ ] **Pip Packaging (`pyproject.toml`):** Package `bd_ledger` as a standalone reusable Django app (`pip install git+https://github.com`).
- [ ] **Corporate Tax Deductions (VDS & AIT):** Add automatic **VAT Deduction at Source (VDS)** and **Advance Income Tax (AIT)** split logic for B2B client payments in Bangladesh.
- [ ] **Live Cloud Demo & Community Launch:** Deploy a free interactive sandbox on Render/Railway and share with the Bangladeshi Python/Django community.
