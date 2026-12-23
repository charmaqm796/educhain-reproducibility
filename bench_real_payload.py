"""Anchor the genuine predictions exported by the learning pipeline (data/onchain_payload.json)
in EduChainCredentialsV2 and compare their execution gas with the synthetic means of bench_gas.py.

For each student: evaluation, official grade, issuance when
grade >= threshold, then verification of the issued credential.
(No refresh: the pipeline exports one prediction per student.) Writes results/real_payload.json.
"""
import json, os, statistics
from web3 import Web3, EthereumTesterProvider

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "build", "EduChainCredentialsV2.json")) as fh:
    art = json.load(fh)
with open(os.path.join(HERE, "data", "onchain_payload.json")) as fh:
    P = json.load(fh)
with open(os.path.join(HERE, "results", "gas.json")) as fh:
    SYN = json.load(fh)["V2"]["ops"]

w3 = Web3(EthereumTesterProvider())
admin, engine = w3.eth.accounts[0], w3.eth.accounts[1]
C = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
c = w3.eth.contract(address=w3.eth.get_transaction_receipt(C.constructor().transact({"from": admin})).contractAddress,
                    abi=art["abi"])
b32 = lambda h: bytes.fromhex(h[2:])
course, model, thr = Web3.keccak(text=P["course_id"]), b32(P["model_hash"]), int(P["passing_threshold"])
c.functions.setAIEngine(engine, True).transact({"from": admin})
c.functions.configureCourse(course, model, thr, True).transact({"from": admin})


def send(fn, sender):
    h = fn.transact({"from": sender})
    r = w3.eth.get_transaction_receipt(h)
    assert r.status == 1
    data = bytes(w3.eth.get_transaction(h)["input"])
    return r.gasUsed - 21000 - sum(4 if b == 0 else 16 for b in data)


ops = {k: [] for k in ["Record evaluation (first)", "Record official grade", "Issue credential"]}
issued = verified = blocked = 0
for e in P["evaluations"]:
    st = Web3.to_checksum_address(e["student"])
    args = (st, course, int(e["predicted_score"]), model, b32(e["input_hash"]), b32(e["report_digest"]))
    ops["Record evaluation (first)"].append(send(c.functions.recordEvaluation(*args), engine))
    ops["Record official grade"].append(send(c.functions.recordOfficialGrade(st, course, int(e["official_grade"])), admin))
    if int(e["official_grade"]) >= thr:
        tx = c.functions.issueCredential(st, course).transact({"from": admin})
        r = w3.eth.get_transaction_receipt(tx)
        data = bytes(w3.eth.get_transaction(tx)["input"])
        ops["Issue credential"].append(r.gasUsed - 21000 - sum(4 if b == 0 else 16 for b in data))
        h = c.events.CredentialIssued().process_receipt(r)[0]["args"]["credentialHash"]
        issued += 1
        verified += c.functions.verifyCredential(st, course, h).call()
    else:
        try:
            c.functions.issueCredential(st, course).transact({"from": admin}); raise SystemExit("issued below threshold")
        except SystemExit:
            raise
        except Exception:
            blocked += 1

out = {"course": P["course_id"], "model_hash": P["model_hash"], "n": len(P["evaluations"]),
       "issued": issued, "verified": verified, "blocked_below_threshold": blocked, "ops": {}}
print(f"{len(P['evaluations'])} genuine predictions, model {P['model_hash'][:10]}..., course {P['course_id']}")
for op, v in ops.items():
    m, s = statistics.mean(v), SYN[op]["exec_mean"]
    out["ops"][op] = {"real_exec_mean": m, "synthetic_exec_mean": s, "difference": m - s, "n": len(v)}
    print(f"{op:30s} real {m:10,.1f}  synthetic {s:10,.1f}  diff {m - s:+.1f}")
print(f"issued {issued}, verified {verified}/{issued}, refused below threshold {blocked}")
with open(os.path.join(HERE, "results", "real_payload.json"), "w") as fh:
    json.dump(out, fh, indent=1)
