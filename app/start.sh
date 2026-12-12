#!/bin/sh
# Nutlet - entrypoint
# Writes the public page config, starts busybox httpd (background) and the collector.
D="${DATA_DIR:-/app/www/data}"
mkdir -p "$D"

# config.json: only non-secret settings the page needs
awk 'function q(s) { gsub(/\\/, "\\\\", s); gsub(/"/, "\\\"", s); return "\"" s "\"" }
BEGIN {
  e["TITLE"] = ENVIRON["TITLE"]; e["SHUTDOWN_PLAN"] = ENVIRON["SHUTDOWN_PLAN"]; e["CLIENT_NAMES"] = ENVIRON["CLIENT_NAMES"]
  w = ENVIRON["UPS_POWER_W"]; if (w !~ /^[0-9]+$/) w = 0
  tests = (ENVIRON["NUT_CMD_USER"] != "" && ENVIRON["NUT_CMD_PASS"] != "") ? "true" : "false"
  deep = tolower(ENVIRON["DEEP_TEST"]); deep = (tests == "true" && (deep == "on" || deep == "1" || deep == "true" || deep == "yes")) ? "true" : "false"
  settings = (tolower(ENVIRON["SETTINGS_UI"]) == "off") ? "false" : "true"
  host = ENVIRON["NUT_HOST"]; if (host == "") host = "127.0.0.1"
  ups = ENVIRON["UPS_NAME"]; if (ups == "") ups = "ups"
  printf "{\"title\":%s,\"power_w\":%s,\"shutdown_plan\":%s,\"client_names\":%s,\"lang\":%s,\"tests\":%s,\"host\":%s,\"ups\":%s,\"battery_charge\":%s,\"settings\":%s,\"deep_test\":%s}\n",
    q(e["TITLE"]), w, q(e["SHUTDOWN_PLAN"]), q(e["CLIENT_NAMES"]), q(ENVIRON["UI_LANG"]), tests, q(host), q(ups), q(ENVIRON["BATTERY_CHARGE"]), settings, deep
}' > "$D/config.json"

# a battery test cannot survive a restart: clear its lock and live state
rm -rf "$D/.testlock"
grep -q '"running"' "$D/test.json" 2>/dev/null && rm -f "$D/test.json"

# optional login (off by default): see cgi-bin/auth.cgi
sh /app/mkconf.sh
httpd -f -p "${PORT:-8098}" -h /app/www -c "$D/.httpd.conf" &
echo $! > "$D/.httpd.pid"
exec sh /app/collector.sh
