import json
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select

from .db import Review, StoryRun, StoryStep, Training, writer

CURRENT = 'campus-forward.v2'
CASE_FILES = {v: Path(__file__).with_name(f'{v}.json') for v in ('campus-forward.v1', CURRENT)}


@lru_cache
def case(version):
    value = json.loads(CASE_FILES[version].read_text(encoding='utf-8'))
    if value['version'] != version:
        raise ValueError('案件版本与文件不符')
    return value


def matches(item, state):
    return all(state[k] == v for k, v in item.get('when', {}).items())


def screen(config, target, state):
    ending = target in config['endings']
    node = config['endings' if ending else 'nodes'][target]
    return dict(id=target, kind='ending' if ending else node.get('kind', 'action'),
                place=node['place'], title=node['title'], intro=node['intro'],
                lines=[{k: v for k, v in line.items() if k != 'when'}
                       for line in node['lines'] if matches(line, state)],
                question=node.get('question', ''), options=[{'id': o['id'], 'label': o['label']}
                       for o in node.get('options', []) if matches(o, state)])


def transition(config, node, state, option_id):
    option = next((o for o in config['nodes'][node]['options']
                   if o['id'] == option_id and matches(o, state)), None)
    if option is None:
        raise HTTPException(422, '这个选项不属于你当前看到的场景。')
    after = {**state, **option.get('set', {})}
    target = option['to']
    if isinstance(target, list):
        target = next(branch['target'] for branch in target if matches(branch, after))
    after.update(config['nodes'].get(target, {}).get('on_enter', {}))
    return after, screen(config, target, after)


def start(db, sid, version):
    config = case(version)
    state = config['initial_state']
    db.add(StoryRun(sid=sid, version=version, title=config['title'], rubric=config['rubric'],
                    state=state, screen=screen(config, config['start'], state)))


def steps(db, sid):
    rows = db.scalars(select(StoryStep).where(StoryStep.sid == sid).order_by(StoryStep.seq))
    return [dict(id=r.id, seq=r.seq, seen=r.screen, picked=r.picked, before=r.before,
                 after=r.after, created=r.created) for r in rows]


def snapshot(db, run):
    from .story_grading import rubric_for, score_state
    s = db.get(Training, run.sid)
    review = db.get(Review, run.sid)
    status, error = score_state(s, run)
    return dict(mode='story', id=s.id, created=s.created, closed=s.closed, version=run.version,
                title=run.title, revision=run.revision, screen=run.screen, state=run.state,
                history=steps(db, s.id), score_status=status, score_error=error,
                score_retry_at=s.lock_until if run.score_status in ('failed', 'scoring') and s.lock_until else None,
                rubric=rubric_for(run.rubric), report=review.payload if review else None)


def require_run(db, sid):
    run = db.get(StoryRun, sid)
    if run is None:
        raise HTTPException(409, '这是旧版私聊记录，不支持分支剧情操作。')
    return run


def choose(factory, sid, request_id, revision, node, option):
    with writer(factory) as db:
        run = require_run(db, sid)
        receipt = db.scalar(select(StoryStep).where(StoryStep.sid == sid, StoryStep.request_id == request_id))
        if receipt:
            if (receipt.seq - 1, receipt.screen['id'], receipt.picked['id']) != (revision, node, option):
                raise HTTPException(409, '同一请求编号不能改选其他行动。')
            return snapshot(db, run)
        if run.revision != revision or node != run.screen['id'] or run.screen['kind'] == 'ending':
            raise HTTPException(409, '本场已经推进。请查看已保存的最新场景。')
        picked = next((o for o in run.screen['options'] if o['id'] == option), None)
        if picked is None:
            raise HTTPException(422, '这个选项不属于你当前看到的场景。')
        after, following = transition(case(run.version), node, run.state, option)
        db.add(StoryStep(sid=sid, seq=revision + 1, request_id=request_id, screen=run.screen,
                         picked={**picked, 'kind': run.screen['kind']}, before=run.state, after=after))
        run.state, run.screen, run.revision = after, following, revision + 1
        if following['kind'] == 'ending':
            db.get(Training, sid).closed = True
            run.score_status = 'pending'
        return snapshot(db, run)
