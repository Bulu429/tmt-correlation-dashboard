"""Inject Tab 0 (Executive Summary & Navigation Guide) as the first, default-active tab
in tmt_correlation_2023_2026_full_1062.html, with one-click jump buttons to supporting tabs.
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
HTML_OUT = BASE_DIR / "tmt_correlation_2023_2026_full_1062.html"


def main():
    html = HTML_OUT.read_text(encoding="utf-8")

    # Remove 'active' from t1 button and t1 section so t0 becomes the default landing tab
    html = html.replace(
        '<button class="tab-btn active" data-tab="t1">',
        '<button class="tab-btn active" data-tab="t0">0. 核心结论与导览</button>\n    <button class="tab-btn" data-tab="t1">',
        1,
    )
    html = html.replace('<section id="t1" class="panel active">', '<section id="t1" class="panel">', 1)

    extra_css = """
  .sum-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 14px; margin-bottom: 16px; }
  @media (max-width: 980px) { .sum-grid { grid-template-columns: 1fr; } }
  .sum-card { background: #fff; border: 1px solid var(--border); border-left: 4px solid var(--primary); border-radius: 10px; padding: 15px 17px; box-shadow: var(--shadow); display: flex; flex-direction: column; justify-content: space-between; }
  .sum-card.warn { border-left-color: #dc2626; }
  .sum-card.hedge { border-left-color: #0f766e; }
  .sum-card.capw { border-left-color: #7c3aed; }
  .sum-card.timing { border-left-color: #d97706; }
  .sum-num { display: inline-block; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: var(--primary-soft); color: var(--primary); margin-bottom: 6px; }
  .sum-card.warn .sum-num { background: #fef2f2; color: #dc2626; }
  .sum-card.hedge .sum-num { background: #f0fdfa; color: #0f766e; }
  .sum-card.capw .sum-num { background: #f5f3ff; color: #7c3aed; }
  .sum-card.timing .sum-num { background: #fffbeb; color: #b45309; }
  .sum-card h3 { margin: 0 0 8px; font-size: 14.5px; line-height: 1.4; }
  .sum-card p { margin: 0 0 10px; font-size: 12.5px; color: #334155; line-height: 1.65; }
  .jump-bar { display: flex; flex-wrap: wrap; gap: 6px; padding-top: 8px; border-top: 1px dashed var(--border); }
  .jump-btn { border: 1px solid #bfdbfe; background: #eff6ff; color: #1e40af; padding: 4px 10px; border-radius: 6px; font-size: 11.5px; font-weight: 600; cursor: pointer; transition: .15s; }
  .jump-btn:hover { background: #1e40af; color: #fff; border-color: #1e40af; }
  .nav-tbl td { font-size: 12.5px; }
"""
    html = html.replace("</style>", extra_css + "</style>", 1)

    tab0_html = """  <!-- TAB 0: EXECUTIVE SUMMARY -->
  <section id="t0" class="panel active">
    <div class="card" style="background:linear-gradient(135deg,#f8fafc 0%,#eff6ff 100%);border-color:#bfdbfe;">
      <h2>研究全景与方法论说明（2023-01 至 2026-12 · 100% Wind 官方复权数据）</h2>
      <p style="margin:6px 0 0;font-size:12.5px;color:#334155;line-height:1.7;">
        本研究基于 <b>1,062 只全量 TMT 标的</b>（原日频科技池 321 只 + 全 A 申万电子/通信/计算机非 ST 741 只）及 <b>31 个非 TMT 申万行业/风格宽基指数</b>，采用 2023–2026 共 <b>200 个有效交易周</b>的 Wind 复权周收益率，同时完成了<b>「池内去 Beta vs 外部万得全 A 去 Beta」</b>与<b>「等权 vs 动态市值加权」</b>两组交叉验证，用于回答三个核心投研问题：<b>① 科技股里谁和谁是一伙的（防假分散）？② 谁能真正对冲硬科技回撤？③ 当下（2026-12）处于什么轮动位置？</b>
      </p>
    </div>

    <div class="sum-grid">
      <div class="sum-card">
        <div>
          <span class="sum-num">结论 1 · 结构与防假分散</span>
          <h3>全量 TMT 自然收敛为「8 大阵营 / 24 细分」，跨板块警惕隐性重仓</h3>
          <p>纯股价聚类（不依赖行业标签）把 1,062 只 TMT 清晰拆为 <b>7 个基本面主线阵营（M1–M7）+ 1 个风格长尾池（M8）</b>，多拆出互联网金融IT（F1, +0.474）、北交所科技（F3）、中小PCB（F4）、光刻胶（F9）、银行IT（F10）、算力租赁IDC（F12）、商业航天（F13）等 12 个细分赛道。<br>
          <b>假分散警示：</b><code>M2</code>（国产设备制造）与 <code>M3</code>（设计/算力芯片）剔除全 A 后相关性仍达 <b>+0.798</b>（市值加权 +0.674）；跨行业中<b>机械设备（原始 +0.868、去全A +0.421）</b>与<b>国防军工（+0.727）</b>也与硬科技同涨同跌。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t1')">→ Tab 1：8大阵营与24细分</button>
          <button class="jump-btn" onclick="switchTab('t3')">→ Tab 3：相关性热力图</button>
          <button class="jump-btn" onclick="switchTab('t4')">→ Tab 4：1,062只个股查询</button>
        </div>
      </div>

      <div class="sum-card warn">
        <div>
          <span class="sum-num">结论 2 · 打破“硬切软对冲”幻觉</span>
          <h3>M1/2/3 与 M4 软件只是池内相对跷跷板，剔除大盘后相互独立</h3>
          <p>以全 TMT 均值去 Beta 时，<code>M1/M2</code> 与 <code>M4</code> 看似呈 <b>-0.67 ~ -0.73</b> 强负相关（4/4年负），但这源于池内权重均值约束；换成外部基准<b>万得全 A（881001.WI）</b>去 Beta 后，<code>M1/M2</code> 与 <code>M4</code> 的真实相关性骤降至 <b>+0.04 ~ +0.08</b>（市值加权下更是精确归零 <b>-0.023 / +0.004</b>）。<br>
          <b>实测证伪：</b>硬科技周跌 &gt;3% 的 49 周里，<code>M4</code> 平均照样跌 <b>-4.02%</b>、收红胜率仅 <b>10.2%</b>。买 <code>M4</code> 只能博相对少跌或看自身催化，<b>不能当绝对收益对冲</b>。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t2')">→ Tab 2：池内相对跷跷板</button>
          <button class="jump-btn" onclick="switchTab('t6')">→ Tab 6：全A去Beta真实矩阵</button>
        </div>
      </div>

      <div class="sum-card hedge">
        <div>
          <span class="sum-num">结论 3 · 真正的硬科技对冲梯队</span>
          <h3>银行是全市场唯一连续 4 年真逆势对冲；2026 年「银行 + 食饮 + 红利」保护极强</h3>
          <p>过去 4 年 49 个硬科技大跌周（&lt;-3%），全市场 28 个行业几乎普跌，唯独<b>银行（801780.SI）</b>连原始相关都为负（<b>-0.148</b>，去全A <b>-0.525</b>），大跌周均逆势上涨 <b>+0.61%</b>、胜率 <b>55.1%</b>；中证红利（-0.12%）、煤炭（-0.20%）接近保本。<br>
          <b>2026 年跷跷板显著加剧：</b>今年硬科技跌 &gt;2% 的 14 周里（硬科技均跌 -7.70%），<b>银行（+2.00%, 胜率85.7%）</b>与<b>食品饮料（+1.62%, 85.7%）</b>逆势大涨最稳，其次煤炭（+1.10%）、中证红利（+0.82%）、交运（+0.46%）。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t6')">→ Tab 6：全市场31行业对冲排行</button>
          <button class="jump-btn" onclick="switchTab('t7')">→ Tab 7：情景 A &amp; 情景 D（2026）</button>
        </div>
      </div>

      <div class="sum-card hedge">
        <div>
          <span class="sum-num">结论 4 · 区分两类硬科技回调</span>
          <h3>大盘同跌靠降仓/银行红利；纯风格切换周「非银 + M5 券商IT」弹性最大</h3>
          <p>硬科技大跌周里大部分伴随大盘系统性杀跌，此时股票资产几乎无解，最有效是降权益仓位或切银行/红利。<br>
          但在<b>大盘稳住（全A &gt;-0.5%）、唯独硬科技跌 &gt;2%</b>的 11 个纯风格切换周里，资金承接弹性最高的是<b>非银金融（周均 +3.48%, 胜率100%）</b>、<b>银行（+2.48%, 90.9%）</b>、<b>中证红利（+2.47%, 100%）</b>、<b>石油石化（+2.34%）</b>；TMT 内部唯一吃肉的是随非银联动的 <b>M5 互联网金融/券商IT（+2.20%, 63.6%）</b>。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t7')">→ Tab 7：切换至「情景 C：纯风格切换」</button>
        </div>
      </div>

      <div class="sum-card capw">
        <div>
          <span class="sum-num">结论 5 · 市值加权揭示龙头真相</span>
          <h3>等权掩盖了大小盘剧烈分化：M1 龙头深调、M2 龙头领涨、M4/M6 白马四年滞涨</h3>
          <p>加入动态市值加权后，机构真实体感与等权差异巨大：<b>M1 海外算力</b> 26YTD 等权 +26.3% 但<b>市值加权 -7.2%</b>（差 33.5pct，大龙头深调）；<b>M2 国产半导体设备制造</b>是真大龙头领涨（市值加权 YTD <b>+26.2%</b>、近4周 <b>+9.1%</b>）；<b>M4 软件</b>与 <b>M6 消费电子</b>大白马四年市值加权累计分别为 <b>-3.4% / -3.3%</b>。<br>
          此外，市值加权下 <code>M1</code> 与 <code>M2</code> 龙头间的去全 A 相关从等权 +0.535 降至 <b>+0.273</b>，买两边大龙头比买小票分散得多。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t8')">→ Tab 8：市值加权 vs 等权全景对比</button>
        </div>
      </div>

      <div class="sum-card timing">
        <div>
          <span class="sum-num">结论 6 · 当下（2026-12）交易位置</span>
          <h3>处于「硬科技深调反抽 + 软件内部分化」窗口，切 M4 需精选子赛道</h3>
          <p><code>M4 ÷ 硬科技</code> 4 年长周期比值虽仍在底部（13.5% 分位），但近 12 周因 <code>M1</code> 深跌 -32.5%（距 52 周高点已回撤 -46.9%），第一波“硬跌软抗跌”已走过一轮（26 年内分位回到 55.1%）。<br>
          近 4 周 <code>M1/M2</code> 龙头反抽（+5.3% / +9.1%），<code>M4</code> 内部则剧烈分化：真正走出右侧承接的是 <b>F10 银行IT（+12.0%）</b>与 <b>F12 算力租赁IDC（+6.0%）</b>，而 <b>F7 AI SaaS（-9.9%）</b>仍在阴跌，切软件不能一刀切。</p>
        </div>
        <div class="jump-bar">
          <button class="jump-btn" onclick="switchTab('t5')">→ Tab 5：8大阵营走势与高低切监控</button>
          <button class="jump-btn" onclick="switchTab('t8')">→ Tab 8：市值加权净值曲线</button>
        </div>
      </div>
    </div>

    <div class="card">
      <h2>全看板 8 个数据标签页阅读导览</h2>
      <table class="nav-tbl">
        <thead><tr><th>标签页</th><th>核心回答的问题</th><th>适用场景</th><th>直达</th></tr></thead>
        <tbody>
          <tr><td><b>Tab 1 · 强相关分组</b></td><td>1,062 只 TMT 怎么归类为 8 大阵营与 24 个细分抱团集群？</td><td>排查持仓隐性重仓、看清新增 12 个池外细分赛道</td><td><button class="jump-btn" onclick="switchTab('t1')">打开 Tab 1</button></td></tr>
          <tr><td><b>Tab 2 · 负相关跷跷板</b></td><td>剔除全 TMT Beta 后，池内哪两个阵营/个股相对收益最跷跷板？</td><td>科技池内部相对收益轮动（如硬科技 vs 软件）</td><td><button class="jump-btn" onclick="switchTab('t2')">打开 Tab 2</button></td></tr>
          <tr><td><b>Tab 3 · 相关性热力图</b></td><td>8×8 大阵营与 24×24 细分集群的两两相关全景矩阵</td><td>一屏俯瞰板块亲疏关系</td><td><button class="jump-btn" onclick="switchTab('t3')">打开 Tab 3</button></td></tr>
          <tr><td><b>Tab 4 · 1,062只个股查询</b></td><td>任意单只科技股的 Top 12 同涨同伙与 Top 12 反向标的</td><td>单票调研、找替代标的或配对标的</td><td><button class="jump-btn" onclick="switchTab('t4')">打开 Tab 4</button></td></tr>
          <tr><td><b>Tab 5 · 走势与高低切监控</b></td><td>8 大阵营 2026 YTD、近 4/12 周动量及 M4 相对硬科技 4 年分位</td><td>判断当下轮动位置与 M4 内部子赛道强弱</td><td><button class="jump-btn" onclick="switchTab('t5')">打开 Tab 5</button></td></tr>
          <tr><td><b>Tab 6 · 跨行业对冲（全A去Beta）</b></td><td>剔除外部大盘（万得全A）后，全市场 31 行业谁真能对冲硬科技？</td><td>跨行业哑铃配置（银行/红利/食饮/煤炭）与排查假分散</td><td><button class="jump-btn" onclick="switchTab('t6')">打开 Tab 6</button></td></tr>
          <tr><td><b>Tab 7 · 回调情景检验（跌&gt;2%）</b></td><td>硬科技周跌 &gt;2% / 温和回调 / 纯风格切换 / 2026 年内，谁真收红？</td><td>检验左尾胜率、区分系统性大跌 vs 纯风格切换</td><td><button class="jump-btn" onclick="switchTab('t7')">打开 Tab 7</button></td></tr>
          <tr><td><b>Tab 8 · 市值加权 vs 等权</b></td><td>按机构龙头视角（动态市值加权）重算后，哪些结论变了、哪些稳健？</td><td>对比大龙头与中小盘分化、核验机构实盘口径</td><td><button class="jump-btn" onclick="switchTab('t8')">打开 Tab 8</button></td></tr>
        </tbody>
      </table>
    </div>
  </section>

"""

    html = html.replace('  <!-- TAB 1 -->', tab0_html + '  <!-- TAB 1 -->', 1)

    switch_fn = """
function switchTab(tabId) {
  document.querySelectorAll('.tab-btn').forEach(x => x.classList.toggle('active', x.dataset.tab === tabId));
  document.querySelectorAll('.panel').forEach(x => x.classList.toggle('active', x.id === tabId));
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
"""
    html = html.replace("document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {",
                        switch_fn + "document.querySelectorAll('.tab-btn').forEach(b => b.addEventListener('click', () => {", 1)

    HTML_OUT.write_text(html, encoding="utf-8")
    print(f"Injected Tab 0 Executive Summary as default landing tab into {HTML_OUT} ({len(html)/1024:.1f} KB)")


if __name__ == "__main__":
    main()
