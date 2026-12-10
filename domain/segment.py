"""切段穿孔和局部屏蔽。"""
from domain.inputs import fail, integer, one, rows, text


def trim_segment(conn, body, role):
    segment = text(body, 'segment')
    scan = text(body, 'scan')
    from_tick = integer(body, 'from_tick')
    to_tick = integer(body, 'to_tick')
    staff = text(body, 'staff')
    scan_metadata=one(conn,'SELECT * FROM roll_scans WHERE scan=?',(scan,))
    if scan_metadata['state']!='checked' or from_tick>=to_tick or to_tick>=scan_metadata['ticks']:
        fail('Specify a usable continuous scan interval',code='bad_trim')

    row_id = conn.execute(
        'INSERT INTO segments (segment, scan, from_tick, to_tick, staff) VALUES (?, ?, ?, ?, ?)',
        (segment, scan, from_tick, to_tick, staff,),
    ).lastrowid
    conn.execute('UPDATE segments SET spool_revision=? WHERE segment=?',(scan_metadata['revision'],segment))
    recorded = one(
        conn,
        'SELECT segment, scan, from_tick, to_tick, staff FROM segments WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}



def segment_record(conn, body, role):
    segment = text(body, 'segment')
    item = one(
        conn,
        'SELECT * FROM segments WHERE segment=?',
        (segment,),
        'Unknown segments reference',
    )

    return {
        **dict(item),
        'found': True,
    }



def segment_inventory(conn, body, role):
    scan = text(body, 'scan')

    data = rows(
        conn,
        'SELECT segment,from_tick,to_tick,staff FROM segments WHERE scan=? ORDER BY from_tick,segment  LIMIT 100',
        (scan,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def scan_overlap(conn, body, role):
    scan = text(body, 'scan')
    right = integer(body, 'right')
    left = integer(body, 'left')

    data = rows(
        conn,
        'SELECT segment,from_tick,to_tick FROM segments WHERE scan=? AND from_tick<=? AND to_tick>=? ORDER BY from_tick  LIMIT 100',
        (scan, right, left,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def punch_activity(conn, body, role):
    segment = text(body, 'segment')

    data = rows(
        conn,
        'SELECT track,count(*) punches FROM holes WHERE segment=? GROUP BY track ORDER BY track  LIMIT 100',
        (segment,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def staff_segments(conn, body, role):
    staff = text(body, 'staff')

    data = rows(
        conn,
        'SELECT scan,segment,from_tick,to_tick FROM segments WHERE staff=? ORDER BY scan,from_tick  LIMIT 100',
        (staff,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def revise_spool_segments(conn, body, role):
    scan = text(body, 'scan')

    data = rows(
        conn,
        'SELECT s.segment,s.spool_revision,c.revision FROM segments s JOIN roll_scans c USING(scan) WHERE s.scan=? AND s.spool_revision!=c.revision ORDER BY s.segment  LIMIT 100',
        (scan,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def masked_holes(conn, body, role):
    segment = text(body, 'segment')

    data = rows(
        conn,
        "SELECT track,tick FROM holes WHERE segment=? AND visible='no' ORDER BY tick,track  LIMIT 100",
        (segment,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def map_hole(conn, body, role):
    segment = text(body, 'segment')
    track = integer(body, 'track', 1,96)
    tick = integer(body, 'tick')
    limits=provenance(conn,segment)
    if track>limits['channels'] or not limits['from_tick']<=tick<=limits['to_tick']:
        fail('Hole not on a live track in this segment',code='outside_trim')

    row_id = conn.execute(
        'INSERT INTO holes (segment, track, tick) VALUES (?, ?, ?)',
        (segment, track, tick,),
    ).lastrowid
    conn.execute('UPDATE segments SET revision=revision+1 WHERE segment=?',(segment,))
    recorded = one(
        conn,
        'SELECT segment, track, tick FROM holes WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}




def mask_tear(conn,body,role):
    segment=text(body,'segment'); track=integer(body,'track',1,96); tick=integer(body,'tick')
    result=conn.execute("UPDATE holes SET visible='no' WHERE segment=? AND track=? AND tick=? AND visible='yes'",(segment,track,tick))
    if not result.rowcount:
        fail('Known unmasked hole needed to mark a tear',code='not_unmasked')
    conn.execute('UPDATE segments SET revision=revision+1 WHERE segment=?',(segment,))
    return segment_record(conn,body,role)


def provenance(conn,segment):
    found=one(conn,
        'SELECT s.*,r.direction,r.step_ms,r.revision AS current_spool,r.state AS scan_state,p.channels,p.state AS roll_state '
        'FROM segments s JOIN roll_scans r USING(scan) JOIN piano_rolls p USING(roll) WHERE s.segment=?',(segment,))
    if found['spool_revision']!=found['current_spool'] or found['scan_state']!='checked' or found['roll_state']!='stored':
        fail('New physical scan required before matching a motif',code='stale_spool')
    return found
