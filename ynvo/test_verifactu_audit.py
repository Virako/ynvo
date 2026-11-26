from datetime import UTC, datetime
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command

from ynvo.factories import ClientFactory, FeeFactory, InvoiceFactory, TransmitterFactory
from ynvo.services import register_invoice


@pytest.mark.django_db
def test_audit_passes_for_records_issued_from_2027(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(vat="12345678Z")
    now = datetime(2027, 7, 15, 10, 0, 0, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=now):
        for price in (100.5, 103.5):
            invoice = InvoiceFactory.create(
                invo_from=transmitter,
                invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
            )
            FeeFactory(invoice=invoice, price=price, amount=1.0)
            register_invoice(invoice)
    out = StringIO()

    call_command("verifactu_audit", year=2027, stdout=out)

    assert "2/2 records pass" in out.getvalue()


@pytest.mark.django_db
def test_audit_fails_for_records_issued_in_2026():
    transmitter = TransmitterFactory(vat="12345678Z")
    now = datetime(2026, 7, 15, 10, 0, 0, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=now):
        invoice = InvoiceFactory.create(invo_from=transmitter)
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    out = StringIO()

    with pytest.raises(CommandError, match="0/1 records pass"):
        call_command("verifactu_audit", year=2026, stdout=out)

    assert f"{record.serial_number}: Encadenamiento" in out.getvalue()
