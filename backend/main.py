import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import json
import os
from typing import Annotated, Literal
from uuid import UUID
import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from . import story, story_grading, training
from .db import StoryRun
from .classroom import Classroom
from .db import ROOT, database_url, engine_for
from .diagnostics import ModelJSONError, log_turn_failure
from .model import CompatibleModel, ModelUnavailable
from .policy import Role, sensitive
from .registration import OptionId

class ChoiceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    request_id: UUID
    revision: int = Field(ge=0, strict=True)
    node_id: str = Field(min_length=1, max_length=48)
    option_id: str = Field(min_length=1, max_length=48)

class ConfirmationInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    option_id: OptionId

class TurnInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    request_id: UUID
    role: Role
    text: str = Field(min_length=1, max_length=600)

class EndInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    kind: Literal['early', 'decision']
    choice: Literal['verify','leave','continue','necessary_only'] | None = None
    reason: str = Field(default='', max_length=600)
    cited: list[int] = Field(default_factory=list, max_length=6)

    @model_validator(mode='after')
    def check_ending(self):
        if self.kind == 'early' and (self.choice or self.reason or self.cited):
            raise ValueError('early is not a decision')
        if self.kind == 'decision' and self.choice is None:
            raise ValueError('decision requires choice')
        return self

def check_text(text):
    if sensitive(text):
        raise HTTPException(422, '内容疑似包含真实联系方式、证件、卡号或住址。请改用「虚构资料 A」等占位文字。')

def sse(kind, data):
    return 'event: ' + kind + '\ndata: ' + json.dumps(data, ensure_ascii=False, separators=(',',':')) + '\n\n'

