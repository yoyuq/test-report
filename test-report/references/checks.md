# 检查流程
validation.json 保存错误、缺项、计算指标和实际判定；数据错误时不生成 PDF。layout.json 保存最终页面、标题及正文流位置；checks.json 保存 PDF 链接、目录、书签、正文边界、表头等机器检查及人工待审项。previews/ 为最终 PDF 页图。人工逐页检查目录舒适度、文字、截图、分页、留白；核对证据与原始验收语义，禁止将机器通过写成已完成视觉或事实审核。附件清单含哈希；source-input.json 中全部文件路径须能离线定位。回归同时检查失败被保留、缺标准待定、计数冲突、重复 ID、未知来源、保护旧输出和可重跑。evals 只记录真正运行结果，不能伪造通过。


全宽版核验 checks.json 的 links、bookmarks、body_right_boundary、table_headers、headings_within_body、pagination 和 leading_punctuation。逐页查看预览，标点、图内标签、文本冲突、跨页表注、案例与原图内容须目视复核。确认发生错判而无业务验收标准时，case_results 仍保留失败，assessment 为待定。检查表格、图表、文字的分母、排序及单位一致。只有实际完成审阅才写入 visual_review 和 semantic_review。旧版侧栏另用 verify_sidebar.py 回归。
检查专项图是否位于所属小节内，规则列表能否与结论和风险清楚区分。多系列图须检查相邻和重合位置的颜色与标记，双图图例顺序应一致。核对 PDF 与 Markdown 中表头的单位括号、列内小数位及原始数值。

行首避用字符由 fullwidth.py 的 NO_LINE_START 统一定义，预览检查与折行共用。verify_examples.py 将非空的 leading_punctuation 视为回归失败。核对无数值列与缺测列、超长导航项、同源列表、逆向哑铃图和浮点散点刻度，确认行名、数据和页码互不遮挡。
