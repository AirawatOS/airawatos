# P1 prospective shadow-validation runner. No network at runtime: run with --network none.
FROM python:3.12-slim

# Pinned (requirements.txt) to the cp312 stack verified by tools/compat_check.py. Binary wheels only, nothing built.
# Changing a pin needs a dated protocol note and a rerun of tests/ and tools/compat_check.py before P1 starts.
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.txt && rm /tmp/requirements.txt \
 && groupadd --gid 10001 p1 && useradd --uid 10001 --gid p1 --no-create-home --shell /usr/sbin/nologin p1

WORKDIR /app
COPY p1runner/ /app/p1runner/
COPY score.py run.sh /app/
RUN chmod 0555 /app/run.sh && chmod -R a-w /app

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 IN_DIR=/in OUT_DIR=/out
USER 10001:10001
ENTRYPOINT ["/app/run.sh"]
