from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from lxml import etree

from verifactu.hash import compute_registration_fingerprint
from ynvo.factories import FeeFactory, InvoiceFactory, TransmitterFactory
from ynvo.services import register_invoice

# Records issued before 2027 must keep being generated exactly as they were in
# production, rounding and timestamp quirks included.

SUMMER_2026 = datetime(2026, 7, 15, 10, 0, 0, tzinfo=UTC)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("price", "tax", "total"),
    [
        (100.5, 21.105, 106.53),
        (103.5, 21.735, 109.71000000000001),
        (103.75, 21.787499999999998, 109.975),
    ],
)
def test_2026_totals_stay_unrounded_floats(price, tax, total):
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        invoice = InvoiceFactory.create(tax=21, reverse_tax=15)
    FeeFactory(invoice=invoice, price=price, amount=1.0)

    assert invoice.get_totals() == [
        ["subtotal", "Subtotal", price],
        ["tax", "IVA (21%)", tax],
        ["reverse-tax", "IRPF (15%)", price * (15 / 100)],
        ["total", "TOTAL", total],
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("price", "hash_tax", "stored_tax", "hash_total", "stored_total"),
    [
        (100.5, "21.10", "21.11", "106.53", "106.53"),
        (103.5, "21.74", "21.73", "109.71", "109.71"),
        (103.75, "21.79", "21.79", "109.98", "109.97"),
    ],
)
def test_2026_registration_keeps_mismatched_rounding(
    price, hash_tax, stored_tax, hash_total, stored_total
):
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        invoice = InvoiceFactory.create(invo_from=transmitter, tax=21, reverse_tax=15)
        FeeFactory(invoice=invoice, price=price, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert record.tax_amount == Decimal(stored_tax)
    assert record.total_amount == Decimal(stored_total)
    assert record.fingerprint == compute_registration_fingerprint(
        issuer_nif="12345678Z",
        serial_number=invoice.number_wadobo(),
        issue_date="15-07-2026",
        invoice_type="F1",
        tax_amount=hash_tax,
        total_amount=hash_total,
        previous_fingerprint="",
        generation_timestamp="2026-07-15T10:00:00+01:00",
    )
    assert f"importe={hash_total}" in record.qr_url
    assert root.xpath("//*[local-name()='CuotaTotal']/text()") == [stored_tax]
    assert root.xpath("//*[local-name()='ImporteTotal']/text()") == [stored_total]


@pytest.mark.django_db
def test_2026_timestamp_is_utc_labelled_plus_one():
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        invoice = InvoiceFactory.create()
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert root.xpath("//*[local-name()='FechaHoraHusoGenRegistro']/text()") == [
        "2026-07-15T10:00:00+01:00"
    ]


@pytest.mark.django_db
def test_2026_xml_chains_to_its_own_fingerprint():
    transmitter = TransmitterFactory()
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        first = InvoiceFactory.create(invo_from=transmitter)
        FeeFactory(invoice=first, price=100.0, amount=1.0)
        first_record = register_invoice(first)
        second = InvoiceFactory.create(invo_from=transmitter)
        FeeFactory(invoice=second, price=200.0, amount=1.0)
        second_record = register_invoice(second)
    first_root = etree.fromstring(first_record.xml_content.encode())
    second_root = etree.fromstring(second_record.xml_content.encode())

    assert second_record.previous_fingerprint == first_record.fingerprint
    assert first_root.xpath("//*[local-name()='PrimerRegistro']") == []
    assert second_root.xpath("//*[local-name()='Huella']/text()") == [
        second_record.fingerprint,
        second_record.fingerprint,
    ]


@pytest.mark.django_db
def test_2026_xml_ignores_the_current_software_settings(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "B12345674"
    settings.VERIFACTU_SOFTWARE_NAME = "otro"
    settings.VERIFACTU_SOFTWARE_VERSION = "2.0"
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        invoice = InvoiceFactory.create(invo_from=transmitter)
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert root.xpath("//*[local-name()='NombreRazon']/text()") == []
    assert root.xpath("//*[local-name()='NIF']/text()") == ["12345678Z"]
    assert root.xpath("//*[local-name()='NombreSistemaInformatico']/text()") == ["ynvo"]
    assert root.xpath("//*[local-name()='Version']/text()") == ["1.0"]
