# The Silver job: the same CLI a laptop runs, as the Fargate task's entry point.
#
# Code and contracts only. No data, no credential and no account value is ever part of the image;
# the task gets its catalog and landing location from its definition, and AWS access from its role.

# The digest of the image index, so every platform resolves to the same build. The version is the
# one in .python-version; see "Renewing the pins" in docs/silver-rebuild.md.
FROM python:3.12.16-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

# Fail fast and log immediately: a buffered stdout in a scheduled task means the log arrives after
# the interesting part is over.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first, so a code change does not re-resolve them.
# constraints.txt locks what they pull in; a package it does not name, or names in another version,
# fails the build here.
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt \
    && pip freeze | diff constraints.txt -

RUN useradd --create-home --uid 10001 silver

# DuckDB reads landing from S3 through httpfs and the AWS credential chain, and assigns listings
# to census sections with spatial. Installing the three extensions here, as the user that runs
# the job, means a run never downloads one. Loading spatial once makes a missing or unloadable
# build of it fail here and not in the first run that is given census sections.
USER silver
RUN python -c "import duckdb; duckdb.sql('INSTALL httpfs'); duckdb.sql('INSTALL aws'); duckdb.sql('INSTALL spatial'); duckdb.sql('LOAD spatial')"
USER root

COPY src/ ./src/
COPY contracts/ ./contracts/
RUN chown -R silver:silver /app

USER silver
ENTRYPOINT ["python", "-m", "src.silver.rebuild"]
