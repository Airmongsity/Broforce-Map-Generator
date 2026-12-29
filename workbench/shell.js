'use strict'
document.body.insertAdjacentHTML('afterbegin',`
<header>
  <canvas id="horizon" aria-hidden="true" width="560" height="40"></canvas>
  <div class="brand" aria-label="BroGen Map Generator">
    <span id="logo">BROGEN</span>
    <div><b>MAP</b><b>GENERATOR</b></div>
  </div>
  <div id="mode" role="status">离线图册</div>
  <button id="language" title="术语设置" aria-label="术语设置"><i data-icon="lang"></i><span>术语设置</span></button>
  <button id="help" title="快捷键与说明" aria-label="快捷键与说明"><i data-icon="keys"></i><span>快捷键</span></button>
  <button id="stop" hidden title="退出并关闭本地服务" aria-label="退出并关闭本地服务"><i data-icon="power"></i><span>退出</span></button>
</header>

<main>
  <aside class="plate">
    <div id="tabs">
      <button id="settings" aria-controls="controls"><i data-icon="sliders"></i>生成设置</button>
      <button id="inspect" aria-controls="intel"><i data-icon="target"></i>战术检查</button>
    </div>
    <div id="controls">
      <form id="form">
        <fieldset id="options"><div id="fields">
          <div>
            <div class="label"><label for="seed">地形种子</label><button type="button" id="adopt" title="载入左侧成图的种子、结构、路线和布置">沿用当前图</button></div>
            <div class="row"><input type="number" required id="seed" step="1" min="-2147483648" max="2147483647" value="5400">
              <button type="button" id="lockSeed" aria-label="固定种子" title="手动输入种子会自动固定"><i data-icon="unlock"></i></button>
            </div>
          </div>
          <div>
            <div class="label" id="biome">地图主题</div>
            <div class="row choices" role="group" aria-labelledby="biome" id="theme">
              <button type="button" data-value="Forest" title="Forest"><canvas id="forest" width="96" height="44"></canvas><span>森林</span><i data-icon="check"></i></button>
              <button type="button" data-value="Jungle" title="Jungle"><canvas id="jungle" width="96" height="44"></canvas><span>丛林</span><i data-icon="check"></i></button>
            </div>
          </div>
          <div id="mapSettings">
            <div>
              <div class="label"><label for="width">尺寸</label><span id="sizeHint">宽 × 高</span><button id="unlockSize" hidden type="button" title="解除原地形锁定后，按新尺寸重新规划">解除锁定</button></div>
              <div class="row">
                <input type="number" required step="1" id="width" aria-label="地图宽度（格）" value="100">
                <span aria-hidden="true">×</span>
                <input type="number" required step="1" id="height" aria-label="地图高度（格）" value="60">
              </div>
            </div>
            <div>
              <label for="weather">天气</label>
              <select id="weather" title="写入战役的初始天气。草稿仅预览结构。各主题效果不同，地狱传送门出现时可能切换到夜晚。"><option value="auto">自动</option></select>
            </div>
          </div>
          <div>
            <div class="label">地图结构与路线</div>
            <div class="row">
              <input type="hidden" id="kind" value="auto">
              <button id="structure" type="button" aria-haspopup="dialog"><i id="profile" data-icon="auto"></i><span>自动选择</span><i data-icon="right"></i></button>
              <button id="sketch" type="button" aria-haspopup="dialog"><i data-icon="pen"></i><span>画路线</span></button>
            </div>
          </div>
          <div>
            <div class="label" id="force">兵力密度</div>
            <div class="row choices" id="density" role="group" aria-labelledby="force">
              <button type="button" data-value="quiet"><i data-icon="rank1"></i>稀疏</button>
              <button type="button" data-value="standard"><i data-icon="rank2"></i>标准</button>
              <button type="button" data-value="busy"><i data-icon="rank3"></i>密集</button>
            </div>
          </div>
          <div>
            <label for="variant">布置编号</label>
            <div class="row">
              <div class="step"><button type="button" id="less" aria-label="减小布置编号">−</button>
                <input type="number" id="variant" required step="1" min="0" max="2147483647" value="0">
                <button type="button" id="more" aria-label="增大布置编号">+</button>
              </div>
              <button type="button" id="remix" title="保持地形，预览下一个布置编号"><i data-icon="shuffle"></i>同图换布置</button>
            </div>
          </div>
          <div id="batchSettings">
            <div>
              <div class="label" id="quantity"><span>生成数量</span><span id="range"></span></div>
              <div class="row choices" role="group" aria-label="生成数量" id="count">
                <button type="button" data-value="1">1 张</button>
                <button type="button" data-value="4">4 张</button>
                <button type="button" data-value="12">12 张</button>
              </div>
            </div>
            <div>
              <label for="eventMode">触发器（实验）</label>
              <select id="eventMode" title="保存时按实际关卡检查。不合适时不添加触发器。">
                <option value="off">关闭</option>
                <option value="guide">终点指路</option>
                <option value="boss">BOSS 登场</option>
                <option value="trap">脚下塌陷</option>
              </select>
            </div>
          </div>
        </div></fieldset>
        <div id="actions" class="row">
          <button type="button" id="dice" aria-label="随机换图预览" title="换个随机种子，先预览不保存 (R)"><i data-icon="dice"></i></button>
          <button class="primary" id="generate" type="submit" title="完整渲染并保存 (G)"><i data-icon="bolt"></i><span>随机生成</span></button>
        </div>
        <p id="offline" hidden>双击 <b>start.cmd</b> 启动本地生成器</p>
      </form>
    </div>

    <div id="intel" hidden>
      <div id="summary"></div>
      <h2>地图标记</h2>
      <div class="row"><button id="clean">原图<kbd>0</kbd></button><button id="all">全体<kbd>D</kbd></button><button id="lines">火力<kbd>F</kbd></button></div>
      <div id="ways">
        <h2>路线检查<small>静态近似</small></h2>
        <div class="routes"><button id="plan">预设路线<kbd>P</kbd></button><button id="intact">无破坏<kbd>1</kbd></button><button id="rifle">常规射击<kbd>2</kbd></button><button id="heavy">强火力<kbd>3</kbd></button></div>
      </div>
      <h2>物件定位<small>再次点击看下一处</small></h2>
      <div id="filters"></div>
      <p id="info" aria-live="polite"></p>
    </div>
  </aside>

  <section class="plate" id="workspace" aria-label="地图预览">
    <section id="blueprint" hidden aria-label="新地图路线">
      <div class="row">
        <b id="draftBadge" role="status">草稿</b><strong id="draftSeed"></strong>
        <select id="draftBatch" aria-label="切换预览种子"></select>
        <span id="draftKind"></span><span id="draftMeta"></span>
        <div class="grow"></div><span id="draftStatus" role="status"></span>
        <button id="hideDraft" title="查看已保存的地图 (Esc)">看成图</button>
      </div>
      <div id="chart"><div class="chartGrid">
        <canvas id="relief"></canvas>
        <canvas id="renderFx" aria-hidden="true" hidden></canvas>
        <svg id="draftInk" aria-label="路线走向"></svg>
      </div></div>
      <div class="row">
        <div class="pins"><b>起点</b><b>终点</b></div>
        <button id="showUnits" title="显示或隐藏敌人、补给和检查点">兵位</button><div class="grow"></div>
        <div id="draftWays" class="row" aria-label="预览路线">
          <button data-way="plan">预设路线</button><button data-way="intact">无破坏</button>
          <button data-way="rifle">常规射击</button><button data-way="heavy">强火力</button>
        </div>
      </div>
    </section>
    <div id="toolbar">
      <i data-icon="map"></i><strong id="number"></strong><h1 id="title">地图预览</h1><span id="category"></span>
      <div class="grow"></div>
      <span id="source"></span>
      <button id="endpoints" aria-pressed="false" title="显示出生点和终点。SpawnPoint[1] 在游戏渲染中不显示角色。">起终点<span id="clearance" hidden>留意头顶</span></button>
      <div id="zoom">
        <button id="minus" aria-label="缩小" title="缩小">−</button><button id="fit" title="恢复全图 (Esc)">适应</button>
        <button id="plus" aria-label="放大" title="放大">+</button>
      </div>
      <button id="native" title="原始分辨率">1:1</button>
      <button id="expand" title="展开地图 (V)" aria-label="展开地图"><i data-icon="expand"></i></button>
    </div>
    <div id="stage">
      <div id="canvas" hidden><img id="terrain" alt="完整地图" draggable="false"><svg id="ink"></svg></div>
      <div id="empty" hidden><i data-icon="map"></i><strong>还没有地图</strong><span></span></div>
    </div>
    <div id="foot">
      <div id="versions">
        <select id="edition" aria-label="同地形布置" title="切换同一地形的不同批次"></select>
        <button id="old" title="对照旧版布置 (B)"><i data-icon="compare"></i><span>旧布置</span><kbd>B</kbd></button>
        <button id="weapon" title="WallOfGuns (W)"><i class="sprite"></i><span data-term="WallOfGuns">WallOfGuns</span><i class="switch"></i><kbd>W</kbd></button>
        <button id="reward" title="切换机甲奖励 (M)"><i class="sprite"></i><span>机甲奖励</span><i class="switch"></i><kbd>M</kbd></button>
      </div>
      <button id="eventResult" hidden><span></span></button>
      <div id="files">
        <a id="png" download title="保存完整渲染图"><i data-icon="photo"></i>PNG</a>
        <a id="record" download title="保存布置记录 .scene.json" aria-label="保存布置记录"><i data-icon="code"></i><span>记录</span></a>
        <a id="bfc" download title="导出当前预览对应的单关 BFC"><i data-icon="download"></i>导出 BFC</a>
      </div>
    </div>
  </section>

  <nav id="library" class="plate" aria-label="全部地图，最新在前">
    <div id="shelf">
      <div class="row" id="historyHeader">
        <button id="latest" title="跳到最新一张 (Home)"><i data-icon="history"></i>全部地图</button>
        <time id="when"></time><button id="resume" hidden>返回草稿</button>
      </div>
      <div class="row">
        <button id="blind" title="切换本地作者原图 (H)"><span>看原作</span><kbd>H</kbd></button>
        <div class="grow"></div>
        <button id="prev" aria-label="上一张" title="上一张 (←)"><i data-icon="left"></i></button><b id="page"></b>
        <button id="next" aria-label="下一张" title="下一张 (→)"><i data-icon="right"></i></button>
      </div>
    </div>
    <div id="strip"></div>
  </nav>
</main>
<div id="notice" hidden><span id="message" role="status"></span><button aria-label="关闭提示" id="dismiss">×</button></div>

<dialog id="structures" aria-labelledby="structureTitle">
  <div class="row"><i data-icon="map"></i><h2 id="structureTitle">选择地图结构</h2><div class="grow"></div>
    <button data-close aria-label="关闭">×</button></div>
  <div id="samples"></div>
  <button id="automatic"><i data-icon="shuffle"></i>自动选择<span>随种子切换结构</span></button>
  <p>从绿点出发，到达橙点。亮线表示不同走法。更换种子会改变地形，手绘路线会在所选地形上开路。</p>
</dialog>
<dialog id="editor" aria-labelledby="editorTitle">
  <div class="row"><i data-icon="pen"></i><h2 id="editorTitle">手绘路线</h2><span id="gridSize"></span>
    <div class="grow"></div><button id="underlay">显示当前图</button><button data-close aria-label="关闭">×</button></div>
  <p>拖动画线或依次点击加点，拖动圆点调整。沿线会铺平台、搭梯子、开通道，首尾就近落在平台上。</p>
  <div id="pad" class="chartGrid"><img id="tracing" hidden alt="" draggable="false">
    <svg id="strokes" aria-label="手绘区"></svg>
  </div>
  <div class="row" id="drawingTools">
    <div class="pins"><b>起点</b><b>终点</b></div>
    <div class="grow"></div>
    <button id="undoStroke" title="撤销上一次操作 (Ctrl+Z)">撤销</button>
    <button id="reverseStroke">反向</button><button id="clearStroke">清空</button>
  </div>
  <div class="row" id="applyTools">
    <button id="noStroke">恢复自动</button><span id="strokeStatus" role="status"></span>
    <div class="grow"></div><button id="applyStroke">使用路线</button>
  </div>
</dialog>
<dialog id="guide" aria-labelledby="guide-title">
  <div class="row"><i data-icon="keys"></i><h2 id="guide-title">操作与快捷键</h2><div class="grow"></div><button id="close" aria-label="关闭">×</button></div>
  <dl>
    <dt>R / G</dt><dd>随机换图预览 / 完整生成并保存</dd>
    <dt>滚轮 / 拖动</dt><dd>缩放 / 平移，点击放大或还原</dd>
    <dt>← →</dt><dd>按时间切换地图</dd>
    <dt>V / Esc</dt><dd>展开地图 / 还原视图</dd>
    <dt>B / W / M</dt><dd>旧布置 / <span data-term="WallOfGuns">WallOfGuns</span> / 机甲奖励</dd>
    <dt>D / F / 0</dt><dd>战斗物件 / 火力方向 / 清除标记</dd>
    <dt>P / 1 / 2 / 3</dt><dd>预设 / 无破坏 / 常规射击 / 强火力</dd>
  </dl>
  <p>「画路线」支持连笔或逐点绘制，可拖动节点或按 Ctrl+Z 撤销。首尾标记为出生点和目标，竖梯附近会就近留出落脚处。按 P 查看实际铺设的路线，按 1 查看寻路器找到的走法。</p>
  <p>调整设置后，点「生成此图」保存。改变地图尺寸会按比例移动手绘节点。天气写入导出文件，结构图不模拟游戏光照。开启自动换种时，成图后再点生成会换新种子。手动输入种子会固定它。</p>
  <p>按 Esc 看历史图，点「返回草稿」接着改。「沿用当前图」载入历史图的参数，「同图换布置」保留地形并重排物件和敌人。按 Home 回到最新地图。</p>
  <p>触发器（实验）在保存时按每张图单独判断。终点指路会提示反向或折返等路线的终点，BOSS 登场会在接近已有小 Boss 时移镜，脚下塌陷会在踩入指定区域时破坏地形。条件不符时保留原图。点击成图下方的触发器状态查看说明。</p>
  <p>生成结果自动保存在历史记录里。导出的 BFC 供编辑器继续制作，不含胜利或撤离触发器。路线与射界为静态估计，预览不会执行触发器。</p>
</dialog>
<dialog id="terms" aria-labelledby="terms-title">
  <div class="row"><i data-icon="lang"></i><h2 id="terms-title">术语设置</h2><div class="grow"></div><button id="cancelTerms" aria-label="关闭">×</button></div>
  <p>按类别选择显示方式。原文使用地图编辑器里的名称，中文为辅助说明。导出的文件保持原样。</p>
  <div id="termChoices"></div>
  <div id="termError" role="alert"></div>
  <div class="row"><button id="defaults">恢复默认</button><div class="grow"></div><button id="saveTerms">保存设置</button></div>
</dialog>
`)
