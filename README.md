# 《四边形牛仔》简体中文汉化工程

[下载汉化补丁与安装说明](https://github.com/zfyu222/quadrilateral-cowboy-hanhua/releases/)

## 游戏简介

这是一款复古赛博朋克题材的第一人称解谜冒险游戏。玩家携带便携电脑、遥控机器人等设备潜入目标场所，通过输入游戏内指令操控门禁和监控设备，规划路线并完成委托。[Steam 商店](https://store.steampowered.com/app/240440/)

## 工程文件

- [常规文本译文](quadrilateral-cowboy_text_translated.csv)和[资源位置映射](mappings/quadrilateral-cowboy_text.mapping.json)用于重建文本覆盖包。
- [贴图译文](quadrilateral-cowboy_images_text_translated.csv)和[贴图位置映射](mappings/quadrilateral-cowboy_images_text.mapping.json)用于核对图片文字及其原始资源路径。v1.1 合入 661 张贴图中的 2,846 处文字。
- [视频字幕原文、译文及时间轴](TranslateFiles/video-text/)包含 41 条字幕记录，在 6 段视频中合计触发 47 处字幕。
- 贴图补录覆盖[场景标牌](TranslateFiles/image-text-supplement/)、[图纸](TranslateFiles/image-text-diagrams/)、[纸质资料](TranslateFiles/image-text-remaining/)、[航天表格](TranslateFiles/image-text-reference-tables/)、[图表标题](TranslateFiles/image-text-reference-title/)及[图集复查](TranslateFiles/image-text-final-audit/)。
- [引擎构建](engine/README.md)提供上游提交、中文适配源码和依赖说明。
- [v1.1 载荷校验记录](verification/v1.1.json)列出覆盖包和贴图条目的 SHA-256。[v1.0 校验记录](verification/v1.0.json)

## 文本和字体构建

需要 Python 3.12、Pillow、fontTools、自行安装的 Steam Windows 版游戏，以及 [Noto Sans SC 可变字体](https://github.com/google/fonts/tree/main/ofl/notosanssc)。从 [Steam 库](https://store.steampowered.com/app/240440/) 安装游戏，使用本机路径替换以下命令中的示例目录。首次提取会在项目根目录生成原文、映射和上下文。

```powershell
New-Item -ItemType Junction -Path Game -Target 'D:\SteamLibrary\steamapps\common\quadrilateralcowboy'
python -m pip install Pillow fonttools
$env:PYTHONPATH = (Resolve-Path 'tools/shared').Path
New-Item -ItemType Directory -Force build
python tools/extract_pk4.py
python tools/build_text_pk4.py --out build/qc_zh_text.pk4
python tools/build_font_pk4.py --translated quadrilateral-cowboy_text_translated.csv --font 'D:\Fonts\NotoSansSC-variable.ttf' --out build/qc_zh_font.pk4
```

上述脚本检查原文位置、脚本字符串常量和字体字形。比较 PK4 内容时按条目比对，ZIP 时间戳随构建而异。可对生成的文本包执行以下离线检查。

```powershell
python tools/check_dynamic_hud.py build/qc_zh_text.pk4
python tools/check_gui_localization.py build/qc_zh_text.pk4
python tools/check_hud_badges.py build/qc_zh_text.pk4
python tools/check_video_subtitles.py build/qc_zh_text.pk4
```

## 贴图构建

[游戏资源提取脚本](tools/extract_pk4.py)的 `--images build/export` 可从本机游戏提取用于核对的底图。使用工作区的图片文字流程对照贴图位置映射，在完成清字、中文排版和逐图视觉审核后，使用[贴图回填脚本](tools/build_image_pk4.py)打包。

```powershell
python tools/build_image_pk4.py --inventory build/image-inventory --approved build/image-approved --out build/qc_zh_images.pk4
```

这里的两个输入分别为图片工作清单目录和已审核成图集合。Git 树只保存译文、坐标及资源映射，复刻发布版的贴图需要从原画重建审核成图，或从发布 ZIP 取得已完成覆盖资源。


[航天图表排版脚本](tools/paint_reference_tables.py)需放在 [StaticHanHua 工作区](https://github.com/zfyu222/StaticHanHua) 的 `Projects/quadrilateral-cowboy/tools/`，依赖该工作区的 `Tools/image_text`、Noto Sans SC 可变字体和本机提取的贴图清单。其余贴图的逐轮清字蒙版及审核成图需要重做，发布包内的成品可按 [v1.1 哈希清单](verification/v1.1.json) 校验。

## 对外发布

v1.1 支持 Steam Windows BuildID `23943114`，载荷包含中文引擎、文本、字库和场景贴图覆盖包。发布说明和安装脚本随 ZIP 提供，封面沿用[现有成图](Artwork/title.jpg)。[发布页](https://github.com/zfyu222/quadrilateral-cowboy-hanhua/releases/tag/v1.1)
