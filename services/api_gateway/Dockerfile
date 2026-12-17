FROM nginx:1.27-alpine

ARG NGINX_CONF=services/api_gateway/nginx.conf
COPY ${NGINX_CONF} /etc/nginx/nginx.conf

EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
