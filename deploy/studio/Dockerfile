FROM darkroom-browser:verified
USER root
COPY codex /usr/local/bin/codex
RUN ln -sf /usr/local/lib/python3.12/dist-packages/playwright/driver/node /usr/local/bin/node
COPY npm /opt/npm
RUN ln -s /opt/npm/bin/npm-cli.js /usr/local/bin/npm && node --version && npm --version && codex --version
WORKDIR /opt/ui
COPY package.json .
RUN npm install --ignore-scripts --no-audit --no-fund --cache=/opt/offline
COPY codex-code-mode-host /usr/local/bin/codex-code-mode-host
COPY --chmod=755 check-ui /usr/local/bin/check-ui
COPY session.py /opt/studio/session.py
USER 1000
WORKDIR /tmp
ENTRYPOINT ["python","-I","/opt/studio/session.py"]
