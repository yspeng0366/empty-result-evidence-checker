import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from empty_result_evidence import VERDICTS, assess_empty_result, summarize

GOOD = {
    "result_kind": "empty_list",
    "inspected_explicitly": True,
    "coverage_complete": True,
    "error_masked_as_empty": False,
    "source_authoritative": True,
}


def ev(**over):
    d = dict(GOOD)
    d.update(over)
    return d


class TestAssess(unittest.TestCase):
    def test_absence_confirmed_empty_list(self):
        self.assertEqual(assess_empty_result(ev())["verdict"], "absence_confirmed")

    def test_absence_confirmed_not_found(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="not_found"))["verdict"],
            "absence_confirmed")

    def test_no_explicit_inspection_unproven(self):
        self.assertEqual(
            assess_empty_result(ev(inspected_explicitly=False))["verdict"],
            "absence_unproven")

    def test_missing_inspection_unproven(self):
        d = ev(); del d["inspected_explicitly"]
        self.assertEqual(assess_empty_result(d)["verdict"], "absence_unproven")

    def test_incomplete_coverage_partial(self):
        self.assertEqual(
            assess_empty_result(ev(coverage_complete=False))["verdict"],
            "partial_coverage")

    def test_missing_coverage_partial_when_inspected(self):
        d = ev(); del d["coverage_complete"]
        self.assertEqual(assess_empty_result(d)["verdict"], "partial_coverage")

    def test_non_authoritative_unproven(self):
        self.assertEqual(
            assess_empty_result(ev(source_authoritative=False))["verdict"],
            "absence_unproven")

    def test_masking_not_ruled_out_unproven(self):
        d = ev(); del d["error_masked_as_empty"]
        self.assertEqual(assess_empty_result(d)["verdict"], "absence_unproven")

    def test_masked_error(self):
        self.assertEqual(
            assess_empty_result(ev(error_masked_as_empty=True))["verdict"],
            "error_masked_as_absence")

    def test_masked_error_beats_error_kind(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="permission_denied",
                                   error_masked_as_empty=True))["verdict"],
            "error_masked_as_absence")

    def test_masked_conflicts_present(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="present",
                                   error_masked_as_empty=True))["verdict"],
            "insufficient_evidence")

    def test_present(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="present"))["verdict"],
            "presence_confirmed")

    def test_error_kinds_never_absence(self):
        for kind in ("error", "timeout", "permission_denied", "transport_error"):
            with self.subTest(kind=kind):
                self.assertEqual(
                    assess_empty_result(ev(result_kind=kind))["verdict"],
                    "insufficient_evidence")

    def test_partial_kind(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="partial"))["verdict"],
            "partial_coverage")

    def test_bool_borrowed_int_rejected(self):
        for bad in (0, 1, "true", 1.0):
            with self.subTest(bad=bad):
                self.assertEqual(
                    assess_empty_result(ev(inspected_explicitly=bad))["verdict"],
                    "insufficient_evidence")

    def test_explicit_none_bool_rejected(self):
        self.assertEqual(
            assess_empty_result(ev(coverage_complete=None))["verdict"],
            "insufficient_evidence")

    def test_result_kind_type_strict(self):
        class S(str):
            pass
        for bad in (S("empty_list"), b"empty_list", 42, None, ["empty_list"]):
            with self.subTest(bad=repr(bad)):
                self.assertEqual(
                    assess_empty_result(ev(result_kind=bad))["verdict"],
                    "insufficient_evidence")

    def test_unknown_result_kind(self):
        self.assertEqual(
            assess_empty_result(ev(result_kind="gone"))["verdict"],
            "insufficient_evidence")

    def test_evidence_not_dict(self):
        for bad in (None, [], "empty_list", 42, {1, 2}):
            with self.subTest(bad=repr(bad)):
                self.assertEqual(
                    assess_empty_result(bad)["verdict"], "insufficient_evidence")

    def test_unknown_fields_not_echoed(self):
        d = ev(secret_field_xyz="hunter2-example", another_unknown=10 ** 30)
        out = assess_empty_result(d)
        self.assertEqual(out["verdict"], "absence_confirmed")
        self.assertNotIn("secret_field_xyz", str(out))
        self.assertNotIn("hunter2", str(out))

    def test_unhashable_values_do_not_crash(self):
        self.assertEqual(
            assess_empty_result(ev(inspected_explicitly=[]))["verdict"],
            "insufficient_evidence")
        self.assertEqual(
            assess_empty_result(ev(result_kind={}))["verdict"],
            "insufficient_evidence")

    def test_huge_int_bool_field_rejected(self):
        self.assertEqual(
            assess_empty_result(ev(source_authoritative=10 ** 100))["verdict"],
            "insufficient_evidence")

    def test_evil_dict_does_not_crash(self):
        class Evil(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
        self.assertEqual(
            assess_empty_result(Evil())["verdict"], "insufficient_evidence")

    def test_reasons_are_fixed_phrases(self):
        out = assess_empty_result(ev(inspected_explicitly=False,
                                     coverage_complete=False))
        self.assertIn("no_explicit_inspection", out["reasons"])
        self.assertIn("coverage_not_complete", out["reasons"])

    def test_verdict_always_known(self):
        for kind in ("empty_list", "not_found", "error", "timeout",
                     "permission_denied", "transport_error", "partial",
                     "present"):
            self.assertIn(assess_empty_result(ev(result_kind=kind))["verdict"],
                          VERDICTS)


class TestSummarize(unittest.TestCase):
    def test_counts(self):
        out = summarize(["absence_confirmed", {"verdict": "partial_coverage"},
                         "absence_confirmed"])
        self.assertEqual(out["absence_confirmed"], 2)
        self.assertEqual(out["partial_coverage"], 1)

    def test_unknown_and_unhashable_count_insufficient(self):
        out = summarize(["nope", ["x"], {"verdict": ["y"]}, None, 10 ** 30])
        self.assertEqual(out["insufficient_evidence"], 5)

    def test_malformed_iterable(self):
        self.assertEqual(summarize(None)["insufficient_evidence"], 1)
        self.assertEqual(summarize(42)["insufficient_evidence"], 1)

    def test_raising_generator(self):
        def gen():
            yield "absence_confirmed"
            raise ValueError("boom")
        self.assertEqual(summarize(gen())["insufficient_evidence"], 1)


class TestInvariants(unittest.TestCase):
    def test_only_two_combinations_confirm_absence(self):
        import itertools
        kinds = ("empty_list", "not_found", "error", "timeout",
                 "permission_denied", "transport_error", "partial", "present")
        fields = ("inspected_explicitly", "coverage_complete",
                  "error_masked_as_empty", "source_authoritative")
        confirmed = []
        for kind in kinds:
            for combo in itertools.product((True, False, None), repeat=4):
                d = {"result_kind": kind}
                for name, val in zip(fields, combo):
                    if val is not None:
                        d[name] = val
                if assess_empty_result(d)["verdict"] == "absence_confirmed":
                    confirmed.append((kind, combo))
        self.assertEqual(confirmed, [("empty_list", (True, True, False, True)),
                                     ("not_found", (True, True, False, True))])

    def test_each_bool_field_missing_or_mistyped_never_confirms(self):
        for name in ("inspected_explicitly", "coverage_complete",
                     "error_masked_as_empty", "source_authoritative"):
            d = ev(); del d[name]
            self.assertNotEqual(assess_empty_result(d)["verdict"],
                                "absence_confirmed")
            self.assertEqual(assess_empty_result(ev(**{name: 1}))["verdict"],
                             "insufficient_evidence")

    def test_summarize_empty_and_evil_entry(self):
        self.assertTrue(all(v == 0 for v in summarize([]).values()))

        class Evil(dict):
            def get(self, *a, **k):
                raise RuntimeError("boom")
        out = summarize([Evil(), "absence_confirmed"])
        self.assertEqual(out["insufficient_evidence"], 1)
        self.assertEqual(out["absence_confirmed"], 1)

    def test_summarize_iteration_failure_discards_partial(self):
        def gen():
            yield "absence_confirmed"
            yield "absence_confirmed"
            raise ValueError("boom")
        out = summarize(gen())
        self.assertEqual(out["absence_confirmed"], 0)
        self.assertEqual(out["insufficient_evidence"], 1)


if __name__ == "__main__":
    unittest.main()
