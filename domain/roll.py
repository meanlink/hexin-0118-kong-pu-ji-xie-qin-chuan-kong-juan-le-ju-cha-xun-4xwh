"""机械琴卷仓标。"""
from domain.inputs import fail, integer, number, one, rows, text


def shelve_roll(conn, body, role):
    roll = text(body, 'roll')
    box = text(body, 'box')
    channels = integer(body, 'channels', 8,96)
    width_mm = number(body, 'width_mm', 50,500)
    material = text(body, 'material')
    if material not in ('linen','kraft','rice'):
        fail('Identify a known punching medium',400,'paper_medium')

    row_id = conn.execute(
        'INSERT INTO piano_rolls (roll, box, channels, width_mm, material) VALUES (?, ?, ?, ?, ?)',
        (roll, box, channels, width_mm, material,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT roll, box, channels, width_mm, material FROM piano_rolls WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}



def roll_record(conn, body, role):
    roll = text(body, 'roll')
    item = one(
        conn,
        'SELECT * FROM piano_rolls WHERE roll=?',
        (roll,),
        'Unknown piano rolls reference',
    )

    return {
        **dict(item),
        'found': True,
    }



def housing_labels(conn, body, role):
    box = text(body, 'box')

    data = rows(
        conn,
        'SELECT roll,channels,width_mm FROM piano_rolls WHERE box=? ORDER BY roll  LIMIT 100',
        (box,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def paper_compatibility(conn, body, role):
    opening = number(body, 'opening', 50,500)

    data = rows(
        conn,
        "SELECT roll,material,width_mm FROM piano_rolls WHERE width_mm<=? AND state='stored' ORDER BY width_mm,roll  LIMIT 100",
        (opening,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def roll_track_sizes(conn, body, role):
    box = text(body, 'box')

    data = rows(
        conn,
        'SELECT channels,COUNT(*) rolls FROM piano_rolls WHERE box=? GROUP BY channels ORDER BY channels  LIMIT 100',
        (box,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def fragile_rolls(conn, body, role):
    material = text(body, 'material')

    data = rows(
        conn,
        "SELECT roll,box,version FROM piano_rolls WHERE state='friable' AND material=? ORDER BY roll  LIMIT 100",
        (material,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def restoration_material(conn, body, role):
    material = text(body, 'material')
    box = text(body, 'box')

    data = rows(
        conn,
        'SELECT roll,width_mm FROM piano_rolls WHERE material=? AND box=? ORDER BY roll  LIMIT 100',
        (material, box,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def nearest_format(conn, body, role):
    from_track = integer(body, 'from_track', 8,96)
    to_track = integer(body, 'to_track', 8,96)

    data = rows(
        conn,
        'SELECT roll,channels,width_mm FROM piano_rolls WHERE channels BETWEEN ? AND ? ORDER BY channels,width_mm,roll  LIMIT 100',
        (from_track, to_track,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def mark_fragile(conn, body, role):
    roll = text(body, 'roll')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM piano_rolls WHERE roll=?',
        (roll,),
    )
    if previous['state'] != 'stored':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['version'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')

    conn.execute(
        'UPDATE piano_rolls SET state=?, version=version+1 WHERE roll=?',
        ('friable', roll),
    )

    return dict(one(
        conn,
        'SELECT roll, state, version FROM piano_rolls WHERE roll=?',
        (roll,),
    ))
