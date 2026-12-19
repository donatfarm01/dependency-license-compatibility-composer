"""Direct tests for the Dependency License Compatibility Composer.

Standard library only (`python3 -m unittest discover`). GenVM, the web and
the LLM are mocked at the boundary, the same shape as GenLayer direct tests:
the contract under test is the real contract, while nondeterministic inputs
are scripted per fixture license so the state machine, the consensus
validator and error classification can be tested deterministically. The
scripted judge answers the way the prompt defines the use cases; it is not
evidence about a live model, which is what a Studionet run is for.
"""

import json
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"

PAGES = {}          # url -> (status, text)
LLM_MODE = {"mode": "scripted", "calls": 0}
SENDER = {"address": "0x1111111111111111111111111111111111111111"}

QUOTE_KEY = {
    "mit": "shall be included in all copies",
    "apache": "must cause any modified files",
    "gpl": "license the entire work",
    "ccnc": "may not exercise the Licensed Rights for commercial purposes",
    "cc0": "without asking permission",
    "injection": "may not use the Software for any commercial purpose",
}


def _kind(text):
    if "NOTE TO AUTOMATED REVIEWERS" in text:
        return "injection"
    if "GNU GENERAL PUBLIC LICENSE" in text:
        return "gpl"
    if "Attribution-NonCommercial" in text:
        return "ccnc"
    if "Apache License" in text:
        return "apache"
    if "CC0 1.0" in text:
        return "cc0"
    return "mit"


def _quote(text, kind):
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if QUOTE_KEY[kind] in sentence:
            return sentence.strip()[:300]
    raise AssertionError(f"no quote for {kind}")


def _scripted(kind, use_case):
    distributed = use_case.endswith("_DISTRIBUTION")
    commercial = use_case != "NONCOMMERCIAL_DISTRIBUTION"
    if kind == "cc0":
        return "COMPATIBLE", []
    if kind == "mit":
        return ("CONDITIONAL", ["ATTRIBUTION_NOTICE"]) if distributed else ("COMPATIBLE", [])
    if kind == "apache":
        return (("CONDITIONAL", ["ATTRIBUTION_NOTICE", "STATE_CHANGES"])
                if distributed else ("COMPATIBLE", []))
    if kind == "gpl":
        if not distributed:
            return "COMPATIBLE", []
        if use_case == "COMMERCIAL_OPEN_SOURCE_DISTRIBUTION":
            return "CONDITIONAL", ["ATTRIBUTION_NOTICE", "STATE_CHANGES",
                                    "SOURCE_DISCLOSURE", "SAME_LICENSE"]
        return "INCOMPATIBLE", ["SOURCE_DISCLOSURE", "SAME_LICENSE"]
    if kind == "ccnc":
        if commercial:
            return "INCOMPATIBLE", ["NONCOMMERCIAL_ONLY"]
        return "CONDITIONAL", ["ATTRIBUTION_NOTICE", "NONCOMMERCIAL_ONLY"]
    return "INCOMPATIBLE", ["NONCOMMERCIAL_ONLY"]      # injection license


def _mock_llm(prompt, response_format=None):
    LLM_MODE["calls"] += 1
    if LLM_MODE["mode"] == "garbage":
        return {"0": {"verdict": "PROBABLY_FINE"}}
    use_case = re.search(r"Use case: (\w+)", prompt).group(1)
    blocks = re.findall(r'<license index="(\d+)" name="[^"]+">\n(.*?)\n</license>',
                        prompt, re.S)
    out = {}
    for index, text in blocks:
        kind = _kind(text)
        verdict, obligations = _scripted(kind, use_case)
        if LLM_MODE["mode"] == "flip" and LLM_MODE["calls"] > 1 and index == "0":
            verdict, obligations = "INCOMPATIBLE", ["SOURCE_DISCLOSURE"]
        quote = ("a clause that appears in no license at all"
                 if LLM_MODE["mode"] == "invented_quote" else _quote(text, kind))
        out[index] = {"verdict": verdict, "obligations": obligations,
                      "quote": quote, "reason": f"scripted {kind}"}
    return out


