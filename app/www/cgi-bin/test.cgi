#!/bin/sh
# Nutlet - battery test endpoint (busybox httpd CGI)
# Starts a short battery test, follows it and returns a verdict as JSON.
# Allowed: ?quick (~10 s), ?minute (60 s), ?stop. Nothing else, POST only.
# Needs NUT_CMD_USER / NUT_CMD_PASS: a NUT user allowed only these instcmds.
D=/app/www/data
H="${NUT_HOST:-127.0.0.1}"; P="${NUT_PORT:-3493}"; U="${UPS_NAME:-ups}"

out() {
  printf 'Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n%s\n' "$1"
  exit 0
}
[ "$REQUEST_METHOD" = "POST" ] || out '{"ok":false,"code":"method"}'
# JSON content type: a plain cross-site form cannot send it (CSRF guard)
case "$CONTENT_TYPE" in application/json*) ;; *) out '{"ok":false,"code":"method"}' ;; esac
case "$QUERY_STRING" in
  quick)  CMD="test.battery.start.quick"; MAX=45 ;;
  minute) CMD="test.battery.start 60";    MAX=110 ;;
  stop)   CMD="test.battery.stop";        MAX=0 ;;
  *) out '{"ok":false,"code":"notallowed"}' ;;
esac
[ -n "$NUT_CMD_USER" ] && [ -n "$NUT_CMD_PASS" ] || out '{"ok":false,"code":"nouser"}'

vars() { printf 'LIST VAR %s\nLOGOUT\n' "$U" | nc -w 5 "$H" "$P" 2>/dev/null; }
# prints: status|battery.voltage|battery.voltage.nominal|battery.voltage.low|battery.voltage.high
pick() {
  awk '/^VAR /{q=index($0,"\""); v=substr($0,q+1); sub(/"$/,"",v); V[$3]=v}
       END{printf "%s|%s|%s|%s|%s\n", V["ups.status"], V["battery.voltage"], V["battery.voltage.nominal"], V["battery.voltage.low"], V["battery.voltage.high"]}'
}
# prints the server's answer to INSTCMD (or the first error)
send() {
  printf 'USERNAME %s\nPASSWORD %s\nINSTCMD %s %s\nLOGOUT\n' "$NUT_CMD_USER" "$NUT_CMD_PASS" "$U" "$CMD" \
    | nc -w 5 "$H" "$P" 2>/dev/null | awk 'NR<=3 && /^ERR/{print; exit} NR==3{print}'
}
clean() { printf '%s' "$1" | tr -cd 'A-Za-z0-9 ._-'; }

if [ "$QUERY_STRING" = "stop" ]; then
  r=$(send)
  case "$r" in OK*) out '{"ok":true,"code":"stopsent"}' ;; *) out "{\"ok\":false,\"code\":\"refused\",\"detail\":\"$(clean "$r")\"}" ;; esac
fi

# one test at a time
now=$(date +%s)
if ! mkdir "$D/.testlock" 2>/dev/null; then
  t=$(cat "$D/.testlock/ts" 2>/dev/null || echo 0)
  [ $((now - t)) -lt 180 ] && out '{"ok":false,"code":"busy"}'
fi
echo "$now" > "$D/.testlock/ts"
trap 'rm -rf "$D/.testlock"' EXIT

base=$(vars | pick)
case "$base" in ""|"|"*) out '{"ok":false,"code":"nonut"}' ;; esac
case "${base%%|*}" in *OB*|*LB*) out '{"ok":false,"code":"onbattery"}' ;; esac

r=$(send)
case "$r" in
  OK*) ;;
  *) out "{\"ok\":false,\"code\":\"refused\",\"detail\":\"$(clean "${r:-no answer}")\"}" ;;
esac

start=$(date +%s)
samples="$base"
seen=0; quiet=0
while :; do
  sleep 2
  s=$(vars | pick)
  [ -n "$s" ] && samples="$samples
$s"
  case "${s%%|*}" in *CAL*|*OB*) seen=1; quiet=0 ;; *) quiet=$((quiet + 1)) ;; esac
  el=$(( $(date +%s) - start ))
  # done: test ran and ended 4 s ago, or never started within 20 s, or timeout
  if [ $seen = 1 ] && [ $quiet -ge 2 ]; then break; fi
  if [ $seen = 0 ] && [ $el -ge 20 ]; then break; fi
  if [ $el -ge $MAX ]; then break; fi
done
dur=$(( $(date +%s) - start ))

# verdict: ko (LB/RB seen), unknown (UPS never reported the test),
# warn (voltage fell into the lowest 25% between low and high), ok
res=$(printf '%s\n' "$samples" | awk -F'|' -v seen="$seen" '
  function tot(x) { x += 0; return (x < 3 && nom > 20) ? x * nom / 2 : x }
  NR == 1 { nom = $3 + 0; low = $4 + 0; high = $5 + 0; v0 = tot($2); vmin = v0 }
  { if ($2 != "") { v = tot($2); if (v < vmin) vmin = v }
    if ($1 ~ /LB/) lb = 1; if ($1 ~ /RB/) rb = 1 }
  END {
    warn = (high > low) ? low + (high - low) * 0.25 : 0
    if (rb)        { verdict = "ko";      code = "rb" }
    else if (lb)   { verdict = "ko";      code = "lb" }
    else if (!seen){ verdict = "unknown"; code = "nostart" }
    else if (low > 0 && vmin < warn) { verdict = "warn"; code = "low" }
    else           { verdict = "ok";      code = "good" }
    printf "%s %s %.1f %.1f %.1f", verdict, code, v0, vmin, low
  }')
set -- $res
printf '%s,%s,%s,%s,%s,%s,%s\n' "$start" "$QUERY_STRING" "$1" "$3" "$4" "$dur" "$2" >> "$D/tests.csv"
out "{\"ok\":true,\"kind\":\"$QUERY_STRING\",\"verdict\":\"$1\",\"code\":\"$2\",\"v0\":$3,\"vmin\":$4,\"vlow\":$5,\"duration\":$dur,\"ts\":$start}"
