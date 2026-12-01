# Windows 中文引擎构建

本项目使用 [Blendo Games 官方 GPL-3.0 源码](https://github.com/blendogames/quadrilateralcowboy/tree/67e5fdfdc185b647934dd37ef6346fcedf6af810)。[steam-zh.patch](steam-zh.patch) 和 [QcChineseFont.h](../tools/QcChineseFont.h) 是中文测试版对应的源码改动。[GPL-3.0](GPL-3.0.txt) 随引擎提供，[Noto Sans SC 字体授权](NotoSansSC-OFL.txt) 随字库图集提供。

在项目根目录的 PowerShell 中执行以下命令，创建不含原版游戏资源的引擎源码目录。

```powershell
git clone https://github.com/blendogames/quadrilateralcowboy.git engine-src
git -C engine-src checkout 67e5fdfdc185b647934dd37ef6346fcedf6af810
$patch = (Resolve-Path 'engine/steam-zh.patch').Path
git -C engine-src apply $patch
Copy-Item -LiteralPath 'tools/QcChineseFont.h' -Destination 'engine-src/ui/QcChineseFont.h'
```

使用 x86 Native Tools 命令环境和 MSVC、CMake、Ninja。发布时使用了 MSVC 19.52、CMake 3.31.6 和 Ninja 1.13.2。

Steam 编译需要 [Valve Proton 源码的 Steamworks SDK 1.37 头文件](https://github.com/ValveSoftware/Proton/tree/proton_11.0/lsteamclient/steamworks_sdk_137)。将该目录下的 `*.h` 放到 `engine-src/steam/`。用自己安装的 Windows Steam 版 `steam_api.dll` 的导出名生成 Win32 导入库。在 PowerShell 中运行以下命令前，将 `Game` 联接到本机的游戏目录。

```powershell
$exports = & dumpbin.exe /nologo /exports 'Game/steam_api.dll'
$names = $exports | ForEach-Object {
    if ($_ -match '^\s+\d+\s+[0-9A-Fa-f]+\s+[0-9A-Fa-f]+\s+(\S+)') { $Matches[1] }
}
if (!$names) { throw 'steam_api.dll 导出表为空' }
@('LIBRARY steam_api.dll', 'EXPORTS') + $names |
    Set-Content -Encoding ascii 'engine-src/steam/steam_api.def'
lib.exe /nologo /machine:x86 /def:engine-src/steam/steam_api.def /out:engine-src/steam/steam_api.lib
cmake -S engine-src -B engine-build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSTEAM=ON
cmake --build engine-build --target qc
```

输出为 `engine-build/qc.exe`。发布支持 Steam Windows BuildID `23943114`。游戏的原始 PK4、Steam DLL 和 SDL DLL 由玩家自己的 Steam 安装提供。
