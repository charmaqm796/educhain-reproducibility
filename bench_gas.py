"""Gas benchmark of the EduChain paper (Table VI): prototype V1 and contract V2.

Protocol (Section VII-A):
  - solc 0.8.24, optimizer 200 runs, evmVersion paris (compile.js)
  - local EVM with the Prague gas schedule (web3.py EthereumTesterProvider, py-evm)
  - execution gas = transaction gas - 21,000 - calldata cost (4 gas per zero byte, 16 otherwise)
  - mean over 30 students; V2 receives random 32-byte commitments, V1 a random 46-character CIDv0
  - life cycle: V2 = first evaluation + refresh + official grade + issuance;
                V1 = first evaluation + refresh + issuance (V1 has no grading step)
Writes results/gas.json and prints the table.
"""
import json, os, random, statistics
from web3 import Web3, EthereumTesterProvider

N, SEED, THRESHOLD, COURSE = 30, 2026, 40, "BBB-2014J"
HERE = os.path.dirname(os.path.abspath(__file__))
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def load(name):
    return json.load(open(os.path.join(HERE, "build", name + ".json")))


def run(name, scenario):
    art = load(name)
    w3 = Web3(EthereumTesterProvider())
    admin, engine = w3.eth.accounts[0], w3.eth.accounts[1]
    rng = random.Random(SEED)

    def send(fn, sender):
        h = fn.transact({"from": sender})
        r = w3.eth.get_transaction_receipt(h)
        assert r.status == 1
        data = bytes(w3.eth.get_transaction(h)["input"])
        return r.gasUsed, r.gasUsed - 21000 - sum(4 if b == 0 else 16 for b in data), len(data)

    C = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
    r = w3.eth.get_transaction_receipt(C.constructor().transact({"from": admin}))
    c = w3.eth.contract(address=r.contractAddress, abi=art["abi"])
    gas = {"Deployment": [(r.gasUsed, None, None)]}
    life = scenario(c, admin, engine, rng, send, gas)
    out = {}
    for op, v in gas.items():
        ex = [x[1] for x in v if x[1] is not None]
        out[op] = {"tx_mean": statistics.mean(x[0] for x in v),
                   "exec_mean": statistics.mean(ex) if ex else None,
                   "calldata_bytes_max": max((x[2] for x in v if x[2] is not None), default=None),
                   "n": len(v)}
    out["Life cycle per student"] = {"tx_mean": statistics.mean(life), "exec_mean": None, "n": len(life)}
    vm = type(w3.provider.ethereum_tester.backend.chain.get_vm()).__name__
    return {"compiler": art["compiler"], "vm": vm, "ops": out}


def v2(c, admin, engine, rng, send, gas):
    rb = lambda: bytes(rng.getrandbits(8) for _ in range(32))
    add = lambda op, res: gas.setdefault(op, []).append(res)
    add("Authorise AI engine", send(c.functions.setAIEngine(engine, True), admin))
    course, model = Web3.keccak(text=COURSE), rb()
    add("Configure course (once)", send(c.functions.configureCourse(course, model, THRESHOLD, True), admin))
    life = []
    for _ in range(N):
        st = Web3.to_checksum_address("0x" + "%040x" % rng.getrandbits(160))
        a = send(c.functions.recordEvaluation(st, course, rng.randint(1, 100), model, rb(), rb()), engine)
        b = send(c.functions.recordEvaluation(st, course, rng.randint(1, 100), model, rb(), rb()), engine)
        g = send(c.functions.recordOfficialGrade(st, course, rng.randint(THRESHOLD, 100)), admin)
        s = send(c.functions.issueCredential(st, course), admin)
        v = send(c.functions.revokeCredential(st, course), admin)
        for op, res in [("Record evaluation (first)", a), ("Record evaluation (refresh)", b),
                        ("Record official grade", g), ("Issue credential", s), ("Revoke credential", v)]:
            add(op, res)
        life.append(a[0] + b[0] + g[0] + s[0])
    return life


def v1(c, admin, engine, rng, send, gas):
    rb = lambda: bytes(rng.getrandbits(8) for _ in range(32))
    cid = lambda: "Qm" + "".join(rng.choice(B58) for _ in range(44))
    add = lambda op, res: gas.setdefault(op, []).append(res)
    add("Authorise AI engine", send(c.functions.authorizeAIEngine(engine), admin))
    model = rb()
    life = []
    for _ in range(N):
        st = Web3.to_checksum_address("0x" + "%040x" % rng.getrandbits(160))
        a = send(c.functions.recordEvaluation(st, COURSE, rng.randint(1, 100), cid(), model), engine)
        b = send(c.functions.recordEvaluation(st, COURSE, rng.randint(THRESHOLD, 100), cid(), model), engine)
        s = send(c.functions.issueCredential(st, COURSE, THRESHOLD), admin)
        for op, res in [("Record evaluation (first)", a), ("Record evaluation (refresh)", b), ("Issue credential", s)]:
            add(op, res)
        life.append(a[0] + b[0] + s[0])
    return life


res = {"protocol": {"n_students": N, "seed": SEED, "threshold": THRESHOLD, "course": COURSE},
       "V2": run("EduChainCredentialsV2", v2), "V1": run("EduChainCredentialsV1", v1)}
json.dump(res, open(os.path.join(HERE, "results", "gas.json"), "w"), indent=1)

ops = ["Deployment", "Authorise AI engine", "Configure course (once)", "Record evaluation (first)",
       "Record evaluation (refresh)", "Record official grade", "Issue credential", "Revoke credential",
       "Life cycle per student"]
f = lambda d, k: "-" if d is None or d.get(k) is None else f"{d[k]:,.0f}"
print(f"compiler {res['V2']['compiler']}  VM {res['V2']['vm']}  ({N} students)")
print(f"{'operation':30s} {'V2 exec':>9s} {'V2 tx':>10s} {'V1 exec':>9s} {'V1 tx':>10s}")
for op in ops:
    a, b = res["V2"]["ops"].get(op), res["V1"]["ops"].get(op)
    print(f"{op:30s} {f(a,'exec_mean'):>9s} {f(a,'tx_mean'):>10s} {f(b,'exec_mean'):>9s} {f(b,'tx_mean'):>10s}")
