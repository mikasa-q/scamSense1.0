# ScamSense · 求职判断力训练室

从训练工作台选择王宇、陈浩或林悦，自由提问并回看原话。导航中的「多结局剧情版」提供《那张被裁掉页脚的海报》，共有 15 个可操作场景、6 个结局，每局 7–13 次选择。两种训练都可以从同一浏览器的训练记录继续。

- [自由对话首页](https://api-production-1b849a94.up.railway.app/)
- [多结局剧情入口](https://api-production-1b849a94.up.railway.app/#/story)

## 本地运行

安装 Python 3.11+（推荐 3.13）、Node.js 22.12+ 和 npm，在仓库根目录运行：

```powershell
py -3.13 run.py --setup
```

首次会创建 `.venv`、安装锁定的前端依赖、类型检查及构建 `frontend/dist`、迁移 SQLite，然后启动同源服务。打开 **http://127.0.0.1:8765/**；以后用 `py -3.13 run.py`，Ctrl+C 停止。macOS / Linux 用 `python3` 替代 `py -3.13`。开发时也可用 `npm --prefix frontend run dev`，代理指向 8765。

**剧情评分**　 沿用后端 OpenAI 兼容 Chat Completions 接口，模型需支持 JSON 对象输出。只有到达结局才请求一次评分，不按场景调用。模型不可用时照常走到结局，明确展示失败而不是伪造分数。以下是本机已验证的无密钥方案（需要本机已有该模型并启动 Ollama 服务）：

```powershell
$env:OPENAI_BASE_URL='http://127.0.0.1:11434/v1'
$env:OPENAI_MODEL='qwen3-vl:4b-instruct'
py -3.13 run.py
```

远程部署仍使用既有 `OPENAI_BASE_URL`、`OPENAI_MODEL`、`OPENAI_API_KEY`；Railway 班级版仍隔离使用 `SCAMSENSE_DEEPSEEK_API_KEY`。只通过后端进程环境注入密钥，远端用 HTTPS；前端不要配置密钥、不要把邀请码当作密钥。`/api/health` 只表示配置存在，不证明模型可用。

## 体验和回看

- 从同一条招聘消息出发，一条路线独立核实收费，另一条在付款后止损。[比赛演示路线](docs/demo.md)
- [本地验收结果](docs/verification.md)：分支、浏览器操作、模型故障重试和旧库迁移。
- 记录索引与场次凭据仍用同一浏览器的原 `scamsense.archive.v1`。**升级既有实例应先备份，保留原 SQLite、协议、域名、端口与浏览器**；清除浏览器数据不能只靠训练链接恢复权限。默认库在 `data/scamsense.sqlite3`；可用 `SCAMSENSE_DATABASE_URL` 指定原库（SQLite 的父目录必须存在）。新旧场次不互相转换，旧凭据不会因本次迁移而轮换。
- 已完成的对话可从复盘定位原消息，进行中的私聊可继续。`frontend/public/fieldnote.html` 是旧教学摘录，不是新剧情的真实评分。

自由对话每轮通常调用模型三次。陈浩回答招聘授权、资料用途或保存与转交时，后端只记录实际披露的事实。需要修正时最多再选一次获准答句，修正失败时使用中性答复。私聊与剧情评分在等待模型时显示转圈，结果就绪即展示。满两分钟仍未获得结果时可以手动重试。学生表现只依据学生自己的发言。

首页的自由私聊从一张缺页脚的海报展开。追问名单会看到 198 元面试费；联系企业核实能得到回函，提醒同学可以让王宇暂缓付款。还可以继续追问已付款室友的经历，劝他停止追加 298 元，并协助提交交易争议。公开动态和本轮发言一起存档，切换联系人可以继续跟进。私聊原文只传给当事角色。学生可以随时自行收尾，复盘会保存走到的进展。

## 剧情推进与评分

- 新版 `backend/campus-forward.v2.json` 涵盖冒名面试收费、再次收费及止损，旧场次继续使用 `v1`。案件文件描述起点、节点、按状态显示的台词/选项、写入的状态、条件跳转及结局。`backend/story.py` 是配置解释器。每场固定案件和量表版本；修改已发布剧情应发布新版本并保留旧版本供续玩。前端拿不到未到达的场景或选项的跳转目标。
- `POST /api/sessions` 沿用班级邀请与私有凭据。`GET /api/sessions/{sid}` 按原场次类型读取。新场只走 `POST .../choices`，携带 `request_id`、`revision`、`node_id`、`option_id`；客户端不能提交剧情状态、引用或分数。SQLite 写事务同时保存展示快照、选择、前后状态和下一幕。相同回执可安全重放；过期页面不能替新节点选择。
- 终局事务先封存剧情，页面显示结果后才 `POST .../score`。模型在完整路径的当时可见信息下，按风险识别 25、主动核实 30、决策合理性 25、证据分析 20 评阅。每项的高/中/低锚点在剧情页可展开。角色线索记在角色名下。后端只接受本场玩家真实选择的步骤编号，核对四维、严格整数和上限，再求总分并保存报告。评分失败或进程中断可重试，报告成功后不再重新调用。剧情点击不消耗班级模型次数；实际评分尝试沿用原班级并发和额度。
- 增量迁移 `0006_branching_story` 只添加两张表：`story_runs` 保存当前展示、版本、资料和评分状态；`story_steps` 保存每步现场及行为。凭据、座位和成功报告沿用原表。重启不要求从起点重算轨迹。

## 验证

```powershell
npm --prefix frontend run build
.\.venv\Scripts\python.exe -m pytest -q
# 可选：实跑构建产物的浏览器验收
.\.venv\Scripts\python.exe -m pip install 'playwright>=1.51,<2'
$env:SCAMSENSE_TEST_BROWSER='1'
$env:SCAMSENSE_BROWSER_CHANNEL='msedge'
.\.venv\Scripts\python.exe -m pytest -q
```

没有 Edge 时可运行 `python -m playwright install chromium` 并不设置 `SCAMSENSE_BROWSER_CHANNEL`。常规套件用临时库和测试评分器，不产生真实模型费用；本机真模型的独立验收与分数见上面的验收记录。已有旧版 K05 真模型专项仍需显式开启。

## 原有托管与 Docker

[部署与班级邀请](docs/deploy.md)保留 Railway 持久卷保护、公开/邀请两种开场模式以及 Render/CVM 的原有配置。班级邀请在 `#invite=...` 片段中传递，仅用于建场，不能读取别人的场次。分离前端时，构建前设置非敏感的 `VITE_API_BASE_URL`，后端用 `SCAMSENSE_WEB_ORIGIN` 精确允许该前端来源。本版的线上验证与本机真实模型验证分别记录在[验收记录](docs/verification.md)。

```sh
docker build -t scamsense:local .
docker run -d --name scamsense -p 127.0.0.1:8765:8765 -v scamsense-data:/app/data scamsense:local
```

容器启动会迁移数据库；更新前备份、保留原卷和端口，不要删卷。`python tests/docker_preview.py scamsense:local` 使用独立临时卷检查容器替换后的结局与轨迹，默认不调用模型。
