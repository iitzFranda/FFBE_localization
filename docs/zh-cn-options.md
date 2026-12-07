# 首轮简中化 · 设置页

## 首轮范围

从 Exvius Offline 主页面右上角的三条横线进入 **Options**。首轮覆盖这页的标题、选项、开关说明，以及该页打开的语言选择和确认提示。以当前离线版的界面和行为为验收基准。

## 语言选择

- 在游戏的语言选择入口提供独立的「简体中文」选项。English 保持可选，初始语言沿用当前版本的默认行为。
- 简中优先采用能与目标文本键对应的国服译文。本轮缺少译文的条目显示英文。切回 English 时显示原英文。
- 保存玩家选定的语言，下次启动时恢复。文档用 `zh-CN` 指代简体中文。实际的语言值、资源目录和保存位置由客户端当前的加载方式决定。如果现有的 `zh` 代表繁体中文，保留它原有的含义。

## v0.1.93 定位结果

在 Android 模拟器实测，**Options → Language Settings → Language** 能打开选择弹窗，目前只显示 English。`shared_prefs/gamedata.xml` 中当前语言为 `keylocalization_language=LANGUAGE_ENGLISH`。

- 当前安装的数据中，`files/localized_texts/en/Ver265_0ThfQQWd.dat` 包含 `MENUSETTING_LANG_TOP`、`LANGUAGE_TOP`、`LANGUAGE_ENGLISH` 和 `LANGUAGE_CHINESE`。`LANGUAGE_CHINESE` 的值是「繁體中文」，而弹窗没有对应选项。
- `game-assets.apk` 里的 `assets/cpk/layout.cpk` 包含 `layout_menu_setting_*.csv`。检查的 Options 页面布局记录了滚动区域和各设置区块的位置，未定义语言候选项。`assets/cpk/en/sd/resources/resources_pretutorial.cpk` 的 `menu.plist` 已包含英文和繁中语言按钮的贴图。
- 游戏仓库的 `source/exvius/title_menu.js` 引用了 `MenuSettingScene::initialize()`，可作为定位设置场景的线索。当前发布包内的客户端逻辑需从 `lib/arm64-v8a/libgame.so` 确认，公开仓库未找到生成该弹窗候选项的源码。

## 语言按钮接入点

对 `ffbe-offline/release/exvius-offline-v0.1.93.apk`（versionCode `9133`）的 `lib/arm64-v8a/libgame.so` 进行只读定位。从 `MenuSettingScene::initialize()` 或 `MENUSETTING_LANG_TOP`、`LANGUAGE_TOP` 的引用追到打开 Language 弹窗、添加 English 按钮及处理点击的位置。找出当前只生成 English 的条件，确认候选项来自客户端列表、配置或本地资源可用性，并核对选中后写入的语言值及加载目录。记录函数名或模块内偏移和对应证据。

首个可运行版本在现有弹窗增加可点击的「简体中文」。English 和简中应能分别选中并保存为不同的语言值。文案与字形覆盖按后续验收项逐步补齐。

## 模拟器验收

1. 从 Options 选择「简体中文」，核对该页文案、字形、断行及开关操作。
2. 切回 English，核对同一页恢复原文，并确认设置值与切换前一致。
3. 选中「简体中文」后重启游戏，核对语言选择仍有效，缺少简中译文的条目显示英文。
