"""Which of a case's passages a case answer reads beside its claims."""

import unittest
import uuid
from unittest import mock

from sealbook.agents import ask, read


def passage(sha, start, size, sensitive=False):
    return read.Claim(
        id=uuid.uuid4(),
        subject=f"blob:{sha}",
        person=None,
        prop="passage",
        text="x" * size,
        lo=None,
        hi=None,
        source=sha,
        span_blob=sha,
        span={"start": start, "end": start + size},
        tier="unconfirmed",
        sensitive=sensitive,
    )


class PickTest(unittest.TestCase):
    def test_a_small_case_is_read_whole_without_sensitive_files(self):
        a, b, secret = (
            passage("a", 0, 10),
            passage("b", 0, 10),
            passage("s", 0, 10, True),
        )
        self.assertEqual(ask.pick([a, b, secret], []), [a, b])

    def test_a_large_case_reads_around_the_kept_claims_first(self):
        far, near = passage("a", 0, 60), passage("b", 100, 60)
        claim = passage("b", 120, 5)  # stands in for a kept claim on that span
        with mock.patch.object(ask, "PASSAGE_CHARS", 100):
            self.assertEqual(ask.pick([far, near], [claim]), [near])


class FictionTest(unittest.TestCase):
    def test_the_case_study_notice_is_not_read_as_evidence(self):
        for text in (
            "Mill Bridge today.\n\nFictional: the account, the caption and the date are invented.\n",
            'Mill Bridge today.\nFictional document for the Sealbook case study "X".',
            "Mill Bridge today.\nFictional. Every name, business and place in this case is invented.",
        ):
            self.assertEqual(ask.FICTION.sub("", text).strip(), "Mill Bridge today.")


class FictionScopeTest(unittest.TestCase):
    def test_a_real_source_keeps_its_own_words(self):
        text = "Fictional: the account given by the officer was false."
        self.assertEqual(ask.FICTION.sub("", text), text)


class LockedTest(unittest.TestCase):
    def test_a_copy_match_needs_both_files_revealed(self):
        from types import SimpleNamespace

        match = passage("a", 0, 5)
        case = SimpleNamespace(
            depends={match.id: ("b",)},
            docs={"a": {"sensitive": False}, "b": {"sensitive": True}},
        )
        with mock.patch.object(ask, "granted", lambda sha: False):
            self.assertEqual(ask.locked(case, match), ["b"])
        with mock.patch.object(ask, "granted", lambda sha: sha == "b"):
            self.assertEqual(ask.locked(case, match), [])


if __name__ == "__main__":
    unittest.main()
