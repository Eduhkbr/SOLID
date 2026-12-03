# Ferramenta de testes separada das imagens Java da aula.
# Node LTS e Newman fixados; npm ci respeita versões/integridades do lockfile.
FROM node:24-alpine@sha256:116b800c3754b440ee0aa3ed2f20f5bf3d99a554bfd9adeea09ea8017f6e85f5
WORKDIR /opt/runner
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund \
    && npm cache clean --force
USER node
WORKDIR /etc/newman
ENTRYPOINT ["/opt/runner/node_modules/.bin/newman"]
