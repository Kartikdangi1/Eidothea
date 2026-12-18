"""Offline tests for evidence cards, the verifier and the model path (against a fake local server)."""

import http.server
import json
import threading

import pytest

from eidothea.fulltext.document import Document, Section
from eidothea.report import build_catalog
from eidothea.summarize import card, cli, llm, verify

INTRO = ("Robots fall. In this paper, we propose a sparse spiking controller for legged robots. "
         "Prior work used dense networks.")
METHOD = "The controller keeps k = 3 winners per layer. It is trained with PPO for 1,000,000 steps."
RESULTS = ("Our controller reaches 91.5% success, outperforming the dense baseline by 12 points. "
           "It runs 3.2x faster on a CPU.")
LIMITS = "A limitation is that we only tested in simulation. Real hardware remains open."


def make_doc(pid: str = "2501.00001") -> Document:
    return Document(pid, "Sparse Spiking Control", "We study sparse control for robots.",
                    [Section("1 Introduction", 1, [INTRO]), Section("2 Method", 1, [METHOD]),
                     Section("3 Experiments", 1, [RESULTS]), Section("4 Limitations", 1, [LIMITS])],
                    captions=["Table 1: Success rates over 5 seeds."], source="test", format="test")


def test_normalize_and_numbers():
    assert verify.normalize("The “sparse” con-\n troller — fast") == 'the "sparse" controller - fast'
    assert verify.canonical_number("1,000,000") == "1000000" and verify.canonical_number("0.50") == "0.5"
    paper = verify.Paper(make_doc().text())
    assert paper.missing_numbers("trained for 1000000 steps to 91.5% success") == []
    assert paper.missing_numbers("reaches 95% success") == ["95"]


def test_quote_support_levels():
    paper = verify.Paper(make_doc().text())
    assert paper.quote_support("we propose a sparse spiking controller for legged robots")[0] == "exact"
    close = "In this paper we propose a sparse, spiking controller for legged robots"   # punctuation differs
    assert paper.quote_support(close)[0] == "close"
    assert paper.quote_support("The controller was deployed on a real quadruped outdoors.")[0] == "none"
    item = verify.check_item(paper, {"claim": "95% success", "quote": "Our controller reaches 91.5% success"})
    assert not item["verified"] and item["missing_numbers"] == ["95"]
    assert verify.status([item]) == "unverified" and verify.status([]) == "empty"


def test_card_picks_quoted_sentences_by_section():
    c = card.card(make_doc())
    quotes = {k: [i["quote"] for i in v] for k, v in c.items()}
    assert "In this paper, we propose a sparse spiking controller for legged robots." in quotes["contributions"]
    assert quotes["method"][0] == "The controller keeps k = 3 winners per layer."
    assert any("91.5%" in q for q in quotes["results"]) and any("3.2x" in q for q in quotes["results"])
    assert any("only tested in simulation" in q for q in quotes["limitations"])
    assert quotes["captions"] == ["Table 1: Success rates over 5 seeds."]
    text = make_doc().text()
    assert all(q in text for qs in quotes.values() for q in qs)   # every line is verbatim


def test_parse_json_from_chatty_answers():
    assert llm.parse_json('Sure! ```json\n{"a": {"b": "}"}}\n``` done') == {"a": {"b": "}"}}
    with pytest.raises(ValueError):
        llm.parse_json("no json here")


@pytest.fixture()
def fake_model(monkeypatch):
    answer = {"one_line": [{"claim": "A sparse controller reaches 91.5% success.",
                            "quote": "Our controller reaches 91.5% success"}],
              "results": [{"claim": "It is 3.2x faster on a CPU.", "quote": "It runs 3.2x faster on a CPU."},
                          {"claim": "It reaches 99% on hardware.", "quote": "Deployed on hardware it reaches 99%."}],
              "limitations": [{"claim": "Only simulation.", "quote": "we only tested in simulation"}]}
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            out = {"model": body["model"], "usage": {"prompt_tokens": 10},
                   "choices": [{"message": {"content": "Here you go:\n" + json.dumps(answer)}}]}
            data = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("EIDOTHEA_LLM_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("EIDOTHEA_LLM_MODEL", "fake-model")
    yield seen
    server.shutdown()


def test_model_summary_is_verified_claim_by_claim(fake_model, tmp_path):
    ft, out = tmp_path / "ft", tmp_path / "sum"
    make_doc().save(ft)
    assert cli.main(["--fulltext", str(ft), "--out", str(out)]) == 0
    req = fake_model[0]
    assert req["temperature"] == 0 and "Sparse Spiking Control" in req["messages"][1]["content"]
    r = json.loads((out / "2501.00001.json").read_text())
    assert r["status"] == "partly verified" and r["checked"] == {"items": 4, "verified": 3}
    bad = r["summary"]["results"][1]
    assert not bad["verified"] and bad["quote_match"] == "none" and bad["missing_numbers"] == ["99"]
    assert r["summary"]["one_line"][0]["section"] == "3 Experiments"
    md = (out / "2501.00001.md").read_text()
    assert "3 of 4 claims verified" in md and "✗ It reaches 99% on hardware." in md and "Evidence card" in md
    # a rerun skips papers that already have a model summary
    assert cli.main(["--fulltext", str(ft), "--out", str(out)]) == 0 and len(fake_model) == 1


def test_card_mode_without_model_and_catalog_status(tmp_path, monkeypatch):
    monkeypatch.delenv("EIDOTHEA_LLM_URL", raising=False)
    ft, out = tmp_path / "ft", tmp_path / "sum"
    make_doc().save(ft)
    assert cli.main(["--fulltext", str(ft), "--out", str(out)]) == 0
    assert json.loads((out / "2501.00001.json").read_text())["status"] == "card"
    assert build_catalog.load_summary_status(str(out)) == {"2501.00001": "card"}
