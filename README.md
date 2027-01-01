<div align="center">
  <img src="docs/icon.png" width="88" height="88" alt="A7R5 Toolbox" />
  <h1>A7R5 Toolbox</h1>
  <p><strong>Sony A7R V 的 Windows 工作台 · 首次准备、固件生成、24 槽滤镜与自定义快门声</strong><br />
  Set up your Sony A7R V, build firmware, arrange 24 filter slots and edit shutter sounds.</p>
  <p>
    <a href="https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.15"><img src="docs/toolbox.svg" alt="Toolbox v0.9.15 试用版" /></a>
    <img src="docs/windows.svg" alt="Windows 10 / 11 x64" />
    <img src="docs/ui.svg" alt="WinUI 3" />
    <a href="LICENSE"><img src="docs/license.svg" alt="PolyForm Noncommercial 1.0.0" /></a>
  </p>
  <p><a href="https://github.com/Aestate/A7R5-Toolbox/releases/download/v0.9.15/A7R5-Toolbox-0.9.15-Windows-x64-Portable.zip"><strong>下载 Windows 便携版 · Download ZIP</strong></a>　·　<a href="https://github.com/Aestate/A7R5-Toolbox/releases/download/v0.9.15/SHA256SUMS.txt">SHA-256</a>　·　<a href="https://github.com/Aestate/A7R5-Toolbox/releases">历史版本</a></p>
  <p><a href="#start">快速上手</a>　·　<a href="docs/guide.md">使用指南</a>　·　<a href="#notes">研究笔记</a>　·　<a href="#credits">致谢</a>　·　<a href="#english">English</a></p>
</div>

## 0.9.15 试用版更新

**0.9.15 修复退出服务模式后误判“USB位置变化/恢复失败”。** 部分 USB 3 口上，普通/服务身份（0E0A/0336）在端口 24，退出服务时的过渡身份（096F）短暂出现在同一物理接口的配对端口 9。旧恢复检查一看到 `location_id` 不同就报“本次检查期间USB位置变化”，不再等待普通口恢复；即使备份、清理和 STOP 已完成，也会被判失败。0.9.15 只允许 096F 过渡身份使用配对端口；最终普通 0E0A 仍必须回到原端口，媒体/驱动基线也必须一致。

0.9.14 的驱动准备后机型识别、0.9.13 的读卡器提示、0.9.12 的写后超时误报修复、0.9.11 的 0336 服务接口、0.9.10 的认证读取、0.9.9 的 Pipe 容错、0.9.8 的 `driver_setup` 导入和 0.9.7 的旧任务/安装反馈修复全部继续包含。**没有改相机固件、WinUSB 安装命令、写卡或写入逻辑。**

**从 0.9.12–0.9.14 换到 0.9.15，不用重刷相机，也不用重做首次准备。** 如果上一次备份/清理/首次准备已经完成、只是退出恢复检查判失败，换 0.9.15 后按「恢复引导」确认相机正常即可；不要重复写入。

> [!NOTE]
> 0.9.15 只修退出服务模式的配对端口恢复。若备份在**读取中途**（如 `native-output`、分区块）出现 `USBTimeoutError`，那属于传输中断，仍需 `backup/session-result.json` 判断链路/相机端问题，不能当备份成功。

| 你的情况 | 选择工具箱 |
| --- | --- |
| 想使用最新修复（含配对端口恢复等待） | [0.9.15 试用版](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.15) |
| 想继续使用上一版，等新版稳定后再升级 | [0.9.6 R5 试用版](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.6) |
| 已经在用 4.48，想沿用上一版简中界面 | [0.9.5](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.5) |
| 想保留 4.44 的功能和原来的滤镜库 | [0.8.11 经典版](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.8.11) |

> [!IMPORTANT]
> 0.9.15 为试用版。已收到机主与多位用户反馈驱动准备、备份和首次安装成功；不同 Windows/相机环境的长尾表现仍在收集。首次准备会写入机身，请先备份并保持供电稳定；一次只连接一台相机，检查后不要换机或换 USB 口。

## 0.9.5 更新 · 4.48 功能包

- **FL2 / FL3**　修复取景画面与 JPEG 成片花屏的问题。
- **快门声**　修复自定义声与原声混播、漏声和切换时偶尔无法重选的问题。
- **画幅标记**　画幅外保持黑色，画幅内的构图遮罩可调 16 档透明度。标记与画幅同一比例时，只保留边框和黑边。

<table>
  <tr>
    <td align="center" width="50%"><a href="docs/library.png"><img src="docs/library.png" width="460" alt="滤镜库左侧为 F01 到 F24，右侧按品牌和风格筛选配方" /></a><br /><sub><b>滤镜库 · Filter library</b></sub></td>
    <td align="center" width="50%"><a href="docs/shutter.png"><img src="docs/shutter.png" width="460" alt="快门声音页面，可导入 WAV 或 R5S，剪裁和试听后导出" /></a><br /><sub><b>快门声音 · Shutter sounds</b></sub></td>
  </tr>
