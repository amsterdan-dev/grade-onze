FROM node:26.15.1-bookworm-slim@sha256:91800df00693b328158b9ed5ed77eb28d63afdba500fed37789eed57dc17e214 AS base
WORKDIR /app/web
ENV PATH="/app/web/node_modules/.bin:$PATH"
RUN chown node:node /app/web
USER node

FROM base AS deps
COPY --chown=node:node web/package.json web/package-lock.json ./
# Bootstrap the local CLI from the same lock. Run outside the tree replaced by npm ci.
RUN --mount=type=cache,id=grade-onze-npm,target=/home/node/.npm,uid=1000,gid=1000 \
    npm ci --ignore-scripts --no-audit --no-fund && mv node_modules /tmp/node_modules && \
    /tmp/node_modules/.bin/vp install --frozen-lockfile && rm -rf /tmp/node_modules

FROM deps AS dev
COPY --chown=node:node web/ ./
CMD ["vp","dev","--host","0.0.0.0"]

FROM mcr.microsoft.com/playwright:v1.66.1-noble@sha256:6e51ecafc37cbc4a35e851b5610767561f89e7f0de7d2e91032b74a24f854199 AS browser
WORKDIR /app/web
# Source changes should not copy the entire Playwright dependency tree again.
COPY --from=deps --chown=pwuser:pwuser /app/web/node_modules ./node_modules
COPY --chown=pwuser:pwuser web/ ./
USER pwuser
ENV PATH="/app/web/node_modules/.bin:$PATH"
CMD ["playwright","test"]

FROM dev AS build
RUN vp build

FROM node:26.15.1-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS runtime
RUN apk add --no-cache busybox=1.38.0-r13 busybox-binsh=1.38.0-r13 ssl_client=1.38.0-r13 && \
    rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
WORKDIR /app/web
USER node
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3000
COPY --from=build /app/web/.output ./.output
CMD ["node", ".output/server/index.mjs"]
