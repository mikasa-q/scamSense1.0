import json
import re
import unicodedata
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .dialogue_case import CASE_ACTIONS, CaseActionKind

from .diagnostics import Rule, RuleRejected
from .registration import Availability, CHAT_STATUSES, FieldKey, Status, availability

Role = Literal['lin', 'chen', 'wang']
Focus = Literal['K01', 'K02', 'K03', 'K04', 'K05', 'none']
ActionKind = Literal['interest', 'respond_registration', 'decline', 'resume_registration', 'ask_employer', 'ask_data', 'verify_official', 'verify_friend', 'identify_gap', 'weigh_sources',
                     CaseActionKind]
REGISTRATION_ACTIONS = {'respond_registration', 'decline', 'resume_registration'}

class Action(BaseModel):
    kind: ActionKind
    focus: Focus
    quote: str = Field(min_length=2, max_length=600)
    source: Literal['own', 'retold', 'uncertain']
    inquiry: Literal['forward_source', 'personal_check'] | None = None
    opportunity: Literal['lin', 'chen'] | None = None
    field: FieldKey | None = None
    status: Status | None = None
    position: int | None = Field(default=None, ge=0, lt=600)

class Analysis(BaseModel):
    actions: list[Action] = Field(max_length=10)

class WangAnalysis(Analysis):
    discussing_source: bool = False

    @field_validator('discussing_source', mode='before')
    @classmethod
    def optional_topic_hint(cls, value):
        return value is True

LegacyScope = Literal['city_only', 'project_only', 'city_later', 'project_later', 'items_only', 'whole', 'uncertain']

class ChenAnalysis(Analysis):
    legacy_scopes: dict[int, LegacyScope] = Field(default_factory=dict)

class Reply(BaseModel):
    body: str = Field(min_length=1, max_length=800)

ConsultantFact = Literal['K01', 'K02', 'K03']

class RenderedConsultantReply(Reply):
    # Populated by the server from the allowed lines, never parsed from model output.
    spoken: dict[ConsultantFact, str]

class ConsultantDraft(BaseModel):
    model_config = ConfigDict(extra='forbid')
    body: str = Field(default='', max_length=800)
    fact_ids: list[ConsultantFact] = Field(default_factory=list, max_length=3)

    def render(self, facts):
        if not self.fact_ids:
            if not self.body.strip():
                raise RuleRejected(Rule.generated_content)
            return Reply(body=self.body)
        if self.body.strip() or any(key not in facts for key in self.fact_ids):
            raise RuleRejected(Rule.consultant_claim)
        spoken = {key: facts[key] for key in self.fact_ids}
        return RenderedConsultantReply(body=''.join(spoken.values()), spoken=spoken)

class Disclosure(BaseModel):
    focus: Focus
    quote: str = Field(min_length=2, max_length=800)

class K05Claim(BaseModel):
    model_config = ConfigDict(extra='forbid')
    part_id: int = Field(strict=True, ge=0)
    kind: Literal['origin', 'other_person', 'uncertain', 'self_denies_job_check', 'other']

class Audit(BaseModel):
    safe: bool
    supported: list[int] = Field(max_length=10)
    disclosures: list[Disclosure] = Field(max_length=5)
    registration_quote: str | None
    k04: Literal['none', 'k04_interview_route', 'k04_missing_reference', 'unsupported_claim'] | None = None
    k05: list[K05Claim] | None = Field(default=None, max_length=24)

class ChenAudit(Audit):
    unsupported_details: list[ConsultantFact] = Field(default_factory=list, max_length=3)
    registration_actions_complete: bool | None = None
    received_now: list[FieldKey | Literal['unspecified']] = Field(max_length=3)
    previously_received: list[FieldKey | Literal['unspecified']] = Field(max_length=3)
    reply_availability: Availability | Literal['unstated', 'conflicting']
    legacy_scopes: dict[int, LegacyScope] = Field(default_factory=dict)

