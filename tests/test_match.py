from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_reject_nonconforming_field(self):
        self.rejected(400, 'bind-match', {'match_key': None, 'segment': 'cuts3', 'tune': 'ben-12', 'segment_revision': 4, 'tune_revision': 1}, role='admin', code='invalid_input')

    def test_reject_writer_with_insufficient_role(self):
        self.rejected(403, 'bind-match', {'match_key': 'proof0', 'segment': 'cuts3', 'tune': 'ben-12', 'segment_revision': 4, 'tune_revision': 1}, role='viewer', code='forbidden')

    def test_reject_missing_reference(self):
        self.rejected(404, 'match-record', {'match_key': 'not-registered'}, role='viewer', code='missing_record')

    def test_roll_certificates(self):
        response = self.call('roll-certificates', {'roll': 'PR88'}, role='viewer')
        self.assertEqual(response['count'], 0)

    def test_tune_uses(self):
        response = self.call('tune-uses', {'tune': 'ben-12'}, role='viewer')
        self.assertEqual(response['count'], 0)

    def test_timing_register(self):
        response = self.call('timing-register', {'segment': 'cuts3'}, role='viewer')
        self.assertEqual(response['count'], 0)

    def test_low_confidence_issues(self):
        response = self.call('low-confidence-issues', {'ceiling': 0.9}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_stale_certificates(self):
        response = self.call('stale-certificates', {}, role='admin')
        self.assertEqual(response['count'], 0)

    def test_reject_stale_tune(self):
        self.rejected(409, 'bind-match', {'match_key': 'proof0', 'segment': 'cuts3', 'tune': 'ben-12', 'segment_revision': 4, 'tune_revision': 1}, role='admin', code='motif_unverified')

    def test_stale_certificate_after_punch_ingest(self):
        response = self.call('bind-match', {'match_key': 'proof0', 'segment': 'cuts3', 'tune': 'ben-12', 'segment_revision': 4, 'tune_revision': 4}, role='admin')
        self.assertEqual(response['segment_revision'], 4)
        response = self.call('map-hole', {'segment': 'cuts3', 'track': 7, 'tick': 65}, role='operator')

        response = self.call('segment-record', {'segment': 'cuts3'}, role='viewer')
        self.assertEqual(response['revision'], 5)
        self.rejected(409, 'bind-match', {'match_key': 'reuse', 'segment': 'cuts3', 'tune': 'ben-12', 'segment_revision': 4, 'tune_revision': 4}, role='admin', code='motif_unverified')
