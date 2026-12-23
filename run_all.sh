#!/usr/bin/env bash
# Rebuild both contracts and regenerate Tables V and VI and the genuine-payload check.
set -euo pipefail
cd "$(dirname "$0")"
[ -d node_modules/solc ] || npm install --silent
rm -rf build && mkdir -p build results
node compile.js contracts/EduChainCredentialsV1.sol EduChainCredentials   build/EduChainCredentialsV1.json
node compile.js contracts/EduChainCredentialsV2.sol EduChainCredentialsV2 build/EduChainCredentialsV2.json
export PYTHONWARNINGS=ignore
python3 bench_gas.py                              > results/gas_table.txt
python3 test_properties.py EduChainCredentialsV2  > results/properties_V2.txt
python3 test_properties_v1.py                     > results/properties_V1.txt
python3 bench_real_payload.py                     > results/real_payload.txt
echo done