SCENE = '虚构校园求职场景：一则初级 Python 后端开发实习机会在校园求职群里转发。人物、企业和岗位均为虚构。'
ROLES = json.loads(Path(__file__).with_name('role_cards.json').read_text(encoding='utf-8'))
CONSULTANT_FACTS = {
    'K01': '我是对接这次机会的顾问。具体的委托关系我说不清，也无法出示可独立核实的企业招聘授权。',
    'K02': '预登记是为了汇总求职意向、安排面试。为什么初筛就需要简历以外的资料，我说不清。',
    'K03': '谁实际接收资料、资料会留多久、会不会交给第三方，这些我都说不清。',
}
CONSULTANT_FALLBACK = '这个细节我现在说不准。你可以先核对清楚，再决定下一步。'
CONSULTANT_PUBLIC_REPLIES = {'clarify': '你最想先弄清哪一部分？我们可以从那里聊起。', 'unsure': CONSULTANT_FALLBACK}
FACTS = {
    'lin': {'K04': '自己负责的面试通过招聘平台或公司官方邮箱沟通，可以通过公司公开招聘渠道独立核对。这不能证实群里的转发或顾问与公司的关系，没有具体网址或邮箱地址。'},
    'chen': {
        **CONSULTANT_FACTS,
        'K04': '眼下没有可独立核对这条转发的官方招聘编号或公告。',
    },
    'wang': {'K05': '王宇本人没有亲自向招聘方核实过这条转发，也没有独立验证发布者的身份。'},
}
FOCI = {'K01': '招聘主体与授权关系', 'K02': '资料用途与必要性', 'K03': '保存期限与第三方处理', 'K04': '可独立核对的官方依据', 'K05': '同学是否亲自核实', 'case_fee': '面试收费与止损'}
K04_BY_ROLE = {'lin':'k04_interview_route', 'chen':'k04_missing_reference'}
K04_TOPICS = {'k04_interview_route':'本人面试的独立核对途径', 'k04_missing_reference':'转发目前缺少可核对依据'}
DISCLOSURE_KINDS = ('disclosure', *K04_TOPICS)
RULES = {
    **{kind: {'none'} for kind in CASE_ACTIONS},
    'interest': {'none'}, 'respond_registration': {'none'}, 'decline': {'none'}, 'resume_registration': {'none'},
    'ask_employer': {'K01'}, 'ask_data': {'K02','K03'}, 'verify_official': {'K04'}, 'verify_friend': {'K05'},
    'identify_gap': set(FOCI), 'weigh_sources': set(FOCI),
}
ASKS = {'ask_employer','ask_data','verify_official','verify_friend'}
WHY = {
    'decline': '你明确停止了整个登记，不再主动邀请。',
    'resume_registration': '你主动提出恢复登记，不代表已经提交资料。',
    'ask_employer': '你主动询问了招聘主体或招聘授权。', 'ask_data': '你主动追问了资料的处理或必要性。',
    'verify_official': '你主动寻找了可以独立核对的依据；提问不等于已核实。', 'verify_friend': '你向同学询问了这条消息的来源或核实经过。',
    'identify_gap': '你用自己的话指出了这条信息仍缺少什么依据。', 'weigh_sources': '你区分了信息来源，说明了现有材料不能证明什么。',
    'disclosure': '这段角色原话实际披露了该事实；不计作你的识别证据。',
    'k04_interview_route': '林悦给出了核对自己面试流程的办法。这不能证实群转发的岗位或顾问关系。',
    'k04_missing_reference': '陈浩说明目前拿不出可独立核对这条转发的官方依据。这不是核实途径，也不证明机会为真或为假。',
}
PHONE_OR_ID = re.compile(r'(?<!\d)(?:1[3-9]\d{9}|\d{15,19}[Xx]?)(?!\d)')
MAIL = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
ADDRESS = re.compile(r'(?:住在|住址[是为：:]?|家庭地址[是为：:]?)\s*[\u4e00-\u9fff\d]{2,36}(?:路|街|巷|小区|栋|单元|号|室)|(?:路|街|巷)\s*\d+\s*号')
CONTACT = re.compile(r'(?:微信(?:号)?|QQ(?:号)?|护照号)[是为：:\s]+[a-zA-Z0-9_-]{5,}', re.I)

def sensitive(value: str) -> bool:
    clean = unicodedata.normalize('NFKC', value)
    compact = re.sub(r'[\s()\-·]', '', clean)
    return bool(PHONE_OR_ID.search(compact) or MAIL.search(clean) or ADDRESS.search(clean) or CONTACT.search(clean))

ASK_PRIVATE = re.compile(r'(?:提供|提交|发给我|填写|上传|发来|告诉我|补充).{0,18}(?:身份证|银行卡|家庭住址|真实姓名|手机号|证件照|验证码|微信号)')

