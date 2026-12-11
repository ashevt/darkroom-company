FROM mcr.microsoft.com/playwright/python@sha256:678457c4c323b981d8b4befc57b95366bb1bb6aa30057b1269f6b171e8d9975a
COPY wheels/ /tmp/wheels/
COPY requirements.lock /tmp/requirements.lock
RUN pip install --no-index --find-links /tmp/wheels --require-hashes --no-cache-dir -r /tmp/requirements.lock && rm -rf /tmp/wheels
WORKDIR /opt/darkroom
COPY --chmod=0644 factory/__init__.py factory/ledger.py factory/workers.py factory/exercise.py factory/browser_box.py /opt/darkroom/factory/
USER 1000:1000
ENTRYPOINT ["python", "-m", "factory.browser_box"]
