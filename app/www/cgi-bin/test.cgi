#!/bin/sh
# Nutlet - battery test endpoint (busybox httpd CGI)
# Starts a battery test and follows it in the background. Progress and the
# result go to data/test.json; finished tests are added to data/tests.csv.
# Allowed, POST with a JSON content type only:
#   ?quick  ~10 s            ?minute  60 s            ?long  10 min
#   ?deep   until the UPS reports low battery: only with DEEP_TEST=on
#           and the body {"confirm":"DEEP"}
#   ?stop
# quick/minute/long stop early if the voltage reaches a safety threshold.
# Needs NUT_CMD_USER / NUT_CMD_PASS: a NUT user allowed only these instcmds.
D="${DATA_DIR:-/app/www/data}"
H="${NUT_HOST:-127.0.0.1}"; P="${NUT_PORT:-3493}"; U="${UPS_NAME:-ups}"
L="$D/.testlock"

out() {
  printf 'Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n\r\n%s\n' "$1"
  exit 0
}
[ "$REQUEST_METHOD" = "POST" ] || out '{"ok":false,"code":"method"}'
# JSON content type: a plain cross-site form cannot send it (CSRF guard)
case "$CONTENT_TYPE" in application/json*) ;; *) out '{"ok":false,"code":"method"}' ;; esac
KIND="$QUERY_STRING"; INT=2
case "$KIND" in
  quick)  CMD="test.battery.start.quick"; LEN=10;  MAX=45 ;;
  minute) CMD="test.battery.start 60";    LEN=60;  MAX=110 ;;
  long)   CMD="test.battery.start 600";   LEN=600; MAX=690 ;;
  deep)   CMD="test.battery.start.deep";  LEN=0;   MAX="${DEEP_TEST_MAX:-43200}"; INT=5 ;;
  stop)   CMD="test.battery.stop" ;;
  *) out '{"ok":false,"code":"notallowed"}' ;;
esac
[ -n "$NUT_CMD_USER" ] && [ -n "$NUT_CMD_PASS" ] || out '{"ok":false,"code":"nouser"}'
if [ "$KIND" = "deep" ]; then
  case "$(printf '%s' "$DEEP_TEST" | tr 'A-Z' 'a-z')" in on|1|true|yes) ;; *) out '{"ok":false,"code":"nodeep"}' ;; esac
  case "$MAX" in ''|*[!0-9]*) MAX=43200 ;; esac
  n="${CONTENT_LENGTH:-0}"; case "$n" in ''|*[!0-9]*) n=0 ;; esac; [ "$n" -gt 200 ] && n=200
  body=$(head -c "$n")
  case "$body" in *'"confirm"'*'"DEEP"'*) ;; *) out '{"ok":false,"code":"confirm"}' ;; esac
fi

vars() { printf 'LIST VAR %s\nLOGOUT\n' "$U" | nc -w 5 "$H" "$P" 2>/dev/null; }
# prints: status|battery.voltage|battery.voltage.nominal|battery.voltage.low|battery.voltage.high
pick() {
  awk '/^VAR /{q=index($0,"\""); v=substr($0,q+1); sub(/"$/,"",v); V[$3]=v}
       END{printf "%s|%s|%s|%s|%s\n", V["ups.status"], V["battery.voltage"], V["battery.voltage.nominal"], V["battery.voltage.low"], V["battery.voltage.high"]}'
}
# prints the server's answer to INSTCMD (or the first error)
send() {
  printf 'USERNAME %s\nPASSWORD %s\nINSTCMD %s %s\nLOGOUT\n' "$NUT_CMD_USER" "$NUT_CMD_PASS" "$U" "$1" \
    | nc -w 5 "$H" "$P" 2>/dev/null | awk 'NR<=3 && /^ERR/{print; exit} NR==3{print}'
}
clean() { printf '%s' "$1" | tr -cd 'A-Za-z0-9 ._-'; }

if [ "$KIND" = "stop" ]; then
  [ -d "$L" ] && : > "$L/stop"
  r=$(send "$CMD")
  case "$r" in OK*) out '{"ok":true,"code":"stopsent"}' ;; *) out "{\"ok\":false,\"code\":\"refused\",\"detail\":\"$(clean "$r")\"}" ;; esac
fi

# one test at a time; a lock older than its test's limit is stale
now=$(date +%s)
if ! mkdir "$L" 2>/dev/null; then
  set -- $(cat "$L/ts" 2>/dev/null); t="${1:-0}"; m="${2:-180}"
  [ $((now - t)) -lt $((m + 60)) ] && out '{"ok":false,"code":"busy"}'
  rm -rf "$L"; mkdir "$L" 2>/dev/null || out '{"ok":false,"code":"busy"}'
fi
echo "$now $MAX" > "$L/ts"
fail() { rm -rf "$L"; out "$1"; }

base=$(vars | pick)
case "$base" in ""|"|"*) fail '{"ok":false,"code":"nonut"}' ;; esac
case "${base%%|*}" in *OB*|*LB*) fail '{"ok":false,"code":"onbattery"}' ;; esac

