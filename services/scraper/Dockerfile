FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8080

WORKDIR /app

# 先裝依賴（利用 layer cache）
COPY pyproject.toml requirements.txt ./
RUN pip install -r requirements.txt

# 再複製原始碼並 editable 安裝（讓 `python -m finance_scraper.*` 找得到）
COPY --from=finance_shared /pyproject.toml /opt/finance-common/
COPY --from=finance_shared /finance_common/*.py /opt/finance-common/finance_common/
RUN pip install --no-cache-dir /opt/finance-common
COPY src ./src
RUN pip install -e .

# 內建一份預設 config；k3s 可用 ConfigMap 掛 /app/config 覆蓋，
COPY config ./config

# Non-root：k3s 若啟用 PodSecurity restricted 不會擋
RUN useradd --create-home --uid 10001 appuser \
 && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

CMD ["python", "-m", "finance_scraper.server"]
