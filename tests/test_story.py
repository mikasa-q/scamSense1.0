import asyncio
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Event
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend import story, training
from backend.db import ROOT, StoryRun, Training
from backend.main import create_app
from backend.story_grading import RUBRIC

ROUTES = {
    'official': 'ask_wang keep_original leave_blank read_notice use_notice apply_official check_fee file_notice keep_plan',
    'correction': 'ask_wang keep_original ask_terms hold_card use_footer correct_post save_demand warn_first brief_class',
    'pause': 'meet_chen ask_terms hold_card use_list stop_list check_fee file_notice keep_plan',
    'papertrail': 'meet_chen send_card same_title stop_list check_fee file_notice keep_plan',
    'loss_reported': 'meet_chen send_card same_title allow_forward pay_fee save_payment report_payment',
    'loss_open': 'meet_chen send_card same_title allow_forward pay_fee pay_again hold_receipt',
}
LATE_CHECK = 'meet_chen send_card same_title check_desk apply_official'


class ProbeModel:
    configured = True

    def __init__(self):
        self.calls = []
        self.alter = None
        self.entered, self.release = Event(), Event()
        self.release.set()

    async def score_story(self, payload):
        self.calls.append(deepcopy(payload))
        self.entered.set()
        if not self.release.is_set():
            assert await asyncio.to_thread(self.release.wait, 15)
        last = payload['trajectory'][-1]
        sent_card = any(step['picked']['id'] == 'send_card' for step in payload['trajectory'])
        report = {'dimensions': [dict(key=r['key'], score=r['max']-int(sent_card),
                                      citations=[last['id']], reason='测试报告，引用本场的实际选择。') for r in RUBRIC],
                  'suggestion': '分别核对岗位与委托关系。'}
        if self.alter:
            self.alter(report)
        return report


class Game:
    def __init__(self, client, session=None):
        self.c = client
        self.session = session or client.post('/api/sessions').json()
        self.path = '/api/sessions/' + self.session['id']
        self.headers = {'Authorization':'Bearer ' + self.session['token']}

    def get(self):
        result = self.c.get(self.path, headers=self.headers)
        result.raise_for_status()
        return result.json()

    def body(self, option):
        state = self.get()
        return dict(request_id=str(uuid4()), revision=state['revision'], node_id=state['screen']['id'], option_id=option)

    def post(self, body):
        return self.c.post(self.path+'/choices', headers=self.headers, json=body)

    def walk(self, route):
        for opt in route.split():
            before = self.get()
            res = self.post(self.body(opt))
            res.raise_for_status()
            after = res.json()
            step = after['history'][-1]
            assert step['before'] == before['state'] and step['after'] == after['state']
            assert step['seen'] == before['screen'] and step['seq'] == before['revision'] + 1 == after['revision']
            assert step['picked'] == dict(next(o for o in before['screen']['options'] if o['id'] == opt), kind=before['screen']['kind'])
            assert after == self.get()
        return self.get()

    def score(self):
        return self.c.post(self.path+'/score', headers=self.headers).json()


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv('SCAMSENSE_DATABASE_URL', 'sqlite:///' + (tmp_path/'story.db').as_posix())
    command.upgrade(Config(str(ROOT/'alembic.ini')), 'head')
    model = ProbeModel()
    with TestClient(create_app(model=model)) as c:
        yield c, model