</table>
<p align="center"><sub>截图来自 0.9.4，点击可放大。快门声支持范围见<a href="docs/guide.md#sounds">使用指南</a>。</sub></p>

<a id="start"></a>

## 快速上手

下载完整 ZIP，解压到新的本地文件夹，双击 `A7R5 Toolbox.exe`。**无需先装旧版，也不用另下首次安装组件。** 只想试试滤镜和声音，可以先不接相机。

| 你的情况 | 从这里开始 |
| --- | --- |
| 第一次使用，机身是原厂 4.00 | 先读[首次准备与备份](docs/guide.md#setup)。Windows 版已包含大葱 v1.0 组件，无需 Linux 或虚拟机。 |
| 已用旧版完成首次准备 | 无需重做。若弹出询问，选择「已完成首次安装」。[从 4.44 或 4.47 升级](docs/guide.md#upgrade) |
| 想生成固件 | 在「固件 → 生成固件」选择 A7R V 4.00 和 A7CR 2.01 两份官方文件。支持标准编号、自动递增和自定义编号。[文件与编号](docs/guide.md#firmware) |
| 只想整理滤镜或声音 | 直接打开「滤镜」或「声音」，可独立导出 `R5NATIVE.BIN` 或 `.R5S`。 |

> [!WARNING]
> 标准方案日常更新只用 **4.48 功能包（main）**。**4.50（rescue）** 仅用于恢复 4.44 的功能，两包不要连续安装。旧版也有名为 4.48 的备用包，请先[核对用途和文件](docs/guide.md#packages)。
>
> 请保留本机备份。自定义固件可能导致相机无法启动，备用包无法保证恢复或还原原厂系统。A7CR 文件仅作素材，切勿装入 A7R V。

## 功能一览

| 功能 | 能做什么 |
| --- | --- |
| Windows安装 | 在 Windows 上完成固件的首次安装，安装后可直接刷写 rea 或 custom 固件 |
| 主体识别 | 在 Auto 中选择参与识别的主体类别，支持半按追踪和眼部对焦。 |
| 画幅与构图 | 提供 17∶6、65∶24（XPan）、5∶4、7∶6 等画幅。网格跟随裁切区域，构图标记可单独设置。 |
| [机内滤镜](docs/guide.md#filters) | 拖放编排 F01–F24。新版目录含 248 款 REA 配方和两款本地拟合的 HNCS-C2、HNCS-F2，可同步旧草稿并调整 v6 高光参数。 |
| [快门声音](docs/guide.md#sounds) | 导入 WAV 或 R5S，剪取最多 2 秒，试听原音和编码结果，导出十档音量。 |
| A 口镜头 | 调整 LA-EA5 转接时的视频对焦选项，实际支持取决于镜头和拍摄模式。 |
| 机身记录 | 按机身保存版本和生成批次，核对文件用途，遇到中断可查看恢复引导。 |

<a id="notes"></a>

## 研究笔记

为什么取景已经是宽幅，照片却仍是 3∶2？为什么 Auto 能追到人眼，却认不出鸟？[研究笔记](docs/research/README.md) 记录了当时的现象、验证方法和失败案例。

[主体识别与移植](docs/research/porting.md) · [固件空间](docs/research/capacity.md) · [宽幅取景](docs/research/aspect.md) · [FL2 / FL3](docs/research/looks.md) · [24 槽滤镜](docs/research/filters.md) · [A 口对焦](docs/research/a-mount.md)

<details>
<summary><strong>与 REA 4.31 的历史功能对照 · Historical comparison</strong></summary>

下表对照 [REA 4.31 存档](https://github.com/Liwenru88/a7r5-rea/tree/4e8301068cc792545cca92bd1964d2ebf69ec47e)，仅反映这个版本的差异。

| 功能 | A7R5 Toolbox 0.9.5 | REA 4.31 |
| --- | --- | --- |
| 主体识别 | Auto 可在所选类别间自动识别 | 手动指定识别对象 |
| 画幅 | 17∶6、65∶24、5∶4、7∶6 等，支持构图遮罩 | 六档自定义 JPEG / HEIF 画幅 |
| 滤镜 | 24 槽拖放编排、旧草稿同步、v6 高光微调 | 24 槽、精选配方和 Color Lab |
| 转接镜头 | LA-EA5 视频对焦选项 | 转接镜头对焦兼容处理 |
| 桌面工具 | Windows x64 便携版 | Apple Silicon Mac 客户端与构建脚本 |

</details>

<a id="english"></a>

## English

[Download for Windows x64](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.15) · [Build from source](docs/build.md) · [Credits](#credits)

**[0.9.15 is a trial release](https://github.com/Aestate/A7R5-Toolbox/releases/tag/v0.9.15)**. It fixes recovery after the service exit on USB 3 ports where the ordinary/service identity (0E0A/0336) is on port 24 and the short-lived transition identity 096F appears on its paired port 9 of the same physical socket. The old check aborted with "USB location changed" before ordinary MSC returned. 0.9.15 allows only the 096F transition identity to differ; the final ordinary 0E0A must still match the baseline port, media and drivers. It includes the 0.9.14 model recognition fix and all earlier driver, task and UI fixes. No camera firmware, WinUSB install command, card-write or write logic change. A backup timeout in the middle of a transfer (for example native-output) is not fixed by this and still needs its session log to distinguish USB/camera-side stall from our transfer layer.

Extract the full ZIP to a new folder and open `A7R5 Toolbox.exe`. The first-install component is included. If you already completed setup with an earlier Toolbox, skip it. You can edit filters and sounds offline with the camera disconnected.

**Version 0.9.5** builds firmware 4.48 with fixes for FL2/FL3 corruption in live view and JPEGs, overlapping or missing shutter sounds, and framing mask opacity. These fixes passed offline checks and still need camera testing.

Use **main 4.48** for a standard update. Keep **rescue 4.50** separate. It restores the 4.44 feature set. Older bundles also used 4.48 for a rescue file, so check the file's role first. Keep the camera's own backup. Custom firmware can prevent startup, and recovery is not guaranteed. Never install the A7CR input on an A7R V.

<a id="credits"></a>

## 致谢 / Acknowledgements

特别感谢 **大葱蘸大酱** 和 **Wenru Li** 为首次安装、固件生成和机内滤镜打下基础。也感谢分享配方、记录实验和反馈实拍问题的每一位贡献者。

Thank you to the developers, photographers and testers who shared their code, presets and camera results.

| 作者与项目 · Project | 贡献 · Contribution |
| --- | --- |
| [大葱蘸大酱 · DaCongJiang](https://github.com/DaCongJiang) · [A7R5 Studio v1.0](https://github.com/DaCongJiang/dacong-a7r5/tree/v1.0) | 首次安装引擎、更新器备份与读回。First-install engine, backup and readback. |
| [Wenru Li · Liwenru88](https://github.com/Liwenru88) · [a7r5-rea](https://github.com/Liwenru88/a7r5-rea) | 固件容器、文件系统、图标编码、画幅和滤镜基础，初始 24 槽与[新版配方目录](https://github.com/Liwenru88/a7r5-rea/tree/7e5695a5df9db92d1940f2f2656100e888697b89/sony-r5-colorlab/filters)。Firmware tools, crops, icons and presets. |
| [Michael · Hearts-Ace](https://github.com/Hearts-Ace) · [sony-a7r5-custom-firmware](https://github.com/Hearts-Ace/sony-a7r5-custom-firmware) · [sony-r5-colorlab](THIRD_PARTY.md#滤镜配方) | R5 画幅与色彩研究、经 REA 引入的组件和 142 款 ColorLab 配方。Crop and color research, components via REA and 142 presets. |
| [Fishvivfish](https://github.com/fishvivfish) · [HNCS-Lightroom](https://github.com/fishvivfish/HNCS-Lightroom) | 两款本地 HNCS 实验配方的拟合参考。Reference for the two local HNCS approximations. |

### 研究参考 / Research references

- **Erlla** · [sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware) — JPEG 主副图处理和 Windows 安装中断后的任务衔接。
- **lzh2016** · [a7cr-fl23-research](https://github.com/lzh2016zzz/a7cr-fl23-research) — A7CR 的 FL2 / FL3 参数与状态研究。
- **OsmotischeEnte** · [a7r5-openpano](https://github.com/OsmoticDuck/a7r5-openpano) — 宽幅取景、对焦点与追踪行为对照。
- **QAQLeonard** · [a7c2-tools](https://github.com/QAQLeonard/a7c2-tools) — A7C II 滤镜和色彩参数研究，旧项目名为 a7c2-fl23-research。
- **ma1co** · [fwtool.py](https://github.com/ma1co/fwtool.py) 与 **David Buchanan** · [fwtool.py](https://github.com/DavidBuchanan314/fwtool.py)、[ILCE-7M4-RE](https://github.com/DavidBuchanan314/ILCE-7M4-RE) — 上游项目参考的固件格式、引导与存储研究。

## 源码与许可 / Source and licenses

[构建说明](docs/build.md) · [生成核心](core/README.md) · [维护说明](core/MAINTAINERS.md) · [第三方声明](THIRD_PARTY.md) · [核心来源](core/THIRD_PARTY.md) · [上游声明](core/licenses/native12/THIRD_PARTY_NOTICES.md)

本项目与 Sony 无隶属关系。前端与生成核心的原创部分采用 [PolyForm Noncommercial 1.0.0](LICENSE)，仅供非商业使用。独立的 [InstallBackend](InstallBackend/README.md) 采用 GPL-3.0-only。第三方组件、配方和素材沿用各自许可。仓库不提供索尼原厂固件或可直接安装的 DAT。

Independent project, unaffiliated with Sony. The original frontend and core use PolyForm Noncommercial 1.0.0. The separate installation backend uses GPL-3.0-only. Third-party terms apply.
