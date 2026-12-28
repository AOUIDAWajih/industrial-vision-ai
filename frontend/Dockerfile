# syntax=docker/dockerfile:1
# Development image: dependencies are installed in the image (never on the Windows
# bind mount). docker-compose mounts the source and keeps node_modules in a volume.
FROM node:24-alpine AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]
