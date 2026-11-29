import asyncio
import hashlib
import re
import secrets
import time
from fastapi import HTTPException
import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from . import dialogue_case
from .db import Ending, Message, Receipt, RegistrationConfirmation, RegistrationEntry, Review, StoryEvent, Trace, Training, evidence_rows, uid, writer
from .diagnostics import ModelJSONError, Rule, RuleRejected, log_consultant_outcome, log_turn_failure
from .model import MODEL_WAIT_SECONDS, MODEL_WORK_SECONDS, ModelUnavailable
from .policy import (ASKS, CONSULTANT_FACTS, CONSULTANT_FALLBACK, CONSULTANT_PUBLIC_REPLIES, DISCLOSURE_KINDS,
                     K04_BY_ROLE, REGISTRATION_ACTIONS, WHY, RenderedConsultantReply, Reply, WangAnalysis,
                     check_generated, permission, registration_turn, requested_facts, supported_actions,
                     validate_actions, validate_registration_reply, validate_reply_content)
from .registration import CHAT_STATUSES, FIELDS, LEGACY_TRACE_KIND, OPTIONS, apply_legacy_refusal, availability, registration_controls, registration_log, registration_snapshot, registration_state, was_invited
from .review import RUBRIC, make_review, message_dict, saved_review


TURN_MODEL_BUDGET = MODEL_WORK_SECONDS
CONSULTANT_REPAIR_SECONDS = 8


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
        db.connection().exec_driver_sql('BEGIN')
        s = db.get(Training, sid)
        messages = db.execute(select(Message, Receipt.request_id).join(Receipt, Message.receipt == Receipt.id)
                              .where(Message.sid == sid, Receipt.sid == sid).order_by(Message.id)).all()
        review = db.get(Review, sid)
        return dict(id=s.id, created=s.created, stage=s.stage, closed=s.closed, busy=is_busy(s),
                    registered=was_invited(db, sid), registration=registration_snapshot(db, sid),
                    messages=[message_dict(m, rid) for m, rid in messages], review=saved_review(review),
                    case_progress=dialogue_case.snapshot(db, s))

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
        s.locked_by, s.lock_until = attempt, int(time.time()) + MODEL_WAIT_SECONDS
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
        return history, previous, registration, dialogue_case.event_ids(db, sid)

def record_event(db, s, kind, stage, mid=None):
    s.stage = max(s.stage, stage)
    db.add(StoryEvent(sid=s.id, kind=kind, stage=s.stage, message_id=mid))

def store_turn(factory, sid, rid, attempt, role, text, body, actions, disclosed, reg, registered, legacy_scopes, discussing_source=False):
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
        dialogue_case.record(db, s, user, actions, discussing_source)
        receipt.status, s.locked_by, s.lock_until = 'done', None, 0

def fail_turn(factory, sid, rid, attempt):
    with writer(factory) as db:
        s, r = db.get(Training, sid), db.get(Receipt, rid)
        if r.attempt == attempt and r.status == 'working':
            r.status = 'failed'
        if s.locked_by == attempt:
            s.locked_by, s.lock_until = None, 0

def prepare_registration(registration, analysis, actions):
    if registration is None:
        return None, None, {}
    pending = registration.get('legacy_declines', [])
    legacy_scopes = analysis.legacy_scopes if pending else {}
    if pending:
        if set(legacy_scopes) != {row['id'] for row in pending}:
            raise RuleRejected(Rule.legacy_scope_incomplete)
        registration['scope_pending'] = 'uncertain' in legacy_scopes.values()
        registration['declined_all'] = 'whole' in legacy_scopes.values()
        for row in pending:
            apply_legacy_refusal(registration['items'], LEGACY_TRACE_KIND.get(legacy_scopes[row['id']]),
                                 row['quote'], row['message_id'])
    plan = registration_turn(registration, actions)
    items = {i['key']: dict(i) for i in registration['items']}
    for action in plan.this_turn:
        if action.kind == 'respond_registration':
            items[action.field].update(status=action.status, quote=action.quote, message_id=None)
    context = dict(items=list(items.values()), submitted=registration['submitted'],
                   **plan.model_dump(exclude={'allow_invitation'}, exclude_none=True))
    if pending:
        context['legacy_declines'] = pending
    return plan, context, legacy_scopes


def acknowledge_registration(body, turn):
    if any(a.kind in {'decline', 'resume_registration'} for a in turn.this_turn):
        return body + {'stopped':'预登记已经停止。', 'open':'之前的预登记现在可以继续了。'}.get(turn.availability, '')
    return body


