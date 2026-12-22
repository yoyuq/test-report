"""UI strings only. Never translate evidence, user prose or identifiers."""
import json
import re
from pathlib import Path

PALETTES = {
    'slate':dict(primary='#1E3A5F',text='#1F2937',muted='#6B7280',highlight='#EEF4FB',surface='#F4F7FA',border='#D7E1EB',accent='#31689F',good='#15803D',bad='#B91C1C',warning='#B45309'),
    'graphite':dict(primary='#26282B',text='#222327',muted='#565B62',highlight='#EDEFF2',surface='#F5F6F7',border='#DADBDF',accent='#555F70'),
    'forest':dict(primary='#144D40',text='#1F302C',muted='#556C65',highlight='#E2F3EC',surface='#F2F8F5',border='#CBDDD5',accent='#19695B')
}
# Preserve the original print palette for slate. All other themes use neutral supporting inks.
SUPPORT = {
    'header_rule':('#A4BCD3','#B9B9B9'), 'empty_cell':('#E7ECF2','#ECECEC'),
    'baseline':('#A9BED2','#BDBDBD'), 'connector':('#8CA8C0','#A6A6A6'),
    'muted_bar':('#8DA6BC','#A2A2A2'), 'muted_point':('#92A9BE','#A8A8A8'),
    'median':('#879FB8','#999999')
}
PALETTES['slate'].update({k:v[0] for k,v in SUPPORT.items()})
EN = {'用例变化':'Case changes','指标转为达标':'Measurements now meeting limits','指标转为未达标':'New limit violations','失败':'Fail','通过':'Pass','阻塞':'Blocked','待定':'Pending','不通过':'Fail',
'来源':'Sources','参考截图':'Reference','实际截图':'Actual','输入':'Input','预期':'Expected','实际':'Actual',
'示例数据（合成）':'Synthetic example','测试报告':'Test report','执行摘要':'Executive summary',
'返回首页':'Back to start','章节导航':'Contents','第 {} / {} 页':'Page {} / {}','数据集':'Dataset',
'记录':'Record','总数 / 失败':'Total / Failed','错误率':'Error rate','目标 / 实际负载':'Target / Actual load',
'指标':'Metric','基线':'Baseline','本次':'Current','较上版变化':'Change','条件':'Criterion','要求':'Required',
'验收结论':'Assessment','用例':'cases','条符合':'met','未达标记录':'Failed records','单位':'Unit',
'未提供验收标准，结论待定。':'No acceptance criteria supplied. Assessment pending.',
'缺少验收标准，不能直接宣布通过':'Acceptance criteria missing. A pass cannot be declared.',
'附件缺失':'Missing attachment','数据集缺失':'Missing dataset','数据集缺验收标准':'No criteria for dataset',
'{} 的 P95 来自汇总记录，仅转换单位。':'{} uses aggregate P95. Only units were converted.',
'已修复':'Fixed','新增失败':'New failures','未匹配或口径不一致':'Unmatched or incompatible',
'无可比指标':'No comparable metrics','基线证据不完整':'Incomplete baseline evidence',
'无基线':'No prior','本次缺测':'Missing','口径不同':'Incompatible','变化明细':'Comparison details',
'通过数':'Passed','无标准':'Unrated','未评估':'Pending','上版':'Previous',
'新增用例':'Added cases','移除用例':'Removed cases','与基线对比':'Changes since baseline'}
lang = 'zh'
colors = {}

def tr(s):
    if lang=='zh':
        return s
    prefix,sep,tail = s.partition(': ')
    return EN.get(prefix,prefix)+sep+tail

def sep():
    return ', ' if lang=='en' else '、'

def configure(language, theme):
    global lang, colors
    lang = language
    if theme in PALETTES:
        override = PALETTES[theme]
    else:
        override = json.loads(Path(theme).read_text(encoding='utf-8-sig'))
        if not isinstance(override,dict) or not override or any(
            k not in PALETTES['slate'] or not isinstance(v,str) or not re.fullmatch('#[0-9a-fA-F]{6}',v)
            for k,v in override.items()):
            raise ValueError('Theme must map palette keys to #RRGGBB')
    configured=override
    if theme!='slate':
        override={**{k:v[1] for k,v in SUPPORT.items()},**override}
    colors = {PALETTES['slate'][k]:v for k,v in override.items()}
    return configured


