"""节拍定位签证。"""
from domain.inputs import fail, integer, number, one, rows, text


def bind_match(conn, body, role):
    match_key = text(body, 'match_key')
    segment = text(body, 'segment')
    tune = text(body, 'tune')
    segment_revision = integer(body, 'segment_revision', 1)
    tune_revision = integer(body, 'tune_revision', 1)
    target=one(conn,'SELECT collection FROM tunes WHERE tune=?',(tune,))
    result=tempo_candidates(conn,{'segment':segment,'collection':target['collection']},role)
    hit=next((item for item in result['hits'] if item['tune']==tune),None)
    if not hit or (hit['segment_revision'],hit['tune_revision'])!=(segment_revision,tune_revision):
        fail('Current motif and scan versions do not support certification',code='motif_unverified')

    row_id = conn.execute(
        'INSERT INTO matches (match_key, segment, tune, segment_revision, tune_revision) VALUES (?, ?, ?, ?, ?)',
        (match_key, segment, tune, segment_revision, tune_revision,),
    ).lastrowid
    conn.execute('UPDATE matches SET lag_ms=?,ratio=?,similarity=? WHERE match_key=?',(hit['offset_ms'],hit['ratio'],hit['similarity'],match_key))
    recorded = one(
        conn,
        'SELECT match_key, segment, tune, segment_revision, tune_revision FROM matches WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}



def match_record(conn, body, role):
    match_key = text(body, 'match_key')
    item = one(
        conn,
        'SELECT * FROM matches WHERE match_key=?',
        (match_key,),
        'Unknown matches reference',
    )

    return {
        **dict(item),
        'found': True,
    }



def roll_certificates(conn, body, role):
    roll = text(body, 'roll')

    data = rows(
        conn,
        'SELECT m.match_key,m.state,m.tune FROM matches m JOIN segments s USING(segment) JOIN roll_scans c USING(scan) WHERE c.roll=? ORDER BY match_key  LIMIT 100',
        (roll,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def tune_uses(conn, body, role):
    tune = text(body, 'tune')

    data = rows(
        conn,
        'SELECT tune,segment,segment_revision FROM matches WHERE tune=? ORDER BY segment  LIMIT 100',
        (tune,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def timing_register(conn, body, role):
    segment = text(body, 'segment')

    data = rows(
        conn,
        'SELECT match_key,lag_ms,ratio,similarity FROM matches WHERE segment=? ORDER BY similarity DESC,match_key  LIMIT 100',
        (segment,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def low_confidence_issues(conn, body, role):
    ceiling = number(body, 'ceiling', 0,1)

    data = rows(
        conn,
        'SELECT match_key,tune,similarity FROM matches WHERE similarity<=? ORDER BY similarity,match_key  LIMIT 100',
        (ceiling,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



def stale_certificates(conn, body, role):

    data = rows(
        conn,
        "SELECT match_key,tune,segment FROM matches WHERE state='stale' ORDER BY match_key  LIMIT 100",
        (),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }



from collections import Counter
from domain.phrase import SCORE_CELL_MS
from domain.segment import provenance
from runtime.errors import BusinessError


def tempo_candidates(conn,body,role):
    segment=text(body,'segment'); collection=text(body,'collection')
    try:
        part=provenance(conn,segment)
    except BusinessError as exc:
        if exc.code!='stale_spool':
            raise
        return {'hits':[],'reason':'rescan_required'}
    data=rows(conn,"SELECT track,tick FROM holes WHERE segment=? AND visible='yes' ORDER BY tick,track LIMIT 90",(segment,))
    if part['direction']<0:
        data=[dict(x,tick=part['to_tick']-x['tick']) for x in data]
    query={(x['track'],x['tick']) for x in data}
    # 馆谱动机以 25ms 谱格记录，而扫描刻按本次读头步长计量。把谱格偏移
    # 换算到扫描刻坐标后再投票：25ms 粗扫换算系数为 1（行为不变），
    # 12.5ms 细扫系数为 2，于是同一三音句在两种步长下得到同一滞后与起点。
    ticks_per_cell=SCORE_CELL_MS/float(part['step_ms'])
    found=[]
    for song in rows(conn,"SELECT * FROM tunes WHERE collection=? AND status='active' ORDER BY tune LIMIT 40",(collection,)):
        notes=rows(conn,'SELECT track,offset_tick FROM motif WHERE tune=? ORDER BY offset_tick,track LIMIT 80',(song['tune'],))
        if len(notes)<3 or len(query)<3:
            continue
        choices=[]
        for scale in (0.9,1,1.1):
            reference={(r['track'],round(scale*r['offset_tick']*ticks_per_cell)) for r in notes}
            histogram=Counter(x-y for track,x in query for ref,y in reference if track==ref)
            for lag,repeat in histogram.most_common(4):
                if repeat<3:
                    continue
                matched=len(query & {(track,time+lag) for track,time in reference})
                score=matched/len(query | {(track,time+lag) for track,time in reference})
                choices.append((score,scale,lag))
        if choices:
            score,scale,lag=max(choices,key=lambda x:(x[0],-abs(1-x[1]),-abs(x[2]),-x[2]))
            if score>=0.6:
                found.append(dict(tune=song['tune'],ratio=scale,offset_ms=lag*part['step_ms'],similarity=round(score,6),
                                  segment_revision=part['revision'],tune_revision=song['revision']))
    found.sort(key=lambda r:(-r['similarity'],r['tune']))
    return {'hits':found[:15],'reason':'matched' if found else 'insufficient_motif'}


def expire(conn):
    conn.execute("""
        UPDATE matches SET state='stale' WHERE state='valid' AND EXISTS(
          SELECT 1 FROM segments s JOIN roll_scans c USING(scan) JOIN piano_rolls p USING(roll) JOIN tunes t ON t.tune=matches.tune
          WHERE s.segment=matches.segment AND (s.revision!=segment_revision OR s.spool_revision!=c.revision
             OR c.state!='checked' OR p.state!='stored' OR t.revision!=tune_revision OR t.status!='active'))
    """)
