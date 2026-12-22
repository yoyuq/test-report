# 本机验证 · Local verification

Windows · Python 3.12 · test-report 4.0.1

| 检查 · Suite | 已通过 · Passed | 记录 · Record |
|---|---:|---|
| 原有全宽排版、证据与异常输入 · Core | 36/36 | [JSON](../test-report/evals/verification.json) |
| 旧版侧栏 · Legacy sidebar | 15/15 | [JSON](../test-report/evals/sidebar-verification.json) |
| 自定义指标、双语、主题、解析与复测 · v4 | 19/19 | [JSON](../test-report/evals/v4-verification.json) |

Run the following from the skill directory. Each output directory must be new.

```sh
python scripts/verify_examples.py --work-dir ../check-core
python scripts/verify_sidebar.py --work-dir ../check-legacy
python scripts/verify_v4.py
```

CI 已配好，尚无远程执行记录。The badge records this local run only. The workflow covers Python 3.10 and 3.12 on Ubuntu and Windows. The Windows 3.12 results above are the only matrix entry exercised locally.

## 4.0 宿主验证 · Host checks

- **Codex CLI 0.179.0** — In an isolated Git project the app server returned test-report with repo scope and enabled status under `.agents/skills`. 已验证项目发现。
- **Claude Code 2.1.322** — The local skill and slash command lists both included test-report. An explicit `/test-report` invocation expanded the skill body into a request to a loopback-only test endpoint, which intentionally stopped before inference. 已验证技能发现和显式调用展开。
- **Gemini CLI 0.74.1** — The release bundle's SHA-256 matched the published digest. `gemini skills list` showed test-report enabled in the isolated user skill directory. 未信任工作区限制项目技能，用户级目录验证通过。
- **Cursor** — [Skills documentation](https://cursor.com/docs/context/skills) checked. Desktop unavailable for execution. 仅核实安装路径。

No paid inference was requested. These checks do not measure natural-language routing. 未实测模型能否根据自然语言自动选择技能。正式试用时请在受信任项目中给出原始数据、标准与报告需求，核对是否实际加载了对应 SKILL.md。

## 复算示例 · Manual cross-check

Two synthetic boards were compared against FPS ≥ 25 and temperature < −5 °C. Board B moved from 21 to 28 fps and from −6 to −4 °C. One measurement now meets its limit and one newly violates it. Board A still meets both limits. 复核了两轮共八项判定，四项差值与方向。没有用例时首页不再显示用例计数，标准与实测文件共同作为验收来源。

