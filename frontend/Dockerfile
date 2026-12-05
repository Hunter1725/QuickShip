FROM node:22-bookworm-slim AS build

WORKDIR /workspace/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
ARG VITE_ORDERING_API_BASE_URL=/api/v1
ARG VITE_PAYMENT_API_BASE_URL=/payment-api/api/v1
ARG VITE_WORKFLOW_API_BASE_URL=/workflow
ARG VITE_SHOW_DEV_CONTROLS=false
ENV VITE_ORDERING_API_BASE_URL=${VITE_ORDERING_API_BASE_URL} \
    VITE_PAYMENT_API_BASE_URL=${VITE_PAYMENT_API_BASE_URL} \
    VITE_WORKFLOW_API_BASE_URL=${VITE_WORKFLOW_API_BASE_URL} \
    VITE_SHOW_DEV_CONTROLS=${VITE_SHOW_DEV_CONTROLS}
RUN npm run build

FROM nginxinc/nginx-unprivileged:alpine AS runtime
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /workspace/frontend/dist /usr/share/nginx/html
EXPOSE 8080