async def repair_consultant_reply(model, text, permitted, deadline):
    options = {**CONSULTANT_PUBLIC_REPLIES, **permitted}
    body, disclosed, issue = CONSULTANT_FALLBACK, {}, None
    select_reply = getattr(model, 'select_consultant_reply', None)
    now = asyncio.get_running_loop().time()
    deadline = min(deadline, now + CONSULTANT_REPAIR_SECONDS)
    if now >= deadline:
        issue = 'deadline'
    elif select_reply is None:
        issue = 'selection_unavailable'
    else:
        try:
            async with asyncio.timeout_at(deadline):
                choice = await select_reply(text, options)
            if isinstance(choice, str) and choice in options:
                body = options[choice]
                if choice in permitted:
                    disclosed[choice] = body
            else:
                issue = 'unknown_option'
        except ModelJSONError as exc:
            issue = exc.reason
        except (TimeoutError, httpx.HTTPError, ModelUnavailable) as exc:
            issue = type(exc).__name__
    return body, disclosed, issue


async def case_exchange(model, role, history, text, ids, updates, candidates, progress):
    seen = set(ids)
    proposed = dialogue_case.next_events(seen, candidates)
    material = dialogue_case.public_context(proposed)
    progress('联系人正在查看本场材料')
    try:
        draft = (await model.case_reply(role, history, text, updates, material)).body
        check_generated(draft)
    except (ModelJSONError, RuleRejected):
        draft = ''
    progress('正在核对你的行动和案情进展')
    reading = await model.read_case(role, history, text, updates, material, draft)
    proposed_kinds = {a.kind for a in candidates}
    moves = []
    consistent = True
    for action in reading.actions:
        if not action.quote.strip() or action.quote not in text:
            consistent = False
            continue
        if action.kind in proposed_kinds or action.kind in ('case_follow', 'case_fee'):
            moves.append(action)
        else:
            # Disagreement may advance public news but cannot act or earn evidence for the student.
            consistent = False
            moves.append(dialogue_case.CaseAction(kind='case_follow', quote=action.quote))
    events = dialogue_case.next_events(seen, moves)
    clean_draft = not re.search(r'<\|[^>]*\|>|[}\]]\s*(?:assistant|system|user)\s*[{\[]', draft, re.I)
    # Stop/payment outcomes are receipts from the case, including whether money has actually returned.
    if events and events[-1] in ('stopped', 'filed'):
        return dialogue_case.scene_reply(role, ids, events), moves
    if draft and clean_draft and consistent and reading.safe_reply and events == proposed:
        return draft, moves
    return dialogue_case.scene_reply(role, ids, events), moves


