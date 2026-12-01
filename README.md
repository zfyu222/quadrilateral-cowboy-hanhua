# 《四边形牛仔》简体中文汉化工程

[下载汉化补丁与安装说明](https://github.com/zfyu222/quadrilateral-cowboy-hanhua/releases/)

## 游戏简介

这是一款复古赛博朋克题材的第一人称解谜冒险游戏。玩家携带便携电脑、遥控机器人等设备潜入目标场所，通过输入游戏内指令操控门禁和监控设备，规划路线并完成委托。[Steam 商店](https://store.steampowered.com/app/240440/)

## 工程文件

- [常规文本译文](quadrilateral-cowboy_text_translated.csv)和[资源位置映射](mappings/quadrilateral-cowboy_text.mapping.json)用于重建文本覆盖包。
- [贴图译文](quadrilateral-cowboy_images_text_translated.csv)和[贴图位置映射](mappings/quadrilateral-cowboy_images_text.mapping.json)用于核对图片文字及其原始资源路径。v1.0 合入 7 张场景标牌。
- [引擎构建](engine/README.md)提供上游提交、中文适配源码和依赖说明。
- [载荷校验记录](verification/v1.0.json)列出发布文件和贴图条目的 SHA-256。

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

上述脚本检查原文位置、脚本字符串常量和字体字形。比较 PK4 内容时按条目比对，ZIP 时间戳随构建而异。

## 贴图构建

[游戏资源提取脚本](tools/extract_pk4.py)的 `--images build/export` 可从本机游戏提取用于核对的底图。使用工作区的图片文字流程对照贴图位置映射，在完成清字、中文排版和逐图视觉审核后，使用[贴图回填脚本](tools/build_image_pk4.py)打包。

```powershell
python tools/build_image_pk4.py --inventory build/image-inventory --approved build/image-approved --out build/qc_zh_images.pk4
```

这里的两个输入分别为图片工作清单目录和已审核成图集合。Git 树只保存译文、坐标及资源映射，复刻发布版的贴图需要从原画重建审核成图，或从发布 ZIP 取得已完成覆盖资源。
