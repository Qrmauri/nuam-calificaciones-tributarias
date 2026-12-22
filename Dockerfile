FROM python:3.14.7-slim-bookworm@sha256:82bc3c539b8813ada9d68c63b40158fa002f7f33de9bf3312a3dfdc0620dff56

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 nuam \
    && useradd --uid 10001 --gid nuam --no-create-home nuam
COPY --chown=10001:10001 . .
RUN DJANGO_SECRET_KEY="collectstatic-solo-construccion-$(python -c 'import secrets; print(secrets.token_urlsafe(48))')" \
    python manage.py collectstatic --noinput \
    && chown -R 10001:10001 staticfiles
USER 10001:10001
EXPOSE 8000
# Con hilos, una conexión que el navegador abre y no usa se cierra sin ocupar un proceso ni devolver un 500.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--worker-class", "gthread", "--threads", "8", "--access-logfile", "-", "--error-logfile", "-"]
