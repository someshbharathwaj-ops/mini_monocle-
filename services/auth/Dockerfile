FROM node:22-alpine

WORKDIR /app

COPY services/auth/package.json ./
RUN npm install --omit=dev --no-audit --no-fund

COPY services/auth/index.js ./

EXPOSE 8004
CMD ["node", "index.js"]
