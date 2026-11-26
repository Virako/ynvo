from dataclasses import replace

from verifactu.audit import audit_registration
from verifactu.constants import InvoiceType
from verifactu.hash import compute_registration_fingerprint
from verifactu.qr import build_verification_url
from verifactu.xml_builder import (
    InvoiceData,
    PreviousInvoice,
    SoftwareInfo,
    TaxDetail,
    build_registration_xml,
)

FIRST_FINGERPRINT = compute_registration_fingerprint(
    issuer_nif="12345678Z",
    serial_number="2027/001",
    issue_date="15-07-2027",
    invoice_type="F1",
    tax_amount="21.00",
    total_amount="121.00",
    previous_fingerprint="",
    generation_timestamp="2027-07-15T12:00:00+02:00",
)
FIRST = InvoiceData(
    issuer_nif="12345678Z",
    issuer_name="Emisor",
    serial_number="2027/001",
    issue_date="15-07-2027",
    invoice_type=InvoiceType.F1,
    description="Servicios profesionales",
    recipient_name="Cliente",
    recipient_nif="B87654321",
    tax_details=[TaxDetail(tax_base="100.00", tax_rate="21", tax_amount="21.00")],
    tax_amount="21.00",
    total_amount="121.00",
    fingerprint=FIRST_FINGERPRINT,
    generation_timestamp="2027-07-15T12:00:00+02:00",
    software=SoftwareInfo(name="Productor", nif="12345678Z", software_name="ynvo"),
)
FIRST_QR = build_verification_url(
    nif="12345678Z",
    serial_number="2027/001",
    issue_date="15-07-2027",
    total_amount="121.00",
)

SECOND_FINGERPRINT = compute_registration_fingerprint(
    issuer_nif="12345678Z",
    serial_number="2027/002",
    issue_date="16-07-2027",
    invoice_type="F1",
    tax_amount="21.00",
    total_amount="121.00",
    previous_fingerprint=FIRST_FINGERPRINT,
    generation_timestamp="2027-07-16T12:00:00+02:00",
)
SECOND = replace(
    FIRST,
    serial_number="2027/002",
    issue_date="16-07-2027",
    fingerprint=SECOND_FINGERPRINT,
    generation_timestamp="2027-07-16T12:00:00+02:00",
    previous=PreviousInvoice(
        issuer_nif="12345678Z",
        serial_number="2027/001",
        issue_date="15-07-2027",
        fingerprint=FIRST_FINGERPRINT,
    ),
)
SECOND_QR = build_verification_url(
    nif="12345678Z",
    serial_number="2027/002",
    issue_date="16-07-2027",
    total_amount="121.00",
)


def test_consistent_first_record_passes():
    xml = build_registration_xml(FIRST)

    assert audit_registration(xml, previous_fingerprint="", qr_url=FIRST_QR) == []


def test_consistent_chained_record_passes():
    xml = build_registration_xml(SECOND)

    errors = audit_registration(
        xml, previous_fingerprint=FIRST_FINGERPRINT, qr_url=SECOND_QR
    )

    assert errors == []


def test_fingerprint_not_reproducible_from_xml_fails():
    xml = build_registration_xml(
        replace(FIRST, generation_timestamp="2027-07-15T10:00:00+01:00")
    )

    errors = audit_registration(xml, previous_fingerprint="", qr_url=FIRST_QR)

    assert len(errors) == 1
    assert "Huella" in errors[0]


def test_first_record_chained_to_itself_fails():
    xml = build_registration_xml(
        replace(
            FIRST,
            previous=PreviousInvoice(
                issuer_nif="12345678Z",
                serial_number="2027/001",
                issue_date="15-07-2027",
                fingerprint=FIRST_FINGERPRINT,
            ),
        )
    )

    errors = audit_registration(xml, previous_fingerprint="", qr_url=FIRST_QR)

    assert any("Encadenamiento" in error for error in errors)


def test_chained_record_marked_as_first_fails():
    xml = build_registration_xml(replace(SECOND, previous=None))

    errors = audit_registration(
        xml, previous_fingerprint=FIRST_FINGERPRINT, qr_url=SECOND_QR
    )

    assert any("Encadenamiento" in error for error in errors)


def test_qr_amount_different_from_xml_total_fails():
    qr_url = build_verification_url(
        nif="12345678Z",
        serial_number="2027/001",
        issue_date="15-07-2027",
        total_amount="106.00",
    )

    errors = audit_registration(
        build_registration_xml(FIRST), previous_fingerprint="", qr_url=qr_url
    )

    assert len(errors) == 1
    assert "QR" in errors[0]


def test_total_with_withholding_deducted_fails():
    fingerprint = compute_registration_fingerprint(
        issuer_nif="12345678Z",
        serial_number="2027/001",
        issue_date="15-07-2027",
        invoice_type="F1",
        tax_amount="21.00",
        total_amount="106.00",
        previous_fingerprint="",
        generation_timestamp="2027-07-15T12:00:00+02:00",
    )
    xml = build_registration_xml(
        replace(FIRST, total_amount="106.00", fingerprint=fingerprint)
    )
    qr_url = build_verification_url(
        nif="12345678Z",
        serial_number="2027/001",
        issue_date="15-07-2027",
        total_amount="106.00",
    )

    errors = audit_registration(xml, previous_fingerprint="", qr_url=qr_url)

    assert len(errors) == 1
    assert "ImporteTotal" in errors[0]


def test_xml_not_valid_against_xsd_fails():
    xml = build_registration_xml(replace(FIRST, recipient_nif=""))

    errors = audit_registration(xml, previous_fingerprint="", qr_url=FIRST_QR)

    assert any("XSD" in error for error in errors)
