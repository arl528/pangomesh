#!/bin/sh
# Host tests for the shared protocol + copy check. Needs a C++ compiler (c++ / clang++ / g++).
cd "$(dirname "$0")/.." || exit 1
sh tools/check_proto_copies.sh || exit 1
OUT="${TMPDIR:-/tmp}/pm_test_proto.$$"
${CXX:-c++} -std=c++11 -Wall -Wextra -I firmware/common tools/test_proto.cpp -o "$OUT" && "$OUT"
rc=$?; rm -f "$OUT"; exit $rc
