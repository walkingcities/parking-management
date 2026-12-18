FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
    && groupadd -g 10001 parking && useradd --no-create-home -u 10001 -g parking parking
COPY . .
RUN DATA_DIR=/tmp/build-only python manage.py collectstatic --noinput
ENV PORT=8000 DATA_DIR=/var/lib/parking
EXPOSE 8000
ENTRYPOINT ["python", "ops/entrypoint.py"]
CMD ["serve"]
