FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG GHOSTSCAN_API_PROXY_TARGET
ARG NEXT_PUBLIC_API_URL=/api/v1
ARG NEXT_PUBLIC_PREVIEW_AUTH_HEADER=false
ENV GHOSTSCAN_API_PROXY_TARGET=${GHOSTSCAN_API_PROXY_TARGET}
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
ENV NEXT_PUBLIC_PREVIEW_AUTH_HEADER=${NEXT_PUBLIC_PREVIEW_AUTH_HEADER}
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=builder --chown=node:node /app/public ./public
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
