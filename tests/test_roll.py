from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_read_installed_business_record(self):
        response = self.call('roll-record', {'roll': 'PR88'}, role='viewer')
        self.assertEqual(response['found'], True)

    def test_reject_nonconforming_field(self):
        self.rejected(400, 'shelve-roll', {'roll': None, 'box': 'thin', 'channels': 24, 'width_mm': 174, 'material': 'linen'}, role='admin', code='invalid_input')

    def test_reject_writer_with_insufficient_role(self):
        self.rejected(403, 'shelve-roll', {'roll': 'PR88', 'box': 'thin', 'channels': 24, 'width_mm': 174, 'material': 'linen'}, role='viewer', code='forbidden')

    def test_reject_missing_reference(self):
        self.rejected(404, 'roll-record', {'roll': 'not-registered'}, role='viewer', code='missing_record')

    def test_reject_duplicate_business_key(self):
        self.rejected(409, 'shelve-roll', {'roll': 'PR88', 'box': 'thin', 'channels': 24, 'width_mm': 174, 'material': 'linen'}, role='admin', code='constraint')

    def test_housing_labels(self):
        response = self.call('housing-labels', {'box': 'thin'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_paper_compatibility(self):
        response = self.call('paper-compatibility', {'opening': 175}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_roll_track_sizes(self):
        response = self.call('roll-track-sizes', {'box': 'thin'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_fragile_rolls(self):
        response = self.call('fragile-rolls', {'material': 'linen'}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_restoration_material(self):
        response = self.call('restoration-material', {'material': 'linen', 'box': 'thin'}, role='operator')
        self.assertEqual(response['count'], 1)

    def test_nearest_format(self):
        response = self.call('nearest-format', {'from_track': 20, 'to_track': 24}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_reject_unknown_paper_medium(self):
        self.rejected(400, 'shelve-roll', {'roll': 'PR88', 'box': 'thin', 'channels': 24, 'width_mm': 174, 'material': 'styrene'}, role='admin', code='paper_medium')
