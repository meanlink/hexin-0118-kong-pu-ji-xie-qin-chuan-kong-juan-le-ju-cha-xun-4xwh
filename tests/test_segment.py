from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_read_installed_business_record(self):
        response = self.call('segment-record', {'segment': 'cuts3'}, role='viewer')
        self.assertEqual(response['found'], True)

    def test_reject_nonconforming_field(self):
        self.rejected(400, 'trim-segment', {'segment': None, 'scan': 'sessionB', 'from_tick': 12, 'to_tick': 90, 'staff': 'Ari'}, role='operator', code='invalid_input')

    def test_reject_missing_reference(self):
        self.rejected(404, 'segment-record', {'segment': 'not-registered'}, role='viewer', code='missing_record')

    def test_reject_duplicate_business_key(self):
        self.rejected(409, 'trim-segment', {'segment': 'cuts3', 'scan': 'sessionB', 'from_tick': 12, 'to_tick': 90, 'staff': 'Ari'}, role='operator', code='constraint')

    def test_segment_inventory(self):
        response = self.call('segment-inventory', {'scan': 'sessionB'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_scan_overlap(self):
        response = self.call('scan-overlap', {'scan': 'sessionB', 'right': 40, 'left': 22}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_punch_activity(self):
        response = self.call('punch-activity', {'segment': 'cuts3'}, role='viewer')
        self.assertEqual(response['count'], 3)

    def test_staff_segments(self):
        response = self.call('staff-segments', {'staff': 'Ari'}, role='operator')
        self.assertEqual(response['count'], 1)

    def test_revise_spool_segments(self):
        response = self.call('revise-spool-segments', {'scan': 'sessionB'}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_masked_holes(self):
        response = self.call('masked-holes', {'segment': 'cuts3'}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_reject_lost_hole(self):
        self.rejected(409, 'map-hole', {'segment': 'cuts3', 'track': 80, 'tick': 31}, role='operator', code='outside_trim')
