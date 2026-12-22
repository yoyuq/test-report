# 中文测试报告样例

case-evidence  v1.0    /    2026-11-16    /    示例数据（合成）

## 一、基本信息

本报告使用合成数据验证程序。测试对象为示例服务 v1.0。

来源　record

## 二、测试方案

性能目标负载为 50，实际负载为 48，单位由记录定义。

来源　data

## 三、用例详情

#### TC-01 · 通过

输入　正常凭据

预期　接受

实际　接受

![reference · reference](attachments/004.png)

![actual · actual](attachments/005.png)

001.txt:2 TC-01 正常输入：预期接受，实际接受，通过。

#### TC-02 · 通过

输入　错误密码

预期　拒绝

实际　拒绝

![reference · reference](attachments/004.png)

![actual · actual](attachments/005.png)

001.txt:3 TC-02 错误密码：预期拒绝，实际拒绝，通过。

#### TC-03 · 失败

输入　错误密码

预期　拒绝

实际　接受

![reference · reference](attachments/004.png)

![actual · actual](attachments/005.png)

001.txt:4 TC-03 错误密码：预期拒绝，实际接受，失败。

来源　record

## 四、判定条件

| 条件 | 数据集 | 指标 | 要求 |
| --- | --- | --- | --- |
| C1 | perf | 错误率 | <= 0% |
| C2 | perf | P95 (ms) | <= 200 |

来源　standard

## 五、结论

> 验收结论　不通过

失败用例　TC-03

性能条件 C1　3/3 条符合

性能条件 C2　3/3 条符合

来源　record、data、standard