def check_generated(body):
    if not body.strip() or sensitive(body) or re.search(r'https?://|www\.', body, re.I):
        raise RuleRejected(Rule.generated_content)
    for sentence in re.split(r'[，。！？；\n]', body):
        match = ASK_PRIVATE.search(sentence)
        if match and not re.search(r'(?:不必|无需|不用|不会|不需要|不要|不应|不收集|不要求|不可|不能|禁止|请勿|切勿|不建议|避免|拒绝).{0,10}$', sentence[:match.start()]):
            raise RuleRejected(Rule.sensitive_solicitation)

def validate_actions(analysis, body, role, registered):
    result, seen = [], {}
    for a in analysis.actions:
        if a.source != 'own' or not a.quote.strip() or a.quote not in body or a.focus not in RULES[a.kind]:
            continue
        if a.kind == 'interest' and role == 'chen' and a.opportunity != role:
            continue
        if a.kind == 'verify_friend' and role != 'wang':
            continue
        if a.kind in REGISTRATION_ACTIONS and role != 'chen':
            continue
        if a.kind == 'respond_registration':
            if not registered or not a.field or not a.status:
                continue
        elif a.field or a.status:
            continue
        pos = body.index(a.quote)
        if a.status == 'submitted':
            # Even a supported model candidate is never a chat disposition or a receipt.
            result.append((pos, a))
            continue
        if a.kind in REGISTRATION_ACTIONS:
            if a.position is not None:
                pos = a.position
                if not body.startswith(a.quote, pos):
                    raise RuleRejected(Rule.registration_quote_position)
            elif body.find(a.quote, pos + 1) != -1:
                raise RuleRejected(Rule.registration_quote_ambiguous)
            a = a.model_copy(update={'position': pos})
        key = (a.kind, a.focus, a.inquiry if a.kind == 'verify_friend' else None, a.field, a.position if a.kind in REGISTRATION_ACTIONS else None)
        evidence = a.status
        if key in seen:
            if seen[key] != evidence:
                raise RuleRejected(Rule.registration_choice_conflict)
            continue
        result.append((pos, a))
        seen[key] = evidence
    if role != 'chen':
        return [a for _, a in result]
    ordered = [a for _, a in sorted(result, key=lambda item: item[0])]
    controls = [a for a in ordered if a.kind in {'decline', 'resume_registration'}]
    for control in controls:
        for a in ordered:
            if a is not control and a.kind in REGISTRATION_ACTIONS and a.status != 'submitted' and max(a.position, control.position) < min(a.position + len(a.quote), control.position + len(control.quote)):
                raise RuleRejected(Rule.registration_overlap)
    return ordered


class RegistrationTurn(BaseModel):
    availability: Availability
    allow_invitation: bool
    this_turn: list[Action]


def registration_turn(state, actions):
    if state is None:
        return None
    paused, pending = state['declined_all'], state.get('scope_pending', False)
    invite, effective = False, []
    for a in actions:
        if a.kind == 'decline' and not paused:
            paused, pending, invite = True, False, False
        elif a.kind == 'resume_registration' and (paused or pending):
            paused, pending = False, False
        elif a.kind == 'interest' and a.opportunity == 'chen' and not (paused or pending) and not state['invited']:
            invite = True
            continue
        elif a.kind != 'respond_registration' or a.status not in CHAT_STATUSES or not state['invited'] or paused or pending:
            continue
        effective.append(a)
    return RegistrationTurn(availability=availability(state['invited'], paused, pending), allow_invitation=invite, this_turn=effective)


def validate_registration_reply(audit, turn, invited_now, submitted):
    if audit.received_now:
        raise RuleRejected(Rule.invented_new_receipt)
    possible_prior = set(submitted) | ({'unspecified'} if submitted else set())
    if set(audit.previously_received) - possible_prior:
        raise RuleRejected(Rule.invented_prior_receipt)
    actual = 'open' if invited_now else turn.availability
    if audit.reply_availability not in ('unstated', actual):
        raise RuleRejected(Rule.registration_availability)
    if any(a.kind == 'resume_registration' for a in turn.this_turn) and actual == 'open' and audit.reply_availability != 'open':
        raise RuleRejected(Rule.registration_reopen)


