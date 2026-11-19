# Tools

| File | Use |
|---|---|
| `run_tests.sh` | Proto copy check + C++ host test of `firmware/common/pm_proto.h`: `sh tools/run_tests.sh` (uses `c++`; set `CXX=...` for another compiler) |
| `test_proto.cpp` | The host test (beacon decode, DATA/ACK/beacon builders and parsers, duplicate filter, parent choice) |
| `check_proto_copies.sh` | Fails if the gateway sketch's copy of `pm_proto.h` differs from `firmware/common/pm_proto.h` |
| `pm_beacon.py` | Encode/decode the 24-byte tag beacon; `python3 tools/pm_beacon.py` checks the test vector, `python3 tools/pm_beacon.py <hex>` decodes one |
| `pm_log.py` | Log a node's USB serial output with timestamps and send commands: `python3 tools/pm_log.py /dev/ttyACM0 --seconds 60 --send ST --log relay.log` (needs `pyserial`) |
