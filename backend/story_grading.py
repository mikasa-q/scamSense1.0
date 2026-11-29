import asyncio
import time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .db import Review, Training, now, uid, writer
from .diagnostics import log_turn_failure
from .model import MODEL_WAIT_SECONDS, MODEL_WORK_SECONDS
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


FEE_RUBRIC = [
    dict(key='risk', label='风险识别', max=25, high='19–25：首次付款前，通过自己的选择指出收费风险，并据此核实、拒付或提醒同学。',
         mid='10–18：有疑虑而暂缓，或在首次付款后识别二次收费风险并停止追加。', low='0–9：仅凭岗位名称或退款承诺就接受收费，继续追加。'),
    dict(key='verify', label='主动核实', max=30, high='23–30：亲自使用独立渠道核对通知，比较岗位、批次或收费授权。',
         mid='12–22：追问转发来源、保留原始通知或主动找人核实。', low='0–11：只接收他人结论或继续按收费账号的说法行动。'),
    dict(key='decision', label='决策合理性', max=25, high='19–25：根据当时的信息拒付、阻止转交，或在付款后停止追加并向适当渠道求助。',
         mid='10–18：保护了部分资料或资金，能改口但还缺少后续处置。', low='0–9：为保住名额或追回已付款而扩大损失，忽略可见的疑点。'),
    dict(key='sources', label='证据分析', max=20, high='15–20：本人用原图、公告、收费或交易记录说明各自能证明什么，并区分受理和退款。',
         mid='8–14：本人保留或转述一项可追溯的依据。', low='0–7：以同名、转发或口头承诺代替证明，或只看到他人给出的判断。'),
]

def rubric_for(version):
    return {VERSION: RUBRIC, 'choice-evidence.v2': FEE_RUBRIC}[version]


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


PROMPT = '''你评阅一场虚构校园求职训练。按 rubric 的四个维度给整数分，依据完整选择过程评阅。
trajectory 按时间排列。每步 picked.label 是学生亲自点选的唯一行动或判断，changes 是这一步实际发生的状态变化。seen 里的信息（包括角色的发现）只能说明当时有什么可看。学生若选择相信同名岗位，则观察到异常的是场景中的人，不能据此给学生加识别分。以每一步的实际选择区分付款前的判断与付款后的止损，按各维度的锚点分别评阅。
每项 reason 引用一句 picked.label 中的短原文解释分档。不要在 reason 写编号，界面会附原文链接。citations 填所引步骤的整数 id。按语境给分，不统计点击数，不按结局套分，不计算总分。用简短中文输出 JSON：{"dimensions":[{"key":"risk","score":整数,"citations":[步骤id],"reason":"结合所引选择解释分档"},...],"suggestion":"针对这名学生的一条可行建议"}。四个 key 各出现一次：risk、verify、decision、sources。'''


def grading_trajectory(history):
    result = []
    for step in history:
        scene = step['seen']
        result.append(dict(
            id=step['id'], seq=step['seq'],
            seen=dict(title=scene['title'], intro=scene['intro'],
                      lines=[dict(role=line['role'], text=line['text']) for line in scene['lines']]),
            picked=step['picked'],
            changes={k: v for k, v in step['after'].items() if step['before'].get(k) != v},
        ))
    return result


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
        if score_state(s, run)[0] in ('ready', 'scoring') or (run.score_status == 'failed' and s.lock_until > time.time()):
            return snapshot(db, run)
        s.locked_by, s.lock_until = None, 0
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
        s.locked_by, s.lock_until = attempt, int(time.time()) + MODEL_WAIT_SECONDS
        run.score_status, run.score_error = 'scoring', None
        payload = dict(case=run.version, rubric=rubric_for(version), trajectory=grading_trajectory(steps(db, sid)),
                       outcome=dict(id=run.screen['id'], title=run.screen['title']))
    try:
        async with asyncio.timeout(MODEL_WORK_SECONDS):
            report = validated_report(await model.score_story(payload), payload, version)
    except Exception as exc:
        log_turn_failure('story_score', exc)
        report = None
    with writer(factory) as db:
        run, s = require_run(db, sid), db.get(Training, sid)
        if s.locked_by == attempt:
            s.locked_by = None
            if report is None:
                run.score_status, run.score_error = 'failed', '模型未返回可核验的完整报告。结局和选择均已保存，可以重试。'
            else:
                s.lock_until = 0
                db.add(Review(sid=sid, rubric=version, payload=report))
                run.score_status = 'ready'
        return snapshot(db, run)
