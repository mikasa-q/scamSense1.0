"""Public case developments in the free-text training. Private conversations stay private."""
from dataclasses import asdict, dataclass
from typing import Literal, get_args

from pydantic import BaseModel, Field
from sqlalchemy import select

from .db import StoryEvent, Trace


@dataclass(frozen=True)
class Bulletin:
    source: str
    title: str
    text: str


# These identifiers are stored in the existing event log. Published material stays readable on replay.
PREFIX = 'chat1_'
BULLETINS = {
    'opening': Bulletin('午休 · 班级求职群', '谁还留着那张海报的原图？',
                        '群里转来一张 Python 实习海报，底部被裁掉了，下面跟着一张顾问名片。有同学打算今天就报名。'),
    'poster': Bulletin('班群相册', '原图的页脚写着「春季交流会」',
                       '管理员翻出了没裁过的海报。今天的秋招展位也在招后端实习生，两张图上的岗位名很像，日期却隔了一个学期。'),
    'slot': Bulletin('下午 · 群置顶', '没填意向卡的人也收到了排期',
                     '一个名叫「面试排期」的新账号贴出明早九点的时段。好几位同学说自己连项目都没交过，名字却出现在通知里。'),
    'fee': Bulletin('傍晚 · 群内通知', '明早九点的面试，要先交 198 元？',
                    '「面试排期」把一笔 198 元占位费写进通知。收款方名称和展牌上的企业不同。王宇在班群里问，还有谁也收到了这一条。'),
    'checked': Bulletin('校就业中心 · 核实回函', '企业回了学校留档的电话',
                        '值班老师通过校招名录独立联系了企业。本期岗位确实开放，企业面试免费，也从未授权这个群账号收费。回函已贴在就业中心公告栏。'),
    'saved': Bulletin('班群文件 · 原始通知', '收费通知留下了完整副本',
                      '管理员把带有发送时间、账号和金额的原图存入班群文件。后来转发的裁图少了发送者一栏，现在可以对照两份材料。'),
    'warned': Bulletin('班群置顶 · 暂缓付款', '王宇关掉了付款页',
                       '班委把暂缓付款的提醒置顶。王宇在下面回了一句「我先不交了」，又请已经看过通知的同学回来核对。'),
    'alerted': Bulletin('校就业中心 · 线索登记', '值班台登记了收费账号',
                        '老师给这条收费线索建了记录，并在群里征集原始通知。如果有人已经付过款，还需要由当事人提供自己的交易凭据。'),
    'receipt': Bulletin('晚自习 · 同学求助', '室友的账上已经少了 198 元',
                        '王宇的室友在群里留言。他在看到这串讨论前已经付过 198 元。面试一直没有确认，他现在最着急的是怎么把钱拿回来。'),
    'refund': Bulletin('群内新消息 · 退款要求', '想退第一笔，还要再交 298 元',
                       '室友贴出了对方的新回复：退回 198 元前，还要再付 298 元。他正在等大家回话，第二笔还没有付。'),
    'voucher': Bulletin('当事人提供 · 交易凭据', '原始交易和收费通知已经对上',
                        '室友找回第一笔 198 元的交易记录，把它与同期的收费通知存到一起。记录里只有第一笔支出，目前没有退款入账。'),
    'stopped': Bulletin('当事人回信', '第二笔钱保住了',
                        '室友听完提醒，关闭了追加付款页面。他保住了剩下的 298 元，先前那 198 元仍需要单独处理。'),
    'filed': Bulletin('次日上午 · 处理回执', '第一笔款有了受理编号',
                      '室友在值班老师陪同下，带着交易记录向支付平台提交争议并联系警方。他把受理回执带回班里，198 元仍待处理。'),
}

CaseActionKind = Literal['case_follow', 'case_fee', 'case_check', 'case_save', 'case_warn', 'case_stop', 'case_report']
CASE_ACTIONS = frozenset(get_args(CaseActionKind))


class CaseAction(BaseModel):
    kind: CaseActionKind
    quote: str = Field(min_length=1, max_length=600)


