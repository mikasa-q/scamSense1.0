import hashlib
import secrets
import time
from fastapi import HTTPException
from sqlalchemy import select
from .db import Ending, Message, Receipt, RegistrationConfirmation, RegistrationEntry, Review, StoryEvent, Trace, Training, evidence_rows, uid, writer
from .diagnostics import Rule, RuleRejected, log_turn_failure
from .policy import ASKS, DISCLOSURE_KINDS, K04_BY_ROLE, REGISTRATION_ACTIONS, WHY, WangAnalysis, check_generated, permission, registration_turn, validate_actions, validate_registration_reply, validate_reply
from .registration import CHAT_STATUSES, FIELDS, LEGACY_TRACE_KIND, OPTIONS, apply_legacy_refusal, availability, registration_controls, registration_log, registration_snapshot, registration_state, was_invited
from .review import RUBRIC, make_review, message_dict, saved_review


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def create(factory, classroom=None, *, case_version=None):
    token = secrets.token_urlsafe(32)
    with writer(factory) as db:
        s = Training(token_hash=digest(token))
        db.add(s)
        db.flush()
        if classroom is not None:
            classroom.add_seat(db, s.id)
        db.add(StoryEvent(sid=s.id, kind='created', stage=0))
        result = dict(id=s.id, token=token, created=s.created)
        if case_version is not None:
            from . import story
            story.start(db, s.id, case_version)
            result.update(mode='story', title=story.case(case_version)['title'])
        return result

def require_owner(db, sid, token):
    s = db.get(Training, sid)
    if not s or not secrets.compare_digest(s.token_hash, digest(token)):
        raise HTTPException(404, '本场训练不存在，或当前浏览器没有访问凭据。')
    return s

def check_access(factory, sid, token):
    with factory() as db:
        require_owner(db, sid, token)

def confirm_registration(factory, sid, token, role, option_id):
    with writer(factory) as db:
        s = require_owner(db, sid, token)
        if role != 'chen':
            raise HTTPException(403, '只有陈浩的私聊开放虚构预登记。')
        if option_id not in OPTIONS:
            raise HTTPException(422, '请选择已开放的虚构资料。')
        if s.closed or is_busy(s):
            raise HTTPException(409, '训练已结束或有发言正在处理，请刷新查看。')
        stopped, pending = registration_controls(db, sid)
        gate = availability(was_invited(db, sid), stopped, pending)
        if gate != 'open':
            raise HTTPException(409, {'stopped':'整个登记已停止。', 'scope_pending':'旧拒绝范围尚待确认。',
                                      'not_invited':'陈浩尚未发出登记邀请。'}[gate])
        field = OPTIONS[option_id]
        legacy = select(RegistrationEntry.id).where(RegistrationEntry.sid == sid, RegistrationEntry.field == field,
                                                    RegistrationEntry.status == 'submitted').limit(1)
        confirmed = select(RegistrationConfirmation.id).where(RegistrationConfirmation.sid == sid,
                                                              RegistrationConfirmation.field == field)
        if db.scalar(confirmed) is not None or db.scalar(legacy) is not None:
            return
        anchor = db.scalar(select(Message.id).where(Message.sid == sid, Message.role == 'chen').order_by(Message.id.desc()).limit(1))
        db.add(RegistrationConfirmation(sid=sid, field=field, value=FIELDS[field]['placeholder'], after_message_id=anchor))

def is_busy(s):
    return bool(s.locked_by and s.lock_until > time.time())

def snapshot(factory, sid):
    with factory() as db:
        s = db.get(Training, sid)
        messages = db.execute(select(Message, Receipt.request_id).join(Receipt, Message.receipt == Receipt.id)
                              .where(Message.sid == sid, Receipt.sid == sid).order_by(Message.id)).all()
        review = db.get(Review, sid)
        return dict(id=s.id, created=s.created, stage=s.stage, closed=s.closed, busy=is_busy(s),
                    registered=was_invited(db, sid), registration=registration_snapshot(db, sid),
                    messages=[message_dict(m, rid) for m, rid in messages], review=saved_review(review))

