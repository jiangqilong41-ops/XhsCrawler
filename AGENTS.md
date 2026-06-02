# MediaCrawler Repo Rules

## Scope

- 本文件只补充 `/Users/jql/Documents/MediaCrawler-main` 的仓库级规则；全局规则继续继承上层 `AGENTS.md`
- 目标是减少修改平台、存储、WebUI 和登录链路时的遗漏同步与误操作

## Repo Snapshot

- 这是一个 Python 3.11 的多平台爬虫仓库，存在两条主入口：
  - CLI 入口：`main.py`
  - WebUI/API 入口：`api/main.py`
- 平台实现按统一骨架组织：
  - 爬虫与登录：`media_platform/<platform>/{core.py,client.py,login.py}`
  - 存储：`store/<platform>/__init__.py` 与 `_store_impl.py`
- 运行配置是可变的模块级全局变量：
  - 基础配置：`config/base_config.py`
  - 数据库与代理环境变量：`config/db_config.py`
  - CLI 解析后会直接改写 `config.*`，不是独立的 settings 对象
- 环境变量当前直接通过 `os.getenv` 读取；仓库内未看到统一的 `load_dotenv()` 启动逻辑
  - `.env.example` 是示例清单，不等于运行时一定会自动加载 `.env`

## Entrypoints

- 修改抓取行为前，先确认你改的是哪条链路：
  - CLI：`main.py -> cmd_arg/arg.py -> CrawlerFactory -> media_platform/*/core.py`
  - WebUI：`api/main.py -> api/routers/* -> api/services/crawler_manager.py -> 子进程执行 main.py`
- 修改浏览器、登录态、cookie、代理或反爬相关逻辑时，默认同时检查：
  - 标准 Playwright 路径
  - CDP 路径
- 原因：`config/base_config.py` 默认 `ENABLE_CDP_MODE = True`

## Change Rules

- 新增或修改平台支持时，至少同步检查这些注册点：
  - `main.py` 里的 `CrawlerFactory.CRAWLERS`
  - `cmd_arg/arg.py` 里的 `PlatformEnum`
  - `api/schemas/crawler.py` 里的 `PlatformEnum`
  - `api/main.py` 的 `/api/config/platforms`
  - 对应的 `media_platform/<platform>/` 与 `store/<platform>/`
- 新增或修改保存类型时，至少同步检查这些注册点：
  - `cmd_arg/arg.py` 里的 `SaveDataOptionEnum`
  - `api/schemas/crawler.py` 里的 `SaveDataOptionEnum`
  - `api/main.py` 的 `/api/config/options`
  - 各平台 `store/<platform>/__init__.py` 的 `STORES`
  - `tests/test_store_factory.py`
- 涉及 `config.*` 的实现或测试时，优先显式 patch 配置值，不要依赖默认值串行泄漏

## WebUI Rules

- 仓库内当前可见的是 `api/webui/` 下的构建产物；动 WebUI 前先确认是否存在前端源码
- 如果仓库里只有 `api/webui/assets/*` 这类 bundle，默认不要直接改打包产物，除非用户明确要求做最小应急修补
- 修改 WebUI 启动或 API 行为时，同时检查：
  - `api/main.py`
  - `api/routers/`
  - `api/services/crawler_manager.py`
  - `api/schemas/`

## Security Boundaries

- `api/main.py` 暴露的 WebUI/API 默认没有鉴权；`tools/browser_launcher.py` 会以 `--remote-debugging-address=0.0.0.0` 启动 CDP 浏览器
- 因此默认假设本项目只能在受信任本机或受限内网中运行；不要把 WebUI 或 CDP 端口直接暴露到公网
- `api/services/crawler_manager.py` 会把启动命令写入日志；在共享环境中不要把真实 cookie 直接通过 WebUI 或命令行透传给日志系统
- 把这些目录和内容视为敏感状态，不提交、不截图外传：
  - `.env`
  - `browser_data/`
  - `data/`
  - 本地数据库文件与导出数据
- `config/db_config.py` 与 `.env.example` 里的密码是本地开发占位值，不是安全默认配置

## Tests And Verification

- 默认优先使用 `uv` 工作流：
  - `uv sync`
  - `uv run playwright install`
  - `uv run main.py --help`
- 默认质量门优先跑 `tests/` 下最相关用例：
  - `uv run pytest tests/test_store_factory.py`
  - `uv run pytest tests/test_excel_store.py`
- `test/` 目录混有真实依赖或脚本式检查，例如代理池、MongoDB、数据库同步；不要把它们当成默认快速回归
- 新增或修改 Python 文件后，优先运行：
  - `pre-commit run --all-files`
- 原因：仓库启用了 Python 文件头检查，文件头不符合约定会直接失败

## Data And State

- 仓库默认会在工作目录下生成运行状态：
  - `browser_data/`
  - `data/`
  - `database/*.db`
- 这些路径已在 `.gitignore` 中忽略；如果你调整输出目录或状态目录，记得同步检查 `.gitignore` 与相关文档
