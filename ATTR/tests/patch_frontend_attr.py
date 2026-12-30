# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p = base + r'\web\index.html'
s = io.open(p, encoding='utf-8').read()
if 'data-tab="attr"' not in s:
    a = '<button class="tab" data-tab="accept" role="tab">验收报告</button>'
    assert a in s
    s = s.replace(a, a + '\n    <button class="tab" data-tab="attr" role="tab">地震属性</button>', 1)
    view = '''
    <!-- ================= 地震属性 ================= -->
    <section class="view" id="view-attr" hidden>
      <div class="attr-wrap">
        <aside class="attr-left panel">
          <div class="panel-head"><div class="panel-title">检索与样本</div><button class="btn small" id="attrDrawerBtn" title="窄屏打开/收起参数抽屉">参数</button></div>
          <div class="panel-body">
            <div id="attrSourceBtns" class="src-btns"><button class="btn small" data-src="real">真实数据</button><button class="btn small" data-src="synthetic">合成实验</button></div>
            <div class="hint" id="attrDatasetInfo"></div>
            <div id="attrSampleNav" class="sample-nav"></div>
            <div class="attr-sect">样本检索</div>
            <input id="attrQ" class="win-search" placeholder="如：Z 分量 P 相信噪比低于 5 dB 的漏拾窗" aria-label="检索请求">
            <div class="win-row"><select id="attrFChannel"><option value="">通道</option><option value="Z">Z</option><option value="N">N</option><option value="E">E</option></select>
              <select id="attrFPhase"><option value="">相位</option><option value="P">P</option><option value="S">S</option></select>
              <select id="attrFKind"><option value="">类别</option><option value="event">事件</option><option value="background">背景</option></select></div>
            <div class="win-row"><select id="attrFVerdict"><option value="">判定</option><option value="hit">命中</option><option value="miss">漏拾</option><option value="bg_over">背景超阈</option><option value="bg_ok">背景未超</option></select>
              <input id="attrFDb" type="number" step="1" placeholder="最大SNR dB" style="width:86px"><button class="btn small primary" id="attrSearchBtn">检索</button></div>
            <div id="attrSearchRes" class="as-wrap"><div class="hint">—</div></div>
            <div class="attr-sect">11 种方法</div>
            <div id="attrMethods" class="am-list"></div>
            <div id="attrSubTabs" class="row-actions" hidden></div>
          </div>
        </aside>
        <div class="attr-vsplit" data-side="left" role="separator" aria-orientation="vertical"></div>
        <section class="attr-center">
          <div class="attr-head" id="attrHead"></div>
          <div class="attr-wave panel">
            <div class="attr-vtools"><span id="attrStatus"></span><span class="spacer"></span>
              <span class="attr-chlabel">通道</span><span id="attrChannelBtns" class="src-btns"><button class="btn small" data-ch="Z">Z</button><button class="btn small" data-ch="N">N</button><button class="btn small" data-ch="E">E</button></span>
              <button class="btn small" id="attrFocus" title="专注展示（隐藏次要控件）">专注</button>
              <button class="btn small" id="attrExp_png" title="导出 PNG（含原波形+结果+参数+帧）">PNG</button><button class="btn small" id="attrExp_csv" title="导出 CSV">CSV</button><button class="btn small" id="attrExp_html" title="导出 HTML 报告">HTML</button>
            </div>
            <div class="attr-wave-wrap"><canvas id="attrWave" tabindex="0" aria-label="原始波形：点击跳帧、拖动框选缩放、滚轮缩放、双击复位"></canvas><div id="attrWaveTip" class="wave-tip" hidden></div></div>
          </div>
          <div class="attr-main panel"><canvas id="attrChart"></canvas></div>
          <div class="panel attr-framebar" id="attrFrameBar"></div>
        </section>
        <div class="attr-vsplit" data-side="right" role="separator" aria-orientation="vertical"></div>
        <aside class="attr-right panel"><div class="panel-head"><div class="panel-title">参数与解读</div></div><div class="panel-body" id="attrParams"></div></aside>
      </div>
    </section>
'''
    a2 = '  <div class="focus-bar" id="focusBar" hidden>'
    assert a2 in s
    s = s.replace(a2, view + '\n' + a2, 1)
    a3 = '<script src="app_v3.js"></script>'
    assert a3 in s
    s = s.replace(a3, a3 + '\n<script src="app_attr.js"></script>', 1)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('index.html patched')