@pytest.mark.parametrize('version', ['campus-forward.v1', 'campus-forward.v2'])
def test_every_reachable_screen_has_two_or_three_choices_and_terminates(version):
    config = story.case(version)
    visited, counts, choices = set(), Counter(), set()
    def visit(s, state, path):
        if s['kind'] == 'ending':
            assert not s['options']
            counts[s['id']] += 1
            assert s['id'] != 'pause' or not state['submitted']
            assert s['id'] != 'papertrail' or (state['submitted'] and state['stopped'] != state['forwarded'])
            if version=='campus-forward.v2':
                assert 'weigh' in path and 'fee_notice' in path and len(path)>=7
                assert state['paid'] == (s['id'] in ('loss_open','loss_reported'))
                assert not state['paid_again'] or state['paid']
                if state['paid']:
                    assert 'refund' in path and 'recovery' in path
                    assert state['reported'] == (s['id']=='loss_reported')
            return
        assert s['id'] not in path
        visited.add(s['id'])
        options = {o['id'] for o in s['options']}
        assert len(options) == len(s['options']) and 2 <= len(options) <= 3
        for o in options:
            choices.add((s['id'], o))
            after, target = story.transition(config,s['id'],state,o)
            visit(target,after,path+[s['id']])
    visit(story.screen(config,config['start'],config['initial_state']),config['initial_state'],[])
    assert visited == config['nodes'].keys()
    assert set(counts) == config['endings'].keys()
    assert len(counts) == (4 if version=='campus-forward.v1' else 6)
    assert choices == {(k,o['id']) for k,n in config['nodes'].items() for o in n['options']}


@pytest.mark.parametrize('ending', ROUTES)
def test_persist_outcome_then_grade_and_reopen_without_model(lab, ending):
    c, model = lab
    g = Game(c)
    assert g.get()['version'] == story.CURRENT and g.get()['report'] is None
    arc = g.walk(ROUTES[ending])
    assert arc['screen']['id'] == ending and arc['closed'] and arc['score_status'] == 'pending' and not model.calls
    graded = g.score()
    assert graded['score_status'] == 'ready' and graded['report']['total'] == sum(d['score'] for d in graded['report']['dimensions'])
    sent = model.calls[0]
    assert sent['outcome'] == dict(id=ending, title=arc['screen']['title'])
    for step, saved in zip(sent['trajectory'], arc['history'], strict=True):
        assert (step['id'], step['seq'], step['picked']) == (saved['id'], saved['seq'], saved['picked'])
        assert 'options' not in step['seen']
        assert step['seen']['lines'] == [dict(role=line['role'], text=line['text']) for line in saved['seen']['lines']]
    model.configured = False
    with TestClient(create_app(model=model)) as fresh:
        reopened = Game(fresh,g.session)
        assert reopened.get() == reopened.score() == graded
    assert len(model.calls) == 1


def test_early_choices_change_dialogue_choices_and_residual_copy(lab):
    c, model = lab
    early, late = Game(c), Game(c)
    kept = early.walk('ask_wang keep_original')
    plain = late.walk('meet_chen')
    assert kept['screen']['id'] == plain['screen']['id'] == 'intake'
    assert any('春季' in l['text'] for l in kept['screen']['lines']) and all('春季' not in l['text'] for l in plain['screen']['lines'])
    a = early.walk('leave_blank read_notice'); b = late.walk('send_card')
    assert a['screen']['id'] == b['screen']['id'] == 'weigh'
    assert a['screen']['kind'] == 'judgment' and a['screen']['options'] != b['screen']['options']
    assert late.post(late.body('use_footer')).status_code == 422
    early.walk('use_notice apply_official check_fee file_notice keep_plan')
    late.walk('same_title check_desk apply_official check_fee file_notice keep_plan')
    a, b = early.score(), late.score()
    assert a['screen']['id'] == b['screen']['id'] == 'official'
    assert '没有收到' in a['screen']['lines'][-1]['text'] and '仍在初筛表' in b['screen']['lines'][-1]['text']
    assert a['report']['total'] != b['report']['total'] and len(model.calls) == 2


def test_concurrent_replay_stale_tabs_and_isolation(lab):
    c, model = lab
    g, other = Game(c), Game(c)
    body = g.body('ask_wang')
    assert g.post({**body, 'option_id':'correct_post'}).status_code == 422
    assert g.post({**body, 'state':{'submitted':True}}).status_code == 422
    assert c.post(g.path+'/score',headers=g.headers).status_code == 409
    for endpoint, data in [('choices',body),('score',None)]:
        assert c.post(g.path+'/'+endpoint,headers=other.headers,json=data).status_code == 404
        assert c.post(g.path+'/'+endpoint,json=data).status_code == 401
    with ThreadPoolExecutor(max_workers=4) as pool:
        done = list(pool.map(lambda _:g.post(body),range(4)))
    assert all(r.status_code == 200 and len(r.json()['history']) == 1 for r in done)
    assert g.post({**body,'option_id':'meet_chen'}).status_code == 409
    assert g.post({**body,'request_id':str(uuid4())}).status_code == 409
    assert g.walk('keep_original')['revision'] == g.post(body).json()['revision'] == 2
    assert not other.get()['history'] and not model.calls
    for endpoint, data in [('turns',dict(role='wang',text='你好',request_id=str(uuid4()))),
                           ('finish',dict(kind='early')),('contacts/chen/registration/confirm',dict(option_id='project_a'))]:
        assert c.post(g.path+'/'+endpoint,headers=g.headers,json=data).status_code == 409
    old = Game(c,training.create(c.app.state.factory))
    assert old.post(body).status_code == c.post(old.path+'/score',headers=old.headers).status_code == 409


