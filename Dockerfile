# Nutlet - a tiny web dashboard for NUT (Network UPS Tools)
# Only busybox: sh + nc + awk collect the data, busybox httpd serves it,
# the browser draws the gauges and charts.
FROM busybox:stable

LABEL org.opencontainers.image.title="Nutlet" \
      org.opencontainers.image.description="Tiny (~1 MB RAM) web dashboard for NUT UPS servers" \
      org.opencontainers.image.source="https://github.com/Mission-F/nutlet" \
      org.opencontainers.image.licenses="MIT"

COPY app /app
RUN chmod 755 /app/start.sh /app/collector.sh /app/www/cgi-bin/test.cgi \
 && chmod -R a+rX /app \
 && rm -f /app/www/data/.gitkeep \
 && mkdir -p /app/www/data \
 && chown 65534:65534 /app/www/data

USER 65534:65534
EXPOSE 8098
VOLUME /app/www/data
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD wget -q -O /dev/null http://127.0.0.1:${PORT:-8098}/data/now.json || exit 1
CMD ["sh", "/app/start.sh"]
