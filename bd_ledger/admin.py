from django.contrib import admin
from .models import Entity, FiscalYear, Account, JournalEntry, TransactionLine


@admin.register(Entity)
class EntityAdmin(admin.ModelAdmin):
    list_display = ("name", "bin_number", "currency", "created_at")


@admin.register(FiscalYear)
class FiscalYearAdmin(admin.ModelAdmin):
    list_display = ("name", "entity", "start_date", "end_date", "is_closed")
    list_filter = ("entity", "is_closed")


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "account_type", "entity", "is_active")
    list_filter = ("entity", "account_type", "is_active")
    search_fields = ("code", "name")


class TransactionLineInline(admin.TabularInline):
    model = TransactionLine
    extra = 0
    readonly_fields = ("account", "entry_type", "amount", "note")


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ("date", "description", "reference", "entity", "fiscal_year", "is_posted")
    list_filter = ("entity", "fiscal_year", "date")
    search_fields = ("description", "reference")
    inlines = [TransactionLineInline]