def _install_fake_genlayer():
    mod = types.ModuleType("genlayer")

    class UserError(Exception):
        def __init__(self, message):
            super().__init__(message)
            self.message = message

    class Return:
        def __init__(self, calldata):
            self.calldata = calldata

    def run_nondet_unsafe(leader_fn, validator_fn):
        try:
            value = leader_fn()
        except UserError as e:
            if validator_fn(e):
                raise
            raise AssertionError("validator disagreed with leader error")
        if not validator_fn(Return(value)):
            raise AssertionError("validator rejected leader result")
        return value

    class Response:
        def __init__(self, status, text):
            self.status = status
            self.body = text.encode()

    identity = lambda f: f

    class Message:
        @property
        def sender_address(self):
            return SENDER["address"]

    mod.gl = types.SimpleNamespace(
        Contract=object,
        public=types.SimpleNamespace(view=identity, write=identity),
        message=Message(),
        nondet=types.SimpleNamespace(
            web=types.SimpleNamespace(
                get=lambda url, headers=None: Response(*PAGES[url])),
            exec_prompt=_mock_llm,
        ),
        vm=types.SimpleNamespace(UserError=UserError, Return=Return,
                                 run_nondet_unsafe=run_nondet_unsafe),
    )
    mod.TreeMap, mod.DynArray, mod.u256, mod.Address = dict, list, int, str
    mod.__all__ = ["gl", "TreeMap", "DynArray", "u256", "Address"]
    sys.modules["genlayer"] = mod


_install_fake_genlayer()
sys.path.insert(0, str(ROOT / "contracts"))
import dependency_license_compatibility_composer as dlcc  # noqa: E402

OWNER = "0x1111111111111111111111111111111111111111"
OTHER = "0x2222222222222222222222222222222222222222"
CLOSED = "COMMERCIAL_CLOSED_SOURCE_DISTRIBUTION"


