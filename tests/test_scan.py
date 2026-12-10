from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_read_installed_business_record(self):
        response = self.call('scan-record', {'scan': 'sessionB'}, role='viewer')
        self.assertEqual(response['found'], True)

    def test_reject_nonconforming_field(self):
        self.rejected(400, 'register-spool', {'scan': None, 'roll': 'PR88', 'reader': 'dovecote', 'ticks': 96, 'direction': 1, 'step_ms': 25}, role='operator', code='invalid_input')

    def test_reject_missing_reference(self):
        self.rejected(404, 'scan-record', {'scan': 'not-registered'}, role='viewer', code='missing_record')

    def test_reject_duplicate_business_key(self):
        self.rejected(409, 'register-spool', {'scan': 'sessionB', 'roll': 'PR88', 'reader': 'dovecote', 'ticks': 96, 'direction': 1, 'step_ms': 25}, role='operator', code='constraint')

    def test_scan_inventory(self):
        response = self.call('scan-inventory', {'roll': 'PR88'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_mirrored_scans(self):
        response = self.call('mirrored-scans', {}, role='viewer')
        self.assertEqual(response['count'], 0)

    def test_scan_lengths(self):
        response = self.call('scan-lengths', {'roll': 'PR88', 'length': 2400}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_turning_readers(self):
        response = self.call('turning-readers', {'step_ms': 25}, role='operator')
        self.assertEqual(response['count'], 1)

    def test_rejected_scans(self):
        response = self.call('rejected-scans', {'roll': 'PR88'}, role='admin')
        self.assertEqual(response['count'], 0)

    def test_scan_at_speed(self):
        response = self.call('scan-at-speed', {'reader': 'dovecote', 'time': 26}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_reject_bad_direction(self):
        self.rejected(409, 'register-spool', {'scan': 'sessionB', 'roll': 'PR88', 'reader': 'dovecote', 'ticks': 96, 'direction': 0, 'step_ms': 25}, role='operator', code='unreadable_roll')
