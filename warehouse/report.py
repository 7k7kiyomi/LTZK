"""Portable HTML report. All source text is HTML-escaped."""
import html
from pathlib import Path


def render(batch, manifest, tables):
    def esc(x):
        return html.escape(str(x))
    def table(rows, columns):
        return '<table><thead><tr>'+''.join('<th>'+esc(c)+'</th>' for c in columns)+'</tr></thead><tbody>'+''.join(
            '<tr>'+''.join('<td>'+esc(r.get(c,''))+'</td>' for c in columns)+'</tr>' for r in rows)+'</tbody></table>'
    m, b = manifest['metrics'], manifest['bitmap']
    cards = ''.join('<article><small>'+label+'</small><strong>'+esc(value)+'</strong></article>' for label,value in (
        ('服务申请量',m['service_count']),('有效服务量',m['eligible_count']),
        ('完成率（含归档）',format(m['completion_rate'],'.1%') if m['completion_rate'] is not None else '无分母'),
        ('窗口活跃操作人',b['counts']['users']['distinct_count']),('窗口覆盖单位',b['counts']['units']['distinct_count'])))
    trend = sorted(tables['ads_service_trend'],key=lambda x:x['service_date'])
    max_count = max((r['service_count'] for r in trend),default=1)
    bars = ''.join('<div class="barrow"><span>'+esc(r['service_date'])+'</span><i style="width:'+str(round(r['service_count']/max_count*65,2))+'%"></i><b>'+str(r['service_count'])+'</b></div>' for r in trend)
    ranking = sorted(tables['ads_unit_ranking'],key=lambda r:(-r['service_count'],r['unit_key']))[:10]
    bitmap_rows = [dict(entity=k,**v) for k,v in b['counts'].items()]
    body = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>陇图智控 · 数据仓库报告</title><style>
body{font:15px/1.65 system-ui,sans-serif;background:#f1f5f7;color:#17313d;margin:0}main{max-width:1180px;margin:auto;padding:36px 24px}h1{font-size:32px}h2{margin-top:36px}p{color:#516773}.tag{color:#087f8c;font-weight:700;letter-spacing:2px}.cards{display:flex;gap:12px;flex-wrap:wrap}article{background:white;border-top:3px solid #087f8c;padding:18px;flex:1;min-width:150px}small,strong{display:block}strong{font-size:30px}table{border-collapse:collapse;width:100%;background:white}th,td{text-align:left;padding:10px;border-bottom:1px solid #e0e8ec}th{background:#dfebee}.scroll{overflow:auto}.barrow{display:flex;align-items:center;gap:12px;margin:4px 0;font-size:12px}.barrow span{width:85px}.barrow i{display:block;height:12px;background:#087f8c}.note{border-left:3px solid #e0a43e;padding:12px;background:#fff8e9}code{overflow-wrap:anywhere}
</style><main><div class="tag">LTZK / ANALYTICS</div><h1>地图成果与服务运营数据仓库</h1>
<p>ODS → DWD / DIM → DWS → ADS · 完整快照 · 精确集合分析</p>'''
    source_meta = Path(batch) / 'ods/source.json'
    import json
    synthetic = source_meta.exists() and json.loads(source_meta.read_text(encoding='utf-8')).get('synthetic') is True
    body += '<p class="note">'+('本报告使用固定随机种子的合成数据，仅演示技术链路。' if synthetic else '本报告来自外部数据快照，请按业务权限保管。')+' 完成率反映服务申请日期对应的当前状态，不代表当日完成事件。</p>'
    body += '<div class="cards">'+cards+'</div><h2>服务申请趋势</h2>'+bars
    body += '<h2>有效服务单位排行</h2><div class="scroll">'+table(ranking,['unit_name','service_count'])+'</div>'
    body += '<h2>BitMap 跨日去重与 SQL 对账</h2><p>窗口 '+esc(b['start'])+' 至 '+esc(b['end'])+'，两端包含。每日去重人数相加不等于窗口去重人数。</p>'
    body += '<div class="scroll">'+table(bitmap_rows,['entity','daily_distinct_sum','distinct_count','sql_count'])+'</div>'
    body += '<p>view 与 download 均出现的操作人数：'+str(b['view_and_download'])+'；有 view 无 download：'+str(b['view_without_download'])+'。这些动作名称以源日志为准。</p>'
    body += '<h2>成果新增与版本更新</h2><div class="scroll">'+table(sorted(tables['dws_product_daily'],key=lambda r:(r['business_date'],r['product_type'])),['business_date','product_type','new_product_count','new_product_bytes'])+'</div>'
    body += '<p>新增成果 '+str(sum(r['new_product_count'] for r in tables['dws_product_daily']))+'，版本记录 '+str(sum(r['version_count'] for r in tables['dws_version_daily']))+'。两者独立计数。</p>'
    body += '<h2>数据质量与批次</h2><p>隔离 '+str(manifest['quality']['rejected'])+' 条；重复投递等警告 '+str(manifest['quality']['warnings'])+' 条。引擎：'+esc(manifest['engine'])+'。</p><p>批次 <code>'+esc(manifest['batch_id'])+'</code></p><p>数据模型、指标口径及运行指南见 docs/warehouse。</p></main></html>'
    (Path(batch)/'report.html').write_text(body,encoding='utf-8')
