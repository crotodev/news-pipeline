FROM node:24-alpine AS build
WORKDIR /ui
COPY apps/analytics-web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY apps/analytics-web/ ./
RUN npm run build

FROM nginx:stable-alpine
COPY --from=build /ui/dist/ /usr/share/nginx/html/
COPY infra/analytics/nginx.conf /etc/nginx/templates/default.conf.template
ENV NGINX_ENVSUBST_FILTER=^ANALYTICS_BANNER$
EXPOSE 8080
