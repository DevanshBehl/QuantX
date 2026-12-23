# QUANTX backend: the FastAPI API and every data / training script (one image for both).
# The source keeps the repository layout (/quantx/backend, /quantx/config, /quantx/ml, ...)
# because the settings resolve data, config and artifact paths from the repository root.
FROM python:3.12-slim

# libgomp1: the OpenMP runtime XGBoost needs
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/quantx/backend

WORKDIR /quantx

# Dependencies first (cached layer): the runtime ranges from pyproject.toml, held to the exact
# versions every result was produced with (requirements.lock), so saved models load unchanged.
COPY backend/pyproject.toml backend/requirements.lock backend/
RUN python - <<'PY' > /tmp/requirements.txt
import tomllib
print("\n".join(tomllib.load(open("backend/pyproject.toml", "rb"))["project"]["dependencies"]))
PY
RUN pip install -c backend/requirements.lock -r /tmp/requirements.txt

COPY backend/app backend/app
COPY config config
COPY scripts scripts
COPY ml/training ml/training
COPY ml/evaluation ml/evaluation

WORKDIR /quantx/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
