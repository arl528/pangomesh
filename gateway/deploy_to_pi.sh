#!/bin/sh
# Restore the PangoMesh gateway files on the Pi and report its state (run from your workstation).
#   sh gateway/deploy_to_pi.sh [host]      (default host: raspberrypi.local; SSH key login assumed)
# Copies the scripts to ~/pangomesh (keeps data/, outbox/ and logs), checks the venv
# (pyserial, rockblock9704), the systemd timer, the sudoers rule, the serial ports and power.
# Does not flash anything and needs no sudo.
HOST=${1:-raspberrypi.local}
DIR="$(cd "$(dirname "$0")" && pwd)"
set -e
ssh -o ConnectTimeout=10 "$HOST" 'mkdir -p ~/pangomesh/flash ~/pangomesh/data ~/pangomesh/outbox'
scp -q "$DIR"/pm_gateway.py "$DIR"/pm_uplink.py "$DIR"/test_uplink.py "$DIR"/rb_check.py "$DIR"/rb_send_test.py \
    "$DIR"/rb_provision.py "$DIR"/run_cycle.sh "$DIR"/99-pangomesh-leds.rules "$DIR"/install_leds.sh "$DIR"/pangomesh-gateway.service "$DIR"/pangomesh-gateway.timer \
    "$DIR"/../tools/pm_log.py "$HOST":pangomesh/
if [ -f "$DIR"/../firmware/gateway-rak3172/build/gate_rak3172.ino.bin ]; then
  scp -q "$DIR"/../firmware/gateway-rak3172/build/gate_rak3172.ino.bin "$HOST":pangomesh/flash/
fi
ssh "$HOST" 'cd ~/pangomesh
echo "== venv";  [ -x venv/bin/python ] && venv/bin/python -c "import serial, rockblock9704; print(\"ok\")" || echo "MISSING: rebuild venv (wheels in ~/pangomesh/wheels)"
echo "== uplink test"; venv/bin/python test_uplink.py 2>&1 | tail -1
echo "== timer"; systemctl is-enabled pangomesh-gateway.timer 2>&1; systemctl is-active pangomesh-gateway.timer 2>&1
echo "== sudoers"; sudo -n -l 2>/dev/null | grep -E "date|shutdown" || echo "no NOPASSWD rule"
echo "== ports"; ls -l /dev/serial0 /dev/ttyUSB* 2>&1; pinctrl get 14,15 2>/dev/null
echo "== power"; vcgencmd get_throttled
echo "== records"; venv/bin/python -c "import sqlite3;d=sqlite3.connect(\"data/pangomesh.db\");print(d.execute(\"select count(*), sum(sent_msg is null) from records\").fetchone())" 2>&1'
