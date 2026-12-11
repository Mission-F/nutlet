#!/bin/sh
# Nutlet - optional login (busybox httpd Basic auth). Off by default.
# GET  -> {"enabled":bool,"user":"name"}
# POST (Content-Type: application/json) {"enabled":true,"user":"<base64>","pass":"<base64>"}
#      or {"enabled":false}. The password is stored only as an MD5-crypt hash.
# Locked out? Delete .auth from the data folder and restart the container.
# SETTINGS_UI=off disables this endpoint.
D=/app/www/data
out() {
  printf 'Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n%s\n' "$1"
  exit 0
}
[ "$(echo "$SETTINGS_UI" | tr A-Z a-z)" = "off" ] && out '{"ok":false,"code":"disabled"}'

if [ "$REQUEST_METHOD" = "GET" ]; then
  if [ -s "$D/.auth" ]; then out "{\"enabled\":true,\"user\":\"$(head -n 1 "$D/.auth" | cut -d: -f1)\"}"; fi
  out '{"enabled":false,"user":""}'
fi
[ "$REQUEST_METHOD" = "POST" ] || out '{"ok":false,"code":"method"}'
# JSON content type: a plain cross-site form cannot send it (CSRF guard)
case "$CONTENT_TYPE" in application/json*) ;; *) out '{"ok":false,"code":"method"}' ;; esac

body=$(head -c "${CONTENT_LENGTH:-0}" | head -c 2048)
field() { printf '%s' "$body" | sed -n "s|.*\"$1\" *: *\"\([A-Za-z0-9+/=]*\)\".*|\1|p"; }

reload() {
  sh /app/mkconf.sh
  pid=$(cat "$D/.httpd.pid" 2>/dev/null)
  [ -n "$pid" ] && ( sleep 1; kill -HUP "$pid" ) >/dev/null 2>&1 &
}

case "$body" in
  *'"enabled":false'*|*'"enabled": false'*)
    rm -f "$D/.auth"; reload; out '{"ok":true,"code":"off"}' ;;
esac

user=$(field user | base64 -d 2>/dev/null)
pass=$(field pass | base64 -d 2>/dev/null)
printf '%s' "$user" | grep -qE '^[A-Za-z0-9._-]{1,32}$' || out '{"ok":false,"code":"baduser"}'
[ ${#pass} -ge 6 ] && [ ${#pass} -le 128 ] || out '{"ok":false,"code":"badpass"}'
hash=$(httpd -m "$pass" 2>/dev/null)
case "$hash" in '$1$'*) ;; *) out '{"ok":false,"code":"nohash"}' ;; esac
umask 077
printf '%s:%s\n' "$user" "$hash" > "$D/.auth.tmp" && mv "$D/.auth.tmp" "$D/.auth"
reload
out '{"ok":true,"code":"on"}'
