#!/bin/sh
# Run once as root on the Pi: sudo sh ~/pangomesh/install_leds.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"   # the folder holding this script and the rule (e.g. ~/pangomesh)
install -m 644 "$DIR"/99-pangomesh-leds.rules /etc/udev/rules.d/99-pangomesh-leds.rules
for l in ACT PWR; do
  chgrp gpio /sys/class/leds/$l/brightness /sys/class/leds/$l/trigger
  chmod g+w /sys/class/leds/$l/brightness /sys/class/leds/$l/trigger
done
ls -l /sys/class/leds/ACT/brightness /sys/class/leds/ACT/trigger
echo "LED rule installed"
