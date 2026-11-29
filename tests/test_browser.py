"""Production Vue assets against a loopback FastAPI service and disposable SQLite."""
import os
import socket
import threading
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
import uvicorn
from alembic import command
from alembic.config import Config

from backend import training
from backend.db import ROOT, Message, Receipt, Training
from backend.main import create_app
from test_story import ProbeModel, ROUTES

pytestmark = pytest.mark.skipif(os.getenv('SCAMSENSE_TEST_BROWSER') != '1', reason='enable built-page browser tests explicitly')
INVITE = 'classroom-only-test-invitation-with+slash/and=padding'


@contextmanager
def running_api(app):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); sock.listen()
        url = f'http://127.0.0.1:{sock.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False))
        thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            with httpx.Client(trust_env=False, timeout=10) as client:
                assert client.get(url+'/api/health').is_success
            yield url
        finally:
            server.should_exit = True
            thread.join(15)
            assert not thread.is_alive()


@pytest.fixture
def ui(tmp_path, monkeypatch, request):
    from playwright.sync_api import sync_playwright
    assert (ROOT/'frontend/dist/index.html').is_file()
    monkeypatch.setenv('SCAMSENSE_DATABASE_URL','sqlite:///'+(tmp_path/'ui.db').as_posix())
    mode=getattr(request,'param','local')
    monkeypatch.setenv('SCAMSENSE_ACCESS_MODE',mode)
    if mode=='classroom':
        monkeypatch.setenv('SCAMSENSE_CLASS_INVITE',INVITE)
        monkeypatch.setenv('SCAMSENSE_MAX_TURNS','1')
    command.upgrade(Config(str(ROOT/'alembic.ini')),'head')
    model=ProbeModel();app=create_app(model=model)
    with running_api(app) as url,sync_playwright() as pw:
        browser=pw.chromium.launch(channel=os.getenv('SCAMSENSE_BROWSER_CHANNEL') or None)
        page=browser.new_context().new_page(); errors=[]
        page.on('pageerror',lambda exc:errors.append(str(exc)))
        page.goto(url+'/#/story')
        try: yield SimpleNamespace(page=page,url=url,model=model,factory=app.state.factory)
        finally: model.release.set();browser.close()
        assert not errors


@pytest.mark.parametrize('width',[390,1280])
def test_pixel_assets_navigation_and_sample_anchors(ui,width):
    from playwright.sync_api import expect
    p=ui.page;p.set_viewport_size({'width':width,'height':844})
    p.get_by_role('button',name='进入训练').wait_for()
    assert p.locator('.case-picture img').evaluate('(im)=>im.decode().then(()=>im.naturalWidth)')==384
    assert p.locator('.contact-card .portrait').evaluate_all('(imgs)=>Promise.all(imgs.map(im=>im.decode().then(()=>im.naturalWidth)))')==[40]*3
    assert p.evaluate('async()=> (await document.fonts.load(\'24px "Field Display"\',"那张被裁掉页脚的海报")).length')==1
    nav=p.get_by_role('navigation',name='主导航')
    if width==390:
        toggle=p.get_by_role('button',name='展开导航');toggle.focus();p.keyboard.press('Enter')
        nav.get_by_role('link',name='训练指南').focus();p.keyboard.press('Escape');expect(toggle).to_be_focused();expect(nav).to_be_hidden()
        p.keyboard.press('Enter')
    nav.get_by_role('link',name='示例复盘').click();sample=p.frame_locator('.sample-frame');sample.get_by_role('link',name='定位王宇回复').click()
    expect(sample.locator('.line:target')).to_contain_text('没亲自核实');sample.locator('#r1 a').click();expect(sample.locator('.card:target')).to_contain_text('角色实际披露')
    assert p.evaluate('document.documentElement.scrollWidth<=innerWidth && document.querySelector("iframe").contentDocument.documentElement.scrollWidth<=document.querySelector("iframe").clientWidth')
    assert not ui.model.calls


def enter(p):
    if not p.url.endswith('#/story'):
        link=p.get_by_role('navigation',name='主导航').get_by_role('link',name='多结局剧情版')
        if not link.is_visible():
            p.get_by_role('button',name='展开导航').click()
        link.click()
    p.get_by_role('button',name='进入训练').click()
    p.locator('[data-option=ask_wang]').wait_for()


def test_home_resumes_dialogue_while_the_story_keeps_its_own_progress(ui):
    from playwright.sync_api import expect
    p=ui.page
    enter(p)
    p.locator('[data-option=ask_wang]').click()
    expect(p.locator('.trail')).to_have_count(1)
    story_url=p.url
    p.goto(ui.url)
    p.get_by_role('button',name='进入训练').click()
    expect(p.locator('#message')).to_be_editable()
    chat_url=p.url
    p.goto(ui.url)
    p.get_by_role('button',name='继续训练').click()
    expect(p).to_have_url(chat_url)
    p.reload()
    expect(p.locator('#message')).to_be_editable()
    p.get_by_role('navigation').get_by_role('link',name='多结局剧情版').click()
    p.get_by_role('button',name='继续训练').click()
    expect(p).to_have_url(story_url)
    p.reload()
    expect(p.locator('.trail')).to_have_count(1)
    p.goto(ui.url+'/#/story')
    p.get_by_role('button',name='另开新剧情').click()
    expect(p.locator('[data-option=ask_wang]')).to_be_visible()
    assert p.url!=story_url
    expect(p.locator('.trail')).to_have_count(0)
    p.goto(ui.url+'/#/archive')
    p.locator('.archive-row').filter(has_text='相册里还有一张原图').click()
    expect(p).to_have_url(story_url)
    expect(p.locator('.trail')).to_have_count(1)


