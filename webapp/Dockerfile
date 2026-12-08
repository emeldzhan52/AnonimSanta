# syntax=docker/dockerfile:1

# --- Сборка Mini App в статику ---
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# --- Caddy: HTTPS, статика и прокси на backend ---
FROM caddy:2-alpine
COPY --from=build /app/dist /srv
