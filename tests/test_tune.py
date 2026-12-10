from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_read_installed_business_record(self):
        response = self.call('tune-record', {'tune': 'ben-12'}, role='viewer')
        self.assertEqual(response['found'], True)

    def test_reject_nonconforming_field(self):
        self.rejected(400, 'catalog-tune', {'tune': None, 'collection': 'harps', 'title': 'A minor round', 'meter': 3}, role='admin', code='invalid_input')

    def test_reject_writer_with_insufficient_role(self):
        self.rejected(403, 'catalog-tune', {'tune': 'ben-12', 'collection': 'harps', 'title': 'A minor round', 'meter': 3}, role='viewer', code='forbidden')

    def test_reject_missing_reference(self):
        self.rejected(404, 'tune-record', {'tune': 'not-registered'}, role='viewer', code='missing_record')

    def test_reject_duplicate_business_key(self):
        self.rejected(409, 'catalog-tune', {'tune': 'ben-12', 'collection': 'harps', 'title': 'A minor round', 'meter': 3}, role='admin', code='constraint')

    def test_collection_index(self):
        response = self.call('collection-index', {'collection': 'harps'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_metrical_types(self):
        response = self.call('metrical-types', {'collection': 'harps'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_available_scores(self):
        response = self.call('available-scores', {'collection': 'harps'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_retired_tunes(self):
        response = self.call('retired-tunes', {'collection': 'harps'}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_motif_events(self):
        response = self.call('motif-events', {'tune': 'ben-12'}, role='viewer')
        self.assertEqual(response['count'], 3)

    def test_durations_by_tune(self):
        response = self.call('durations-by-tune', {'collection': 'harps'}, role='operator')
        self.assertEqual(response['count'], 1)

    def test_reject_motif_missing_title(self):
        self.rejected(404, 'annotate-motif', {'tune': 'none', 'track': 1, 'offset_tick': 0}, role='operator', code='missing_record')
