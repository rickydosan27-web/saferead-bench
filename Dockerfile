FROM python:3.13.15-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LC_ALL=C.UTF-8
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr=5.3.0-2 tesseract-ocr-eng=1:4.1.0-2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /bench
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY saferead saferead
COPY tests tests
COPY judge.sh judge.sh
RUN useradd --create-home --uid 10001 judge && mkdir /results && chown judge:judge /results
USER judge
CMD ["sh", "judge.sh", "/results"]
