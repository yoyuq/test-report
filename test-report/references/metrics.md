# From evidence to a retest / 从证据到复测

Run from the skill directory with Python 3.10+. The parsers use only the standard library. Choose one command per draft. Output paths must be new.

```sh
python scripts/parsers/csv_summary.py raw/bench.csv --out bench.json --id-column model --unit FPS=fps --unit power=W --project Lab
python scripts/parsers/junit_xml.py raw/junit.xml --out suite.json --lang en
python scripts/parsers/init_draft.py raw --out inventory.json --project Lab --version 2
python scripts/run_report.py examples/delta/current.json --out-dir trial --baseline examples/delta/previous.json --lang en --theme forest
python scripts/run_report.py trial/source-input.json --out-dir replay
```

- CSV selects `id` or the first column. Numeric headers like `延迟（ms）`, `Power (W)` supply units. Use `--unit COLUMN=UNIT` or confirm units manually. For the original six-column preset add `--preset ms` or `--preset s`. Mixed numeric/text or missing measurements require review.
- JUnit maps failure/error to fail, skipped to blocked. IDs use class or suite plus name. Resolve duplicates at source. Confirm generated expectations, inspect full messages in the XML.
- Directory import records relative paths and SHA-256. It never guesses links between screenshots and cases. Review all attachments for relevance and sensitive content before sharing. Merge drafts by unique IDs, update all references and relative paths, then add verified criteria, analysis and conclusions. Replace placeholder metadata and review date. Hash mismatch stops generation.
- `--validate-only` checks input without rendering. `validation.json` records per-rule results and evidence. A successful process can still report failed acceptance. `report.md` is an export. Review `checks.json`, previews, and source evidence.

## 指标与验收 / Metrics and acceptance

```json
{
  "datasets": [{"id":"edge","source":"bench","path":"data.csv","id_column":"model","metrics":[
    {"metric":"FPS","unit":"fps","direction":"higher"},
    {"metric":"Power","column":"watts","unit":"W","direction":"lower"},
    {"metric":"Recall","numerator":"hits","denominator":"positives","scale":100,"unit":"%"}
  ]}],
  "criteria": [{"id":"R1","source":"limits","dataset":"edge","metric":"FPS","unit":"fps","op":">","value":24}]
}
```

Register both `bench` and `limits` as sources. See [complete example](../examples/delta/current.json). CSV headers are exact. Use either `column` (default metric name) or numerator / positive denominator × scale (default 1). A unit must match literally. Use `ratio` for 0–1 fractions, `%` for 0–100 percentages. No arbitrary formula execution. Numeric values must be finite. Only the original load preset converts s to ms and computes failed / total. Supported comparisons are `< <= > >=`. Define one rule for each applicable bound. Directions default to higher for lower bounds, lower for upper bounds, neutral for mixed or absent bounds. Explicit `higher|lower|neutral` overrides styling only.

每个标准逐行验收。未设标准的指标只作观察，不计入通过数。数据集完全缺标准时待定，已有标准且有明确失败时失败优先。unknown 单位不得验收或跨轮相减。自定义指标可为负值。原六列预设保留 error_rate（ratio）、p95_ms（ms）。生成前核对真实业务口径，不能用单次均值替代分位数或根据结论倒填标准。

## Delta mode / 复测

Use `--baseline prev/source-input.json` with the same project and stable case, dataset and record IDs. Keep only the immediate baseline. `delta.json` lists each transition, missing evidence, comparable measurements, unmatched rows and incompatible definitions. Baseline attachments and index live under `baseline/`. Replaying source-input retains the paired run, language and theme.

仅 fail → pass 计已修复。非失败或新出现的用例转为 fail 计新增失败。记录删除、缺测、口径或单位变化不补零。指标差值为本次减基线，百分数变化用 pp（百分点）。首页优先展示新增未达标、其次转为达标的记录，每个指标最多一条，共三项。只有两轮门槛相同时才统计达标状态变化。明细见 results 自动表及分指标哑铃图。手写 table 没有可靠主键，不参与自动计算。用例 ID 和指标定义要跨轮稳定，人工复核测试环境可比性。

## Language and theme / 界面和主题

`--lang zh|en` localizes generated labels only. Author prose, headings, evidence and identifiers remain intact. `--theme slate|forest|graphite` or `--theme path/to/theme.json`. Override any subset of primary, text, muted, highlight, surface, border, accent, good, bad, warning with six-digit hex colors, e.g. `{"primary":"#263449","accent":"#256678"}`. Check contrast in previews. Defaults are zh and slate. The legacy sidebar only supports original inputs and default styling.


### 辅助色 / Supporting inks
Slate retains the original blue-gray accents. Other themes default to neutral gray. Override header_rule, empty_cell, baseline, connector, muted_bar, muted_point or median with #RRGGBB. 自定义主题文件只保存显式指定的颜色。单位参数使用 --unit 列名=单位，中文全角括号、半角圆括号与方括号表头均可解析。
