FROM node:22-alpine

WORKDIR /app

COPY services/product/package.json ./
RUN npm install --omit=dev --no-audit --no-fund

COPY services/product/index.js ./

EXPOSE 8005
CMD ["node", "index.js"]
