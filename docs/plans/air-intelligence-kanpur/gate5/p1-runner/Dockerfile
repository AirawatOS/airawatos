# P1 prospective shadow-validation runner. No network at runtime: run with --network none.
FROM python:3.12-slim

# Pinned to the versions the replay and tests were run with. If a pin has no wheel for 3.12 when the image is built,
# change it only by a dated protocol note and rerun tests/ inside the image before P1 starts.
RUN pip install --no-cache-dir numpy==2.5.5 pandas==3.1.2 \
 && groupadd --gid 10001 p1 && useradd --uid 10001 --gid p1 --no-create-home --shell /usr/sbin/nologin p1

WORKDIR /app
COPY p1runner/ /app/p1runner/
COPY score.py run.sh /app/
RUN chmod 0555 /app/run.sh && chmod -R a-w /app

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 IN_DIR=/in OUT_DIR=/out
USER 10001:10001
ENTRYPOINT ["/app/run.sh"]