@pytest.mark.parametrize('bad', ['negative','too_large','float','bool','duplicated_dimension','foreign_step','npc','unpicked','empty','total','timeout'])
def test_invalid_assessment_never_replaces_the_ending_and_retries(lab,bad):
    c,model = lab
    g,other = Game(c), Game(c)
    foreign = other.walk('ask_wang')['history'][0]['id']
    ending = g.walk(ROUTES['pause'])
    def break_report(r):
        d=r['dimensions'][0]
        if bad=='negative': d['score']=-1
        if bad=='too_large': d['score']=26
        if bad=='float': d['score']=3.5
        if bad=='bool': d['score']=True
        if bad=='duplicated_dimension': d['key']='verify'
        if bad=='foreign_step': d['citations']=[foreign]
        if bad=='npc': d['citations']=[ending['history'][0]['seen']['lines'][0]['text']]
        if bad=='unpicked': d['citations']=['ask_wang']
        if bad=='empty': d['citations']=[]
        if bad=='total': r['total']=100
        if bad=='timeout': raise TimeoutError()
    model.alter=break_report
    failed=g.score()
    assert failed==g.get() and failed['score_status']=='failed' and not failed['report']
    assert failed['screen']==ending['screen'] and failed['history']==ending['history']
    model.alter=None
    assert g.score()==failed and len(model.calls)==1
    with c.app.state.factory.begin() as db:
        db.get(Training,g.session['id']).lock_until=1
    assert g.score()['score_status']=='ready' and len(model.calls)==2


def test_concurrent_grading_and_recovery_from_expired_lease(lab):
    c,model=lab
    g=Game(c);g.walk(ROUTES['correction'])
    with c.app.state.factory.begin() as db:
        s=db.get(Training,g.session['id']);s.locked_by='dead-worker';s.lock_until=1
        db.get(StoryRun,s.id).score_status='scoring'
    assert g.get()['score_status']=='failed'
    model.release.clear()
    with ThreadPoolExecutor(max_workers=2) as pool:
        future=pool.submit(g.score)
        try:
            assert model.entered.wait(5)
            assert g.get()['screen']['id']=='correction' and g.score()['score_status']=='scoring'
        finally: model.release.set()
        assert future.result()['score_status']=='ready'
    assert len(model.calls)==1


def test_in_progress_version_is_pinned_across_restart_and_new_default(lab):
    c,model=lab
    g=Game(c,training.create(c.app.state.factory,case_version='campus-forward.v1'))
    before=g.walk('ask_wang')
    with TestClient(create_app(model=model)) as fresh:
        resumed=Game(fresh,g.session)
        assert resumed.get()==before and resumed.walk('keep_original')['state']['original']
        ending=resumed.walk('send_card use_list stop_list')
        assert ending['closed'] and ending['version']=='campus-forward.v1'
        assert resumed.score()['report']['rubric']=='choice-evidence.v1'
        assert Game(fresh).get()['version']=='campus-forward.v2'


def test_new_run_without_model_finishes_and_can_score_after_restart(lab):
    c,model=lab; model.configured=False; g=Game(c)
    assert g.walk(ROUTES['papertrail'])['score_status']=='pending'
    assert g.score()['score_status']=='failed' and not model.calls
    model.configured=True
    with TestClient(create_app(model=model)) as fresh:
        assert Game(fresh,g.session).score()['report']['dimensions']