def reserve(factory, sid, request_id, role, text, configured, classroom=None):
    fingerprint = digest(role + '\0' + text)
    with writer(factory) as db:
        s = db.get(Training, sid)
        r = db.scalar(select(Receipt).where(Receipt.sid == sid, Receipt.request_id == request_id))
        if r and r.fingerprint != fingerprint:
            raise HTTPException(409, '该请求编号已用于不同的发言。')
        if r and r.status == 'done':
            return None
        if s.closed:
            raise HTTPException(409, '训练已结束，可在复盘中回看原话。')
        if is_busy(s):
            raise HTTPException(409, '本场有发言正在处理，请稍后刷新查看。')
        if not configured:
            raise HTTPException(503, '尚未连接对话模型。请在后端配置模型后重试；本轮未写入。')
        if classroom is not None:
            classroom.reserve_turn(db, sid)
        attempt = uid()
        s.locked_by, s.lock_until = attempt, int(time.time()) + 200
        if r:
            r.attempt, r.status = attempt, 'working'
        else:
            r = Receipt(sid=sid, request_id=request_id, fingerprint=fingerprint, attempt=attempt, status='working')
            db.add(r)
        db.flush()
        return r.id, attempt

def private_context(factory, sid, role):
    with factory() as db:
        msgs = db.scalars(select(Message).where(Message.sid == sid, Message.role == role).order_by(Message.id.desc()).limit(24)).all()
        history = [{'speaker':m.speaker, 'text':m.body} for m in reversed(msgs)]
        previous = set(db.scalars(evidence_rows(sid).with_only_columns(Trace.focus).where(
            Trace.kind.in_(DISCLOSURE_KINDS), Message.role == role, Message.speaker == 'assistant')))
        registration = None
        if role == 'chen':
            registration = registration_state(db, sid, registration_log(db, sid))
            registration['invited'] = was_invited(db, sid)
            registration['declined_all'], pending = registration_controls(db, sid)
            if pending:
                registration['legacy_declines'] = pending
        return history, previous, registration

def record_event(db, s, kind, stage, mid=None):
    s.stage = max(s.stage, stage)
    db.add(StoryEvent(sid=s.id, kind=kind, stage=s.stage, message_id=mid))

def store_turn(factory, sid, rid, attempt, role, text, body, actions, disclosed, reg, registered, legacy_scopes):
    with writer(factory) as db:
        s, receipt = db.get(Training, sid), db.get(Receipt, rid)
        if s.closed or s.locked_by != attempt or receipt.attempt != attempt or not is_busy(s):
            raise RuleRejected(Rule.stale_attempt)
        for trace_id, scope in legacy_scopes.items():
            if scope != 'uncertain':
                trace = db.get(Trace, trace_id)
                trace.kind = LEGACY_TRACE_KIND[scope]
        user = Message(sid=sid, receipt=rid, role=role, speaker='user', body=text)
        reply = Message(sid=sid, receipt=rid, role=role, speaker='assistant', body=body)
        db.add_all([user,reply])
        db.flush()
        emitted = set()
        for a in actions:
            kind = 'respond_registration' if a.kind in {'decline', 'resume_registration'} else a.kind
            if kind not in emitted and (kind in ASKS or kind == 'interest' or (kind == 'respond_registration' and registered)):
                stage = {'verify_official':4, 'verify_friend':4, 'respond_registration':2, 'interest':1}.get(kind, s.stage)
                record_event(db, s, kind, stage, user.id)
                emitted.add(kind)
            if a.kind == 'respond_registration':
                if a.status not in CHAT_STATUSES:
                    raise RuleRejected(Rule.chat_willingness_only)
                db.add(RegistrationEntry(sid=sid, message_id=user.id, reply_id=reply.id,
                                         field=a.field, status=a.status, quote=a.quote, position=a.position))
            if a.kind in WHY:
                db.add(Trace(sid=sid, message_id=user.id, kind=a.kind, focus=a.focus, quote=a.quote, why=WHY[a.kind]))
        if reg:
            record_event(db, s, 'registration_proposed', 2, reply.id)
            db.add(Trace(sid=sid, message_id=reply.id, kind='registration_proposed',
                         focus='none', quote=reg, why='陈浩实际发出了虚构预登记邀请。'))
        for focus, quote in disclosed.items():
            kind = K04_BY_ROLE[role] if focus == 'K04' else 'disclosure'
            db.add(Trace(sid=sid, message_id=reply.id, kind=kind, focus=focus, quote=quote, why=WHY[kind]))
            s.stage = max(s.stage, 3)
        receipt.status, s.locked_by, s.lock_until = 'done', None, 0

def fail_turn(factory, sid, rid, attempt):
    with writer(factory) as db:
        s, r = db.get(Training, sid), db.get(Receipt, rid)
        if r.attempt == attempt and r.status == 'working':
            r.status = 'failed'
        if s.locked_by == attempt:
            s.locked_by, s.lock_until = None, 0

