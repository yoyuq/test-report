# test-report 4.0.1 · 测试报告

[![Local regression results](docs/gallery/local.svg)](docs/verification.md) [![CI](https://github.com/yoyuq/test-report/actions/workflows/ci.yml/badge.svg)](https://github.com/yoyuq/test-report/actions/workflows/ci.yml) · [中文样张](docs/gallery/showcase-zh.pdf) · [English retest](docs/gallery/delta-en.pdf) · [MIT](LICENSE)

从 CSV、JUnit 和原始附件生成可复核的报告。Compare test runs, check acceptance limits and trace results back to the supplied evidence.

| 中文全宽版 · Chinese | 英文主题 · Forest | 基线复测 · Delta |
|:---:|:---:|:---:|
| [![中文全宽摘要](docs/gallery/fullwidth-zh.png)](docs/gallery/showcase-zh.pdf) | [![English forest report](docs/gallery/forest-en.png)](docs/gallery/forest-en.pdf) | [![Changes and dumbbell chart](docs/gallery/baseline.png)](docs/gallery/delta-en.pdf) |

## 一键安装 · Install with the Skills CLI

~~~sh
npx skills add https://github.com/yoyuq/test-report --skill test-report
~~~

安装后在使用该技能的 Python 环境中安装依赖。Install the dependencies in the Python environment used by your agent.

## 30 秒上手 · Quick start

Python 3.10+。在仓库根目录安装依赖，然后任选一条导入路径。Install once, then try CSV or JUnit. Use fresh output paths.

```sh
cd test-report
python -m pip install -r requirements.txt
```

**CSV → PDF**

```sh
python scripts/parsers/csv_summary.py examples/delta/current.csv --unit FPS=fps --unit power=W --unit hits=count --unit total=count --out ../draft.json
python scripts/run_report.py ../draft.json --out-dir ../table
```

**JUnit → PDF**

```sh
python scripts/parsers/junit_xml.py examples/delta/smoke.xml --lang en --out ../junit.json
python scripts/run_report.py ../junit.json --out-dir ../suite
```

**带验收标准的复测 · Compare two runs with supplied limits**

```sh
python scripts/run_report.py examples/delta/current.json --baseline examples/delta/previous.json --lang en --theme graphite --out-dir ../trial
```

打开 `trial/report.pdf`。示例有意保留失败。Birch 功耗从 5.4 W 升到 6.1 W，超过 6 W 上限。Atlas 召回率从 84% 升到 94%，变化为 10 个百分点。所有样张均为合成数据。

Open `trial/report.pdf`. This synthetic example keeps failures visible. Birch misses its power target. Atlas improves recall by ten percentage points. Check `delta.json` and `validation.json` for the underlying numbers and rules. A successful render can contain a failed assessment.

## 安装 · Install

从仓库根目录选择对应的一条命令。使用全新目标目录，避免覆盖已有技能。首次使用前安装 `test-report/requirements.txt`。核心压缩包也可直接解压到宿主的 skills 目录。请勿将同名技能同时安装到多个搜索路径。

From the repository root, choose one command for your client. The commands use Python 3.10+ and refuse to overwrite an existing installation. Install dependencies in the Python environment used by the client. Reopen the project or start a fresh session.

| 客户端 · Client | 安装命令 · Installation | 本机结果 · Local check |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills) | `python -c "import shutil; shutil.copytree('test-report','.claude/skills/test-report')"` | 识别并展开 `/test-report` · Listed and expanded locally |
| [Codex](https://developers.openai.com/codex/skills/) | `python -c "import shutil; shutil.copytree('test-report','.agents/skills/test-report')"` | 项目技能已启用 · Listed and enabled |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `python -c "import pathlib,shutil; shutil.copytree('test-report',pathlib.Path.home()/'.gemini/skills/test-report')"` | 用户技能已启用 · Listed and enabled |
| [Cursor](https://cursor.com/docs/context/skills) | `python -c "import shutil; shutil.copytree('test-report','.cursor/skills/test-report')"` | 仅核对文档 · Documented path only |

**触发示例 · Example prompt** “Compare the two benchmark CSVs, verify the supplied limits and generate an English PDF test report.” 或“把这两版测试记录整理为中文复测报告，列出新增失败并绑定证据。”

自动选择由宿主、信任设置和模型决定。离线发现测试没有调用在线模型。Discovery and automatic selection are distinct. See [verification scope](docs/verification.md).

## 工作流 · Workflow

1. **导入 · Import** — `scripts/parsers/csv_summary.py` handles numeric tables. `junit_xml.py` maps pytest and Java cases. `init_draft.py` inventories logs, screenshots and supporting files with SHA-256. 解析器仅依赖 Python 标准库。
2. **核对 · Review** — Provide stable IDs, units and sourced thresholds. 核对草稿与原件，补充正文与结论。无标准时验收待定，附件中的命令只作为原始记录处理。
3. **生成 · Render** — `--lang zh|en` applies to generated UI. `--theme slate|graphite|forest` or `--theme path/to/theme.json` selects the palette. 用户正文保持原文，默认界面中文。
4. **复测 · Compare** — Pass `--baseline prev/source-input.json`. Only aligned measurements are subtracted. New limit violations appear first. 变化列和哑铃图来自结构化结果。手写表格不按行号强行匹配。不同口径、缺测和删除项单列。
5. **交付 · Deliver** — Inspect PDF previews and `checks.json`. Rerun `source-input.json` to reproduce the report with its local attachments. 核对两轮证据和隐私后再分发。生成器离线运行。

[字段、单位与命令 · Fields and commands](test-report/references/metrics.md) · [Schema](test-report/assets/input.schema.json) · [Examples](test-report/examples) · [Gallery](docs/gallery)

## 选择方案 · Choosing a workflow

下表比较常见的默认用法。Other tools can implement domain-specific checks through custom logic.

| 维度 · Capability | test-report | Markdown | LaTeX | WeasyPrint |
|---|---|---|---|---|
| 输入 · Input | 结构化数据与证据 / JSON + evidence | 轻量文本 / Text | 排版源文件 / TeX | HTML + CSS |
| 自动验收 · Acceptance | 内置阈值与来源 / Rules + sources | 自建 / Custom | 自建 / Custom | 自建 / Custom |
| 基线复测 · Delta | ID 匹配、变化表、图 / Tables + charts | 自建 / Custom | 自建 / Custom | 自建 / Custom |
| 输出 · Output | PDF, Markdown, JSON, previews | 取决于渲染器 / Renderer-specific | PDF | PDF |
| 适用场景 · Fit | 重复评测 / Repeatable tests | 快速记录 / Notes | 精细排版 / Fine typography | CSS 品牌模板 / Branded templates |

## 维护 · Maintenance

[CI](.github/workflows/ci.yml) runs on pushes, pull requests and manual dispatches. 本地标识只反映本次实测。首次 GitHub Actions 运行摘要会给出对应仓库的实时徽章链接。Generated PDFs and preview PNGs live under `docs/gallery`, outside the installable skill. 使用 `test-report` 目录发布核心包。

Code and original materials use [MIT](LICENSE). Noto Sans SC is distributed under its own [SIL Open Font License](test-report/assets/fonts/OFL.txt). 字体来源和静态实例信息见 [provenance](test-report/assets/fonts/provenance.json)。

