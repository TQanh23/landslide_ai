# m16_4 (artifacts/decisions/m16_4_plan.md section 4): one image for the loader and the test dashboard.
# Experimental prototype on a local machine; no operational claim. Pinned base image; digest in m16_4_environment.json.
FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Only what the dashboard and the db code import: the core versions of the .venv used by m16_1/m16_2, then the
# pinned extras 'dashboard' and 'db' of pyproject.toml (the heavy research dependencies are not needed here).
COPY pyproject.toml ./
RUN pip install pandas==3.0.2 numpy==2.4.4 pyarrow==25.0.1 PyYAML==6.0.3 pytest==9.1.1 \
 && python -c "import tomllib; e = tomllib.load(open('pyproject.toml', 'rb'))['project']['optional-dependencies']; print('\n'.join(e['dashboard'] + e['db']))" > /tmp/extras.txt \
 && pip install -r /tmp/extras.txt

# Allow-list in .dockerignore: src/, db/, config/, .streamlit/, tests/conftest.py, tests/db/, CLAUDE.md.
# artifacts/ (the m16_1 pack, the reports) is mounted read-only by docker-compose.yml.
COPY . .
EXPOSE 8501
