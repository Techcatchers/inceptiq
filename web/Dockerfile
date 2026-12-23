# syntax=docker/dockerfile:1
# Two images from one file. `dev` (docker-compose.yml) is the development server. `prod`
# (docker-compose.prod.yml) is the static site, built once, served by Caddy.
FROM node:25-alpine AS dev
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
EXPOSE 3000
CMD ["npm", "run", "dev", "--", "--hostname", "0.0.0.0"]

FROM dev AS build
COPY . .
RUN npm run build

FROM caddy:2.11-alpine AS prod
COPY --from=build /app/out /srv
