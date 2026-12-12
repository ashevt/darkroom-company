FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
LABEL exe.dev/login-user="exedev"
ENV PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/usr/bin/chromium \
    NODE_PATH=/usr/local/lib/node_modules \
    HOME=/home/exedev
RUN apt-get update && apt-get install -y --no-install-recommends \
        bash ca-certificates chromium-headless-shell curl fonts-liberation git gh openssh-client \
        procps python3 python3-venv ripgrep unzip xz-utils \
    && ln -s /usr/bin/chromium-headless-shell /usr/bin/chromium \
    && rm -rf /var/lib/apt/lists/* \
    && usermod -l exedev -m -d /home/exedev -s /bin/bash node && groupmod -n exedev node
RUN HOME=/root npm install -g --no-fund --no-audit --ignore-scripts \
        @openai/codex@0.177.1 pnpm@10.32.1 playwright@1.60.0 typescript@5.9.3 \
    && rm -rf /root/.npm
USER exedev
WORKDIR /home/exedev
RUN node -v && codex --version && pnpm -v && playwright --version && tsc -v

# Codex filters NODE_PATH. Workspace scripts still resolve modules through
# the home directory, with per-project dependencies taking precedence.
USER root
RUN ln -s /usr/local/lib/node_modules /home/exedev/node_modules
RUN HOME=/root npm install -g --no-fund --no-audit --ignore-scripts jsdom@27.4.0 \
    && rm -rf /root/.npm
COPY --chmod=755 check.sh /usr/local/bin/check-engineering
USER exedev
RUN env -u NODE_PATH check-engineering
CMD ["sleep","infinity"]
