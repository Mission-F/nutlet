<p align="center"><img src="docs/nutlet-icon.svg" width="96" alt="Nutlet icon"></p>

<h1 align="center">Nutlet</h1>

**A tiny, good-looking web dashboard for your UPS, built on [NUT (Network UPS Tools)](https://networkupstools.org/).**
It uses about **1 MB of RAM**. The page and its charts are drawn by your browser, not by the server.

*[Leggi in italiano](README.it.md)*

![Nutlet, dark theme](docs/overview.jpg)

![Nutlet, light theme](docs/overview-light.jpg)

## The idea: light *and* complete

Nutlet was built around two goals that usually pull in opposite directions:

1. **Lightness.** A UPS monitor runs 24/7 on the same box it protects, so it should cost practically nothing: about 1 MB of RAM, no runtime, no database, no build step.
2. **Completeness.** Being small is not an excuse to show less. Every variable your UPS reports is there, along with:
   - history and charts;
   - events;
   - the shutdown plan;
   - connected clients;
   - a battery test that gives a clear answer;
   - an interface you can understand without knowing NUT.

The trick is to split the work. The server only collects numbers, and your browser does the drawing.

## Why

Most NUT web interfaces need Node.js, Python, PHP or a database, which means 100+ MB of RAM just to show a handful of numbers.
Nutlet is just **busybox**:

- `nc` and `awk` read the NUT server every 10 seconds;
- they write a few small static files: the current state as JSON, plus history and events as CSV;
- `busybox httpd` serves those files;
- your browser draws everything else: gauges, charts, tooltips, light/dark theme.

The result is a ~4 MB image (busybox included). On TrueNAS SCALE the container uses about **1.2 MiB of RAM** and 0% CPU.

## Features

| What you see | Details |
|---|---|
| **Status at a glance** | On mains, on battery, battery test, low battery, bypass, overload, replace battery, lost contact. All in plain words, with a big icon and a colored banner. |
| **Live power flow** | An isometric scene in the style of modern home-battery apps. The UPS tower has its battery glowing inside, to its charge level. Mains comes in from the left and the server rack sits on the right. Thin lines carry light in the direction of the energy, each in its own color: mains cyan, load blue, battery green when charging and amber when it feeds the load. If mains fails, its line turns red and the battery takes over. Minimal labels show the live values, and the scene tints to match the state. |
| **Key figures** | Battery charge, load (with estimated watts), internal temperature, in large type with a progress bar. On Megatec/Q1 UPSes (`nutdrv_qx`, `blazer_*`), whose reported charge is unreliable, the charge is estimated from the battery voltage. |
| **Tiles** | Input and output voltage with deviation from nominal, frequency, power, battery voltage, runtime. |
| **Charts** | Voltages, load, battery (charge + voltage), temperature + frequency. Ranges: 1 h / 6 h / 24 h / 3 / 7 days, hover tooltips, on-battery periods highlighted. |
| **Automatic shutdown plan** | Shows which machine shuts down after how long on battery, with a live countdown during an outage. |
| **Events** | Log of every status change: power failures, returns, lost contact. |
| **Connected computers** | NUT clients currently logged in (the ones that will receive the shutdown order). |
| **All UPS data** | Every NUT variable, grouped and translated, searchable. |
| **Battery test** *(optional)* | Quick (~10 s), 1-minute and 10-minute tests with live voltage, an automatic safety stop and a clear **Battery OK / Keep an eye on it / Problem** verdict. An optional deep test measures the real runtime, behind a confirmation. History included. |
| **Optional login** | Off by default. The ⚙ button lets you set a username and password (see below). |
| **Extras** | English / Italian (automatic), refined light and dark themes, mobile friendly, Prometheus metrics at `/data/metrics.txt`. |

![Power outage](docs/outage.jpg)

*During an outage: mains crossed out, battery → UPS → load, shutdown countdown running.*

![Charts](docs/charts.jpg)

## Quick start (Docker Compose)

You need a running NUT server (`upsd`) that accepts connections from the network.
That is the case on TrueNAS, Synology, OpenMediaVault, Proxmox, a Raspberry Pi with NUT… Then:

```yaml
services:
  nutlet:
    image: ghcr.io/mission-f/nutlet:latest
    ports:
      - "8098:8098"
    environment:
      NUT_HOST: "192.168.1.10"   # where upsd runs
      UPS_NAME: "ups"            # name of the UPS on that server
    volumes:
      - nutlet-data:/app/www/data
    read_only: true
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 16m
    restart: unless-stopped
volumes:
  nutlet-data:
```

```bash
docker compose up -d
```

Open `http://<your-host>:8098`. A full example with every option is in [`compose.yaml`](compose.yaml).

### TrueNAS SCALE

1. **System → Services → UPS**: make sure the service is running and *Remote Monitor* is enabled.
2. **Apps → Discover Apps → ⋮ → Install via YAML**: paste the compose above.
   - Set `NUT_HOST` to the TrueNAS IP and pick a free port, e.g. `"30224:8098"`.
   - To keep the data in a dataset instead of a Docker volume, use a host path, e.g. `- /mnt/pool/apps/nutlet:/app/www/data`.
     Then add `user: "568:568"` and make the folder writable by the `apps` user.
3. Done. In the Apps list you'll see it using about 1 MiB of RAM.

## Configuration

All settings are environment variables:

| Variable | Default | Description |
|---|---|---|
| `NUT_HOST` | `127.0.0.1` | NUT server address |
| `NUT_PORT` | `3493` | NUT server port |
| `UPS_NAME` | `ups` | UPS name on the NUT server (`upsc -l`) |
| `TITLE` | UPS model | Page title |
| `UPS_POWER_W` | – | UPS rated power in watts, used to show the load in W (uses `ups.realpower.nominal` if the UPS reports it) |
| `SHUTDOWN_PLAN` | – | Display only: `Name@host=seconds,…` e.g. `Backup NAS@192.168.1.20=120,Main NAS@192.168.1.10=180` |
| `CLIENT_NAMES` | – | Friendly names for NUT clients: `ip=Name,…` |
| `UI_LANG` | browser | `en` or `it` |
| `BATTERY_CHARGE` | `auto` | `auto`: estimate the charge from voltage on Megatec/Q1 drivers, use NUT's value otherwise. `nut`: always NUT's value. `voltage`: always estimate. |
| `SETTINGS_UI` | `on` | `off` hides the ⚙ button and disables the login settings |
| `NUT_CMD_USER` / `NUT_CMD_PASS` | – | Enable the battery-test buttons (see below) |
| `DEEP_TEST` | `off` | `on` adds the deep test button (see below) |
| `DEEP_TEST_MAX` | `43200` | Seconds after which a deep test is stopped anyway (12 h) |
| `PORT` | `8098` | Port inside the container |
| `INTERVAL` | `10` | Seconds between reads |
| `HIST_EVERY` | `3` | Store one history point every N reads (default: every 30 s) |
| `HIST_MAX` | `20160` | History points kept (default: 7 days) |

## Battery test (optional)

![Battery test](docs/battery-test.jpg)

By default Nutlet is **read-only**: it never sends anything to your UPS.
To enable the test button, create a NUT user that may run **only** battery tests, and give its credentials to Nutlet.

In `upsd.users` on the NUT server (on **TrueNAS**: *System → Services → UPS → Extra users*):

```ini
[nutlet]
    password = a-long-random-password
    instcmds = test.battery.start.quick
    instcmds = test.battery.start
    instcmds = test.battery.stop
```

Then set `NUT_CMD_USER=nutlet` and `NUT_CMD_PASS=…` on the container.

How it works:
- **Quick test** uses `test.battery.start.quick`, about 10 seconds.
- **1-minute test** and **10-minute test** use `test.battery.start` with 60 s and 600 s.
- The test runs on the server: you can close the page, and a reload (or another device) shows it in progress, with elapsed time and live voltage.
- These tests **stop by themselves** if the voltage falls to 95% of the nominal battery voltage (1.90 V per cell), well above the UPS low-battery level.
- Nutlet follows the UPS status and the battery voltage during the test:
  - **Battery OK** means the UPS ran the test and the voltage stayed well above the low-battery threshold.
  - **Keep an eye on it** means the voltage got close to that threshold.
  - **Problem** means the UPS reported low battery or *replace battery* during the test.
- Only these commands can be sent, only one test at a time, and never while already on battery. Commands like `load.off` are never exposed.

### Deep test (off by default)

A deep test discharges the batteries until the UPS ends the test by itself, then the UPS goes back to mains. Many UPSes end it a little above their reserve level, so a real blackout lasts somewhat longer. It measures the runtime with your load, which can take hours. It also wears the batteries and leaves less runtime until they recharge, so run it rarely.

To enable it, add `instcmds = test.battery.start.deep` to the NUT user above and set `DEEP_TEST=on`. The button then opens a warning, and the test starts only after you tick *I understand* and hold the button for 2 seconds. Nutlet stops it anyway after `DEEP_TEST_MAX` seconds.

Your UPS must support these commands. Check with `upscmd -l ups`.

## Login (optional)

Off by default: anyone on your network who opens the page sees the dashboard.
To protect it, click **⚙** in the top right, turn on *Require username and password*, choose a username and a password, and save.
From then on the browser asks for them (HTTP Basic auth, handled by busybox httpd).

- The password is stored only as a hash, in `.auth` inside the data folder.
- Turn it off from the same ⚙ button.
- **Forgot the password?** Delete the `.auth` file from the data folder and restart the container.
- Basic auth sends the credentials with every request: on an untrusted network, put Nutlet behind an HTTPS reverse proxy.
- To manage access only from outside Nutlet, set `SETTINGS_UI=off`.

## Data and API

Everything lives in `/app/www/data`, also reachable over HTTP:

| File | Content |
|---|---|
| `now.json` | Current variables, connected clients, available commands |
| `history.csv` | `ts,input_v,output_v,load,charge,temp,freq,battery_v,status` |
| `events.csv` | `ts,previous_status,new_status` |
| `tests.csv` | Battery test results: `ts,kind,verdict,v_rest,v_min,seconds,reason` |
| `test.json` | The running or last battery test |
| `metrics.txt` | Prometheus text format (`ups_*` gauges) |

## Security notes

- The container runs as an unprivileged user with a read-only filesystem, no capabilities and a 16 MB memory limit.
- Without the optional login, anyone who can open the page can see the UPS data and, if you enabled it, start a short battery test. Expose it only on your LAN, or turn on the login, or put it behind a reverse proxy with authentication.
- Actions (battery test, login settings) only accept JSON requests, so another website cannot trigger them from your browser.
- The NUT test password is used only inside the container. It is never written to the web-served data folder.

## Tested with

- TrueNAS SCALE 25.10 (NUT 2.8.0) with an ELIT NS6000 online UPS (`nutdrv_qx`, Megatec protocol), plus an OpenMediaVault NUT client.

Different UPSes report different variables. Nutlet shows whatever your UPS provides and hides what it doesn't.
Issues and pull requests are welcome.

## License

[MIT](LICENSE)
