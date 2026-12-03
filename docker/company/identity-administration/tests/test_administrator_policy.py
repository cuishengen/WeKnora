"""Standalone synthetic-identity checks; no runtime, files, keys or network."""

import copy
import unittest

from administrator_policy import AdministratorPolicy


ISSUER = "https://login.example.com"
FIRST = "00000000-0000-4000-8000-000000000001"
SECOND = "00000000-0000-4000-8000-000000000002"
ENTRY = {"issuer": ISSUER, "sub": FIRST, "wecom_id": "EmployeeA"}


class PolicyTests(unittest.TestCase):
    def test_exact_triple_and_case_are_required(self):
        policy = AdministratorPolicy([ENTRY], ISSUER)
        self.assertTrue(policy.contains(ISSUER, FIRST, "EmployeeA"))
        self.assertFalse(policy.contains("https://other.example.com", FIRST, "EmployeeA"))
        self.assertFalse(policy.contains(ISSUER, SECOND, "EmployeeA"))
        self.assertFalse(policy.contains(ISSUER, FIRST, "employeea"))

    def test_grants_are_immutable_after_construction(self):
        entries = [copy.deepcopy(ENTRY)]
        policy = AdministratorPolicy(entries, ISSUER)
        entries[0]["sub"] = SECOND
        self.assertTrue(policy.contains(ISSUER, FIRST, "EmployeeA"))
        self.assertFalse(policy.contains(ISSUER, SECOND, "EmployeeA"))

    def test_empty_policy_has_no_delegates(self):
        self.assertFalse(AdministratorPolicy([], ISSUER).contains(ISSUER, FIRST, "EmployeeA"))

    def test_schema_limits_and_unknown_fields_are_rejected(self):
        for value in (None, {}, True, [ENTRY] * 17, [dict(ENTRY, extra=True)]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                AdministratorPolicy(value, ISSUER)

    def test_invalid_identity_fields_are_rejected(self):
        for fields in ({"issuer": "https://other.example.com"}, {"sub": "not-a-uuid"},
                       {"sub": FIRST.replace("-", "")}, {"wecom_id": ""},
                       {"wecom_id": "Employee A"}, {"wecom_id": "Employee\x00A"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                AdministratorPolicy([dict(ENTRY, **fields)], ISSUER)

    def test_duplicate_subject_or_account_is_rejected(self):
        for second in (dict(ENTRY), dict(ENTRY, wecom_id="OtherAccount"), dict(ENTRY, sub=SECOND)):
            with self.subTest(second=second), self.assertRaises(ValueError):
                AdministratorPolicy([ENTRY, second], ISSUER)

    def test_distinct_verified_triples_can_coexist(self):
        second = dict(ENTRY, sub=SECOND, wecom_id="OtherAccount")
        policy = AdministratorPolicy([ENTRY, second], ISSUER)
        self.assertTrue(policy.contains(ISSUER, FIRST, "EmployeeA"))
        self.assertTrue(policy.contains(ISSUER, SECOND, "OtherAccount"))


if __name__ == "__main__":
    unittest.main()
