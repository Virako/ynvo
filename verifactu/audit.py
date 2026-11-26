from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from lxml import etree

from verifactu.hash import compute_registration_fingerprint
from verifactu.xml_builder import NS_SF, validate_xml


def _sf(*tags: str) -> str:
    return "/".join(f"{{{NS_SF}}}{tag}" for tag in tags)


def audit_registration(
    xml: bytes, *, previous_fingerprint: str, qr_url: str
) -> list[str]:
    errors = [f"XSD: {error}" for error in validate_xml(xml)]

    alta = etree.fromstring(xml).find(f".//{_sf('RegistroAlta')}")
    if alta is None:
        return [*errors, "RegistroAlta not found"]
    issuer_nif = alta.findtext(_sf("IDFactura", "IDEmisorFactura"), "")
    serial_number = alta.findtext(_sf("IDFactura", "NumSerieFactura"), "")
    issue_date = alta.findtext(_sf("IDFactura", "FechaExpedicionFactura"), "")
    tax_amount = alta.findtext(_sf("CuotaTotal"), "0")
    total_amount = alta.findtext(_sf("ImporteTotal"), "0")
    chained = alta.findtext(_sf("Encadenamiento", "RegistroAnterior", "Huella"), "")

    recomputed = compute_registration_fingerprint(
        issuer_nif=issuer_nif,
        serial_number=serial_number,
        issue_date=issue_date,
        invoice_type=alta.findtext(_sf("TipoFactura"), ""),
        tax_amount=tax_amount,
        total_amount=total_amount,
        previous_fingerprint=chained,
        generation_timestamp=alta.findtext(_sf("FechaHoraHusoGenRegistro"), ""),
    )
    if recomputed != alta.findtext(_sf("Huella"), ""):
        errors.append("Huella cannot be reproduced from the XML data")

    if chained != previous_fingerprint:
        errors.append(
            f"Encadenamiento points to {chained or 'PrimerRegistro'}, "
            f"expected {previous_fingerprint or 'PrimerRegistro'}"
        )

    breakdown_total = sum(
        (
            Decimal(detail.findtext(_sf("BaseImponibleOimporteNoSujeto"), "0"))
            + Decimal(detail.findtext(_sf("CuotaRepercutida"), "0"))
            + Decimal(detail.findtext(_sf("CuotaRecargoEquivalencia"), "0"))
            for detail in alta.iterfind(_sf("Desglose", "DetalleDesglose"))
        ),
        Decimal("0"),
    )
    if Decimal(total_amount) != breakdown_total:
        errors.append(
            f"ImporteTotal {total_amount} is not base + cuota {breakdown_total}"
        )

    qr = {key: values[0] for key, values in parse_qs(urlparse(qr_url).query).items()}
    expected_qr = {"nif": issuer_nif, "numserie": serial_number, "fecha": issue_date}
    for key, expected in expected_qr.items():
        if qr.get(key) != expected:
            errors.append(f"QR {key} {qr.get(key)} differs from XML {expected}")
    if Decimal(qr.get("importe", "NaN")) != Decimal(total_amount):
        errors.append(
            f"QR importe {qr.get('importe')} differs from ImporteTotal {total_amount}"
        )

    return errors
