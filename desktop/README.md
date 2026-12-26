# BroGen　Windows x64　0.2.0 RC4

完整解压后双击 **BroGen.exe**。保留旁边的 DLL、app 和 runtime 目录。使用 Windows 的 .NET Framework 4.8、Microsoft Edge WebView2 Runtime 和自带的 Python 运行组件。无需安装 Python、打开浏览器或连接账号。窗口启动时会启动一个只监听本机回环地址的生成进程，关闭窗口后一起退出。保存期间关闭会等待当前任务完成。

规划时地图上会有一道青色扫描线。渲染开始时转为金色，沿地形边缘点亮。扫描会循环，画面完成后自动停止。开启系统的减少动态效果设置后，只显示文字状态。

## 地图目录

宽 64–384 格，高 40–256 格。超过上限自动取上限。输入过小的数字或小数，按回车或离开输入框会取最近的合法整数，留空恢复原值。点一次生成，每个种子自动在 **BroGen.exe 同级的 Levels 文件夹** 写一份 .bfc。同名时自动编号，生成结果与游戏内的战役标题相对应。草稿不会写入游戏目录。「打开 Levels」可直接查看文件，PNG 和 JSON 仍可单独保存。

要让 Broforce 直接读取新地图，可将解压得到的 BroGen 文件夹**里的内容**放到 Broforce_beta.exe 同级，使两个程序共用已有的 Levels。保留所有已有文件。仅移动 BroGen.exe 会缺少运行组件。单独放在其他目录也能使用，输出会留在该目录的 Levels。

「打开地图」列出 Levels 中的战役，可以选关。生成记录完整的地图会打开工作台。其他战役、在游戏里编辑过的 BFC 和缺失记录的地图支持只读预览。预览读取上限为解压后 16 MiB，地图上限为 384 × 256 格。外部战役按需渲染，未覆盖所有旧模组和主题。底部历史条按滚轮切换本机生成的地图。

地表图直接保留初始敌人布置。需要另一个布置时，点「同图换布置」再生成，会写新文件。起终点在「战术检查」中，地图参数可悬停种子查看。

## 本机数据

默认在 %LOCALAPPDATA%\BroGen\workspace 缓存生成记录、路线、预览和工作文件，退出重开按 Levels 里的实际文件核对。备份战役请复制 Levels，保留生成记录还需备份工作目录。诊断日志在 %LOCALAPPDATA%\BroGen\engine.log。工作目录可由 BroGen.exe 同级的 workspace.path 指定。这个文件和 renderer.path 都是单行 UTF-8 路径。

默认使用随包离线结构图。需要完整游戏画面时，在 BroGen.exe 旁建 renderer.path，写一行本机已配置好的可信 BfcRender 目录，或预先设置 BFC_RENDER_DIR。渲染器会在本机运行该目录的代码。程序复用原有固定运行时。不要把游戏文件复制到此包。移动到其他机器时不要带上本机专用的 .path 文件。

项目采用 MITNC-1.0，详见仓库或便携包根目录的 LICENSE。随包组件的许可见 runtime/LICENSE.txt、runtime/licenses 和 notices。
