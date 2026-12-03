FROM python:3.12-slim-bookworm

WORKDIR /app
COPY mcp-server/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY mcp-server/server.py mcp-server/github_client.py mcp-server/bundle.py mcp-server/check_acceptance.py mcp-server/test_redact.py mcp-server/test_paths.py mcp-server/test_bundle.py /app/
COPY pipeline/scripts/redact.py /app/redact.py
COPY pipeline/bundle-target.env /app/bundle-target.env
RUN python /app/test_redact.py && python /app/test_paths.py && python /app/test_bundle.py && python -c "import server"
USER nobody
ENTRYPOINT ["python", "-u", "/app/server.py"]
