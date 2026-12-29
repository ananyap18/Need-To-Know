# The hosted Keycloak (Render's free plan: 512 MB, sleeps when idle). Build from infra/keycloak/:
#   docker build -t ntk-keycloak .
# Production mode, prebuilt for Postgres (its own `keycloak` database on Neon), so a wake skips
# the build step. The hosted realm is imported on the first start only; after that it lives in
# the database (a later import skips a realm that exists).
FROM quay.io/keycloak/keycloak:26.8.3@sha256:d4b6ba7b426d96b94d4b47d631d6eaa435c86a4857785491522aec92c51bc222 AS build
ENV KC_DB=postgres \
    KC_HEALTH_ENABLED=true \
    KC_HTTP_MANAGEMENT_HEALTH_ENABLED=false
RUN /opt/keycloak/bin/kc.sh build

FROM quay.io/keycloak/keycloak:26.8.3@sha256:d4b6ba7b426d96b94d4b47d631d6eaa435c86a4857785491522aec92c51bc222
COPY --from=build /opt/keycloak/ /opt/keycloak/
COPY hosted/acme-realm.json /opt/keycloak/data/import/acme-realm.json
# Behind Render's TLS proxy: plain HTTP inside, the public https address in tokens.
# Health is served on the main port (Render checks only that one): /health/ready.
# One instance only: a local cache, not the default cluster. Clustered, it looked for peers
# every 5 seconds (JGroups warnings) and started slower. (The failed first sign-ins after a
# wake were the web app's 10 s token timeout instead: frontend/src/lib/oidc.ts.)
ENV KC_CACHE=local \
    KC_HTTP_ENABLED=true \
    KC_HTTP_PORT=8080 \
    KC_PROXY_HEADERS=xforwarded \
    MALLOC_ARENA_MAX=2 \
    JAVA_OPTS_KC_HEAP="-Xms64m -Xmx256m" \
    JAVA_OPTS_APPEND="-XX:MaxMetaspaceSize=192m -XX:ReservedCodeCacheSize=64m -Xss512k -XX:TieredStopAtLevel=1"
# Memory, measured at 512 MB and 0.1 CPU like Render's free plan: with Keycloak's default
# (70% of RAM for the heap) Java grew past 500 MB; with these limits it holds at about 420 MB.
# A wake (tables and realm already on Neon) takes about 3 minutes at that CPU.
EXPOSE 8080
ENTRYPOINT ["/opt/keycloak/bin/kc.sh", "start", "--optimized", "--import-realm"]
