from django.core.management.base import BaseCommand, CommandError

from django_verifactu.models import InvoiceRecord
from verifactu.audit import audit_registration


class Command(BaseCommand):
    help = "Check registration records: XSD, fingerprint, chaining and QR."

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, help="Only records issued that year")

    def handle(self, *args, year=None, **options):
        last_fingerprint: dict[str, str] = {}
        checked = passed = 0
        for record in InvoiceRecord.objects.get_queryset().chain_ordered():
            expected_previous = last_fingerprint.get(record.issuer_nif, "")
            last_fingerprint[record.issuer_nif] = record.fingerprint
            if record.operation_type != "alta":
                continue
            if year and record.issue_date.year != year:
                continue

            checked += 1
            errors = audit_registration(
                record.xml_content.encode(),
                previous_fingerprint=expected_previous,
                qr_url=record.qr_url,
            )
            if record.previous_fingerprint != expected_previous:
                errors.append("previous_fingerprint does not match the chain")
            for error in errors:
                self.stdout.write(f"{record.serial_number}: {error}")
            passed += not errors

        summary = f"{passed}/{checked} records pass"
        if passed != checked:
            raise CommandError(summary)
        self.stdout.write(summary)
