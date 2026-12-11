FROM mcr.microsoft.com/playwright/python@sha256:678457c4c323b981d8b4befc57b95366bb1bb6aa30057b1269f6b171e8d9975a
RUN --mount=type=bind,source=.,target=/src,readonly \
    pip install --no-index --find-links /src/wheels --require-hashes --no-cache-dir -r /src/requirements.lock \
    && install -d -m 0755 /opt/darkroom/factory \
    && install -m 0644 /src/factory/*.py /opt/darkroom/factory/
ENV PYTHONPATH=/opt/darkroom
USER 1000:1000
ENTRYPOINT ["python", "-m", "factory.browser_box"]
