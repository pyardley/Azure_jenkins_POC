FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

WORKDIR /app
COPY mcp-server/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt
COPY mcp-server/server.py mcp-server/github_client.py mcp-server/bundle.py mcp-server/check_acceptance.py mcp-server/test_redact.py mcp-server/test_paths.py mcp-server/test_bundle.py /app/
COPY pipeline/scripts/redact.py /app/redact.py
COPY pipeline/bundle-target.env /app/bundle-target.env
RUN python /app/test_redact.py && python /app/test_paths.py && python /app/test_bundle.py && python -c "import server"
USER nobody
ENTRYPOINT ["python", "-u", "/app/server.py"]
