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


if __name__ == "__main__":
    unittest.main()
