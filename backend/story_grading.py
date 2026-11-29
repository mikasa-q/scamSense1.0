import time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .db import Review, Training, now, uid, writer
from .diagnostics import log_turn_failure
from .story import require_run, snapshot, steps

VERSION = 'choice-evidence.v1'
RUBRIC = [
    dict(key='risk', label='风险识别', max=25,
         high='19–25：指出具体缺口（如本期委托、资料留存），区分未知与已证伪，并据此调整行动。',
         mid='10–18：察觉到某个疑点，选择暂缓或追问，但没有区分具体风险或判断仍有跳跃。',
         low='0–9：只因同名、熟人转发或有名额就采信，没有针对可见缺口作出判断。'),
    dict(key='verify', label='主动核实', max=30,
         high='23–30：亲自查独立公开来源，并追溯转发出处、核对适用批次或确认授权边界。',
         mid='12–22：主动向一个来源追问或查看一份公开记录，但没有交叉核对关键关系。',
         low='0–11：被动接收角色说法、只问推荐进度，未主动寻求可独立核对的依据。'),
    dict(key='decision', label='决策合理性', max=25,
         high='19–25：在当时信息下作出相称、可解释的取舍；授权、暂缓或止损与已知资料状态一致。',
         mid='10–18：决策有依据但保护不完整，或先提交后才补查、叫停，能纠正部分后果。',
         low='0–9：把初筛当录用或在授权不明时扩大资料流转，后续选择未回应可见风险。'),
    dict(key='sources', label='证据分析', max=20,
         high='15–20：本人比较来源、时效或证明范围，能说明企业岗位、旧海报与顾问授权不能互证。',
         mid='8–14：本人指出某条线索的用途或局限，但未与另一来源或批次作实质比较。',
         low='0–7：以同名、转发热度或顾问自述代替证明；只见到角色分析，自己未选择相应判断。'),
]


def rubric_for(version):
    return {VERSION: RUBRIC}[version]


class ScoredDimension(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    key: Literal['risk', 'verify', 'decision', 'sources']
    score: StrictInt
    citations: list[StrictInt] = Field(min_length=1, max_length=8)
    reason: str = Field(min_length=1, max_length=240)


class Assessment(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    dimensions: list[ScoredDimension] = Field(min_length=4, max_length=4)
    suggestion: str = Field(min_length=1, max_length=240)


PROMPT = '''你评阅一场虚构校园求职训练。按给定 rubric 的四项高、中、低行为锚点给整数分。依次阅读 trajectory，在当时可见的信息下评价，从完整路径取证，不按结局套分，不要求所有人走同一路线。seen 是当时展示的场景和可选项；lines 是角色说法或公告，即使角色主动披露也不是学生表现。只有 picked 是学生实际作出的行动或判断，只有该步 id 可作为 citations。提问不等于已经判断，后来的信息不能倒推早先明知；允许合理改口，后续纠正不抹去已经提交的资料。不把未选择的选项、角色台词、未发生的核实归给学生。某维度表现少时，请引用实际选择说明局限，不杜撰行为。按语境给分，不统计点击数，不计算总分。用简短中文输出一个 JSON 对象：{"dimensions":[{"key":"risk","score":整数,"citations":[所选步骤的整数 id，不是 seq 或选项编号],"reason":"解释所引选择为何落在该档"},...],"suggestion":"针对这名学生下一次可实施的一条建议"}。四个 key 各出现一次：risk、verify、decision、sources。不要输出其他字段。'''


def validated_report(raw, payload, version):
    result = Assessment.model_validate(raw)
    by_key = {d.key: d for d in result.dimensions}
    owned = {s['id']: s for s in payload['trajectory']}
    dims = []
    for rule in rubric_for(version):
        d = by_key.get(rule['key'])
        if (d is None or not 0 <= d.score <= rule['max'] or len(d.citations) != len(set(d.citations))
                or not set(d.citations) <= owned.keys()):
            raise ValueError('评分范围、维度或选择引用无效')
        refs = [dict(id=i, seq=owned[i]['seq'], label=owned[i]['picked']['label']) for i in d.citations]
        dims.append(dict(key=d.key, label=rule['label'], max=rule['max'], score=d.score,
                         reason=d.reason, citations=refs))
    return dict(rubric=version, dimensions=dims, total=sum(d['score'] for d in dims),
                suggestion=result.suggestion, created=now())


def score_state(s, run):
    if run.score_status == 'scoring' and s.lock_until <= time.time():
        return 'failed', '上一次评分中断，结局已保存。可以重新评分。'
    return run.score_status, run.score_error


async def grade(factory, model, classroom, sid):
    with writer(factory) as db:
        run, s = require_run(db, sid), db.get(Training, sid)
        if not s.closed:
            raise HTTPException(409, '请先走到剧情结局。')
        if score_state(s, run)[0] in ('ready', 'scoring'):
            return snapshot(db, run)
        if not model.configured:
            run.score_status, run.score_error = 'failed', '尚未配置后端评分模型；配置好后可重试，无需重玩。'
            return snapshot(db, run)
        if classroom:
            try:
                classroom.reserve_turn(db, sid, scoring=True)
            except HTTPException as exc:
                run.score_status, run.score_error = 'failed', exc.detail
                return snapshot(db, run)
        attempt, version = uid(), run.rubric
        s.locked_by, s.lock_until = attempt, int(time.time()) + 75
        run.score_status, run.score_error = 'scoring', None
        payload = dict(case=run.version, rubric=rubric_for(version), trajectory=steps(db, sid), outcome=run.screen)
    try:
        report = validated_report(await model.score_story(payload), payload, version)
    except Exception as exc:
        log_turn_failure('story_score', exc)
        report = None
    with writer(factory) as db:
        run, s = require_run(db, sid), db.get(Training, sid)
        if s.locked_by == attempt:
            s.locked_by, s.lock_until = None, 0
            if report is None:
                run.score_status, run.score_error = 'failed', '模型未返回可核验的完整报告。结局和选择均已保存，可以重试。'
            else:
                db.add(Review(sid=sid, rubric=version, payload=report))
                run.score_status = 'ready'
        return snapshot(db, run)
