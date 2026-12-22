"""Render only validated measurements. Manual tables have no implicit row identity."""
import ui
from ui import tr,sep
from metrics import specs

def textnum(n):
    if n is None:return '—'
    return str(int(n)) if n==int(n) and abs(n)<1e15 else str(n)

def amount(item):
    v=item['change']
    if v is None:
        return tr({'no_baseline':'无基线','no_current':'本次缺测','incompatible':'口径不同'}[item['status']])
    return ('+' if v>0 else '')+textnum(v)

def overview(delta,prose):
    matched=[x for x in delta['metrics'] if x['change'] is not None]
    matched.sort(key=lambda x:(x.get('transition')!='missed','transition' not in x,x['change']==0))
    def count(label,key):
        ids=delta[key]
        return tr(label)+' '+str(len(ids))+(' ('+sep().join(i[:16] for i in ids[:2])+('…' if len(ids)>2 else '')+')' if ids else '')
    def brief(x):return x[:24]+('…' if len(x)>24 else '')
    summary=tr('与基线对比')+'   '+brief(delta['baseline'])+' → '+brief(delta['current'])
    if delta['cases']:
        summary+='    /    '+tr('用例变化')+'   '+count('已修复','fixed')+'    /    '+count('新增失败','new_failures')
    if any('current_passed' in x for x in matched):
        summary+='\n'+tr('指标转为达标')+' '+str(sum(x.get('transition')=='met' for x in matched))
        summary+='    /    '+tr('指标转为未达标')+' '+str(sum(x.get('transition')=='missed' for x in matched))
    chosen={}
    for m in matched:chosen.setdefault((m['dataset'],m['metric']),m)
    changes=[brief(x['row'])+' · '+brief(x['metric'])+' '+amount(x)+' '+(('pp' if ui.lang=='en' else '个百分点') if x['unit']=='%' else brief(x['unit'])) for x in list(chosen.values())[:3]]
    if delta['metrics']:summary+='\n'+('   /   '.join(changes) or tr('无可比指标'))
    skipped=len(delta['metrics'])-len(matched)
    if skipped:summary+='   /   '+tr('未匹配或口径不一致')+' '+str(skipped)
    if delta['baseline_missing']:summary+='\n'+tr('基线证据不完整')
    prose(summary,[],'blue')

def rules(data,addtable):
    definitions={(d['id'],s['metric']):s['unit'] for d in data['datasets'] for s in specs(d)}
    rows=[]
    for c in data['criteria']:
        key=c['metric']
        unit=definitions[c['dataset'],key]
        rows.append([c['id'],c['dataset'],key+' ('+unit+')',c['op']+' '+textnum(c['value'])])
    addtable(dict(headers=list(map(tr,['条件','数据集','指标','要求'])),rows=rows,
                  evidence=list(dict.fromkeys(c['source'] for c in data['criteria']))))

def results(data,val,b,prose,addtable,plot):
    delta=val.get('delta')
    ids=b['evidence']
    dids={d['id']:d for d in data['datasets']}
    if delta:
        for x in delta['metrics']:dids.setdefault(x['dataset'],None)
    for did,d in dids.items():
        if b.get('dataset',did)!=did:continue
        rr=val['metrics'].get(did,[])
        entries=[x for x in delta['metrics'] if x['dataset']==did] if delta else []
        if not entries and not rr:continue
        refs=list(dict.fromkeys(ids+([d['source']] if d else [])+[c['source'] for c in data['criteria'] if c['dataset']==did]+
            ['baseline/'+i for i in dict.fromkeys(x['baseline_source'] for x in entries if x['baseline_source'])]))
        if d and 'metrics' not in d and rr:
            prose(tr('{} 的 P95 来自汇总记录，仅转换单位。').format(did),[],None,True)
            addtable(dict(headers=list(map(tr,['记录','总数 / 失败','错误率','P95 (ms)','目标 / 实际负载'])),
                rows=[[r['id'],f'{r["total"]}/{r["failed"]}',f'{r["error_rate"]:.2%}',textnum(r['p95_ms']),f'{r["target_load"]:g}/{r["actual_load"]:g}'] for r in rr],evidence=refs))
            if not delta:continue
        if not delta:
            entries=[dict(row=r['id'],metric=s['metric'],unit=s['unit'],current=r['values'][s['metric']])
                     for r in rr for s in specs(d)]
        prose(tr('数据集')+'  '+did,[],None,True)
        rows=[]; colors=[]
        headers=['记录','指标','单位']+(['基线','本次','较上版变化'] if delta else ['本次'])+['验收结论']
        for x in entries:
            subset=[e for e in val['evaluations'] if (e['dataset'],e['row'],e['metric'])==(did,x['row'],x['metric'])]
            required=sum(c['dataset']==did and c['metric']==x['metric'] for c in data['criteria'])
            state='无标准' if not required else '不通过' if any(not e['passed'] for e in subset) else '通过' if len(subset)==required else '未评估'
            row=[x['row'],x['metric'],x['unit']]
            if delta:
                row.extend([textnum(x['baseline']) if x['status']!='incompatible' else '—',textnum(x['current']),amount(x)+(' pp' if x['unit']=='%' and x['change'] is not None else '')])
                colors.append(x['trend'])
            else:row.append(textnum(x['current']))
            rows.append(row+[tr(state)])
        addtable(dict(headers=list(map(tr,headers)),rows=rows,evidence=refs,compact=True,unit_column=2,changes=colors,
                      widths=[1.25,1.45,.82,1,1,1.2,1.1] if delta else [1.25,1.45,.82,1,1.1]))
        if not delta:continue
        for key in dict.fromkeys(x['metric'] for x in entries):
            points=[x for x in entries if x['metric']==key and x['status']=='matched']
            for offset in range(0,len(points),12):
                group=points[offset:offset+12]
                plot(dict(title=key+' ('+group[0]['unit']+')',kind='range',series=[tr('基线'),tr('本次')],
                          labels=[x['row'] for x in group],values=[[x['baseline'],x['current']] for x in group]),refs)

