#!/usr/bin/env bash
set -euo pipefail

PYTHON_BIN="/opt/venv/bin/python"
ODOO_BIN="/opt/odoo/odoo-bin"
ADDONS_PATH="/opt/odoo/addons,/opt/custom_addons"
PORT="${PORT:-7860}"

if [ -z "${DATABASE_URL:-}" ] && [ -z "${DB_HOST:-}" ]; then
    echo "================================================================"
    echo "ERROR: DATABASE_URL is not set!"
    echo "Add DATABASE_URL from Neon.tech in Hugging Face Space Secrets."
    echo "Example: postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require"
    echo "================================================================"
    exit 1
fi

if [ -n "${DATABASE_URL:-}" ]; then
    eval "$($PYTHON_BIN - <<'EOF'
import os
from urllib.parse import urlparse, parse_qs

url = urlparse(os.environ["DATABASE_URL"])
qs = parse_qs(url.query)
print(f'export DB_HOST="{url.hostname or ""}"')
print(f'export DB_PORT="{url.port or 5432}"')
print(f'export DB_USER="{url.username or ""}"')
print(f'export DB_PASSWORD="{url.password or ""}"')
print(f'export DB_NAME="{(url.path or "/neondb").lstrip("/")}"')
sslmode = qs.get("sslmode", ["require"])[0]
print(f'export PGSSLMODE="{sslmode}"')
EOF
)"
fi

export PGSSLMODE="${PGSSLMODE:-require}"
DB_PORT="${DB_PORT:-5432}"

echo "Checking database '${DB_NAME}' at '${DB_HOST}:${DB_PORT}'..."

IS_INITIALIZED="$($PYTHON_BIN - <<'EOF'
import os
import psycopg2

conn = psycopg2.connect(
    host=os.environ["DB_HOST"],
    port=int(os.environ.get("DB_PORT", 5432)),
    user=os.environ["DB_USER"],
    password=os.environ["DB_PASSWORD"],
    dbname=os.environ["DB_NAME"],
    sslmode=os.environ.get("PGSSLMODE", "require"),
)
cur = conn.cursor()
cur.execute("""
    SELECT EXISTS (
        SELECT FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'ir_module_module'
    );
""")
exists = cur.fetchone()[0]
if exists:
    cur.execute("SELECT state FROM ir_module_module WHERE name = 'lc_flow';")
    row = cur.fetchone()
    print("INSTALLED" if row and row[0] == "installed" else "NEED_INSTALL")
else:
    print("EMPTY")
cur.close()
conn.close()
EOF
)"

COMMON_ARGS=(
    --addons-path="${ADDONS_PATH}"
    -d "${DB_NAME}"
    -r "${DB_USER}"
    -w "${DB_PASSWORD}"
    --db_host="${DB_HOST}"
    --db_port="${DB_PORT}"
    --data-dir="${ODOO_DATA_DIR:-/var/lib/odoo}"
    --without-demo=True
)

if [ "$IS_INITIALIZED" = "EMPTY" ]; then
    echo "Fresh database detected. Installing Odoo base + lc_flow..."
    "$PYTHON_BIN" "$ODOO_BIN" "${COMMON_ARGS[@]}" -i base,lc_flow --stop-after-init
elif [ "$IS_INITIALIZED" = "NEED_INSTALL" ]; then
    echo "Installing lc_flow on existing Odoo database..."
    "$PYTHON_BIN" "$ODOO_BIN" "${COMMON_ARGS[@]}" -i lc_flow --stop-after-init
elif [ "${AUTO_UPGRADE_LC_FLOW:-false}" = "true" ]; then
    echo "Upgrading lc_flow..."
    "$PYTHON_BIN" "$ODOO_BIN" "${COMMON_ARGS[@]}" -u lc_flow --stop-after-init
fi

echo "Starting Odoo 20 on port ${PORT}..."
exec "$PYTHON_BIN" "$ODOO_BIN" "${COMMON_ARGS[@]}" \
    --http-port="${PORT}" \
    --db-filter="^${DB_NAME}$" \
    --proxy-mode \
    --workers=0 \
    --no-database-list