def walk(p,route):
    for opt in route.split():
        p.locator(f'[data-option={opt}]').click()


@pytest.mark.parametrize('ending',ROUTES)
def test_play_each_ending_refresh_archive_and_locate_citation(ui,ending):
    from playwright.sync_api import expect
    p=ui.page;enter(p)
    expect(p.locator('textarea,input')).to_have_count(0)
    route=ROUTES[ending].split()
    walk(p,route[0]); p.reload()
    expect(p.locator('.trail')).to_have_count(1)
    p.goto(ui.url+'/#/story');p.get_by_role('button',name='继续训练').click()
    walk(p,' '.join(route[1:]));expect(p.locator('.score-row')).to_have_count(4)
    title=p.locator('#scene-title').inner_text()
    assert ui.model.calls[0]['outcome']['id']==ending
    expect(p.locator('.trail')).to_have_count(len(route))
    expect(p.locator('.action-option')).to_have_count(0)
    p.reload();expect(p.locator('#scene-title')).to_have_text(title)
    p.goto(ui.url+'/#/archive');p.locator('.archive-row').click()
    p.locator('.citation').first.click()
    expect(p.locator('.trail[open]')).to_contain_text('当时可见')
    expect(p.locator('.trail[open]')).to_contain_text('你选了这一项')
    assert len(ui.model.calls)==1


def test_role_owned_clues_and_early_footer_change_later_scene_on_mobile(ui):
    from playwright.sync_api import expect
    p=ui.page;p.set_viewport_size({'width':390,'height':844});enter(p)
    art=p.locator('.scene-cel')
    expect(art).to_have_attribute('data-cel','classroom')
    assert art.locator('img').evaluate('im=>im.decode().then(()=>[im.naturalWidth,im.naturalHeight])')==[768,280]
    walk(p,'ask_wang'); expect(p.locator('.clue-group').filter(has_text='王宇')).to_contain_text('转发人没有向企业核实')
    expect(art).to_have_attribute('data-cel','window')
    walk(p,'keep_original'); expect(p.locator('.scene-sheet')).to_contain_text('你拿到的是春季交流会的图')
    walk(p,'ask_terms hold_card'); expect(p.locator('[data-option=use_footer]')).to_be_visible()
    assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not ui.model.calls


def test_double_click_stale_tab_and_lost_response_commit_one_choice(ui):
    from playwright.sync_api import expect
    p=ui.page;enter(p);stale=p.context.new_page();stale.goto(p.url)
    stale.locator('[data-option=visit_booth]').wait_for()
    req=[];p.on('request',lambda r:req.append(r) if r.url.endswith('/choices') else None)
    def lose_response(route):
        assert route.fetch().ok
        route.abort('failed')
    p.route('**/choices',lose_response,times=1)
    p.locator('[data-option=ask_wang]').evaluate('(el)=>{el.click();el.click()}')
    expect(p.locator('#scene-title')).to_have_text('相册里还有一张原图')
    expect(p.locator('.trail')).to_have_count(1)
    assert len(req)==1
    stale.locator('[data-option=visit_booth]').click()
    expect(stale.get_by_role('alert')).to_contain_text('已经推进')
    expect(stale.locator('#scene-title')).to_have_text('相册里还有一张原图');stale.close()
    sent=req[0];again=p.request.post(sent.url,headers={'Authorization':sent.header_value('authorization')},data=sent.post_data_json)
    assert again.ok and again.json()['revision']==1
    p.reload();expect(p.locator('.trail')).to_have_count(1)
    assert not ui.model.calls


