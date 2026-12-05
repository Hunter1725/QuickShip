FROM mcr.microsoft.com/playwright:v1.65.2-noble

WORKDIR /workspace/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./

CMD ["npm", "run", "test:e2e"]
