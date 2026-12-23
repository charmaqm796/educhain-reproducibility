"""The 18 security properties of Table V, tested on the prototype V1 (EduChainCredentialsV1.sol).

Same properties and attack transactions as test_properties.py, adapted to the V1 interface
(string course identifiers, CID string, threshold passed by the caller).
Outcomes:
  holds          the attack reverts, or verification answers as required
  violated       the attack succeeds, or V1 lacks the mechanism the property requires
                 (engine revocation, credential revocation, two-step admin transfer)
  n/a            the property concerns a step that does not exist in V1's workflow
                 (V1 has no official-grade step and no pending admin)
Writes results/properties_V1.json.
"""
import json, os
from web3 import Web3, EthereumTesterProvider

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "build", "EduChainCredentialsV1.json")) as fh:
    art = json.load(fh)
FUNCS = {f["name"] for f in art["abi"] if f["type"] == "function"}
COURSE = "BBB-2014J"
CID = "Qm" + "a" * 44


def fresh():
    w3 = Web3(EthereumTesterProvider())
    acc = w3.eth.accounts
    C = w3.eth.contract(abi=art["abi"], bytecode=art["bytecode"])
    r = w3.eth.get_transaction_receipt(C.constructor().transact({"from": acc[0]}))
    c = w3.eth.contract(address=r.contractAddress, abi=art["abi"])
    k = dict(w3=w3, c=c, admin=acc[0], engine=acc[1], other=acc[2], student=acc[3],
             hM=Web3.keccak(text="model"))
    c.functions.authorizeAIEngine(k["engine"]).transact({"from": k["admin"]})
    return k


def reverts(call, sender):
    try:
        call.transact({"from": sender})
        return False
    except Exception:
        return True


def evaluate(k, score=70, model=None, course=COURSE):
    k["c"].functions.recordEvaluation(k["student"], course, score, CID, model or k["hM"]).transact({"from": k["engine"]})


def issue(k, score=80, threshold=40):
    evaluate(k, score)
    k["w3"].provider.ethereum_tester.time_travel(k["w3"].eth.get_block("latest")["timestamp"] + 100)
    tx = k["c"].functions.issueCredential(k["student"], COURSE, threshold).transact({"from": k["admin"]})
    ev = k["c"].events.CredentialIssued().process_receipt(k["w3"].eth.get_transaction_receipt(tx))
    return ev[0]["args"]["credHash"]


HOLDS, VIOLATED, NA = "holds", "violated", "n/a"
ok = lambda b: HOLDS if b else VIOLATED
tests = []


def t(goal, name):
    def deco(f):
        tests.append((goal, name, f)); return f
    return deco


@t("G1", "Only authorised engines submit")
def _(k): return ok(reverts(k["c"].functions.recordEvaluation(k["student"], COURSE, 70, CID, k["hM"]), k["other"]))

@t("G1", "Only the approved model hash is accepted")
def _(k): return ok(reverts(k["c"].functions.recordEvaluation(k["student"], COURSE, 70, CID, Web3.keccak(text="rogue")), k["engine"]))

@t("G1", "Scores bounded to [0, 100]")
def _(k): return ok(reverts(k["c"].functions.recordEvaluation(k["student"], COURSE, 101, CID, k["hM"]), k["engine"]))

@t("G1", "Unknown or inactive course rejected")
def _(k): return ok(reverts(k["c"].functions.recordEvaluation(k["student"], "XXX", 70, CID, k["hM"]), k["engine"]))

@t("G1", "Revoked engine can no longer submit")
def _(k):  # V1 has no function to remove an engine once authorised
    return VIOLATED if not (FUNCS & {"revokeAIEngine", "setAIEngine", "removeAIEngine"}) else None

@t("G2", "Engine address stored for each prediction")
def _(k):
    evaluate(k)
    rec = k["c"].functions.evaluations(k["student"], COURSE).call()
    return ok(k["engine"] in [x for x in rec if isinstance(x, str)])

@t("G3", "No credential without official grade")
def _(k):  # V1 issues from the predicted score: no grade is ever entered
    evaluate(k, 99)
    return ok(reverts(k["c"].functions.issueCredential(k["student"], COURSE, 40), k["admin"]))

@t("G3", "Only the registrar enters grades")
def _(k): return NA

@t("G3", "Threshold read from storage, not from the call")
def _(k):  # prediction 10, caller chooses threshold 0
    evaluate(k, 10)
    return ok(reverts(k["c"].functions.issueCredential(k["student"], COURSE, 0), k["admin"]))

@t("G4", "Record frozen after grading")
def _(k): return NA

@t("G4", "Record frozen after issuance")
def _(k):
    h = issue(k, 85)
    rewritten = not reverts(k["c"].functions.recordEvaluation(k["student"], COURSE, 5, CID, k["hM"]), k["engine"])
    still_valid = k["c"].functions.verifyCredential(h).call()[0]
    return VIOLATED if (rewritten and still_valid) else ok(not rewritten)

@t("G5", "No duplicate issuance")
def _(k):
    issue(k)
    return ok(reverts(k["c"].functions.issueCredential(k["student"], COURSE, 40), k["admin"]))

@t("G5", "Credential hash recomputable from state")
def _(k):  # a verifier knowing (student, course) recomputes from the stored evaluation
    h = issue(k)
    ev = k["c"].functions.evaluations(k["student"], COURSE).call()  # dlScore, ipfsCid, evalHash, timestamp, isVerified
    guess = Web3.solidity_keccak(["address", "string", "bytes32", "uint256"], [k["student"], COURSE, ev[2], ev[3]])
    return ok(guess == h)

@t("G5", "Genuine credential verifies")
def _(k):
    h = issue(k)
    return ok(k["c"].functions.verifyCredential(h).call()[0] is True)

@t("G5", "Forged hash rejected")
def _(k):
    issue(k)
    return ok(k["c"].functions.verifyCredential(Web3.keccak(text="forged")).call()[0] is False)

@t("G5", "Revoked credential no longer verifies")
def _(k):  # V1 has no revocation function
    return VIOLATED if not (FUNCS & {"revokeCredential", "revoke"}) else None

@t("G6", "Two-step admin transfer")
def _(k):  # V1 has no admin transfer at all
    return VIOLATED if not (FUNCS & {"transferAdmin", "acceptAdmin"}) else None

@t("G6", "Pending admin cannot act before accepting")
def _(k): return NA


results = []
for goal, name, f in tests:
    try:
        out = f(fresh())
        assert out in (HOLDS, VIOLATED, NA)
    except Exception as e:
        out = f"error: {type(e).__name__}: {e}"
    results.append({"goal": goal, "property": name, "outcome": out})
    print(f"{goal}  {out:9s} {name}")
app = [r for r in results if r["outcome"] in (HOLDS, VIOLATED)]
nv = sum(r["outcome"] == VIOLATED for r in app)
print(f"V1: {len(app)} properties apply, {nv} violated, {len(app) - nv} hold, {len(results) - len(app)} not applicable")
with open(os.path.join(HERE, "results", "properties_V1.json"), "w") as fh:
    json.dump({"contract": "EduChainCredentialsV1", "applicable": len(app), "violated": nv,
               "results": results}, fh, indent=1)
