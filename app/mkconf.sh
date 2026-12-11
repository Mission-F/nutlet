#!/bin/sh
# Nutlet - builds the httpd config used at runtime: MIME types, plus the
# optional login (one "user:md5crypt" line in $D/.auth, written by auth.cgi).
D="${DATA_DIR:-/app/www/data}"
{
  cat /app/httpd.conf
  if [ -s "$D/.auth" ]; then
    printf '/:%s\n' "$(head -n 1 "$D/.auth")"
  fi
} > "$D/.httpd.conf.tmp" && mv "$D/.httpd.conf.tmp" "$D/.httpd.conf"
