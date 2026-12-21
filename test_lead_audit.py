import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory

from lead_audit import main


class AuditTests(unittest.TestCase):
    def invoke(self, expected, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(arg) for arg in args])
        self.assertEqual(code, expected, err.getvalue())
        for sample in ("PRIVATE", "resp_salesforce", "00Q-", "secret@example.invalid"):
            self.assertNotIn(sample, out.getvalue() + err.getvalue())
        if code == 2:
            self.assertFalse(out.getvalue())
            self.assertTrue(err.getvalue())
            return None
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def run_csv(self, expected, source, salesforce, *options):
        with TemporaryDirectory() as d:
            left, right = (Path(d) / f"PRIVATE{x}.csv" for x in [1, 2])
            left.write_bytes(source.encode("utf-8"))
            right.write_bytes(salesforce.encode("utf-8"))
            return self.invoke(expected, left, right, *options)

    def test_guide_examples(self):
        d = Path(__file__).parent / "examples"
        result = self.invoke(1, d / "source.csv", d / "salesforce.csv",
                             "--attempts", d / "attempts.csv")
        self.assertEqual(result["unique_source_responses"], 3)
        self.assertEqual(result["distinct_person_ids_in_source_matches"], 2)
        self.assertEqual(result["flags"], {"multiple_attempts": 1})
        self.assertEqual(result["details"][0]["attempt_rows"], [2, 3])
        self.assertEqual(result["details"][0]["salesforce_rows"], [2])

    def test_many_responses_one_person(self):
        result = self.run_csv(0, "response_id\n1\n2\n", "response_id,person_id\n1,A\n2,A\n")
        self.assertEqual(result["unique_source_responses"], 2)
        self.assertEqual(result["distinct_person_ids_in_source_matches"], 1)
        self.assertEqual(result["details"], [])

    def test_bom_mapped_ids_and_no_private_fields(self):
        result = self.run_csv(0, '\ufeff"ID, Source",email\r\n0001,secret@example.invalid\r\n',
                              "Id,Sync_Key__c\nPRIVATE,0001\n",
                              "--source-id", "ID, Source", "--crm-id", "Sync_Key__c",
                              "--person-id", "Id", "--all")
        self.assertEqual(result["details"][0]["source_rows"], [2])
        self.assertEqual(result["details"][0]["salesforce_rows"], [2])

    def test_case_punctuation_zeros_and_spaces(self):
        for altered in ("A_B", "a-b", " a_b", "a_b ", "0a_b"):
            r = self.run_csv(1, "response_id\na_b\n", f"response_id,person_id\n{altered},A\n")
            self.assertEqual(r["flags"]["no_salesforce_row"], 1)
            self.assertEqual(r["flags"]["outside_source"], 1)
            self.assertEqual(r["distinct_person_ids_in_source_matches"], 0)

    def test_repeated_rows_vs_conflicting_people(self):
        r = self.run_csv(1, "response_id\n1\n1\n", "response_id,person_id\n1,A\n1,A\n1,B\n")
        self.assertEqual(r["unique_source_responses"], 1)
        self.assertEqual(r["flags"], {"multiple_people": 1, "repeated_source": 1,
                                      "repeated_person_receipt": 1})
        self.assertEqual(r["details"][0]["person_count"], 2)

    def test_blank_and_unknown_never_join(self):
        r = self.run_csv(1, 'response_id\n\n"  "\nUnknown\n',
                         'response_id,person_id\n,PRIVATE\nUnknown,\n')
        self.assertEqual(r["unique_source_responses"], 0)
        self.assertEqual(r["unkeyed_rows"], 5)
        self.assertEqual(r["flags"]["missing_response_id"], 5)
        self.assertEqual(len(r["details"]), 5)

    def test_partial_match_and_padded_ids(self):
        r = self.run_csv(1, "response_id\n 1\n", "response_id,person_id\n 1,\n 1,A \n")
        self.assertEqual(r["flags"], {"missing_person_id": 1, "response_whitespace": 1,
                                      "person_whitespace": 1})

    def test_empty_salesforce_export(self):
        r = self.run_csv(1, "response_id\nPRIVATE\n", "response_id,person_id\n")
        self.assertEqual(r["flags"], {"no_salesforce_row": 1})

    def test_reject_missing_or_ambiguous_columns(self):
        for header in ("response_id,response_id,person_id", "response_id", ""):
            self.run_csv(2, "response_id\nPRIVATE\n", header)
        self.run_csv(2, "response_id\n1", "response_id\n1", "--person-id", "response_id")

    def test_bad_input_does_not_leak(self):
        for bad in ('"PRIVATE', "PRIVATE,unexpected", ""):
            self.run_csv(2, "response_id\n" + bad, "response_id,person_id\n")
        self.invoke(2, "/PRIVATE/path-does-not-exist", "PRIVATE")

    def test_extra_attempt_orphan(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "attempts.csv"
            p.write_text("Key\n1\n2\n2\n")
            r = self.run_csv(1, "response_id\n1\n", "response_id,person_id\n1,A\n",
                             "--attempts", p, "--attempt-id", "Key")
        self.assertEqual(r["flags"], {"multiple_attempts": 1, "outside_source": 1})
        self.assertEqual(r["details"][0]["attempt_rows"], [3, 4])


if __name__ == "__main__":
    unittest.main()