# app.js switchTab
p = base + r'\web\app.js'
s = io.open(p, encoding='utf-8').read()
if "'attr'" not in s:
    a = "  ['explore', 'train', 'threshold', 'env', 'accept'].forEach((k) => { $('#view-' + k).hidden = k !== tab; });"
    assert a in s
    s = s.replace(a, "  ['explore', 'train', 'threshold', 'env', 'accept', 'attr'].forEach((k) => { const el = $('#view-' + k); if (el) el.hidden = k !== tab; });\n  if (tab === 'attr' && typeof attrOnTab === 'function') attrOnTab();", 1)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('app.js switchTab patched')

# style.css append
p = base + r'\web\style.css'
s = io.open(p, encoding='utf-8').read()
if '.attr-wrap' not in s:
    s += r'''

/* ===== 地震属性页 ===== */
#view-attr[hidden]{display:none}
#view-attr{height:100%;min-height:0}
.attr-wrap{--attr-left:212px;--attr-right:300px;height:100%;display:grid;grid-template-columns:var(--attr-left) 6px minmax(0,1fr) 6px var(--attr-right);padding:10px 14px 12px;gap:0}
.attr-left,.attr-right{min-height:0;display:flex;flex-direction:column;overflow:hidden}
.attr-left .panel-body,.attr-right .panel-body{overflow:auto;flex:1;min-height:0}
.attr-left .panel-body{padding:8px 9px}
.attr-right .panel-body{padding:8px 11px}
.attr-vsplit{cursor:col-resize;position:relative}
.attr-vsplit::after{content:"";position:absolute;left:2px;top:50%;width:2px;height:36px;margin-top:-18px;border-radius:2px;background:#CBD7E3}
.attr-vsplit:hover::after{background:var(--primary)}
.attr-center{min-width:0;min-height:0;display:grid;grid-template-rows:30px minmax(110px,26%) 6px minmax(0,1fr) auto;gap:6px}
.attr-head{display:flex;align-items:center;gap:10px;flex-wrap:nowrap;overflow:hidden;white-space:nowrap;font-size:12px;color:var(--ink2);padding:0 2px}
.attr-head b{color:var(--ink)}
.ah-item{white-space:nowrap}
.attr-wave{display:flex;flex-direction:column;min-height:0;overflow:hidden}
.attr-vtools{display:flex;align-items:center;gap:6px;padding:4px 8px;border-bottom:1px solid var(--line2);flex-wrap:nowrap;overflow:hidden}
.attr-chlabel{font-size:11.5px;color:var(--muted)}
.attr-wave-wrap{position:relative;flex:1;min-height:0;padding:2px 6px 4px}
#attrWave{width:100%;height:100%;display:block;cursor:crosshair;touch-action:none}
.attr-main{position:relative;min-height:0;overflow:hidden;padding:2px 4px}
#attrChart{width:100%;height:100%;display:block}
.attr-framebar{padding:4px 8px 6px;display:flex;flex-direction:column;gap:3px}
.fb-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--ink2)}
.fb-ctl{display:inline-flex;gap:3px;align-items:center}
.fb-chk{display:inline-flex;align-items:center;gap:4px;white-space:nowrap}
.fb-chk select{border:1px solid var(--line);border-radius:6px;padding:1px 3px;font-size:11.5px;background:#fff}
.fb-pos{font-size:11.5px;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fb-slider input{width:100%;accent-color:var(--primary)}
.src-btns{display:inline-flex;gap:4px;flex-wrap:wrap}
.attr-sect{font-size:11px;font-weight:700;color:var(--faint);letter-spacing:.06em;text-transform:uppercase;margin:9px 0 4px}
.sample-nav{display:flex;align-items:center;gap:5px;margin-top:5px;flex-wrap:nowrap;overflow:hidden}
.as-pos{font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.as-wrap{margin-top:5px;max-height:210px;overflow:auto;border-top:1px dashed var(--line2);padding-top:4px}
.as-list{display:flex;flex-direction:column;gap:3px;margin-top:4px}
.as-item{display:block;text-align:left;border:1px solid var(--line);border-radius:7px;background:#fff;padding:4px 6px;font-size:11px;line-height:1.4}
.as-item:hover{border-color:var(--primary);background:var(--primary-soft)}
.as-item .as-meta{display:block;color:var(--muted);font-size:10.5px;font-family:var(--mono)}
.am-list{display:flex;flex-direction:column;gap:3px}
.am-item{display:flex;align-items:center;gap:6px;text-align:left;border:1px solid var(--line);border-radius:7px;background:#fff;padding:4px 6px;font-size:12px}
.am-item:hover{border-color:#C4D2E0}
.am-item.on{border-color:var(--primary);background:var(--primary-soft)}
.am-no{width:16px;height:16px;border-radius:50%;background:#EEF2F7;color:var(--ink2);font-size:10px;display:grid;place-items:center;flex:none;font-family:var(--mono)}
.am-item.on .am-no{background:var(--primary);color:#fff}
.am-name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ap-sect{font-size:11px;font-weight:700;color:var(--faint);letter-spacing:.06em;margin:9px 0 4px;text-transform:uppercase}
.ap-row{display:grid;grid-template-columns:1fr;gap:2px;margin-bottom:6px;border-bottom:1px dashed var(--line2);padding-bottom:5px}
.ap-lab{font-size:12px;font-weight:600;color:var(--ink)}
.ap-unit{font-weight:400;color:var(--muted);font-size:11px}
.ap-ctl{display:flex;align-items:center;gap:6px}
.ap-ctl input[type=range]{flex:1;min-width:0;accent-color:var(--primary)}
.ap-ctl input[type=number]{width:72px;border:1px solid var(--line);border-radius:6px;padding:2px 4px;font-size:12px;font-family:var(--mono)}
.ap-ctl select{border:1px solid var(--line);border-radius:6px;padding:2px 4px;font-size:12px;background:#fff;max-width:100%}
.ap-desc{font-size:10.5px;color:var(--muted);line-height:1.4}
.ap-range{color:var(--faint);font-family:var(--mono)}
.ap-scanctl{display:flex;flex-direction:column;gap:3px;margin:6px 0;font-size:11.5px;color:var(--ink2)}
.ap-scanctl select,.ap-scanctl input{border:1px solid var(--line);border-radius:6px;padding:2px 5px;font-size:11.5px;width:100%}
.ap-scan-cv{width:100%;height:120px;display:block;background:#fff;border:1px solid var(--line2);border-radius:8px;margin-bottom:4px}
.ap-metrics td,.ap-metrics th{font-size:11px;padding:3px 4px}
.ap-notes{font-size:11px;line-height:1.55}
.ap-delta{color:var(--d);font-size:11px}
.scan-row{cursor:pointer}
body.attr-focus .top,body.attr-focus .tabbar,body.attr-focus .attr-left,body.attr-focus .attr-vsplit,body.attr-focus .attr-head{display:none}
body.attr-focus .app{grid-template-rows:0 0 minmax(0,1fr)}
body.attr-focus .attr-wrap{grid-template-columns:minmax(0,1fr) 0 minmax(0,1fr);grid-template-rows:minmax(0,1fr);padding:6px 8px}
body.attr-focus .attr-left,body.attr-focus .attr-vsplit{display:none}
body.attr-focus .attr-center{grid-column:1 / 3;grid-template-rows:minmax(120px,22%) 6px minmax(0,1fr) auto}
body.attr-focus .attr-right{display:none}
@media (max-width:1380px){
  .attr-wrap{--attr-left:190px;--attr-right:250px;padding:8px 10px}
  .attr-center{grid-template-rows:28px minmax(96px,25%) 6px minmax(0,1fr) auto}
}
@media (max-width:1150px){
  .attr-wrap{--attr-left:176px;grid-template-columns:var(--attr-left) 0 minmax(0,1fr) 0 0}
  .attr-vsplit{display:none}
  .attr-right{position:fixed;right:0;top:98px;bottom:0;width:300px;z-index:70;transform:translateX(102%);transition:transform .18s;box-shadow:var(--shadow-lg)}
  .attr-right.open{transform:none}
}
@media (max-height:780px){
  .attr-wrap{padding:6px 10px 8px}
  .attr-wave-wrap{padding:1px 4px 2px}
  .attr-framebar{padding:2px 6px 4px}
}
'''
    io.open(p, 'w', encoding='utf-8').write(s)
    print('style.css appended')
