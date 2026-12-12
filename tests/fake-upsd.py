#!/usr/bin/env python3
"""Tiny fake NUT server for testing Nutlet's battery tests (CI only).

Speaks just enough of the NUT protocol: LIST VAR, USERNAME, PASSWORD,
INSTCMD, LOGOUT. A started test shows "OL CAL" while the per-cell voltage
falls by DROP volts a second; it ends after CAL_SECONDS, on test.battery.stop,
or (deep test) when the voltage reaches the low-battery level.

    python3 fake-upsd.py [port]      env: CAL_SECONDS (8), DROP (0.01)
"""
import os, socketserver, sys, threading, time

CAL_SECONDS = float(os.environ.get("CAL_SECONDS", "8"))
DROP = float(os.environ.get("DROP", "0.01"))
REST, LOW_CELL = 2.27, 166.4 / 96
lock = threading.Lock()
state = {"t0": None, "deep": False, "cmds": []}


def snapshot():
    with lock:
        t0 = state["t0"]
        if t0 is None:
            return "OL", REST
        el = time.time() - t0
        v = REST - DROP * el
        if state["deep"] and v <= LOW_CELL:
            state["t0"] = None
            return "OL", REST
        if not state["deep"] and el > CAL_SECONDS:
            state["t0"] = None
            return "OL", REST
        return ("OL CAL LB" if v < LOW_CELL + 0.02 else "OL CAL"), v


class H(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            line = raw.decode().strip()
            w = lambda s: self.wfile.write((s + "\n").encode())
            if line.startswith("LIST VAR"):
                st, v = snapshot()
                w("BEGIN LIST VAR ups")
                for k, x in (("ups.status", st), ("battery.voltage", "%.2f" % v),
                             ("battery.voltage.nominal", "192.0"), ("battery.voltage.low", "166.40"),
                             ("battery.voltage.high", "208.00")):
                    w('VAR ups %s "%s"' % (k, x))
                w("END LIST VAR ups")
            elif line.startswith(("USERNAME", "PASSWORD")):
                w("OK")
            elif line.startswith("INSTCMD"):
                cmd = line.split()[2]
                with lock:
                    state["cmds"].append(cmd)
                    if cmd.startswith("test.battery.start"):
                        state["t0"], state["deep"] = time.time(), cmd.endswith(".deep")
                    elif cmd == "test.battery.stop":
                        state["t0"] = None
                print("INSTCMD", " ".join(line.split()[2:]), flush=True)
                w("OK")
            elif line.startswith("LOGOUT"):
                w("OK Goodbye")
                return
            else:
                w("ERR UNKNOWN-COMMAND")


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


S(("0.0.0.0", int(sys.argv[1]) if len(sys.argv) > 1 else 3493), H).serve_forever()