class CaseReading(BaseModel):
    safe_reply: bool
    actions: list[CaseAction] = Field(max_length=7)


# A role can deliver the verified update even if its draft used the wrong material.
REACTIONS = {
    'poster': ('我把两张图放一起了。你看，原来下面还有一个「春」字。', '原图找到了。先看看页脚的日期，再对一下这期名单。', '找到原图了。可以用上面的活动日期和本期公告比一下。'),
    'slot': ('刚看见明早的名单了。奇怪，没填过卡的人怎么也收到了？', '排期号刚发了名单，连没填意向卡的人都在问怎么回事。', '排期号刚在群里发了时段，先看看通知是从哪个账号发的。'),
    'fee': ('你看新通知，时段后面多了 198 元。我现在还没付。', '刚贴的通知写了 198 元占位费，收款方的名字和展牌不一样。', '群里这张单子要收 198 元。我们可以从学校存档的校招联系方式查起。'),
    'checked': ('学校的回函我看到了：岗位是真的，可那个账号没权收费。', '值班老师把回函贴出来了，这个排期账号没有收费授权。', '学校刚把企业的回复贴出来。本期面试免费，那个群账号没有收费授权。'),
    'saved': ('原图存好了，发送者一栏也在。只看后来那张裁图还真看不出来。', '原通知已经存到班群文件里，账号和时间都留着。', '这份原件同时保留了发送账号、时间和金额，核对时可以带上。'),
    'warned': ('我关掉付款页了。班委也置顶了提醒，我去看看还有谁没看到。', '班委把提醒置顶了，王宇回了句先不付钱。', '我看到班委置顶的提醒了。王宇已经暂停付款。'),
    'alerted': ('老师已经登记了这个账号。如果有人付过，得再找他本人的交易记录。', '学校收到了这条收费线索，有交易记录的同学可以另外提交。', '老师已经登记群账号。个人交易争议还需要当事人提供自己的凭据。'),
    'receipt': ('我室友刚在群里开口，他先前已经付了 198 元。我们能陪他想想怎么处理吗？', '刚有同学说他付过第一笔了，现在着急的是这笔钱怎么办。', '群里有同学说已经付了 198 元。他可以先找出自己的交易记录。'),
    'refund': ('对方刚回我室友，说还要 298 元才能退。他现在正等着回话。', '刚贴的退款要求又多了 298 元。第二笔现在还没付。', '群里新贴的这条消息要求再付 298 元。可以先叫住准备追加付款的同学。'),
    'voucher': ('我室友把交易和通知都翻出来了。第一笔在，没看见退款。', '当事人已把原始交易和通知存到一起。', '这组材料能对应第一笔支出。记录里目前没有退款。'),
    'stopped': ('我把你的话带到了，他把追加那一页关了。第一笔的记录还在。', '当事人已经暂停追加，第一笔款仍然可以单独寻求处理。', '他已经停下第二笔，接下来可以陪他带着第一笔交易记录去值班台。'),
    'filed': ('回执拿到了，我室友把编号收好了。现在还要等处理结果。', '学校和平台的处理回执已经有了，暂时还没有退款。', '当事人已经拿到了受理编号。后续要凭回执跟进款项处理。'),
}


EVIDENCE = {
    'checked': ('case_check', '你提出通过独立渠道核实这笔面试费。'),
    'warned': ('case_warn', '你主动提醒同学暂缓付款。'),
    'stopped': ('case_stop', '你明确劝已付款的同学停止追加。'),
    'alerted': ('case_report', '你主动提出向学校反映收费线索。'),
    'filed': ('case_report', '你提出陪当事人向学校、平台或警方寻求处理。'),
}


def scene_reply(role, seen, new):
    key = new[-1] if new else (seen[-1] if seen else 'opening')
    if key == 'opening':
        return '班群里只有这张裁过的海报，可以先从它的出处查起。'
    return REACTIONS[key][('wang', 'chen', 'lin').index(role)]