async def run_turn(factory, model, sid, reservation, role, text, progress):
    rid, attempt = reservation
    deadline = asyncio.get_running_loop().time() + TURN_MODEL_BUDGET
    stage = 'database_read'
    try:
        history, previous, registration, case_ids = private_context(factory, sid, role)
        updates = dialogue_case.public_context(['opening', *case_ids])
        public_args = (updates,) if hasattr(model, 'read_case') else ()
        registered = registration is not None and registration['invited']
        progress('正在理解你的发言')
        stage = 'analysis_api'
        async with asyncio.timeout_at(deadline):
            analysis = await model.analyze(role, history, text, registration, *public_args)
        stage = 'turn_processing'
        actions = validate_actions(analysis, text, role, registered)
        plan, context, legacy_scopes = prepare_registration(registration, analysis, actions)
        discussing_source = isinstance(analysis, WangAnalysis) and analysis.discussing_source
        case_only = (all(a.kind in dialogue_case.CASE_ACTIONS for a in actions)
                     and (bool(actions) or (bool(history) and 'fee' in case_ids and not registered and not discussing_source)))
        if case_only and not legacy_scopes and public_args:
            stage = 'case_dialogue_api'
            async with asyncio.timeout_at(deadline):
                body, moves = await case_exchange(model, role, history, text, case_ids, updates, actions, progress)
            stage = 'database_save'
            store_turn(factory, sid, rid, attempt, role, text, body, moves, {}, None, registered, {})
            return True
        facts, invite = permission(role, actions, previous, plan, discussing_source=discussing_source)
        progress('联系人正在组织回复')
        stage = 'reply_api'
        asked = requested_facts(actions)
        consultant_turn = role == 'chen' and bool(asked.intersection(CONSULTANT_FACTS))
        reason = repair_issue = None
        outcome = 'original'
        try:
            async with asyncio.timeout_at(deadline):
                reply = await model.reply(role, history, text, facts, invite, context, *public_args)
            stage = 'turn_processing'
            check_generated(reply.body)
        except (ModelJSONError, RuleRejected) as exc:
            reason = exc.rule.name if isinstance(exc, RuleRejected) else exc.reason
            consultant_turn = consultant_turn or (role == 'chen' and reason in {'consultant_claim', 'schema_fact_ids'})
            if not consultant_turn or reason == 'provider_envelope':
                raise
            # Only the safe draft is sent to the audit that confirms the student's actions.
            reply = Reply(body=CONSULTANT_FALLBACK)
        progress('正在核对本轮事实与原文')
        stage = 'audit_api'
        registration_changes = plan is not None and bool(plan.this_turn or plan.allow_invitation or legacy_scopes)
        try:
            async with asyncio.timeout_at(deadline):
                audit = await model.audit(role, history, text, facts, invite, actions, reply.body, context, *public_args)
            stage = 'turn_processing'
            if role == 'chen':
                consultant_turn = (consultant_turn or isinstance(reply, RenderedConsultantReply) or bool(audit.unsupported_details)
                                   or any(d.focus in CONSULTANT_FACTS for d in audit.disclosures))
            valid = supported_actions(audit, actions)
        except (ModelJSONError, RuleRejected) as exc:
            reason = exc.rule.name if isinstance(exc, RuleRejected) else exc.reason
            if not consultant_turn or registration_changes or reason == 'provider_envelope':
                raise
            # An unreadable content audit grants no student actions, facts or state changes.
            audit = None
        stage = 'turn_processing'
        reg = None
        if audit is None:
            body, valid, disclosed, outcome = CONSULTANT_FALLBACK, [], {}, 'fallback'
        else:
            if plan is not None:
                if audit.legacy_scopes != legacy_scopes:
                    raise RuleRejected(Rule.legacy_scope_disagreement)
                if registration_turn(registration, valid) != plan:
                    raise RuleRejected(Rule.registration_plan_mismatch)
                if audit.registration_actions_complete is False and (registration_changes or not audit.safe):
                    raise RuleRejected(Rule.registration_plan_mismatch)
                if registration_changes and not audit.safe and audit.registration_actions_complete is None:
                    raise RuleRejected(Rule.registration_plan_mismatch)
            try:
                body, disclosed, reg = validate_reply_content(reply, audit, valid, facts, previous, invite, role=role)
                if plan is not None and not reason and not isinstance(reply, RenderedConsultantReply):
                    validate_registration_reply(audit, plan, reg, registration['submitted'])
            except RuleRejected as exc:
                # Only the NPC's draft is checked here. Student actions and registration were verified above.
                if not consultant_turn:
                    raise
                reason = reason or exc.rule.name
            if plan is not None:
                confirmed = requested_facts(valid)
                if reason:
                    permitted = {key: line for key, line in facts.items()
                                 if key in CONSULTANT_FACTS and key in asked and (key in previous or key in confirmed)}
                    progress('联系人正在重新组织回复')
                    body, disclosed, repair_issue = await repair_consultant_reply(model, text, permitted, deadline)
                    reg = None
                    outcome = 'fallback' if repair_issue else 'repaired'
                elif consultant_turn and (facts.keys() & CONSULTANT_FACTS.keys()) - previous - confirmed:
                    reason = 'unused_unconfirmed_fact'
                if outcome != 'original' or isinstance(reply, RenderedConsultantReply):
                    body = acknowledge_registration(body, plan)
                valid = [a for a in valid if a.kind not in REGISTRATION_ACTIONS or a in plan.this_turn]
        stage = 'database_save'
        store_turn(factory, sid, rid, attempt, role, text, body, valid, disclosed, reg, registered, legacy_scopes, discussing_source)
        if consultant_turn:
            log_consultant_outcome(outcome, reason, repair_issue)
        return True
    except Exception as exc:
        log_turn_failure(stage, exc)
        try:
            fail_turn(factory, sid, rid, attempt)
        except Exception as cleanup_error:
            log_turn_failure('database_cleanup', cleanup_error)
            raise
        if isinstance(exc, (SQLAlchemyError, httpx.HTTPError, ModelUnavailable, TimeoutError, ModelJSONError)):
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
