#!/bin/sh
# Nutlet - collector
# Reads the UPS from a NUT server (plain-text protocol, read-only) and writes
# small static files that the browser turns into gauges and charts.
# Uses busybox only: sh, nc, awk, date, mv, tail, wc, sleep.

NUT_HOST="${NUT_HOST:-127.0.0.1}"
NUT_PORT="${NUT_PORT:-3493}"
UPS="${UPS_NAME:-ups}"
INTERVAL="${INTERVAL:-10}"      # seconds between reads
HIST_EVERY="${HIST_EVERY:-3}"   # one history row every N reads (30 s)
HIST_MAX="${HIST_MAX:-20160}"   # history rows kept (7 days at 30 s)
EVT_MAX="${EVT_MAX:-1000}"      # events kept
D="${DATA_DIR:-/app/www/data}"

mkdir -p "$D"
[ -f "$D/history.csv" ] || : > "$D/history.csv"
[ -f "$D/events.csv" ] || : > "$D/events.csv"

query() {
  printf 'LIST VAR %s\nLIST CLIENT %s\nLIST CMD %s\nLOGOUT\n' "$UPS" "$UPS" "$UPS" \
    | nc -w 5 "$NUT_HOST" "$NUT_PORT" 2>/dev/null
}

# Turns the NUT answer into now.json + metrics.txt (Prometheus)
# and prints the history row: ts,vin,vout,load,charge,temp,freq,vbat,status
parse() {
  awk -v ts="$1" -v J="$D/now.tmp" -v M="$D/metrics.tmp" -v H="$NUT_HOST" -v U="$UPS" '
  function esc(s) { gsub(/\\/, "\\\\", s); gsub(/"/, "\\\"", s); gsub(/\t/, " ", s); return s }
  /^VAR / {
    q = index($0, "\""); name = $3; val = substr($0, q + 1); sub(/"$/, "", val); gsub(/\\"/, "\"", val)
    nv++; vn[nv] = name; vv[nv] = val; V[name] = val; next
  }
  /^CLIENT / { ncl++; cl[ncl] = $3; next }
  /^CMD /    { ncm++; cm[ncm] = $3; next }
  END {
    printf "{\"ts\":%s,\"ok\":%s,\"host\":\"%s\",\"ups\":\"%s\",\"vars\":{", ts, (nv > 0 ? "true" : "false"), esc(H), esc(U) > J
    for (i = 1; i <= nv; i++) printf "%s\"%s\":\"%s\"", (i > 1 ? "," : ""), esc(vn[i]), esc(vv[i]) > J
    printf "},\"clients\":[" > J
    for (i = 1; i <= ncl; i++) printf "%s\"%s\"", (i > 1 ? "," : ""), esc(cl[i]) > J
    printf "],\"commands\":[" > J
    for (i = 1; i <= ncm; i++) printf "%s\"%s\"", (i > 1 ? "," : ""), esc(cm[i]) > J
    printf "]}\n" > J
    close(J)

    printf "# UPS %s@%s\nups_up %d\n", U, H, (nv > 0 ? 1 : 0) > M
    for (i = 1; i <= nv; i++) if (vv[i] ~ /^-?[0-9]+(\.[0-9]+)?$/) {
      m = vn[i]; gsub(/[^a-zA-Z0-9]/, "_", m); printf "ups_%s %s\n", m, vv[i] > M
    }
    if (nv > 0) printf "ups_status{status=\"%s\"} 1\n", esc(V["ups.status"]) > M
    close(M)

    if (nv > 0)
      printf "%s,%s,%s,%s,%s,%s,%s,%s,%s\n", ts, V["input.voltage"], V["output.voltage"], V["ups.load"],
        V["battery.charge"], V["ups.temperature"], V["input.frequency"], V["battery.voltage"], V["ups.status"]
  }'
}

prev=""
i=0
while :; do
  now=$(date +%s)
  line=$(query | parse "$now")
  mv -f "$D/now.tmp" "$D/now.json" 2>/dev/null
  mv -f "$D/metrics.tmp" "$D/metrics.txt" 2>/dev/null

  if [ -n "$line" ]; then st="${line##*,}"; else st="COMMLOST"; fi
  changed=0
  if [ "$st" != "$prev" ]; then
    printf '%s,%s,%s\n' "$now" "$prev" "$st" >> "$D/events.csv"
    prev="$st"; changed=1
  fi

  if [ -n "$line" ] && { [ $((i % HIST_EVERY)) -eq 0 ] || [ "$changed" = 1 ]; }; then
    printf '%s\n' "$line" >> "$D/history.csv"
  fi

  i=$((i + 1))
  if [ $((i % 360)) -eq 0 ]; then
    n=$(wc -l < "$D/history.csv")
    if [ "$n" -gt "$HIST_MAX" ]; then
      tail -n "$HIST_MAX" "$D/history.csv" > "$D/history.tmp" && mv -f "$D/history.tmp" "$D/history.csv"
    fi
    n=$(wc -l < "$D/events.csv")
    if [ "$n" -gt "$EVT_MAX" ]; then
      tail -n "$EVT_MAX" "$D/events.csv" > "$D/events.tmp" && mv -f "$D/events.tmp" "$D/events.csv"
    fi
  fi
  sleep "$INTERVAL"
done
