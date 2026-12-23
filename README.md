# EduChain — reproducibility package

Code and outputs behind the paper *EduChain: Auditable Deep-Learning Early Warning and
Human-Validated Academic Credentialing on Ethereum* (IRASET 2027).

| Paper element | Produced by | Output |
|---|---|---|
| Tables II–IV, Figs. 3–5, significance tests | `notebook/EduChain_pipeline.ipynb` | `results/ml/` |
| Canonical model hash (Section VII-C) | notebook, Section 9 | `results/ml/model_bundle.json`, `model_bundle.npz` |
| Table V (18 security properties) | `test_properties.py` (V2), `test_properties_v1.py` (V1) | `results/properties_*.txt/json` |
| Table VI (gas) | `bench_gas.py` | `results/gas_table.txt`, `results/gas.json` |
| Genuine-prediction check (Section VII-A) | `bench_real_payload.py` | `results/real_payload.txt/json` |

## Learning pipeline

`notebook/EduChain_pipeline.ipynb` is the pipeline, saved with the outputs of the run used in the
paper. That run (23 December 2026) executed the notebook unchanged with
`OULAD_DIR=<folder with the 7 OULAD csv files> jupyter nbconvert --to notebook --execute`, on 2 CPU
cores with Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scikit-learn 1.9.1 and TensorFlow 2.22.1.
Its output files are in `results/ml/`; `results_for_paper.json` records the environment and the
SHA-256 of every OULAD file. On Colab the notebook downloads OULAD itself through `kagglehub`.

An earlier Colab run of the same notebook with the same numpy, pandas and scikit-learn versions
(TensorFlow 2.22.0) gave the same canonical model hash and the same LSTM results; in an
environment with other versions (numpy 2.4.6, pandas 2.2.3, scikit-learn 1.6.1) the
LSTM–logistic-regression comparison changes, as reported in Section VII-B of the paper.

Check the model hash without TensorFlow:

```python
import json, hashlib, numpy as np
def upd(h, name, a):
    a = np.ascontiguousarray(np.asarray(a, dtype="<f4"))
    hd = json.dumps({"name": name, "shape": list(a.shape), "dtype": "<f4"}, sort_keys=True).encode()
    h.update(len(hd).to_bytes(8, "big")); h.update(hd); h.update(a.tobytes())
meta = json.load(open("results/ml/model_bundle.json")); z = np.load("results/ml/model_bundle.npz")
names = sorted(k for k in z.files if k.startswith("w")) + ["scaler_seq_mean", "scaler_seq_scale",
         "scaler_static_mean", "scaler_static_scale"]
h = hashlib.sha256(); m = json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()
h.update(len(m).to_bytes(8, "big")); h.update(m)
for n in names: upd(h, n, z[n])
print("0x" + h.hexdigest())   # 0x2f2daf69...c7d82a33
```

## Contracts

- `contracts/EduChainCredentialsV1.sol` — the initial prototype (baseline V1).
- `contracts/EduChainCredentialsV2.sol` — the contract of Section VI.

Settings: solc-js 0.8.24, optimizer 200 runs, evmVersion paris; local EVM with the Prague gas
schedule (web3.py `EthereumTesterProvider`). Execution gas = transaction gas − 21,000 − calldata
cost. Means over 30 students (seed 2026).

```bash
npm install                 # solc-js 0.8.24
pip install -r requirements.txt
./run_all.sh                # rebuilds both contracts and regenerates every file in results/ (except results/ml)
```

`data/onchain_payload.json` holds the 30 predictions exported by the notebook (course BBB-2014J,
model hash 0x2f2daf69…); it is identical to `results/ml/onchain_payload.json`.

## Limits

Local EVM only (no public testnet), no static analysis or external audit; the official grade in
the payload is a proxy computed from OULAD assessment scores.