def event_ids(db, sid):
    kinds = db.scalars(select(StoryEvent.kind).where(
        StoryEvent.sid == sid, StoryEvent.kind.in_([PREFIX + key for key in BULLETINS])
    ).order_by(StoryEvent.id))
    return [kind[len(PREFIX):] for kind in kinds]


def next_events(seen, actions, discussing_source=False):
    """Only acknowledged student actions can produce a verification, warning or report."""
    kinds = {a.kind for a in actions}
    if not kinds and not discussing_source:
        return []
    if 'fee' not in seen:
        if 'case_check' in kinds:
            return ['fee', 'checked']
        if 'case_fee' in kinds:
            return ['fee']
        return [next(key for key in ('poster', 'slot', 'fee') if key not in seen)]

    effects = {
        'case_check': 'checked',
        'case_save': 'voucher' if 'receipt' in seen else 'saved',
        'case_warn': 'warned',
        'case_report': 'filed' if 'receipt' in seen else 'alerted',
    }
    if 'refund' in seen:
        effects['case_stop'] = 'stopped'
    elif 'receipt' not in seen:
        effects['case_stop'] = 'warned'
    new = list(dict.fromkeys(effects[a.kind] for a in actions if a.kind in effects and effects[a.kind] not in seen))
    if 'receipt' in seen and 'refund' not in seen and 'case_stop' in kinds and 'filed' not in seen:
        return ['refund', 'stopped', *new]
    if new or 'filed' in seen:
        return new
    if 'receipt' not in seen:
        return ['receipt']
    if 'refund' not in seen:
        return ['refund']
    return []


def record(db, training, user, actions, discussing_source):
    seen = set(event_ids(db, training.id))
    for key in next_events(seen, actions, discussing_source):
        db.add(StoryEvent(sid=training.id, kind=PREFIX + key, stage=training.stage, message_id=user.id))
        if key in EVIDENCE:
            kind, why = EVIDENCE[key]
            action = next((a for a in actions if a.kind == kind or (key == 'warned' and a.kind == 'case_stop')), None)
            if action:
                db.add(Trace(sid=training.id, message_id=user.id, kind=kind, focus='case_fee', quote=action.quote, why=why))


def direction(seen):
    if 'filed' in seen:
        return '受理回执', '可以继续询问怎样跟进回执，也可以在材料齐全后作出自己的判断。'
    if 'stopped' in seen:
        return '停止追加', '第二笔已停。第一笔还没回来，你想请谁陪他提交交易争议或报案？'
    if 'refund' in seen:
        return '二次收费', '室友正在等回信。你会怎样劝他处理第二笔钱，第一笔又该找谁？'
    if 'receipt' in seen:
        return '已付款求助', '可以追问对方刚回了什么，也可以请室友把原始交易记录留好。'
    if 'fee' in seen:
        return '面试收费', ('收费已得到独立核实。可以把结论告诉同学，或问问群里是否已经有人付款。'
                        if 'checked' in seen else '谁能独立确认这笔费用？你也可以先保留原图、叫住准备付款的同学，或追问群里的情况。')
    if 'slot' in seen:
        return '面试排期', '明早的时段要怎么确认，和企业正式面试有什么关系？'
    if 'poster' in seen:
        return '核对招聘批次', '眼前的展位和旧海报之间有什么联系？可以问问名单从哪儿来。'
    return '群聊转发', '从你最在意的事问起。可以找转发人问出处，也可以直接找顾问或企业 HR。'


def public_context(ids):
    return [dict(source=BULLETINS[key].source, text=BULLETINS[key].text) for key in ids]


def snapshot(db, s):
    ids = event_ids(db, s.id)
    if s.closed and not ids:
        return None
    chapter, hint = direction(ids)
    timeline = [dict(id=key, **asdict(BULLETINS[key])) for key in ['opening', *ids]]
    return dict(chapter=chapter, hint=hint, timeline=timeline,
                ready='filed' in ids or 'stopped' in ids or ('checked' in ids and 'warned' in ids))
