"""采集手轮和走向。"""
from domain.inputs import fail, integer, number, one, rows, text


def register_spool(conn, body, role):
    scan = text(body, 'scan')
    roll = text(body, 'roll')
    reader = text(body, 'reader')
    ticks = integer(body, 'ticks', 12,100000)
    direction = integer(body, 'direction', -1,1)
    step_ms = number(body, 'step_ms', 1,150)
    roll_row=one(conn,'SELECT state FROM piano_rolls WHERE roll=?',(roll,))
    if direction==0 or roll_row['state']!='stored':
        fail('Select an intact roll and known scanning direction',code='unreadable_roll')

    row_id = conn.execute(
        'INSERT INTO roll_scans (scan, roll, reader, ticks, direction, step_ms) VALUES (?, ?, ?, ?, ?, ?)',
        (scan, roll, reader, ticks, direction, step_ms,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT scan, roll, reader, ticks, direction, step_ms FROM roll_scans WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}



def scan_record(conn, body, role):
    scan = text(body, 'scan')
    item = one(
        conn,
        'SELECT * FROM roll_scans WHERE scan=?',
        (scan,),
        'Unknown roll scans reference',
    )

    return {
        **dict(item),
        'found': True,
    }



def scan_inventory(conn, body, role):
    roll = text(body, 'roll')

    data = rows(
        conn,
        'SELECT scan,reader,ticks,revision FROM roll_scans WHERE roll=? ORDER BY scan  LIMIT 100',
        (roll,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def mirrored_scans(conn, body, role):

    data = rows(
        conn,
        'SELECT scan,roll,reader FROM roll_scans WHERE direction=-1 ORDER BY scan  LIMIT 100',
        (),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def scan_lengths(conn, body, role):
    roll = text(body, 'roll')
    length = number(body, 'length', 1,900000)

    data = rows(
        conn,
        'SELECT scan,ticks*step_ms AS ms FROM roll_scans WHERE roll=? AND ticks*step_ms>=? ORDER BY ms,scan  LIMIT 100',
        (roll, length,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def turning_readers(conn, body, role):
    step_ms = number(body, 'step_ms', 1,150)

    data = rows(
        conn,
        'SELECT reader,count(*) passes FROM roll_scans WHERE step_ms>=? GROUP BY reader ORDER BY reader  LIMIT 100',
        (step_ms,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def rejected_scans(conn, body, role):
    roll = text(body, 'roll')

    data = rows(
        conn,
        "SELECT scan,reader,revision FROM roll_scans WHERE roll=? AND state='rejected' ORDER BY scan  LIMIT 100",
        (roll,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def scan_at_speed(conn, body, role):
    reader = text(body, 'reader')
    time = number(body, 'time', 1,150)

    data = rows(
        conn,
        'SELECT scan,roll,step_ms FROM roll_scans WHERE reader=? AND step_ms<? ORDER BY step_ms,scan  LIMIT 100',
        (reader, time,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def reject_spool(conn, body, role):
    scan = text(body, 'scan')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM roll_scans WHERE scan=?',
        (scan,),
    )
    if previous['state'] != 'checked':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['revision'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')

    conn.execute(
        'UPDATE roll_scans SET state=?, revision=revision+1 WHERE scan=?',
        ('rejected', scan),
    )

    return dict(one(
        conn,
        'SELECT scan, state, revision FROM roll_scans WHERE scan=?',
        (scan,),
    ))




def recalibrate_reader(conn,body,role):
    scan=scan_record(conn,body,role)
    step=number(body,'step_ms',1,150)
    if scan['revision']!=integer(body,'revision',1) or scan['state']!='checked':
        fail('Read the currently inspected spool',code='stale_calibration')
    if abs(step-scan['step_ms'])>scan['step_ms']/4:
        fail('Re-run spool scan after a large speed change',code='reader_shift')
    conn.execute('UPDATE roll_scans SET step_ms=?,revision=revision+1 WHERE scan=?',(step,scan['scan']))
    return scan_record(conn,body,role)