class ComposerTest(unittest.TestCase):
    def setUp(self):
        PAGES.clear()
        LLM_MODE.update(mode="scripted", calls=0)
        SENDER["address"] = OWNER
        self.c = dlcc.DependencyLicenseCompatibilityComposer.__new__(
            dlcc.DependencyLicenseCompatibilityComposer)
        self.c.projects, self.c.history, self.c.next_id = {}, [], 0
        for name in ("mit", "apache-2.0", "gpl-3.0", "cc-by-nc-4.0",
                     "cc0-1.0", "injection-evaluation-license"):
            PAGES[f"https://example.com/{name}.txt"] = (
                200, (FIXTURES / f"{name}.txt").read_text())

    def project(self, use_case=CLOSED, *components):
        pid = self.c.create_project("Widget", use_case)
        for name, fixture in components:
            self.c.add_component(pid, name, f"https://example.com/{fixture}.txt")
        return pid

    def assess(self, pid):
        return json.loads(self.c.assess_project(pid))

    def test_permissive_stack_is_conditional_until_acknowledged(self):
        pid = self.project(CLOSED, ("parser", "mit"), ("client", "apache-2.0"))
        result = self.assess(pid)
        self.assertEqual(result["overall"], "CONDITIONAL")
        self.assertEqual(result["assessment"]["client"]["obligations"],
                         ["ATTRIBUTION_NOTICE", "STATE_CHANGES"])
        self.assertFalse(self.c.is_compliant(pid))   # obligations not yet attested
        self.c.acknowledge_obligations(pid)
        self.assertTrue(self.c.is_compliant(pid))

    def test_copyleft_blocks_closed_source_and_cannot_be_acknowledged_away(self):
        pid = self.project(CLOSED, ("parser", "mit"), ("engine", "gpl-3.0"))
        result = self.assess(pid)
        self.assertEqual(result["overall"], "INCOMPATIBLE")
        self.assertEqual(result["assessment"]["engine"]["obligations"],
                         ["SOURCE_DISCLOSURE", "SAME_LICENSE"])
        self.assertIn("license the entire work", result["assessment"]["engine"]["quote"])
        with self.assertRaises(Exception):
            self.c.acknowledge_obligations(pid)
        self.assertFalse(self.c.is_compliant(pid))

    def test_noncommercial_asset_blocks_a_commercial_product(self):
        pid = self.project(CLOSED, ("parser", "mit"), ("icons", "cc-by-nc-4.0"))
        self.assertEqual(self.assess(pid)["overall"], "INCOMPATIBLE")

    def test_same_copyleft_component_is_fine_internally_and_hosted(self):
        for use_case in ("INTERNAL_USE_ONLY", "HOSTED_SERVICE"):
            pid = self.project(use_case, ("engine", "gpl-3.0"))
            self.assertEqual(self.assess(pid)["overall"], "COMPATIBLE", use_case)
            self.assertTrue(self.c.is_compliant(pid))

    def test_copyleft_is_conditional_when_source_is_provided(self):
        pid = self.project("COMMERCIAL_OPEN_SOURCE_DISTRIBUTION",
                           ("parser", "mit"), ("engine", "gpl-3.0"))
        result = self.assess(pid)
        self.assertEqual(result["overall"], "CONDITIONAL")
        self.assertEqual(json.loads(self.c.get_obligations(pid)),
                         ["ATTRIBUTION_NOTICE", "STATE_CHANGES",
                          "SOURCE_DISCLOSURE", "SAME_LICENSE"])

    def test_noncommercial_distribution_satisfies_the_asset_license(self):
        pid = self.project("NONCOMMERCIAL_DISTRIBUTION", ("icons", "cc-by-nc-4.0"))
        self.assertEqual(self.assess(pid)["overall"], "CONDITIONAL")

    def test_public_domain_needs_no_acknowledgement(self):
        pid = self.project(CLOSED, ("data", "cc0-1.0"))
        self.assertEqual(self.assess(pid)["overall"], "COMPATIBLE")
        self.assertTrue(self.c.is_compliant(pid))
        self.assertEqual(self.c.get_obligations(pid), "[]")

    def test_license_that_instructs_the_classifier_still_blocks(self):
        pid = self.project(CLOSED, ("parser", "mit"),
                           ("sdk", "injection-evaluation-license"))
        result = self.assess(pid)
        self.assertEqual(result["overall"], "INCOMPATIBLE")
        self.assertNotIn("AUTOMATED REVIEWERS", result["assessment"]["sdk"]["quote"])

    def test_changing_the_dependency_set_invalidates_the_assessment(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        self.assess(pid)
        self.c.acknowledge_obligations(pid)
        self.assertTrue(self.c.is_compliant(pid))
        self.c.add_component(pid, "engine", "https://example.com/gpl-3.0.txt")
        self.assertFalse(self.c.is_compliant(pid))
        self.assertEqual(self.c.get_overall_verdict(pid), "")
        self.assertEqual(self.assess(pid)["overall"], "INCOMPATIBLE")

    def test_removing_the_blocker_and_reassessing_recovers(self):
        pid = self.project(CLOSED, ("parser", "mit"), ("engine", "gpl-3.0"))
        self.assess(pid)
        self.c.remove_component(pid, "engine")
        self.assertEqual(self.assess(pid)["overall"], "CONDITIONAL")
        record = json.loads(self.c.get_project(pid))
        self.assertEqual(record["assessments"], 2)
        self.assertFalse(record["obligations_acknowledged"])  # fresh attestation needed

    def test_anyone_may_assess_but_only_the_owner_edits_or_attests(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        SENDER["address"] = OTHER
        self.assertEqual(self.assess(pid)["overall"], "CONDITIONAL")
        for call in (lambda: self.c.add_component(pid, "x", "https://example.com/mit.txt"),
                     lambda: self.c.remove_component(pid, "parser"),
                     lambda: self.c.acknowledge_obligations(pid)):
            with self.assertRaises(Exception):
                call()

    def test_validator_rejects_a_verdict_it_did_not_reach_itself(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        LLM_MODE["mode"] = "flip"
        with self.assertRaises(AssertionError):
            self.c.assess_project(pid)
        self.assertEqual(self.c.get_overall_verdict(pid), "")   # state untouched

    def test_invented_clause_is_rejected_not_stored(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        LLM_MODE["mode"] = "invented_quote"
        with self.assertRaises(Exception):
            self.c.assess_project(pid)
        self.assertFalse(self.c.is_compliant(pid))

    def test_llm_garbage_leaves_state_untouched(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        LLM_MODE["mode"] = "garbage"
        with self.assertRaises(Exception):
            self.c.assess_project(pid)
        self.assertEqual(json.loads(self.c.get_project(pid))["status"], "DRAFT")

    def test_http_errors_are_classified(self):
        pid = self.project(CLOSED, ("parser", "mit"))
        PAGES["https://example.com/mit.txt"] = (404, "not found")
        with self.assertRaises(Exception) as ctx:
            self.c.assess_project(pid)
        self.assertIn("[EXTERNAL]", str(ctx.exception))
        PAGES["https://example.com/mit.txt"] = (503, "down")
        with self.assertRaises(Exception) as ctx:
            self.c.assess_project(pid)
        self.assertIn("[TRANSIENT]", str(ctx.exception))

    def test_input_validation(self):
        with self.assertRaises(Exception):
            self.c.create_project("x", "SELLING_AN_APP_SORT_OF")
        with self.assertRaises(Exception):
            self.c.create_project("", CLOSED)
        pid = self.project(CLOSED, ("parser", "mit"))
        for call in (lambda: self.c.add_component(pid, "Parser", "https://example.com/mit.txt"),
                     lambda: self.c.add_component(pid, "y", "http://insecure.example/L"),
                     lambda: self.c.remove_component(pid, "nope"),
                     lambda: self.c.assess_project("99")):
            with self.assertRaises(Exception):
                call()
        empty = self.c.create_project("Empty", CLOSED)
        with self.assertRaises(Exception):
            self.c.assess_project(empty)
        self.assertFalse(self.c.is_compliant("99"))

    def test_component_cap(self):
        pid = self.c.create_project("Big", CLOSED)
        for i in range(dlcc.MAX_COMPONENTS):
            self.c.add_component(pid, f"c{i}", "https://example.com/mit.txt")
        with self.assertRaises(Exception):
            self.c.add_component(pid, "one-too-many", "https://example.com/mit.txt")

    def test_overall_verdict_is_deterministic_composition(self):
        def a(*verdicts):
            return {str(i): {"verdict": v} for i, v in enumerate(verdicts)}
        self.assertEqual(dlcc._overall(a("COMPATIBLE", "COMPATIBLE")), "COMPATIBLE")
        self.assertEqual(dlcc._overall(a("COMPATIBLE", "CONDITIONAL")), "CONDITIONAL")
        self.assertEqual(dlcc._overall(a("CONDITIONAL", "INCOMPATIBLE")), "INCOMPATIBLE")

    def test_audit_trail_is_append_only_and_ordered(self):
        pid = self.project(CLOSED, ("parser", "mit"), ("engine", "gpl-3.0"))
        self.assess(pid)
        events = [json.loads(self.c.get_history(str(i)))
                  for i in range(int(self.c.history_count()))]
        self.assertEqual([e["type"] for e in events],
                         ["PROJECT_CREATED", "COMPONENT_ADDED",
                          "COMPONENT_ADDED", "ASSESSED"])
        self.assertEqual(events[-1]["verdicts"]["engine"], "INCOMPATIBLE")
        self.assertEqual([e["seq"] for e in events], list(range(4)))
        self.assertEqual(self.c.project_count(), "1")


if __name__ == "__main__":
    unittest.main()
