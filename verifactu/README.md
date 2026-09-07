# verifactu

Librería Python pura para cumplimiento de VeriFactu (Real Decreto 1007/2023).
Sin dependencias de frameworks.

## ¿Qué es VeriFactu?

VeriFactu es el sistema de verificación de facturas establecido por el
Real Decreto 1007/2023 y desarrollado por la Orden HAC/1177/2024.
Obliga a que el software de facturación garantice la integridad, trazabilidad
e inmutabilidad de los registros fiscales.

### Plazos de obligatoriedad

- **Sociedades (IS):** 1 de enero de 2027
- **Autónomos (IRPF):** 1 de julio de 2027

### Modalidades

Existen dos modalidades de cumplimiento:

- **VeriFactu (envío automático):** El software envía los registros a la AEAT
  automáticamente por SOAP con certificado digital (mutual TLS). Requiere
  almacenar el certificado del emisor en el servidor.

- **No VeriFactu (sin envío automático):** El software genera todo lo necesario
  (cadena de hashes, QR, XML) pero no envía automáticamente a la AEAT.
  El contribuyente puede enviar los registros más tarde por la sede electrónica
  de la AEAT usando su certificado digital del navegador. Esta modalidad es
  más sencilla para autónomos con pocas facturas.

Ambas modalidades requieren cumplir los mismos requisitos técnicos de integridad.
La diferencia es solo si el envío a AEAT es automático o manual.

**Actualmente este proyecto opera en modo No VeriFactu.** El cliente SOAP
(`aeat_client.py`) está implementado y testeado para cuando se quiera activar
el envío automático.

### Requisitos técnicos

1. **Cadena de integridad (hash):** Cada factura genera un fingerprint SHA-256
   que incluye los datos de la factura y el fingerprint de la factura anterior,
   formando una cadena inmutable. Si se altera cualquier registro, la cadena
   se rompe.

2. **Código QR:** Cada factura debe incluir un código QR con una URL de
   verificación de la AEAT, permitiendo a cualquiera comprobar la validez
   del registro.

3. **XML según XSD de la AEAT:** Los registros se generan en formato XML
   siguiendo los esquemas XSD oficiales publicados por la AEAT
   (`SuministroLR` / `RegFactuSistemaFacturacion`).

4. **Inmutabilidad:** Una vez registrada una factura, no se puede modificar.
   Solo se puede anular mediante un registro de anulación (`RegistroAnulacion`).

### Concatenación del fingerprint (Orden HAC/1177/2024)

**Alta (RegistroAlta):**
```
IDEmisorFactura=valor&NumSerieFactura=valor&FechaExpedicionFactura=valor&
TipoFactura=valor&CuotaTotal=valor&ImporteTotal=valor&
Huella=valor&FechaHoraHusoGenRegistro=valor
```

**Anulación (RegistroAnulacion):**
```
IDEmisorFacturaAnulada=valor&NumSerieFacturaAnulada=valor&
FechaExpedicionFacturaAnulada=valor&Huella=valor&
FechaHoraHusoGenRegistro=valor
```

Formato: `campo=valor` separados por `&` (sin URL-encoding).
SHA-256 sobre la cadena en UTF-8. Resultado en hexadecimal mayúsculas.
Para el primer registro de la cadena, `Huella` queda vacío (pero el campo se incluye).

## Módulos

- `hash.py` — Cálculo del fingerprint SHA-256 según Orden HAC/1177/2024.
  Dos funciones: `compute_registration_fingerprint()` (alta) y
  `compute_cancellation_fingerprint()` (anulación), con nombres de campo
  diferentes según el tipo de registro.
- `constants.py` — Tipos de factura (StrEnum), URLs de la AEAT y constantes del algoritmo.
- `qr.py` — Generación de código QR con URL de verificación de la AEAT.
- `xml_builder.py` — Generación de XML (`RegistroAlta` y `RegistroAnulacion`)
  y validación contra los XSD oficiales de la AEAT.
- `aeat_client.py` — Cliente SOAP para el envío de registros a la AEAT
  (mutual TLS, SOAP 1.1, parseo de respuesta, conversión PFX→PEM).
- `schemas/` — XSD oficiales de la AEAT (SuministroLR, SuministroInformacion,
  RespuestaSuministro) más `xmldsig-core-schema.xsd` de W3C, que
  SuministroInformacion importa. El `schemaLocation` de ese import apunta al
  fichero local en vez de a w3.org para validar sin red (lxml ≥ 6 no descarga
  esquemas por HTTP).

## Uso

```python
from verifactu.hash import compute_registration_fingerprint

fingerprint = compute_registration_fingerprint(
    issuer_nif="B12345678",
    serial_number="FAC-2027-001",
    issue_date="01-01-2027",
    invoice_type="F1",
    tax_amount="210.00",
    total_amount="1210.00",
    previous_fingerprint="",  # vacío para la primera factura de la cadena
    generation_timestamp="2027-01-01T10:00:00+01:00",
)
```

## Django integration: `django_verifactu`

The `django_verifactu` app provides Django persistence for VeriFactu records:

- **`InvoiceRecord` model** — Stores fingerprint chain, AEAT responses, QR URLs,
  amendment/rejection fields, and submission status.
- **`InvoiceRecordManager`** — QuerySet methods: `pending()`, `by_issuer()`,
  `chain_ordered()`, `last_fingerprint()`.
- **Read-only admin** — All fields are readonly; records cannot be added or
  deleted from the admin.

The `ynvo` app integrates via `ynvo/services.py`:

- `register_invoice(invoice)` — Creates an InvoiceRecord, computes fingerprint
  and QR URL, and links it to the invoice.
- `cancel_invoice_record(invoice)` — Creates a cancellation record.
- `submit_to_aeat(record)` — Builds XML, sends via SOAP, and applies the response.

## Tests

```bash
uv run pytest verifactu/           # pure Python library
uv run pytest django_verifactu/    # Django model/manager
uv run pytest ynvo/test_services.py  # service integration (mocks)
```
