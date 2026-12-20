FROM node:22-alpine3.22 AS build
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ENV VITE_API_URL=/api
RUN npm run build

FROM nginx:1.28-alpine
COPY --from=build /src/dist /usr/share/nginx/html
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/proxy_params_app /etc/nginx/proxy_params_app
COPY deploy/app-locations.conf /etc/nginx/app-locations.conf
EXPOSE 80 443
