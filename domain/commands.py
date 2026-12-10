"""业务命令和角色边界。"""
from domain import roll, scan, segment, tune, match, phrase

OPERATIONS = {
    'shelve-roll': (roll.shelve_roll, ('admin',)),
    'roll-record': (roll.roll_record, ('viewer', 'operator', 'admin')),
    'housing-labels': (roll.housing_labels, ('viewer', 'operator', 'admin')),
    'paper-compatibility': (roll.paper_compatibility, ('viewer', 'operator', 'admin')),
    'roll-track-sizes': (roll.roll_track_sizes, ('viewer', 'operator', 'admin')),
    'fragile-rolls': (roll.fragile_rolls, ('operator', 'admin')),
    'restoration-material': (roll.restoration_material, ('operator', 'admin')),
    'nearest-format': (roll.nearest_format, ('viewer', 'operator', 'admin')),
    'mark-fragile': (roll.mark_fragile, ('admin',)),
    'register-spool': (scan.register_spool, ('operator', 'admin')),
    'scan-record': (scan.scan_record, ('viewer', 'operator', 'admin')),
    'scan-inventory': (scan.scan_inventory, ('viewer', 'operator', 'admin')),
    'mirrored-scans': (scan.mirrored_scans, ('viewer', 'operator', 'admin')),
    'scan-lengths': (scan.scan_lengths, ('viewer', 'operator', 'admin')),
    'turning-readers': (scan.turning_readers, ('operator', 'admin')),
    'rejected-scans': (scan.rejected_scans, ('admin',)),
    'scan-at-speed': (scan.scan_at_speed, ('viewer', 'operator', 'admin')),
    'reject-spool': (scan.reject_spool, ('admin',)),
    'recalibrate-reader': (scan.recalibrate_reader, ('operator', 'admin')),
    'trim-segment': (segment.trim_segment, ('operator', 'admin')),
    'segment-record': (segment.segment_record, ('viewer', 'operator', 'admin')),
    'segment-inventory': (segment.segment_inventory, ('viewer', 'operator', 'admin')),
    'scan-overlap': (segment.scan_overlap, ('viewer', 'operator', 'admin')),
    'punch-activity': (segment.punch_activity, ('viewer', 'operator', 'admin')),
    'staff-segments': (segment.staff_segments, ('operator', 'admin')),
    'revise-spool-segments': (segment.revise_spool_segments, ('operator', 'admin')),
    'masked-holes': (segment.masked_holes, ('operator', 'admin')),
    'map-hole': (segment.map_hole, ('operator', 'admin')),
    'mask-tear': (segment.mask_tear, ('admin',)),
    'catalog-tune': (tune.catalog_tune, ('admin',)),
    'tune-record': (tune.tune_record, ('viewer', 'operator', 'admin')),
    'collection-index': (tune.collection_index, ('viewer', 'operator', 'admin')),
    'metrical-types': (tune.metrical_types, ('viewer', 'operator', 'admin')),
    'available-scores': (tune.available_scores, ('viewer', 'operator', 'admin')),
    'retired-tunes': (tune.retired_tunes, ('operator', 'admin')),
    'motif-events': (tune.motif_events, ('viewer', 'operator', 'admin')),
    'durations-by-tune': (tune.durations_by_tune, ('operator', 'admin')),
    'retire-tune': (tune.retire_tune, ('admin',)),
    'annotate-motif': (tune.annotate_motif, ('operator', 'admin')),
    'bind-match': (match.bind_match, ('admin',)),
    'match-record': (match.match_record, ('viewer', 'operator', 'admin')),
    'roll-certificates': (match.roll_certificates, ('viewer', 'operator', 'admin')),
    'tune-uses': (match.tune_uses, ('viewer', 'operator', 'admin')),
    'timing-register': (match.timing_register, ('viewer', 'operator', 'admin')),
    'low-confidence-issues': (match.low_confidence_issues, ('operator', 'admin')),
    'stale-certificates': (match.stale_certificates, ('admin',)),
    'tempo-candidates': (match.tempo_candidates, ('viewer', 'operator', 'admin')),
    # 展柜试听起点：分辨率无关乐句查寻、定位证与晚到验孔流转。
    'phrase-library': (phrase.phrase_library, ('viewer', 'operator', 'admin')),
    'phrase-search': (phrase.phrase_search, ('viewer', 'operator', 'admin')),
    'phrase-exhibit': (phrase.phrase_exhibit, ('viewer', 'operator', 'admin')),
    'phrase-audition': (phrase.phrase_audition, ('viewer', 'operator', 'admin')),
    'phrase-scenario': (phrase.phrase_scenario, ('viewer', 'operator', 'admin')),
    'phrase-certify': (phrase.phrase_certify, ('operator', 'admin')),
    'phrase-certificate': (phrase.phrase_certificate, ('viewer', 'operator', 'admin')),
    'phrase-inspect-hole': (phrase.phrase_inspect_hole, ('operator', 'admin')),
}

# Business decisions must be recomputed against current revisions and controls.
NO_REPLAY = frozenset(OPERATIONS)


def worker_once(conn):
    match.expire(conn)