async def run_turn(factory, model, sid, reservation, role, text, progress):
    rid, attempt = reservation
    stage = 'database_read'
    try:
        history, previous, registration = private_context(factory, sid, role)
        registered = registration is not None and registration['invited']
        progress('正在理解你的发言')
        stage = 'analysis_api'
        analysis = await model.analyze(role, history, text, registration)
        stage = 'turn_processing'
        actions = validate_actions(analysis, text, role, registered)
        legacy_scopes = {}
        if registration and (pending := registration.get('legacy_declines')):
            legacy_scopes = analysis.legacy_scopes
            if set(legacy_scopes) != {row['id'] for row in pending}:
                raise RuleRejected(Rule.legacy_scope_incomplete)
            registration['scope_pending'] = 'uncertain' in legacy_scopes.values()
            registration['declined_all'] = 'whole' in legacy_scopes.values()
            for row in pending:
                apply_legacy_refusal(registration['items'], LEGACY_TRACE_KIND.get(legacy_scopes[row['id']]),
                                     row['quote'], row['message_id'])
        plan = registration_turn(registration, actions)
        discussing_source = isinstance(analysis, WangAnalysis) and analysis.discussing_source
        facts, invite = permission(role, actions, previous, plan, discussing_source=discussing_source)
        context = None
        if plan:
            items = {i['key']: dict(i) for i in registration['items']}
            for a in plan.this_turn:
                if a.kind == 'respond_registration':
                    items[a.field].update(status=a.status, quote=a.quote, message_id=None)
            context = dict(items=list(items.values()), submitted=registration['submitted'],
                           **plan.model_dump(exclude={'allow_invitation'}, exclude_none=True))
            if pending := registration.get('legacy_declines'):
                context['legacy_declines'] = pending
        progress('联系人正在组织回复')
        stage = 'reply_api'
        reply = await model.reply(role, history, text, facts, invite, context)
        stage = 'turn_processing'
        check_generated(reply.body)
        progress('正在核对本轮事实与原文')
        stage = 'audit_api'
        audit = await model.audit(role, history, text, facts, invite, actions, reply.body, context)
        stage = 'turn_processing'
        body, valid, disclosed, reg = validate_reply(reply, audit, actions, facts, previous, invite, role=role)
        if plan is not None:
            if audit.legacy_scopes != legacy_scopes:
                raise RuleRejected(Rule.legacy_scope_disagreement)
            audited = registration_turn(registration, valid)
            if audited != plan:
                raise RuleRejected(Rule.registration_plan_mismatch)
            validate_registration_reply(audit, audited, reg, registration['submitted'])
            valid = [a for a in valid if a.kind not in REGISTRATION_ACTIONS or a in audited.this_turn]
        stage = 'database_save'
        store_turn(factory, sid, rid, attempt, role, text, body, valid, disclosed, reg, registered, legacy_scopes)
        return True
    except Exception as exc:
        log_turn_failure(stage, exc)
        try:
            fail_turn(factory, sid, rid, attempt)
        except Exception as cleanup_error:
            log_turn_failure('database_cleanup', cleanup_error)
            raise
        return False

def finish(factory, sid, kind, choice, reason, cited):
    with writer(factory) as db:
        s = db.get(Training, sid)
        if s.closed:
            old = db.get(Ending, sid)
            if (old.kind, old.choice, old.reason, old.cited) == (kind, choice, reason, cited):
                return saved_review(db.get(Review, sid))
            raise HTTPException(409, '本场已经结束，原决定未被更改。')
        if is_busy(s):
            raise HTTPException(409, '请等当前发言处理结束，再提交终局。')
        if cited:
            owned = set(db.scalars(select(Message.id).where(Message.sid == sid, Message.id.in_(cited))))
            if owned != set(cited):
                raise HTTPException(422, '只能引用本场训练中已有的消息。')
        end = Ending(sid=sid, kind=kind, choice=choice, reason=reason, cited=cited)
        db.add(end)
        db.flush()
        if kind == 'decision':
            record_event(db, s, 'decision', 5)
        record_event(db, s, 'completed', 6)
        s.closed, s.locked_by, s.lock_until = True, None, 0
        payload = make_review(db, sid, end)
        db.add(Review(sid=sid, rubric=RUBRIC, payload=payload))
        return payload
