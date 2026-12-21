import pytest
from app.commerce_ledger import CommerceLedger, LedgerError

def test_ledger_posts_balanced_transaction_and_is_idempotent():
    ledger=CommerceLedger(":memory:")
    entries=[
        {"account":"processor_clearing","direction":"DEBIT","amount_minor":2500},
        {"account":"customer_funds_liability","direction":"CREDIT","amount_minor":2500},
    ]
    first=ledger.post(source_ref="provider:payment:pay_1",description="Verified customer payment",entries=entries)
    second=ledger.post(source_ref="provider:payment:pay_1",description="Verified customer payment",entries=entries)
    assert first["transaction"]["transaction_id"]==second["transaction"]["transaction_id"]
    assert len(first["entries"])==2
    assert ledger.account_balance_minor("processor_clearing")==2500
    assert ledger.account_balance_minor("customer_funds_liability")==-2500

def test_ledger_rejects_unbalanced_and_invalid_amounts():
    ledger=CommerceLedger(":memory:")
    with pytest.raises(LedgerError,match="balance"):
        ledger.post(source_ref="payment:bad",description="Unbalanced",entries=[
            {"account":"cash","direction":"DEBIT","amount_minor":100},
            {"account":"revenue","direction":"CREDIT","amount_minor":99}])
    with pytest.raises(LedgerError,match="positive integer"):
        ledger.post(source_ref="payment:bad-amount",description="Bad amount",entries=[
            {"account":"cash","direction":"DEBIT","amount_minor":True},
            {"account":"revenue","direction":"CREDIT","amount_minor":1}])

def test_ledger_source_ref_cannot_be_reused_for_different_data():
    ledger=CommerceLedger(":memory:")
    ledger.post(source_ref="payment:once",description="First posting",entries=[
        {"account":"cash","direction":"DEBIT","amount_minor":100},
        {"account":"liability","direction":"CREDIT","amount_minor":100}])
    with pytest.raises(LedgerError,match="different accounting data"):
        ledger.post(source_ref="payment:once",description="Changed posting",entries=[
            {"account":"cash","direction":"DEBIT","amount_minor":200},
            {"account":"liability","direction":"CREDIT","amount_minor":200}])