def create_app(url=None, model=None):
    classroom = Classroom.from_env()
    model = model if model is not None else CompatibleModel(classroom=classroom is not None)
    if os.getenv('RAILWAY_PROJECT_ID') and classroom is not None and not model.configured:
        raise ValueError('班级服务需要先配置后端对话模型。')
    engine = engine_for(url or database_url())
    factory = sessionmaker(engine, expire_on_commit=False)
    tasks = set()

    @asynccontextmanager
    async def lifespan(_):
        yield
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        engine.dispose()

    app = FastAPI(title='ScamSense 训练室', version='0.1.0', lifespan=lifespan)
    app.state.factory, app.state.engine = factory, engine
    if origin := os.getenv('SCAMSENSE_WEB_ORIGIN'):
        app.add_middleware(CORSMiddleware, allow_origins=[origin.rstrip('/')], allow_methods=['GET','POST'], allow_headers=['Content-Type','Authorization'])

    @app.exception_handler(RequestValidationError)
    async def reject_invalid(_, __):
        return JSONResponse(status_code=422, content={'detail':'输入格式不符，请检查内容、字数或选择后重试。'})

    @app.middleware('http')
    async def privacy_headers(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    def bearer(authorization: Annotated[str | None, Header()] = None):
        token = (authorization or '').removeprefix('Bearer ')
        if not authorization or token == authorization:
            raise HTTPException(401, '需要本场训练的访问凭据。')
        return token

    def owned(sid: str, token: Annotated[str, Depends(bearer)]):
        training.check_access(factory, sid, token)

    def legacy(sid: str, _: Annotated[None, Depends(owned)]):
        with factory() as db:
            if db.get(StoryRun, sid) is not None:
                raise HTTPException(409, '本场为选项剧情，请使用当前场景中的行动。')

    @app.post('/api/sessions/{sid}/contacts/{role}/registration/confirm', dependencies=[Depends(legacy)])
    def confirm(sid: str, role: Role, data: ConfirmationInput, token: Annotated[str, Depends(bearer)]):
        training.confirm_registration(factory, sid, token, role, data.option_id)
        return training.snapshot(factory, sid)

    @app.get('/api/health')
    def health():
        return {'service':'ScamSense', 'model_configured':model.configured,
                'invite_required':classroom is not None and classroom.invite_required}

    @app.post('/api/sessions', status_code=201)
    def new_training(authorization: Annotated[str | None, Header()] = None, mode: Literal['dialogue', 'story'] = 'story'):
        if classroom is not None:
            classroom.admit(authorization)
        # The published story client creates sessions without a mode.
        return training.create(factory, classroom, case_version=story.CURRENT if mode == 'story' else None)

    @app.get('/api/sessions/{sid}', dependencies=[Depends(owned)])
    def get_training(sid: str):
        with factory() as db:
            # SQLite's legacy transaction mode does not start a snapshot on SELECT.
            db.connection().exec_driver_sql('BEGIN')
            if run := db.get(StoryRun, sid):
                return story.snapshot(db, run)
        return training.snapshot(factory, sid)

    @app.post('/api/sessions/{sid}/choices', dependencies=[Depends(owned)])
    def choose(sid: str, data: ChoiceInput):
        return story.choose(factory, sid, str(data.request_id), data.revision, data.node_id, data.option_id)

    @app.post('/api/sessions/{sid}/score', dependencies=[Depends(owned)])
    async def score(sid: str):
        return await story_grading.grade(factory, model, classroom, sid)

    @app.post('/api/sessions/{sid}/turns', dependencies=[Depends(legacy)])
    async def turn(sid: str, data: TurnInput):
        check_text(data.text)
        try:
            reservation = training.reserve(factory, sid, str(data.request_id), data.role, data.text, model.configured, classroom)
        except SQLAlchemyError as exc:
            log_turn_failure('database_reserve', exc)
            raise HTTPException(503, '暂时无法开始本轮，请稍后刷新核实。') from None
        queue = asyncio.Queue()
        if reservation:
            async def work():
                try:
                    ok = await training.run_turn(factory, model, sid, reservation, data.role, data.text, lambda status:queue.put_nowait(('progress',{'text':status})))
                    queue.put_nowait(('done', {'cached':False}) if ok else ('error', {'wait_for_result':True, 'detail':'本轮对话未能通过复核，没有写入对话。可原样重试。'}))
                except (httpx.HTTPError, ModelUnavailable, TimeoutError):
                    queue.put_nowait(('error', {'wait_for_result':True, 'detail':'本轮模型服务调用未完成，没有写入对话。可原样重试。'}))
                except ModelJSONError:
                    queue.put_nowait(('error', {'wait_for_result':True, 'detail':'模型返回的内容未能读取，没有写入对话。可原样重试。'}))
                except SQLAlchemyError:
                    queue.put_nowait(('error', {'detail':'训练记录暂时无法读写。请保留原文，刷新核实后重试。'}))
                except Exception:
                    queue.put_nowait(('error', {'detail':'本轮状态暂不可读，请刷新核实后重试。'}))
            task = asyncio.create_task(work())
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        async def events() -> AsyncIterator[str]:
            if not reservation:
                queue.put_nowait(('done', {'cached':True}))
            while True:
                try:
                    kind, obj = await asyncio.wait_for(queue.get(), timeout=12)
                except TimeoutError:
                    yield ': keepalive\n\n'
                    continue
                if kind == 'done':
                    try:
                        obj['session'] = training.snapshot(factory, sid)
                    except Exception as exc:
                        log_turn_failure('database_read', exc)
                        kind, obj = 'error', {'detail':'本轮状态暂不可读，请刷新核实后重试。'}
                yield sse(kind, obj)
                if kind != 'progress':
                    break
        return StreamingResponse(events(), media_type='text/event-stream', headers={'X-Accel-Buffering':'no','Cache-Control':'no-store'})

    @app.post('/api/sessions/{sid}/finish', dependencies=[Depends(legacy)])
    def end(sid: str, data: EndInput):
        check_text(data.reason)
        return training.finish(factory, sid, data.kind, data.choice, data.reason, list(dict.fromkeys(data.cited)))

    dist = ROOT / 'frontend' / 'dist'
    if dist.is_dir():
        app.mount('/', StaticFiles(directory=dist, html=True), name='frontend')
    return app


def serve():
    from alembic import command
    from alembic.config import Config
    import uvicorn

    port = int(os.getenv('PORT', '8765'))
    if not 1 <= port <= 65535:
        raise ValueError('PORT 必须为 1 至 65535。')
    from alembic.script import ScriptDirectory
    from .db import railway_upgrade_guard
    app = create_app()
    config = Config(str(ROOT / 'alembic.ini'))
    with railway_upgrade_guard(ScriptDirectory.from_config(config).get_current_head()):
        command.upgrade(config, 'head')
    uvicorn.run(app, host='0.0.0.0', port=port, workers=1, access_log=False)


if __name__ == '__main__':
    serve()
