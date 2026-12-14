#!/bin/bash
# Host-compile the binary log record packer (src/util/log_record.h), write a
# real .bin with it, and check tools/decode_binlog.py reads back what went in.
set -e
cd "$(dirname "$0")"
g++ -std=c++17 -O1 -Wall -o logrecord logrecord.cpp
./logrecord sample.bin expected.csv
python3 ../decode_binlog.py sample.bin -o decoded.csv
if diff -u expected.csv decoded.csv; then
    echo "decode_binlog.py output matches the packer."
else
    echo "FAIL: decoder output differs from what was packed"; exit 1
fi
# Version 1 (fw <= 0.7.27): a real HIGH log, against the original decoder's output.
python3 ../decode_binlog.py v1_high.bin -o v1_high_decoded.csv
if diff -u v1_high_expected.csv v1_high_decoded.csv; then
    echo "decode_binlog.py still reads version 1 logs unchanged."
else
    echo "FAIL: version 1 decoding changed"; exit 1
fi
