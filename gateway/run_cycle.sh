#!/bin/sh
# One PangoMesh gateway cycle, started by pangomesh-gateway.timer (15 s after boot; the RAK powers the Pi only for one cycle).
# Switch files in ~/pangomesh:  IRIDIUM    -> really send over Iridium (otherwise dry run to outbox/)
#                               FIELD_MODE -> send BYE to the RAK (it cuts the Pi power 20 s later)
#                                             and shut down cleanly first (needs the sudo rule)
cd "$(dirname "$0")" || exit 1   # the gateway folder (e.g. /home/pi/pangomesh)
echo "$(date "+%Y-%m-%d %H:%M:%S") boot up=$(cut -d. -f1 /proc/uptime)s $(vcgencmd get_throttled 2>/dev/null) clock_sync=$(timedatectl show -p NTPSynchronized --value 2>/dev/null) usb=$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | tr '\n' ' ')" >> gateway_cycles.log
# Maintenance mode (no BYE, no shutdown, RAK told PION): HOLD file, or an Ethernet cable plugged in
# (bench / field laptop). In the field nothing is plugged into eth0, so the normal cycle runs.
# FORCE_FIELD=1 sh run_cycle.sh runs the field cycle even with the cable in.
MAINT=0
[ -f HOLD ] && MAINT=1
# The Ethernet link comes up ~15 s after boot, the same moment this runs (2026-11-19: link up at 15.2 s, check
# at 15 s -> field mode -> the Pi halted on the bench). Wait up to 10 s for it before deciding.
if [ $MAINT = 0 ] && [ "$FORCE_FIELD" != 1 ] && [ -e /sys/class/net/eth0/carrier ]; then
  i=0
  while [ $i -lt 10 ] && [ "$(cat /sys/class/net/eth0/carrier 2>/dev/null)" != 1 ]; do sleep 1; i=$((i + 1)); done
fi
[ "$FORCE_FIELD" != 1 ] && [ "$(cat /sys/class/net/eth0/carrier 2>/dev/null)" = 1 ] && MAINT=1
ARGS="--set-clock --wait 240"   # power-on ~21 s to cycle + send <= 240 s + halt ~10 s, inside the RAK 5 min (300 s) window
[ -f IRIDIUM ] && ARGS="$ARGS --iridium"
[ -s PERIOD_MIN ] && ARGS="$ARGS --period $(tr -dc 0-9 < PERIOD_MIN)"   # e.g. 6 for a test, 60 in the field
[ -s RATE_MIN ] && ARGS="$ARGS --rate $(tr -dc 0-9 < RATE_MIN)"         # per-tag record interval (default 10 in the RAK)
[ -f FIELD_MODE ] && [ $MAINT = 0 ] && ARGS="$ARGS --bye"
[ $MAINT = 1 ] && ARGS="$ARGS --pion"
echo "$(date "+%Y-%m-%d %H:%M:%S") cycle maint=$MAINT args=$ARGS" >> gateway_cycles.log
if [ -f FIELD_MODE ] && [ $MAINT = 0 ]; then
  # Hard backstop (the script already aims for BYE by ~265 s after power-on): a send stuck inside the
  # RockBLOCK C library must not keep the Pi up into the RAK's 300 s power cut. Killed at Pi uptime 275 s
  # (~280 s after power-on) at the latest, then the halt below still runs before the cut.
  KILL_S=$((275 - $(cut -d. -f1 /proc/uptime)))
  [ $KILL_S -lt 60 ] && KILL_S=60
  timeout -s KILL $KILL_S venv/bin/python pm_gateway.py $ARGS
else
  venv/bin/python pm_gateway.py $ARGS
fi
rc=$?
[ $rc = 137 ] && echo "$(date "+%Y-%m-%d %H:%M:%S") cycle killed by the time backstop" >> gateway_cycles.log
if [ -f FIELD_MODE ] && [ $MAINT = 0 ]; then sync; sudo -n /usr/sbin/shutdown -h now; fi
exit $rc
