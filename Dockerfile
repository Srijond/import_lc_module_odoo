FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PGSSLMODE=require \
    ODOO_DATA_DIR=/var/lib/odoo

# System dependencies for Odoo 20 + wkhtmltopdf (for QWeb PDF reports)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    build-essential \
    python3 \
    python3-dev \
    python3-pip \
    python3-venv \
    libpq-dev \
    libxml2-dev \
    libxslt1-dev \
    libldap2-dev \
    libsasl2-dev \
    libssl-dev \
    libffi-dev \
    libjpeg-dev \
    zlib1g-dev \
    libfreetype6-dev \
    liblcms2-dev \
    libwebp-dev \
    postgresql-client \
    wkhtmltopdf \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Clone Odoo 20.0 core
RUN git clone --depth 1 --branch 20.0 https://github.com/odoo/odoo.git /opt/odoo

# Install Python dependencies in an isolated venv
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip setuptools wheel \
    && /opt/venv/bin/pip install --no-cache-dir -r /opt/odoo/requirements.txt

# Copy custom lc_flow module
COPY . /opt/custom_addons/lc_flow

# Create non-root user (UID 1000 for Hugging Face Spaces compatibility)
RUN id -u 1000 >/dev/null 2>&1 || useradd -m -u 1000 -s /bin/bash odoo \
    && mkdir -p /var/lib/odoo /opt/custom_addons \
    && chown -R 1000:1000 /var/lib/odoo /opt/custom_addons

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

USER 1000

EXPOSE 7860

ENTRYPOINT ["/entrypoint.sh"]
