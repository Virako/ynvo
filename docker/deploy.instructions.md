## Deuda técnica

### Excluir backups y ficheros locales del contexto de build

- **Severidad**: alta
- **Tamaño**: XS
- **Tipo**: seguridad

`.dockerignore` solo excluye `*.sqlite3`, así que `COPY . /app` mete en la
imagen copias de BD con otro sufijo (`*.sqlite3.bck*`), volcados `*.json`,
`.coverage`, `htmlcov/`, cachés y cualquier venv que no se llame `.venv`.

**Estrategia recomendada**: pasar `.dockerignore` a lista blanca (`*` y luego
`!manage.py`, `!invoices/`, `!ynvo/`, `!verifactu/`, `!django_verifactu/`,
`!docker/`, `!pyproject.toml`, `!uv.lock`), reconstruir y comprobar con
`docker run --rm invoices find /app -maxdepth 1` que solo queda lo necesario.

### Defaults inseguros en settings

- **Severidad**: media
- **Tamaño**: XS
- **Tipo**: seguridad

`SECRET_KEY` tiene como default `"example"` y `DEBUG` es `True` si no se
define la variable: si producción no las define, arranca con debug activo y
una clave conocida. Igual con PostgreSQL: `DB_USER`/`DB_PASSWORD` caen a
`"invoices"` y `DB_HOST` a `localhost`, así que un `.env` incompleto arranca
con credenciales triviales o falla sin decir qué falta.

**Estrategia recomendada**: sin default para `SECRET_KEY` (fallar al
arrancar si falta) y `DEBUG` a `False` por defecto, ajustando el entorno local.
Exigir `DB_USER`, `DB_PASSWORD` y `DB_HOST` cuando `DB_ENGINE` sea PostgreSQL.

### Ejecutar el contenedor como usuario sin privilegios

- **Severidad**: media
- **Tamaño**: S
- **Tipo**: seguridad

El `Dockerfile` no declara `USER`, así que gunicorn corre como root dentro
del contenedor.

**Estrategia recomendada**: crear un usuario de sistema, darle propiedad
de `/app` (incluido `/app/run`, donde vive el socket de gunicorn) y añadir
`USER`; comprobar que el proxy del host puede seguir leyendo el socket.
