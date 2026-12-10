"""对照曲目与节拍样本。"""
from domain.inputs import fail, integer, one, rows, text


def catalog_tune(conn, body, role):
    tune = text(body, 'tune')
    collection = text(body, 'collection')
    title = text(body, 'title')
    meter = integer(body, 'meter', 2,12)


    row_id = conn.execute(
        'INSERT INTO tunes (tune, collection, title, meter) VALUES (?, ?, ?, ?)',
        (tune, collection, title, meter,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT tune, collection, title, meter FROM tunes WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}



def tune_record(conn, body, role):
    tune = text(body, 'tune')
    item = one(
        conn,
        'SELECT * FROM tunes WHERE tune=?',
        (tune,),
        'Unknown tunes reference',
    )

    return {
        **dict(item),
        'found': True,
    }



def collection_index(conn, body, role):
    collection = text(body, 'collection')

    data = rows(
        conn,
        'SELECT tune,title,meter FROM tunes WHERE collection=? ORDER BY title,tune  LIMIT 100',
        (collection,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def metrical_types(conn, body, role):
    collection = text(body, 'collection')

    data = rows(
        conn,
        'SELECT meter,count(*) tunes FROM tunes WHERE collection=? GROUP BY meter ORDER BY meter  LIMIT 100',
        (collection,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def available_scores(conn, body, role):
    collection = text(body, 'collection')

    data = rows(
        conn,
        "SELECT tune,title FROM tunes WHERE collection=? AND status='active' ORDER BY title  LIMIT 100",
        (collection,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def retired_tunes(conn, body, role):
    collection = text(body, 'collection')

    data = rows(
        conn,
        "SELECT tune,revision FROM tunes WHERE collection=? AND status='retired' ORDER BY tune  LIMIT 100",
        (collection,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def motif_events(conn, body, role):
    tune = text(body, 'tune')

    data = rows(
        conn,
        'SELECT tune,track,offset_tick FROM motif WHERE tune=? ORDER BY offset_tick,track  LIMIT 100',
        (tune,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def durations_by_tune(conn, body, role):
    collection = text(body, 'collection')

    data = rows(
        conn,
        'SELECT t.tune,t.meter,max(m.offset_tick) span FROM tunes t JOIN motif m USING(tune) WHERE t.collection=? GROUP BY t.tune,meter ORDER BY span,tune  LIMIT 100',
        (collection,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def retire_tune(conn, body, role):
    tune = text(body, 'tune')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM tunes WHERE tune=?',
        (tune,),
    )
    if previous['status'] != 'active':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['revision'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')

    conn.execute(
        'UPDATE tunes SET status=?, revision=revision+1 WHERE tune=?',
        ('retired', tune),
    )

    return dict(one(
        conn,
        'SELECT tune, status, revision FROM tunes WHERE tune=?',
        (tune,),
    ))



def annotate_motif(conn, body, role):
    tune = text(body, 'tune')
    track = integer(body, 'track', 1,96)
    offset_tick = integer(body, 'offset_tick', 0,1000)
    if one(conn,'SELECT status FROM tunes WHERE tune=?',(tune,))['status']!='active':
        fail('A retired score cannot collect additional reference holes',code='retired_score')

    row_id = conn.execute(
        'INSERT INTO motif (tune, track, offset_tick) VALUES (?, ?, ?)',
        (tune, track, offset_tick,),
    ).lastrowid
    conn.execute('UPDATE tunes SET revision=revision+1 WHERE tune=?',(tune,))
    recorded = one(
        conn,
        'SELECT tune, track, offset_tick FROM motif WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}
