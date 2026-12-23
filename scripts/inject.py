#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 data/yipin_data.json 的逸品数据直接写进 index.html。
—— 不做运行时打补丁，数据固化在 HTML 里，页面打开即是逸品的。
在 GitHub Actions 里跑，改完自动 commit。
"""
import json, re, sys, io, datetime, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'index.html')
TPL  = os.path.join(ROOT, 'template', 'index.html')
DATA = os.path.join(ROOT, 'data', 'yipin_data.json')

def die(msg):
    print('❌ ' + msg); sys.exit(1)

SRC = TPL if os.path.exists(TPL) else HTML
h = io.open(SRC, encoding='utf-8').read()
print('源模板: ' + os.path.relpath(SRC, ROOT))
d = json.load(io.open(DATA, encoding='utf-8'))
orig_len = len(h)
report = []

# ── 0) 年份一律从各月 label（如「2027年1月」）取，不写死 —— 跨年后排序 / 日期 / 下拉才不会错 ──
def _ym(m):
    mo = re.match(r'(\d{4})年(\d{1,2})月$', str(d[m].get('label', '')))
    if not mo or mo.group(2) + '月' != m: die('月份「%s」的 label 不对：%r（要写成 2027年1月 这种）' % (m, d[m].get('label')))
    return int(mo.group(1)), int(mo.group(2))
MONTHS = sorted(d.keys(), key=_ym)   # 旧 → 新

def _tpl(a, b, n):
    """改模板里写死年份的地方；次数对不上就停，不静默漏改。"""
    global h
    c = h.count(a)
    if c != n: die('跨年替换：模板里「%s」应有 %d 处，实际 %d 处' % (a, n, c))
    h = h.replace(a, b)
_tpl("date:'2026-'+d,", "date:monthYear(m)+'-'+d,", 1)
_tpl("const f='2026-'+d;", "const f=monthYear(currentMonth)+'-'+d;", 1)
_tpl("const A = M>1 ? M-1 : M;", "const A = M>1 ? M-1 : 12, YB = monthYear(currentMonth), YA = M>1 ? YB : YB-1;", 1)
_tpl("`2026-${pad(A)}-", "`${YA}-${pad(A)}-", 2)
_tpl("`2026-${pad(M)}-01`;\n  document.getElementById('cmpBEnd').value   = `2026-${pad(M)}-15`", "`${YB}-${pad(M)}-01`;\n  document.getElementById('cmpBEnd').value   = `${YB}-${pad(M)}-15`", 1)
_tpl("`2026-${pad(M)}-01`", "`${monthYear(currentMonth)}-${pad(M)}-01`", 2)
_tpl("d.replace('2026/', '')", "d.replace(/^\\d{4}\\//, '')", 1)
_tpl('<div class="section-sub">2026年6月 · 渠道人员', '<div class="section-sub"><span id="personalMonthLabel">' + d[MONTHS[-1]]['label'] + '</span> · 渠道人员', 1)
_tpl("'overviewMonthLabel',", "'overviewMonthLabel','personalMonthLabel',", 2)
# 数据对比 / 投放策略按产品加总，「全部产品（合计）」是合计行，不能再当产品加一遍（否则总数翻倍）
_tpl("for (const name in dd) {\n      (dd[name] || []).forEach(([d, n, c]) => rows.push(", "for (const name in dd) {\n      if (name === '全部产品（合计）') continue;\n      (dd[name] || []).forEach(([d, n, c]) => rows.push(", 1)
report.append('年份按各月 label 取：' + ' / '.join(d[m]['label'] for m in MONTHS))

# ── 1) monthConfigs 整体替换 ─────────────────────────────
i = h.find('const monthConfigs')
if i < 0: die('找不到 const monthConfigs')
semi = h.find(';', i)
j = h.find('\n', semi)
if j < 0: die('monthConfigs 行尾定位失败')
mc = {}
for m, cfg in d.items():
    mc[m] = {
        'label': cfg['label'], 'lastUpdated': cfg['lastUpdated'],
        'products': cfg['products'], 'dailyData': cfg['dailyData'],
        'orders': cfg.get('orders', []), 'personalData': cfg['personalData'],
    }
h = h[:i] + 'const monthConfigs = ' + json.dumps(mc, ensure_ascii=False, separators=(',', ':')) + ';\n' \
    + "function monthYear(m){return +String(monthConfigs[m].label).slice(0,4);}" + h[j:]
report.append('monthConfigs → ' + ' / '.join(mc.keys()))

# ── 2) orders / ordersJun / ordersJul 换成逸品订单 ────────
DEFAULT_MONTH = MONTHS[-1]
for name in ('const orders =', 'const ordersJun =', 'const ordersJul ='):
    p = h.find(name)
    if p < 0: continue
    e = h.find('];', p)
    if e < 0: die(name + ' 结束符定位失败')
    arr = d[DEFAULT_MONTH].get('orders', []) if name == 'const orders =' else []
    h = h[:p] + name + ' ' + json.dumps(arr, ensure_ascii=False, separators=(',', ':')) + h[e + 1:]
report.append('orders → %s 月 %d 行；ordersJun/ordersJul 置空' % (DEFAULT_MONTH, len(d[DEFAULT_MONTH].get('orders', []))))

# ── 3) 月份下拉 ──────────────────────────────────────────
opts = re.findall(r'<option value="\d+月"[^>]*>[^<]*</option>', h)
if opts:
    first = h.find(opts[0]); last = h.find(opts[-1]) + len(opts[-1])
    months = MONTHS[::-1]
    new = ''.join('<option value="%s">%s</option>' % (m, d[m]['label']) for m in months)
    h = h[:first] + new + h[last:]
    report.append('月份下拉 %d → %s' % (len(opts), ','.join(months)))

# ── 4) 品牌文案（长的先替，避免「悦达」先命中把「悦 达」漏掉）──
for a, b in [('北斗-悦达', '逸品'), ('北斗 · 悦达', '逸品'), ('悦 达', '逸 品'), ('北 斗', '逸 品'),
             ('派驻公司：悦达', '派驻公司：逸品'), ('悦达', '逸品'), ('北斗', '逸品'),
             ('2026 · 马奎斯', '%d · 祁坤' % _ym(MONTHS[-1])[0]), ('第一对接人：马奎斯', '第一对接人：祁坤')]:
    n = h.count(a)
    if n: h = h.replace(a, b); report.append('文案 %s→%s ×%d' % (a, b, n))

# ── 5) 充值 / 商务收款：常量换成「月→数字」，另在页面末尾内联一段修正脚本兜底 ──
for var, key in (('PROD_RECHARGE', 'recharge'), ('BIZ_COLLECT', 'biz')):
    m3 = re.search(r'(?:const|let|var)\s+' + var + r'\s*=\s*', h)
    if not m3:
        continue
    e3 = h.find(';', m3.end())
    obj = {m: (cfg.get('kpiExtra') or {}).get(key, 0) for m, cfg in d.items()}
    h = h[:m3.end()] + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + h[e3:]
    report.append(var + ' → ' + json.dumps(obj, ensure_ascii=False))

_kpi = {m: (cfg.get('kpiExtra') or {}) for m, cfg in d.items()}
_fix = ("\n<script>\n/* 逸品数据注入：产品充值 / 商务收款两张卡（模板常量结构与本项目不同，这里按月直接写值）*/\n"
        "(function(){var K=" + json.dumps(_kpi, ensure_ascii=False, separators=(',', ':')) + ";\n"
        "function M2(n){return (n/1e6).toFixed(2)+'M';}\n"
        "function NUM(n){return Number(n).toLocaleString('en-US');}\n"
        "function set(id,v){var e=document.getElementById(id);if(e&&e.textContent!==v)e.textContent=v;}\n"
        "function fix(){var s=document.getElementById('monthSelector')||document.querySelector('select');\n"
        "var m=(s&&s.value)||Object.keys(K)[0];var e=K[m];if(!e)return;\n"
        "set('ovRechargeTotal', e.recharge>=1e6?M2(e.recharge):NUM(e.recharge));\n"
        "set('ovRechargeDesc','BI 充值合计 · 未设月度目标');\n"
        "set('ovCollectTotal', M2(e.biz));\n"
        "set('ovCollectDesc',e.bizTarget?'目标'+M2(e.bizTarget)+' · 达成'+(e.biz/e.bizTarget*100).toFixed(1)+'%':'未设月度目标');}\n"
        "function burst(){[60,250,600,1200].forEach(function(t){setTimeout(fix,t);});}\n"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',burst);else burst();\n"
        "document.addEventListener('change',burst,true);document.addEventListener('click',burst,true);\n"
        "})();\n</script>\n")
if '</body>' in h:
    h = h.replace('</body>', _fix + '</body>', 1)
    report.append('内联充值/商务收款修正脚本')

# 每日明细的产品下拉：只列该月 dailyData 里真实有逐日数据的项，避免选了空白
_dk = {m: list((cfg.get('dailyData') or {}).keys()) for m, cfg in d.items()}
_fix2 = ("\n<script>\n/* 每日明细：产品下拉按该月实际有逐日数据的项来填 */\n"
         "(function(){var DK=" + json.dumps(_dk, ensure_ascii=False, separators=(',', ':')) + ";\n"
         "function sync(){var ms=document.getElementById('monthSelector')||document.querySelector('select');\n"
         "var m=(ms&&ms.value)||Object.keys(DK)[0];var keys=DK[m]||[];\n"
         "var ps=document.getElementById('daily3ProductSelect');if(!ps||!keys.length)return;\n"
         "var cur=ps.value;var have=Array.prototype.map.call(ps.options,function(o){return o.value;});\n"
         "if(have.length===keys.length&&keys.every(function(k,i){return have[i]===k;}))return;\n"
         "ps.innerHTML=keys.map(function(k){return '<option value=\"'+k+'\">'+k+'</option>';}).join('');\n"
         "ps.value=keys.indexOf(cur)>=0?cur:keys[0];\n"
         "ps.dispatchEvent(new Event('change',{bubbles:true}));}\n"
         "function burst2(){[80,300,700,1400].forEach(function(t){setTimeout(sync,t);});}\n"
         "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',burst2);else burst2();\n"
         "document.addEventListener('change',function(e){if(e.target&&e.target.id==='daily3ProductSelect')return;burst2();},true);\n"
         "document.addEventListener('click',burst2,true);\n})();\n</script>\n")
if '</body>' in h:
    h = h.replace('</body>', _fix2 + '</body>', 1)
    report.append('内联每日明细产品下拉同步脚本')


# ── 5b) 数据对比页：默认区间锁到已有月份，并限制可选范围 ──
def _bounds(dd):
    ds = []
    for m, cfg in dd.items():
        for arr in (cfg.get('dailyData') or {}).values():
            for r in arr:
                ds.append('%d-%s' % (_ym(m)[0], r[0]))
    return (min(ds), max(ds)) if ds else (None, None)

lo, hi = _bounds(d)
if lo and hi:
    months = MONTHS
    def _mrange(m):
        got = sorted('%d-%s' % (_ym(m)[0], r[0]) for arr in (d[m].get('dailyData') or {}).values() for r in arr)
        return got[0], got[-1]
    aS, aE = _mrange(months[0])
    bS, bE = _mrange(months[-1]) if len(months) > 1 else (aS, aE)
    # 默认值：区间A=较早月全月，区间B=较晚月全月
    n_val = 0
    def _fix(mobj):
        global n_val
        tag = mobj.group(0)
        if 'type="date"' not in tag: return tag
        n_val += 1
        default = [aS, aE, bS, bE][(n_val - 1) % 4] if n_val <= 4 else None
        t = re.sub(r'\svalue="[^"]*"', '', tag)
        t = re.sub(r'\smin="[^"]*"', '', t)
        t = re.sub(r'\smax="[^"]*"', '', t)
        ins = ' min="%s" max="%s"' % (lo, hi)
        if default: ins += ' value="%s"' % default
        return t[:-1].rstrip() + ins + '>'
    h = re.sub(r'<input[^>]*type="date"[^>]*>', _fix, h)
    report.append('数据对比默认区间 → A %s~%s / B %s~%s，可选范围锁 %s~%s（共改 %d 个日期框）' % (aS, aE, bS, bE, lo, hi, n_val))

# ── 5c) 切断与北斗 Apps Script 的云端同步（投放策略页会拉到人家的策略文字）──
n_url = len(re.findall(r'https://script\.google\.com/macros/s/[\w-]+/exec', h))
if n_url:
    h = re.sub(r'https://script\.google\.com/macros/s/[\w-]+/exec', '', h)
    report.append('切断北斗云端同步 URL ×%d（投放策略改为本地填写，不再拉别人的数据）' % n_url)

# 清掉模板内嵌的策略默认文案（北斗产品名）
for _v in ('STRAT_L', 'STRAT_DEFAULT', 'DEFAULT_STRATEGY', 'STRATEGY_TEXT'):
    m2 = re.search(r'(?:const|let|var)\s+' + _v + r'\s*=\s*', h)
    if m2:
        e2 = h.find(';', m2.end())
        if e2 > 0:
            h = h[:m2.end()] + '{}' + h[e2:]
            report.append('清空模板内置策略文案 ' + _v)

# 安全清理：只清「= "....北斗产品名...."」这种整串赋值的默认文案，不碰 HTML 属性
BEIDOU_WORDS = ('51tiktok', '51推特', '51成人', '51动漫', '51品茶', '禁漫天堂', '萝莉岛',
                '海角乱伦', '暗网禁区', '抖阴Max', '91Pron', '91鬼父', '草榴社区',
                'AI色色', 'pornhub免费版', '91成人盒子')
def _blank_assign(mo):
    body = mo.group(3)
    return (mo.group(1) + mo.group(2) + mo.group(2)) if any(w in body for w in BEIDOU_WORDS) else mo.group(0)
before = h
h = re.sub(r'(=\s*)(["\'])((?:[^"\'\\\n]|\\.){1,300}?)\2', _blank_assign, h)
if h != before:
    report.append('清空含北斗产品名的默认文案（仅赋值语句）')

# ── 5d) 月度复盘页：用 yipin_data.json 里的 review 数据渲染（模板自带的是北斗5月人工文案，不许照抄）──
_rv_i = h.find('<div class="page" id="page-review">')
_rv_j = h.find('</div><!-- /main -->')
if _rv_i < 0 or _rv_j < 0 or _rv_j <= _rv_i:
    die('page-review 定位失败（i=%d j=%d）' % (_rv_i, _rv_j))

_reviews = {}
for _m, _cfg in d.items():   # 从原始 json 读，mc 是白名单构造的不含 review
    if isinstance(_cfg, dict) and _cfg.get('review'):
        _reviews[_m] = _cfg['review']
if not _reviews:
    die('yipin_data.json 里没有任何月份的 review 数据')

_rv_new = (
 '<div class="page" id="page-review">\n'
 '  <div class="section-title">\u6708\u5ea6\u590d\u76d8</div>\n'
 '  <div class="section-sub" id="reviewSub"></div>\n'
 '  <div id="reviewBody"></div>\n'
 '</div>\n\n'
)
h = h[:_rv_i] + _rv_new + h[_rv_j:]

_rv_js = """<script>
(function(){
  var RV = __RVDATA__;
  function esc(s){ return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
  function render(){
    var m = (typeof currentMonth!=='undefined') ? currentMonth : '';
    var d = RV[m];
    var sub = document.getElementById('reviewSub');
    var body = document.getElementById('reviewBody');
    if(!sub || !body) return;
    if(!d){
      sub.textContent = '\u9038\u54c1\u6e20\u9053 | ' + m + ' \u6708\u5ea6\u590d\u76d8\u62a5\u544a';
      body.innerHTML = '<div class="card" style="padding:64px 24px;text-align:center;color:var(--text3);font-size:13px;">'
        + '\u672c\u6708\u6682\u65e0\u590d\u76d8</div>';
      return;
    }
    sub.textContent = d.sub || '';
    if(d.pending){
      body.innerHTML = '<div class="card" style="padding:64px 24px;text-align:center;">'
        + '<div style="font-size:15px;color:var(--text2);font-weight:600;margin-bottom:10px;">\u590d\u76d8\u5c1a\u672a\u751f\u6210</div>'
        + '<div style="font-size:13px;color:var(--text3);line-height:1.9;">' + esc(d.pending) + '</div></div>';
      return;
    }
    var html = '';
    if(d.kpi && d.kpi.length){
      html += '<div class="kpi-grid kpi-grid-4">';
      d.kpi.forEach(function(k){
        html += '<div class="kpi-card" style="--kc:var(--'+esc(k.c)+')">'
             +  '<div class="icon">'+esc(k.icon)+'</div>'
             +  '<div class="kpi-label">'+esc(k.label)+'</div>'
             +  '<div class="kpi-val">'+esc(k.val)+'</div>'
             +  '<div class="kpi-desc">'+esc(k.desc)+'</div></div>';
      });
      html += '</div>';
    }
    html += '<div class="grid-2"><div>';
    (d.sections||[]).forEach(function(sec, idx){
      if(idx === Math.ceil((d.sections.length)/2)) html += '</div><div>';
      html += '<div class="review-section"><div class="review-header">' + esc(sec.title)
           + (sec.note ? ' <span style="font-weight:400;color:var(--text3);font-size:11px;margin-left:6px">'+esc(sec.note)+'</span>' : '')
           + '</div><div class="review-body">';
      (sec.rows||[]).forEach(function(r){
        html += '<div class="review-row">'
             +  (r.icon ? '<div class="review-icon">'+esc(r.icon)+'</div>' : '')
             +  '<div class="review-content"><h4>'+esc(r.h)+'</h4><p>'+esc(r.p)+'</p></div></div>';
      });
      html += '</div></div>';
    });
    html += '</div></div>';
    body.innerHTML = html;
  }
  window.__renderReview = render;
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', render);
  else render();
  // 切月 / 切页时重渲染
  ['switchMonth','switchPage'].forEach(function(fn){
    try{
      if(typeof window[fn]==='function'){
        var _o = window[fn];
        window[fn] = function(){ var r=_o.apply(this, arguments); try{ render(); }catch(e){} return r; };
      }
    }catch(e){}
  });
  setTimeout(render, 800);
})();
</script>
"""
_rv_js = _rv_js.replace('__RVDATA__', json.dumps(_reviews, ensure_ascii=False, separators=(',', ':')))
report.append('\u6708\u5ea6\u590d\u76d8\u9875\u6539\u4e3a\u6570\u636e\u6e32\u67d3\uff08%d \u4e2a\u6708\u4efd\uff09' % len(_reviews))

# ── 5e) 清掉浏览器 localStorage 里残留的北斗策略文案 ──
#     这些不在代码里，是访问时写进用户浏览器的，改代码清不掉，必须在页面上清
_ls = """<script>
(function(){
  var BAD=/51tiktok|51\u52a8\u6f2b|91Pron|\u7981\u6f2b\u5929\u5802|\u841d\u8389\u5c9b|51\u54c1\u8336|51\u63a8\u7279|Pornhub\u4e2d\u6587\u7248|TikTok\u6210\u4eba\u7248|\u91d1\u4e88|\u8d75\u5c18|\u674e\u6f2b\u59ae|\u6e29\u590f\u9752|\u9a6c\u594e\u65af/;
  function wipe(){
    try{
      ['bi_strategy_note','bi_strategy_notes','bi_strategy_overrides'].forEach(function(k){
        var v=localStorage.getItem(k);
        if(v && BAD.test(v)) localStorage.removeItem(k);
      });
      var ta=document.getElementById('strategyNote');
      if(ta && BAD.test(ta.value||'')) ta.value='';
    }catch(e){}
  }
  wipe();
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', wipe);
  else wipe();
  window.addEventListener('load', wipe);
  setTimeout(wipe, 600); setTimeout(wipe, 2000);
  // 兜底：拦住把北斗文案写回去的调用
  try{
    var _si = localStorage.setItem.bind(localStorage);
    localStorage.setItem = function(k,v){
      if(typeof v==='string' && BAD.test(v)) return;
      return _si(k,v);
    };
  }catch(e){}
})();
</script>
"""
# ── 5e之二) 冷启动月份状态同步 ─────────────────────────────
#     §3 已把最新月排到下拉第一位（DOM 上就是选中态），但模板自带的 JS
#     仍把 currentMonth 初始化成它原来的默认月份（旧月）。结果首屏是「混合态」：
#     侧栏「更新时间」和「每日明细」产品下拉走旧月，概览 KPI 却走新月。
#     用户手点一下月份下拉就全对 —— 这里就是在加载后替他点这一下。
#     只跑到 currentMonth 对齐为止，对齐后立即停，不干扰用户后续自己切月。
_NEWEST = MONTHS[-1]
_sm = ("\n<script>\n/* 冷启动月份同步：把 currentMonth 对齐到下拉选中的最新月 */\n"
       "(function(){var WANT=" + json.dumps(_NEWEST, ensure_ascii=False) + ";var n=0,done=false;\n"
       "function cur(){try{return currentMonth;}catch(e){return null;}}\n"
       "function sync(){\n"
       "  if(done)return; n++;\n"
       "  var s=document.getElementById('monthSelector')||document.querySelector('select');\n"
       "  if(s&&Array.prototype.some.call(s.options,function(o){return o.value===WANT;})){\n"
       "    if(cur()===WANT){done=true;return;}\n"
       "    s.value=WANT;\n"
       "    s.dispatchEvent(new Event('change',{bubbles:true}));\n"
       "    if(cur()===WANT){done=true;return;}\n"
       "  }\n"
       "  if(n<40)setTimeout(sync,150);\n"
       "}\n"
       "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',sync);else sync();\n"
       "window.addEventListener('load',sync);\n"
       "})();\n</script>\n")

_be = h.rfind('</body>')
if _be < 0: die('找不到 </body>')
h = h[:_be] + _rv_js + _ls + _sm + h[_be:]
report.append('已加冷启动月份同步脚本 → ' + _NEWEST)
report.append('\u5df2\u52a0 localStorage \u6b8b\u7559\u6e05\u7406\u811a\u672c')

# ── 5e之三) 人员 KPI 兜底：当月无人员时，最佳/最差 4 格写「—」，不许残留上个月的人名 ──
#     模板 renderPersonal 里是 `if (ranked.length) { ...写这 4 格... }`：
#     当月 people 为空（或全员 target=0）时，这 4 格压根不写 → 会留着上个月的人名和完成率，
#     等于凭空编造。这里不动模板的 renderPersonal / switchMonth，只在页面末尾追加一段
#     独立兜底脚本 —— 万一它自己出问题，也只影响这 4 格，不牵连别的页面。
#     时机：change 走冒泡阶段（模板是 <select onchange="switchMonth(...)">，冒泡到 document
#     时 switchMonth 已经跑完），再加一串 setTimeout 兜住异步渲染，避免「写完 — 又被写回旧值」。
_PKIDS = ('kpiPersonBest', 'kpiPersonBestName', 'kpiPersonWorst', 'kpiPersonWorstName')
for _pid in _PKIDS:
    if ('id="' + _pid + '"') not in h:
        die('\u4eba\u5458 KPI \u515c\u5e95\uff1a\u6a21\u677f\u91cc\u627e\u4e0d\u5230 id="%s"\uff0c\u6a21\u677f\u7ed3\u6784\u53ef\u80fd\u53d8\u4e86' % _pid)
_pcount = {}
for _m, _cfg in d.items():
    _ppl = ((_cfg.get('personalData') or {}).get('people')) or []
    _pcount[_m] = sum(1 for _p in _ppl if (_p or {}).get('target', 0) > 0)
_pk = ("\n<script>\n/* \u4eba\u5458 KPI \u515c\u5e95\uff1a\u5f53\u6708\u65e0\u4eba\u5458 \u2192 \u6700\u4f73/\u6700\u5dee 4 \u683c\u5199\u300c\u2014\u300d\uff0c\u4e0d\u6b8b\u7559\u4e0a\u6708\u4eba\u540d */\n"
       "(function(){var PC=" + json.dumps(_pcount, ensure_ascii=False, separators=(',', ':')) + ";\n"
       "var IDS=" + json.dumps(list(_PKIDS)) + ";\n"
       "function mon(){var s=document.getElementById('monthSelector')||document.querySelector('select');\n"
       "if(s&&s.value)return s.value;try{return currentMonth;}catch(e){return null;}}\n"
       "function fixPerson(){var m=mon();if(m==null||!Object.prototype.hasOwnProperty.call(PC,m))return;\n"
       "if(PC[m]>0)return;/* \u6709\u4eba\u5458\uff1a\u4ea4\u7ed9\u6a21\u677f\u81ea\u5df1\u6e32\u67d3\uff0c\u4e0d\u5e72\u9884 */\n"
       "IDS.forEach(function(id){var e=document.getElementById(id);\n"
       "if(e&&e.textContent!=='\\u2014')e.textContent='\\u2014';});}\n"
       "function burst3(){fixPerson();[0,60,250,600,1200].forEach(function(t){setTimeout(fixPerson,t);});}\n"
       "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',burst3);else burst3();\n"
       "window.addEventListener('load',burst3);\n"
       "document.addEventListener('change',burst3,false);document.addEventListener('click',burst3,false);\n"
       "})();\n</script>\n")
_be_pk = h.rfind('</body>')
if _be_pk < 0: die('\u4eba\u5458 KPI \u515c\u5e95\u811a\u672c\u63d2\u5165\u5931\u8d25\uff1a\u627e\u4e0d\u5230 </body>')
h = h[:_be_pk] + _pk + h[_be_pk:]
report.append('\u5df2\u52a0\u4eba\u5458 KPI \u515c\u5e95\u811a\u672c \u2192 ' + json.dumps(_pcount, ensure_ascii=False))

# ── 5f) 清掉 review 页以外的零星模板残留（都不影响显示，但不留人家的字）──
#     ① 三个 KPI 卡片的静态占位文本：运行时会被真实产品名覆盖，源码里却写死着北斗产品
_kpi_n = 0
for _kid in ('kpiMaxRateName', 'kpiMinRateName', 'kpiMaxConsumeName'):
    _pat = r'(id="' + _kid + r'"[^>]*>)[^<]*'
    h, _c = re.subn(_pat, lambda m: m.group(1) + '—', h)
    _kpi_n += _c
if _kpi_n < 3:
    die('KPI 占位符替换数不足（只换到 %d/3），模板结构可能变了' % _kpi_n)

#     ② 代码注释里的示例产品名（// 示例：const productWhitelist = [...]）
_cm_i = h.find('// \u793a\u4f8b\uff1aconst productWhitelist')
if _cm_i >= 0:
    _cm_j = h.find('\n', _cm_i)
    if _cm_j < 0: die('注释行结尾定位失败')
    h = h[:_cm_i] + "// \u793a\u4f8b\uff1aconst productWhitelist = ['\u4ea7\u54c1A','\u4ea7\u54c1B'];" + h[_cm_j:]
report.append('\u5df2\u6e05 KPI \u5360\u4f4d\u7b26 %d \u5904 + \u6ce8\u91ca\u793a\u4f8b' % _kpi_n)

# ── 6) 拆掉运行时补丁引用（不再寄生）────────────────────
for tag in ('<script src="yipin-patch.js"></script>', "<script src='yipin-patch.js'></script>"):
    if tag in h: h = h.replace(tag, ''); report.append('移除 yipin-patch.js 引用')

# ── 7) 标题 & 更新时间 ───────────────────────────────────
h = re.sub(r'<title>[^<]*</title>', '<title>逸品 | 渠道管理工作台</title>', h)
stamp = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
h = re.sub(r'(id="sidebarUpdateTime"[^>]*>)[^<]*', r'\g<1>' + stamp.strftime('%Y-%m-%d %H:%M'), h)

# ── 校验（防止把文件改坏）────────────────────────────────
for must in ('</html>', '</body>', 'monthConfigs', 'switchMonth',
             'kpiMinRate', 'kpiMaxRate', 'ovTargetTotal', 'ovBudgetTotal', 'monthSelector'):
    if must not in h: die('注入后缺少关键片段: ' + must)
# 残留检查一律排除 5e 的清理脚本本身（它的正则里必然含这些词）
_h_check = h.replace(_ls, '').replace(_rv_js, '')
for bad in ('悦达', '北斗', '马奎斯'):
    if bad in _h_check: die('注入后仍残留「%s」，请检查替换规则' % bad)
for bad in ('51tiktok', '51动漫', '91Pron', '禁漫天堂', '萝莉岛', '51品茶',
            '51推特', 'Pornhub中文版', 'TikTok成人版',
            '金予', '赵尘', '李漫妮', '温夏青'):
    if bad in _h_check: die('注入后仍残留北斗模板内容「%s」' % bad)
if len(h) < orig_len * 0.2: die('注入后体积异常（%d → %d）' % (orig_len, len(h)))

io.open(HTML, 'w', encoding='utf-8').write(h)
print('✅ 注入完成 %d → %d 字符' % (orig_len, len(h)))
for r in report: print('   · ' + r)
