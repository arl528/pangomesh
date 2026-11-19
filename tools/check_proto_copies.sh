#!/bin/sh
# Arduino IDE sketches need their own copy of firmware/common/pm_proto.h. Every copy
# listed here must be byte-identical to the canonical one.
cd "$(dirname "$0")/.." || exit 1
rc=0
for d in firmware/gateway-rak3172/gate_rak3172; do
  if cmp -s firmware/common/pm_proto.h "$d/pm_proto.h"; then echo "pm_proto.h copy in $d identical"
  else echo "pm_proto.h differs in $d: run  cp firmware/common/pm_proto.h $d/pm_proto.h"; rc=1; fi
done
exit $rc
