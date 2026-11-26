# invoices

Django 5.2 + Python 3.13, gestionado con uv.

## Comprobaciones (las mismas que CI)

```bash
uv sync --dev
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run lint-imports      # contratos de capas en pyproject.toml
uv run pytest
```

No hay `.python-version`: con `requires-python = ">=3.13"` uv puede elegir una
3.14 si está instalada. CI usa 3.13; para reproducirlo, `--python 3.13`.

## Imagen

- `docker build -t invoices .`; se despliega como imagen local, sin registry.
- Base y uv pineados por digest; `uv sync --locked` falla si `uv.lock` no
  casa con `pyproject.toml`: regenerar el lock antes de construir.
- `docker/entrypoint {server|migrate|collectstatic}`; gunicorn escucha en
  `unix:/app/run/gunicorn.sock`.
- La configuración va por variables de entorno (`invoices/settings.py`).

## VeriFactu

- Los registros de facturas anteriores a 2027 se generan como se emitieron
  (redondeo, hora y XML incluidos) y no se tocan: lo fija
  `ynvo/test_verifactu_2026.py`. Los arreglos aplican desde
  `VERIFACTU_FIXES_FROM_YEAR` (`ynvo/models.py`).
- Desde 2027, registrar exige `VERIFACTU_SOFTWARE_COMPANY` y
  `VERIFACTU_SOFTWARE_NIF`.
- `manage.py verifactu_audit [--year AAAA]` valida los registros guardados
  (XSD, huella, encadenamiento y QR); sale con error si alguno falla.

## Deuda técnica

En `docker/deploy.instructions.md` (despliegue y seguridad de la imagen).
