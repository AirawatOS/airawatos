# sim-systems — simulated enterprise systems (ADR-0161). Dependency-free stdlib service. DEVELOPMENT/STAGING ONLY.
FROM python:3.12-slim
WORKDIR /app
COPY app.py /app/app.py
COPY systems /app/systems
ENV PORT=8120 DATA_DIR=/data
EXPOSE 8120
CMD ["python", "app.py"]