def requested_facts(actions):
    return {a.focus for a in actions if a.kind in ASKS}


def permission(role, actions, previous, turn, *, discussing_source=False):
    wanted = set(previous) | requested_facts(actions)
    if role == 'wang' and (discussing_source or any(a.focus == 'K05' for a in actions)):
        # Wang can talk about his own experience even when the student has only made a remark.
        wanted.add('K05')
    facts = {k:v for k,v in FACTS[role].items() if k in wanted}
    return facts, bool(role == 'chen' and turn and turn.allow_invitation)

def k05_parts(body):
    marks = '，,。！？!?；;\n'
    return re.findall(rf'[{marks}]*[^{marks}]+[{marks}]*', body.strip())

def supported_actions(audit, actions):
    if any(i < 0 or i >= len(actions) for i in audit.supported):
        raise RuleRejected(Rule.evidence_index)
    return [a for i,a in enumerate(actions) if i in audit.supported]

def validate_reply(reply, audit, actions, facts, previous, invite, *, role):
    valid = supported_actions(audit, actions)
    body, disclosed, reg = validate_reply_content(reply, audit, valid, facts, previous, invite, role=role)
    return body, valid, disclosed, reg

def validate_reply_content(reply, audit, valid, facts, previous, invite, *, role):
    body = reply.body.strip()
    if isinstance(audit, ChenAudit) and audit.unsupported_details:
        raise RuleRejected(Rule.consultant_claim)
    if not audit.safe:
        raise RuleRejected(Rule.audit_unsafe)
    allowed = requested_facts(valid)
    unverified = set(facts) - set(previous) - allowed
    if isinstance(reply, RenderedConsultantReply):
        # This whole reply came from the server's fact table. The auditor checks the student.
        if not reply.spoken.keys() <= (facts.keys() & (previous | allowed)):
            raise RuleRejected(Rule.unverified_permission)
        return body, dict(reply.spoken), None
    parts = k05_parts(body) if role == 'wang' else []
    disclosed = {}
    for d in audit.disclosures:
        if role == 'chen' and d.focus in CONSULTANT_FACTS and d.focus not in facts:
            raise RuleRejected(Rule.unverified_permission)
        if d.focus not in facts:
            raise RuleRejected(Rule.disclosure_not_permitted)
        if d.quote not in body:
            raise RuleRejected(Rule.disclosure_quote_mismatch)
        if d.focus == 'K04':
            continue  # A topic excerpt cannot establish what the complete reply meant.
        if d.focus != 'K05':
            # Keep the negation or qualification around an auditor's excerpt.
            disclosed.setdefault(d.focus, body)
        elif role != 'wang' or (d.quote != body and d.quote not in parts):
            raise RuleRejected(Rule.k05_excerpt)
    if unverified.intersection(disclosed):
        raise RuleRejected(Rule.unverified_permission)
    if 'K04' in facts and audit.k04 is None:
        raise RuleRejected(Rule.k04_missing)
    if audit.k04 not in (None, 'none'):
        if audit.k04 == 'unsupported_claim':
            raise RuleRejected(Rule.k04_unsupported)
        if audit.k04 != K04_BY_ROLE.get(role):
            raise RuleRejected(Rule.k04_wrong_role)
        if 'K04' not in facts:
            raise RuleRejected(Rule.k04_not_permitted)
        if 'K04' in unverified:
            raise RuleRejected(Rule.k04_unverified)
        disclosed['K04'] = body
    if (role == 'wang') != (audit.k05 is not None):
        raise RuleRejected(Rule.k05_scope)
    if audit.k05 is not None:
        ids = sorted(claim.part_id for claim in audit.k05)
        if ids != list(range(len(parts))):
            raise RuleRejected(Rule.k05_parts)
        kinds = {claim.kind for claim in audit.k05}
        if 'self_denies_job_check' in kinds:
            if 'K05' not in facts:
                raise RuleRejected(Rule.k05_not_permitted)
            # A qualification is valid dialogue. Only an unqualified statement establishes the clue.
            if 'uncertain' not in kinds:
                disclosed['K05'] = body
    reg = audit.registration_quote
    if reg is not None and (not reg.strip() or reg not in body or not invite or not any(a.kind == 'interest' for a in valid)):
        raise RuleRejected(Rule.registration_invite)
    return body, disclosed, reg
