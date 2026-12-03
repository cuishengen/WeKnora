"""Explicit company administration grants, separate from personal account ownership."""
import uuid


class AdministratorPolicy:
    def __init__(self, entries, issuer):
        if not isinstance(entries, list) or len(entries) > 16:
            raise ValueError("administrator-policy-rejected")
        identities, subjects, accounts = set(), set(), set()
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {"issuer", "sub", "wecom_id"}:
                raise ValueError("administrator-policy-rejected")
            subject, account = entry["sub"], entry["wecom_id"]
            if entry["issuer"] != issuer or not isinstance(subject, str) or \
                    not isinstance(account, str) or not 1 <= len(account) <= 256 or \
                    any(char.isspace() or ord(char) < 32 or 127 <= ord(char) <= 159 for char in account):
                raise ValueError("administrator-policy-rejected")
            try:
                canonical = str(uuid.UUID(subject))
            except (ValueError, AttributeError):
                raise ValueError("administrator-policy-rejected") from None
            if canonical != subject or subject in subjects or account in accounts:
                raise ValueError("administrator-policy-rejected")
            identities.add((entry["issuer"], subject, account))
            subjects.add(subject)
            accounts.add(account)
        self._identities = frozenset(identities)
        self.subjects = frozenset(subjects)

    def contains(self, issuer, subject, wecom_id):
        return (issuer, subject, wecom_id) in self._identities
