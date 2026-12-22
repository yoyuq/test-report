# 输入规则
路径相对输入 JSON 所在目录；复制交付时重写为 attachments 下路径，source-input.json 可重跑。所有 ID 在各自类型内唯一。metadata 包含 title、project、version、date、example。sources 含 id、path、version、required；缺附件记待定，版本冲突阻断。压测预设的 datasets 含 id、source、path、unit（s 或 ms）；压测 CSV 列 id,total,failed,p95,target_load,actual_load，计数须非负整数，total>0，failed<=total，ID 不可重复。P95 视为汇总指标，仅换算单位；error_rate=failed/total。criteria 含 id、source、dataset、metric（error_rate 或 p95_ms）、op（<、<=、>、>=）、value；必须有真实来源，阈值有限且非负。自定义数据集改用 metrics 和可选 id_column，字段、单位、验收与复测见 [解析与复测](metrics.md)。无标准、标准来源缺失或附件缺失时待定。无标准时验收待定，case_results 独立记通过、失败和阻塞数。有验收标准时已知失败优先，其次资料缺失待定，否则通过；标准须覆盖所宣称验收范围，由人工审核。
modules 按阅读顺序，含 title、blocks。块 type 为 text/results/criteria/assessment/cases/case_details/table/section；text 使用 text，section 使用 title，table 使用 headers/rows，cases 用 case_ids（省略则全部），results 用 dataset（省略则全部）。每个块的 evidence 为来源 ID 数组，事实块必须登记证据（纯说明亦应由人工确认）。cases 记录 source、id、input、expected、actual、status（pass/fail/blocked）、screenshots（source,role=reference/actual）、logs（source,start,end，1 起始闭区间）。不根据输入是否“异常”推测状态，不根据自由文本自动认定预期与实际一致。未知字段拒绝以避免拼写错误。

## 全宽版可选字段
- metadata.kpis 为 1 至 4 个 {value,label} 字符串对，按顺序横排。metadata.guide 为 true 时在第一章后插入可点击导读。短标题更合适。模块和内容块可设 new_page，块可设 keep 表示与下一块同行分页。
- 无底色列表用连续的 text 块，每项 title 填加粗小标题，text 填正文，保留各自 evidence。title 与 tone 不同时使用。仅用于全宽模式。
- text.tone 可取 blue、warning、note、quote、final。仅最后的验收限制使用 final。table.widths 为正数相对列宽，compact 为紧凑行距。highlight 是从 0 计数的数据行序号列表。delta 指向带正负号的整数列，限于正数代表改善的净变化。matrix 是二值字符串所在列的序号列表，保留前导零。
- cases 或 case_details 用 case_ids 指定输出次序。case.scene 为简短场景。截图 clip 是原图像素 [左,上,右,下]，右下不含，只影响 PDF 显示。成对案例应放同一个块。
- type 为 chart 时填写 evidence、可选 height（85 至 400 pt）及 panels（一到两个并排子图）。每个子图包含 kind、title、labels（行名）、values（同行序的数值二维数组），可选 focus 为重点行序号列表。图表与表格须从同一份数据生成。小节图在 chart 块填写 section_title，值为所属 section 的原始 title，不含自动编号。程序校验其与最近的小节标题一致。跨小节综述图可省略此字段。
- bar 每行一个非负数。range 为两端点，group 为两个并排比较值，两者均给 series 两个图例。lines 以 series 为横轴标签，每行对应一条线，y 为递增刻度。scatter 每行 [横值,纵值]，x、y 给出递增刻度，marks 与 labels 等长，0 圆、1 方、2 三角，series 为对应图例，offsets 为各标签相对点的 [横移,下移]，只标 focus 行。自定义偏移后应检查标注相互遮挡。
- 示例块
```json
{"type":"chart","evidence":["record"],"height":120,"panels":[{"kind":"range","title":"请求耗时 (ms)","series":["P50","P95"],"labels":["方案 A","方案 B"],"values":[[22,56],[31,68]]}]}
```

全宽表格按列统一常用单位的后缀格式，如“耗时 (s)”和“样本 (张)”。带单位的纯数值列按已有最大小数位数补零，保留缺失值。不会舍入或修改源数据。其他单位、混合文本列或特殊精度要求请在输入时统一为显示字符串，保留原始证据。