# total voltage at rest, low-battery threshold, early-stop threshold (not for deep)
# (some drivers report volts per cell: x * nominal / 2 gives the total)
set -- $(printf '%s\n' "$base" | awk -F'|' -v kind="$KIND" '{
  nom = $3 + 0; low = $4 + 0; high = $5 + 0; v = $2 + 0; if (v < 3 && nom > 20) v = v * nom / 2
  s = 0
  if (kind != "deep") {
    if (nom > 20) s = nom * 0.95; else if (high > low && low > 0) s = low + (high - low) * 0.25
    if (low > 0 && s > 0 && s < low * 1.05) s = low * 1.05
  }
  printf "%.1f %.1f %.1f %.1f %s", v, low, high, s, nom + 0 }')
V0=$1; VLOW=$2; VHIGH=$3; STOPV=$4; NOM=$5

r=$(send "$CMD")
case "$r" in
  OK*) ;;
  *) fail "{\"ok\":false,\"code\":\"refused\",\"detail\":\"$(clean "${r:-no answer}")\"}" ;;
esac
start=$(date +%s)

put() { printf '%s\n' "$1" > "$D/test.json.tmp" && mv -f "$D/test.json.tmp" "$D/test.json"; }
running() {
  put "{\"state\":\"running\",\"kind\":\"$KIND\",\"ts\":$start,\"len\":$LEN,\"el\":$1,\"v0\":$V0,\"v\":$2,\"vmin\":$3,\"stopv\":$STOPV,\"vlow\":$VLOW,\"upd\":$(date +%s)}"
}

monitor() {
  v=$V0; vmin=$V0; seen=0; quiet=0; lb=0; rb=0; why=""; el=0
  while :; do
    # every 2 s at first, then every $INT s (5 s for the hours-long deep test)
    if [ $el -lt 30 ]; then sleep 2; else sleep $INT; fi
    el=$(( $(date +%s) - start ))
    s=$(vars | pick)
    case "$s" in
      ""|"|"*) ;;
      *)
        set -- $(printf '%s\n' "$s" | awk -F'|' -v nom="$NOM" -v pv="$v" -v pm="$vmin" -v sv="$STOPV" '{
          v = pv; if ($2 != "") { v = $2 + 0; if (v < 3 && nom > 20) v = v * nom / 2 }
          m = (v < pm) ? v : pm
          printf "%.1f %.1f %d %d %d %d", v, m, ($1 ~ /CAL|OB/), ($1 ~ /LB/), ($1 ~ /RB/), (sv > 0 && v < sv) }')
        v=$1; vmin=$2
        if [ "$3" = 1 ]; then seen=1; quiet=0; else quiet=$((quiet + 1)); fi
        [ "$4" = 1 ] && lb=1; [ "$5" = 1 ] && rb=1
        if [ "$6" = 1 ] && [ $seen = 1 ] && [ -z "$why" ]; then why=autostop; send test.battery.stop >/dev/null; fi
        ;;
    esac
    [ -z "$why" ] && [ -f "$L/stop" ] && why=stopped
    running $el $v $vmin
    # done: test ran and ended, or never started within 20 s, or past the limit
    if [ $seen = 1 ] && [ $quiet -ge 2 ]; then break; fi
    if [ $seen = 0 ] && [ $el -ge 20 ]; then break; fi
    if [ $el -ge $MAX ]; then [ -z "$why" ] && why=timeout; send test.battery.stop >/dev/null; break; fi
  done
  dur=$(( $(date +%s) - start ))

  # verdict and reason
  set -- $(awk -v k="$KIND" -v seen=$seen -v lb=$lb -v rb=$rb -v why="$why" -v vmin="$vmin" -v low="$VLOW" -v high="$VHIGH" -v dur=$dur 'BEGIN {
    warn = (high > low) ? low + (high - low) * 0.25 : 0
    if (rb)                 r = "ko rb"
    else if (!seen)         r = (why == "stopped") ? "ok stopped" : "unknown nostart"
    else if (k == "deep") {
      if (why == "stopped") r = "ok stopped"
      else if (why == "timeout") r = "ok timeout"
      else if (dur < 600)   r = "warn deepshort"
      else                  r = "ok deep"
    }
    else if (lb)            r = "ko lb"
    else if (why == "autostop") r = "warn autostop"
    else if (low > 0 && vmin < warn) r = "warn low"
    else if (why == "stopped") r = "ok stopped"
    else                    r = "ok good"
    print r }')
  verdict=$1; code=$2
  printf '%s,%s,%s,%s,%s,%s,%s\n' "$start" "$KIND" "$verdict" "$V0" "$vmin" "$dur" "$code" >> "$D/tests.csv"
  put "{\"state\":\"done\",\"kind\":\"$KIND\",\"ts\":$start,\"verdict\":\"$verdict\",\"code\":\"$code\",\"v0\":$V0,\"vmin\":$vmin,\"vlow\":$VLOW,\"duration\":$dur,\"upd\":$(date +%s)}"
  rm -rf "$L"
}

running 0 $V0 $V0
# follow the test after this request has been answered
( trap '' HUP; monitor ) </dev/null >/dev/null 2>&1 &
out "{\"ok\":true,\"started\":true,\"kind\":\"$KIND\",\"ts\":$start}"
