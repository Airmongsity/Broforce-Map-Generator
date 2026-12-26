# BroGen · Broforce Map Generator

[下载 Windows x64 便携版](https://github.com/Airmongsity/Broforce-Map-Generator/releases/download/v0.2.0-rc.4/BroGen-0.2.0-rc.4-win-x64.zip) · [发行说明与校验文件](https://github.com/Airmongsity/Broforce-Map-Generator/releases/tag/v0.2.0-rc.4) · [桌面版构建](desktop/BUILD.md) · [MITNC-1.0](LICENSE)

Generate original Broforce levels locally. Choose a theme and seed, draw a route or use procedural layouts, inspect traversal options and export a single-level .bfc campaign. The Windows x64 app includes the offline generator and schematic preview. Extract the entire ZIP, launch BroGen.exe and find your campaigns in Levels next to the executable. The interface is in Chinese.

## 本地 Broforce 地图生成器 · 0.2.0-rc.4

在同一个工作台生成地形、背景、物件和敌人。宽度 64–384 格，高度 40–256 格，默认 100 × 60。给定种子、主题和结构后可叠加查看规划路线和静态寻路结果。支持手绘路径、同图更换布置和导出单关 .bfc。生成不调用云端模型。

支持森林、丛林、沙漠、城市、地狱和燃烧丛林六个主题。随包提供离线结构预览。完整游戏画面需要另行配置 BfcRender。静态路线用于辅助制图，实机战斗、破坏后的通行和撤离仍需在游戏里测试。

## Windows 桌面版

使用 win-x64 压缩包时，完整解压后双击 BroGen.exe。自带 Python 运行时，使用系统 WebView2，在独立窗口中预览、生成、另存为。每个种子自动保存一份 .bfc 到 BroGen.exe 同级的 Levels。点击「打开地图」可以读取多关战役。底部历史条用滚轮切图。起终点标记在「战术检查」里。桌面版保留初始布置，可自选「同图换布置」。详见[桌面使用说明](desktop/README.md)。

## 源码版快速开始

将整个文件夹解压到可写位置。使用 64 位 Python 3.13，在本目录的 PowerShell 运行

~~~powershell
$python = "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe"
if (Test-Path -LiteralPath $python) {
    & $python -m venv .venv
} else {
    py -3.13 -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -X utf8 smoke.py
.\start.cmd
~~~

首次安装依赖可能需要联网。之后双击 start.cmd 即可。也可在配好依赖的解释器中运行 python -B -X utf8 -m brogen，追加 --no-browser 只打印本机地址。工作台仅监听 127.0.0.1。请保留默认 Python 检查，勿使用 -O。

如果 Windows 启动器没有登记 3.13，可直接用已安装的 python.exe 路径创建虚拟环境。启动脚本依次查找项目 .venv、用户目录下的 Python313 和系统启动器。用其他平台或版本需要自行验证兼容性。Windows 便携包中的 SHA256SUMS.txt 记录了随包文件的摘要。

## 源码版第一张图

1. 选山地通路、森林、标准、布置 0。手动输入种子 19802，等实时草稿出现后点生成。
2. 打开「通路对照」，点击「同时显示」比较桥上和桥下的走法。清除标记后回到生成设置，用「同图换布置」换一组物件。需要开通和封口对照时可试丛林 19800。
3. 选择其他结构后可以画路线。山地模式会自行安排通路。输入相同种子、换主题会同时影响地形和物件。
4. 在成图下方点「导出 BFC」保存当前版本。下载后可以在游戏编辑器中继续制作。退出时点右上角「退出」关闭本机服务。

历史记录位于当前目录下的 phase11/saved。记录包含一组相互关联的地图、预览和元数据，请按目录整体备份。升级时另解压到新目录。工具不会安装到游戏，也不会扫描已有战役。

## 画布、出生与撤离

- 在「生成设置」中输入整数宽高。两层地形、路线和物件直接在新尺寸上规划。调整手绘尺寸时，节点随画布按比例移动。山地通路仍由程序规划。点击「同图换布置」会锁定尺寸和地形，解锁后重新规划。
- 天气可选自动、保持原状、白天、夜晚、燃烧、阴天和潮湿洞穴。自动会考虑具体关卡环境，保持原状会写入 NoChange。只设置开局天气，切换地狱传送门等事件仍可能改变天气。草稿和离线结构图不模拟光照。部分主题的非默认天气在完整渲染里很暗或有黑色天际线。
- 「起终点」显示实际出生和终点旗坐标。新图为普通战役首次进关保留 Auto 和唯一的隐形 SpawnPoint[1]。编辑器热重载、死亡后的检查点复活、联机重连有各自规则。
- 终点有一面 CheckPoint[0] 和一个 PureEvil[0]。击杀守卫、激活终点旗后撤离。普通途中旗与关底守卫分开。导出时会从 BFC 读回核对，若接应空间有遮挡，工作台提示「留意头顶」。高架和洞内有时需要先打穿楼板。旧版文件不会自动更改。
- 手绘的露天图使用同主题楼层与外墙数据。水平线决定脚下楼面，向上挖出通行空间，交叠的下层路线单独开挖。可把非山地的程序路线载入编辑器再画。系统会简化密集折线，并按新节点重新设计地图。

## 预览与限制

默认用本包绘制的结构图表示地形与主要物件。蓝色标记表示出生点，金色菱形表示规划终点，红色为敌方单位，青色为笼子或补给。部分装饰简化，视差省略。静态检查覆盖起终点绑定和路线。游戏内的撤离、敌人和动态破坏需另行试玩。详情见 RELEASE_NOTES.md 和 NOTICE.md。

已有受信任且配置完成的 BfcRender 时，可以让之后保存的地图改用完整渲染。将下面的路径换成其目录，只对当前 PowerShell 会话生效。该选项会载入该目录的 Python 代码并调用已配置的运行时。它不会替换旧记录的图片。未配置时无需此步骤。

~~~powershell
$env:BFC_RENDER_DIR = 'D:\Tools\BfcRender'
.\start.cmd
~~~

## 我们是怎么走到现在的

最初的问题很简单。给模型看足够多的人类地图，它能不能自己学会做一关 Broforce？我们先后试过几种办法，有些实验是并行做的。

**直接学格子。** 我们先把人类地图拆成前景、背景和物件三层，让模型直接学每个格子里该放什么。也试过用 VQ-VAE 把 4×4 的小块编码，再让 Transformer 学这些块怎么组合。砖墙和楼板可以很像人画的，整栋楼却经常接不上。比如梯子、梯口和上一层的地板可能分别落在三个块里。

**给地图去噪。** 我们试过在离散的前景、背景和物件上做扩散，分段扩写整关。复盘时发现，有些问题出在模型之后。我们拿一张人类地图中的 64×64 片段测试填洞程序。它只沿空格搜索，把梯子两侧和顶上的空间看成了三个小洞，分别只有 3、3、4 格。把梯子也算作可通行格，三个洞就连进了同一片 2,563 格的空间。后来我们开始把生成前后的网格逐格对照。

**把地图画成图片，再转回地图。** 另一条路线把地图编码成色块图，用 Stable Diffusion 1.5 和 LoRA 学画，再把颜色解码回游戏格子。这里遇到了信息损失。同一位置可以同时有背景、梯子和物件，而当时的编码只给它留了一种颜色。就算把输入图片原样交回来，被盖住的层也找不全了。

**先写出我们理解的规律，再让数据改权重。** 在沙漠地下室实验中，我们给两个小网络的输入赋予明确含义。一个预测下一层有多高、通向哪边，另一个预测一段楼面会留空、放守卫、出兵门还是补给。我们手写初始权重，再用原图训练输出层。预测下一层时，按相似条件直接数频次的办法在留出的样本上还略胜一筹。这两个网络留在了实验里。

**今天的程序化生成（PCG）。** 以一座横跨山坡的楼为例，程序先定通路和可用空间，再根据[真实楼层之间的关系](brogen/frames.py)选取宽度变化、错位、层高和梯口位置。二楼既要接得上一楼，也得托得住三楼。敌人和装饰的选址会参考[从地图中训练出的多棵决策树](brogen/placement.py#L50-L68)，布置完成后再检查通路。

这里还有一个很明显的限制。玩家可以从屋顶翻过去，也能沿地下室绕行，前提是生成器想到了要给这两条路留空间。模型可以学到人们常在什么样的楼面上放机枪兵，却很难凭这个决定在整座山下另开一条路。整关有哪些选择，今天仍很大程度上取决于我们写进程序的构造方法。

## 从哪里读代码

- brogen/backend.py 提供 preview、create 和 catalog，工作台和脚本共用这些入口。brogen/remix.py 负责读取选中版本、锁定双层地形并重新布置。
- brogen/models 与各模块的参数文件提供离线推断所需的权重和经验分布。brogen/trusses.py 与 brogen/ridgeline.py 处理支架和跨楼连接。brogen/encounters.py 结合主题与可用位置布置单位。
- phase5 到 phase11 是保留原模块路径的运行库，包含地形、动作、物件、路线和布局算法。只需从项目根目录启动一个工作台。
- portable_bfc.py、phase6/campaign.py 写出一张新的单关战役。portable_render.py 读取导出结果并绘图。workbench 和 phase11/index.html 提供本机界面。
- smoke.py 在临时目录执行预览、导出和记录重开，可用作修改代码后的快速检查。

## 许可和数据

项目以 [MITNC-1.0](LICENSE) 公开源码，含针对特定使用方的限制。请阅读[分发说明](NOTICE.md)和完整许可。第三方组件保留各自许可。仓库提供生成器、离线推断所需参数和 Windows 桌面宿主，原始地图及训练资料不随项目发布。