def test_ending_visible_during_score_refresh_then_retry_failed_score(ui):
    from playwright.sync_api import expect
    p=ui.page;ui.model.release.clear();p.clock.install()
    def invalid(report):report['dimensions'][0]['score']=999
    ui.model.alter=invalid
    enter(p);walk(p,ROUTES['papertrail'])
    try:
        expect(p.locator('#scene-title')).to_have_text('留在表里的一份副本')
        assert ui.model.entered.wait(6)
        p.reload();expect(p.get_by_role('heading',name='大肥鱼正在判断')).to_be_visible()
        reader=p.get_by_role('img',name='蓝发少女',exact=False)
        assert reader.evaluate('im=>im.decode().then(()=>[im.naturalWidth,im.naturalHeight])')==[550,977]
        assert reader.evaluate('im=>getComputedStyle(im).imageRendering')=='auto'
        expect(p.locator('.outcome')).to_contain_text('初筛表里的那一份还在')
    finally:ui.model.release.set()
    expect(p.locator('.model-spinner')).to_be_visible()
    expect(p.get_by_role('button',name='重试评分')).to_have_count(0)
    p.reload();expect(p.locator('.model-spinner')).to_be_visible()
    p.clock.fast_forward(115_000)
    expect(p.get_by_role('button',name='重试评分')).to_have_count(0)
    with ui.factory.begin() as db:
        db.get(Training,p.url.split('/story/')[-1]).lock_until=1
    p.clock.fast_forward(5_200)
    expect(p.get_by_role('button',name='重试评分')).to_be_visible()
    assert len(ui.model.calls)==1
    ui.model.alter=None;p.get_by_role('button',name='重试评分').click()
    expect(p.locator('.score-row')).to_have_count(4)
    avatar=p.get_by_alt_text('DeepSeek 大肥鱼',exact=True)
    assert avatar.evaluate('im=>im.decode().then(()=>[im.naturalWidth,im.naturalHeight])')==[160,160]
    p.reload();expect(p.locator('.score-row')).to_have_count(4)
    assert len(ui.model.calls)==2


@pytest.mark.parametrize('ui',['public','classroom'],indirect=True)
def test_public_and_invited_private_records_and_class_budget(ui,request):
    from playwright.sync_api import expect
    p=ui.page; invited=request.node.callspec.params['ui']=='classroom';requests=[]
    p.on('request',lambda r:requests.append(r.url))
    if invited:
        p.get_by_role('button',name='进入训练').click();expect(p.get_by_role('alert')).to_contain_text('有效邀请')
        p.goto(ui.url+'/#invite='+INVITE);expect(p.get_by_role('status')).to_contain_text('已读取邀请')
        assert p.url.endswith('#/desk');p.reload()
    with p.expect_request('**/api/sessions?mode=story') as created:enter(p)
    assert ('authorization' in created.value.all_headers())==invited
    walk(p,ROUTES['pause']);expect(p.locator('.score-row')).to_have_count(4)
    assert INVITE not in p.evaluate('JSON.stringify(localStorage)') and not any(INVITE in u for u in requests)
    other=p.context.browser.new_context()
    try:
        peer=other.new_page();peer.goto(p.url);expect(peer.get_by_role('alert')).to_contain_text('没有这场训练的访问凭据')
        peer.goto(ui.url+('/#invite='+INVITE if invited else ''));enter(peer)
        assert peer.url!=p.url
        if invited:
            walk(peer,ROUTES['papertrail']);expect(peer.locator('.grade-sheet')).to_contain_text('全班模型额度已用完')
            expect(peer.locator('.outcome')).to_contain_text('留在表里的一份副本')
            assert len(ui.model.calls)==1
    finally:other.close()


def test_scoring_after_reopening_a_terminal_tab_with_suspended_animation_frames(ui):
    from playwright.sync_api import expect
    p=ui.page;enter(p);p.clock.install()
    p.route('**/score',lambda route:route.abort('failed'),times=1)
    walk(p,ROUTES['pause']);expect(p.locator('.model-spinner')).to_be_visible()
    expect(p.get_by_role('alert')).to_have_count(0)
    assert not ui.model.calls
    p.add_init_script('window.requestAnimationFrame = () => 0')
    p.reload();expect(p.locator('.outcome')).to_contain_text('一行始终空着的名单')
    p.clock.fast_forward(120_001)
    p.get_by_role('button',name='重试评分').dispatch_event('click')
    expect(p.locator('.score-row')).to_have_count(4)
    assert len(ui.model.calls)==1


def test_original_browser_index_legacy_review_and_message_deep_link(ui):
    from playwright.sync_api import expect
    p=ui.page;old=training.create(ui.factory);sid=old['id'];quote='我是在校园群里看见的，没有亲自核实。'
    with ui.factory.begin() as db:
        receipt=Receipt(sid=sid,request_id=str(uuid4()),fingerprint='legacy',attempt='old',status='done');db.add(receipt);db.flush()
        m=Message(sid=sid,receipt=receipt.id,role='wang',speaker='assistant',body=quote);db.add(m);db.flush();mid=m.id
    training.finish(ui.factory,sid,'decision','verify','',[mid]); active=training.create(ui.factory)
    p.evaluate("rows=>localStorage.setItem('scamsense.archive.v1',JSON.stringify(rows))",[dict(old,closed=True,stage=6,count=1),dict(active,closed=False,stage=0,count=0)])
    p.reload();p.goto(ui.url+'/#/archive');p.locator('.archive-row').first.click()
    expect(p.locator('.report-summary')).to_contain_text('先核实再决定')
    p.locator('.report-summary').get_by_text('定位原话').click();expect(p.locator('.message.highlight')).to_contain_text(quote)
    p.reload();expect(p.locator('.message.highlight')).to_contain_text(quote)
    p.goto(ui.url+'/#/chat/'+active['id']+'/chen');expect(p.locator('.thread-head')).to_contain_text('陈浩')
    expect(p.locator('#message')).to_be_editable()
    p.goto(ui.url+'/#/desk');enter(p);assert not ui.model.calls
