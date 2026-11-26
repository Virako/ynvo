from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from lxml import etree

from django_verifactu.models import InvoiceRecord
from verifactu.audit import audit_registration
from ynvo.factories import ClientFactory, FeeFactory, InvoiceFactory, TransmitterFactory
from ynvo.services import register_invoice

SUMMER_2026 = datetime(2026, 7, 15, 10, 0, 0, tzinfo=UTC)
WINTER_2027 = datetime(2027, 1, 15, 10, 0, 0, tzinfo=UTC)
SUMMER_2027 = datetime(2027, 7, 15, 10, 0, 0, tzinfo=UTC)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("price", "subtotal", "tax", "invoice_total", "withholding", "to_pay"),
    [
        (100.5, "100.50", "21.11", "121.61", "15.08", "106.53"),
        (103.5, "103.50", "21.74", "125.24", "15.53", "109.71"),
        (103.75, "103.75", "21.79", "125.54", "15.56", "109.98"),
    ],
)
def test_2027_totals_are_rounded_once_half_up(
    price, subtotal, tax, invoice_total, withholding, to_pay
):
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create(tax=21, reverse_tax=15)
    FeeFactory(invoice=invoice, price=price, amount=1.0)

    assert invoice.get_totals() == [
        ["subtotal", "Subtotal", Decimal(subtotal)],
        ["tax", "IVA (21%)", Decimal(tax)],
        ["invoice-total", "Total factura", Decimal(invoice_total)],
        ["reverse-tax", "IRPF (15%)", Decimal(withholding)],
        ["total", "Total a pagar", Decimal(to_pay)],
    ]


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("price", "tax", "invoice_total"),
    [
        (100.5, "21.11", "121.61"),
        (103.5, "21.74", "125.24"),
        (103.75, "21.79", "125.54"),
    ],
)
def test_2027_registration_uses_the_same_amounts_everywhere(
    settings, price, tax, invoice_total
):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
            tax=21,
            reverse_tax=15,
        )
        FeeFactory(invoice=invoice, price=price, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert record.tax_amount == Decimal(tax)
    assert record.total_amount == Decimal(invoice_total)
    assert f"importe={invoice_total}" in record.qr_url
    assert root.xpath("//*[local-name()='CuotaTotal']/text()") == [tax]
    assert root.xpath("//*[local-name()='ImporteTotal']/text()") == [invoice_total]
    assert (
        audit_registration(
            record.xml_content.encode(),
            previous_fingerprint=record.previous_fingerprint,
            qr_url=record.qr_url,
        )
        == []
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (WINTER_2027, "2027-01-15T11:00:00+01:00"),
        (SUMMER_2027, "2027-07-15T12:00:00+02:00"),
    ],
)
def test_2027_timestamp_is_local_time_with_its_offset(settings, now, expected):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=now):
        invoice = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
        )
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert root.xpath("//*[local-name()='FechaHoraHusoGenRegistro']/text()") == [
        expected
    ]
    assert (
        audit_registration(
            record.xml_content.encode(),
            previous_fingerprint=record.previous_fingerprint,
            qr_url=record.qr_url,
        )
        == []
    )


@pytest.mark.django_db
def test_2027_first_record_of_the_chain_is_marked_as_first(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
        )
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert root.xpath("//*[local-name()='PrimerRegistro']/text()") == ["S"]
    assert root.xpath("//*[local-name()='RegistroAnterior']") == []


@pytest.mark.django_db
def test_2027_records_chain_to_the_previous_record_across_years(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        last_2026 = InvoiceFactory.create(invo_from=transmitter)
        FeeFactory(invoice=last_2026, price=100.0, amount=1.0)
        last_2026_record = register_invoice(last_2026)
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        first_2027 = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
        )
        FeeFactory(invoice=first_2027, price=100.0, amount=1.0)
        first_2027_record = register_invoice(first_2027)
        second_2027 = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(transmitter=transmitter, vat="B87654321"),
        )
        FeeFactory(invoice=second_2027, price=200.0, amount=1.0)
        second_2027_record = register_invoice(second_2027)
    previous_xpath = (
        "//*[local-name()='RegistroAnterior']/*[local-name()='Huella']/text()"
    )

    assert etree.fromstring(first_2027_record.xml_content.encode()).xpath(
        previous_xpath
    ) == [last_2026_record.fingerprint]
    assert etree.fromstring(second_2027_record.xml_content.encode()).xpath(
        previous_xpath
    ) == [first_2027_record.fingerprint]
    assert (
        audit_registration(
            second_2027_record.xml_content.encode(),
            previous_fingerprint=first_2027_record.fingerprint,
            qr_url=second_2027_record.qr_url,
        )
        == []
    )


@pytest.mark.django_db
def test_2027_xml_identifies_issuer_and_recipient(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = "Productor"
    settings.VERIFACTU_SOFTWARE_NIF = "12345678Z"
    transmitter = TransmitterFactory(name="Emisor", vat="12345678Z")
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create(
            invo_from=transmitter,
            invo_to=ClientFactory(
                transmitter=transmitter, name="Cliente", vat="B87654321"
            ),
        )
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)
        record = register_invoice(invoice)
    root = etree.fromstring(record.xml_content.encode())

    assert root.xpath(
        "//*[local-name()='ObligadoEmision']/*[local-name()='NombreRazon']/text()"
    ) == ["Emisor"]
    assert root.xpath("//*[local-name()='NombreRazonEmisor']/text()") == ["Emisor"]
    assert root.xpath(
        "//*[local-name()='IDDestinatario']/*[local-name()='NombreRazon']/text()"
    ) == ["Cliente"]
    assert root.xpath(
        "//*[local-name()='IDDestinatario']/*[local-name()='NIF']/text()"
    ) == ["B87654321"]
    assert root.xpath(
        "//*[local-name()='SistemaInformatico']/*[local-name()='NombreRazon']/text()"
    ) == ["Productor"]


@pytest.mark.django_db
def test_2027_registration_requires_the_software_identity(settings):
    settings.VERIFACTU_SOFTWARE_COMPANY = ""
    settings.VERIFACTU_SOFTWARE_NIF = ""
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create()
        FeeFactory(invoice=invoice, price=100.0, amount=1.0)

        with pytest.raises(ImproperlyConfigured):
            register_invoice(invoice)

    assert InvoiceRecord.objects.count() == 0


@pytest.mark.django_db
def test_2027_invoice_prints_invoice_total_and_total_to_pay(client):
    with patch("django.utils.timezone.now", return_value=SUMMER_2027):
        invoice = InvoiceFactory.create(tax=21, reverse_tax=15)
    FeeFactory(invoice=invoice, price=100.5, amount=1.0)
    client.force_login(invoice.invo_from.user)

    response = client.get(reverse("ynvo_view", args=[invoice.year, invoice.number]))

    assert response.status_code == 200
    assert "Total factura" in response.content.decode()
    assert "121,61" in response.content.decode()
    assert "Total a pagar" in response.content.decode()
    assert "106,53" in response.content.decode()


@pytest.mark.django_db
def test_2026_invoice_keeps_printing_a_single_total(client):
    with patch("django.utils.timezone.now", return_value=SUMMER_2026):
        invoice = InvoiceFactory.create(tax=21, reverse_tax=15)
    FeeFactory(invoice=invoice, price=100.5, amount=1.0)
    client.force_login(invoice.invo_from.user)

    response = client.get(reverse("ynvo_view", args=[invoice.year, invoice.number]))

    assert response.status_code == 200
    assert "Total factura" not in response.content.decode()
    assert "Total a pagar" not in response.content.decode()
    assert "106,53" in response.content.decode()
