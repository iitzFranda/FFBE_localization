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
- 模拟器的 `files/exvius/diagnostics/native-current.log` 在打开弹窗时记录了 `Current Scene=LanguageSelectPopup`。

## 语言按钮接入点

以下地址对应 `ffbe-offline/release/exvius-offline-v0.1.93.apk`（versionCode `9133`）的 `lib/arm64-v8a/libgame.so`，使用该文件的 ELF 虚拟地址。库的 SHA-256 为 `dc5ca54ba0fce486b52a2367aaf73a7d04ef6c69e269dcbc3b9baabc20f8d2aa`。

| 位置 | 地址 | 作用 |
| --- | --- | --- |
| 内置 `GameSettingRequest` 回包中的 `P_GS_ACTIVE_LANGUAGES` | `0x043337F9`（值的文件偏移 `0x03DBF7F9`） | 当前值为 `en`。离线回包在 `0x0417C5DC` 从内置表读取设置。 |
| `GameSettingResponse::readParam()` | `0x01986328`（匹配键的位置） | 将名单交给 `GameSettingInfo::setActiveLanguageList()`。 |
| `GameSettingInfo::getActiveLanguages()` | `0x01E2064C` | 用 `:` 拆分名单，查找已注册的语言代码。 |
| `LanguageSelectPopup::initialize()` | `0x02323860` | 取名单，为每个候选项创建按钮。 |
| `LocalizationEnum` 构造函数 | `0x01A61058` | 注册语言及其文本标识、资源后缀和按钮贴图。其中 `zh` 是已有的繁中项。 |
| `LanguageConfirmPopup::onConfirmOk()` | `0x02323338` | 设置当前语言，调用 `LocalizationManager::onLanguageChanged()`，刷新主文本。 |
| `LocalizationManager::onLanguageChanged()` | `0x01A3EB60` | 保存 `localization_language`，对应 Android 上的 `keylocalization_language`。 |

在现有弹窗增加简中时，先接入独立的简中语言定义和资源，再把其语言代码加入离线回包的名单。原生弹窗和确认流程可以复用。`en:zh` 对应 English 和已有的繁體中文。直接把未注册的 `zh-CN` 写入名单时，客户端会跳过该项。

首个可运行版本在现有弹窗增加可点击的「简体中文」。English 和简中应能分别选中并保存为不同的语言值。文案与字形覆盖按后续验收项逐步补齐。

## v0.1.93 切换预览

测试包的构建脚本位于 `ffbe-offline/source/exvius/build_zh_cn_preview.py`。它注册独立的 `zh-CN` 和 `LANGUAGE_SIMPLIFIED_CHINESE`，在原弹窗与 English 一起显示，并沿用原有的确认和保存流程。预览阶段简中选项仍加载英文资源。设置里显示的当前语言和确认页中的语言名称均使用「简体中文」。

使用本地测试密钥签名并安装到独立的 `FFBE_ZH_CN_TEST` 模拟器。测试实例复用 v0.1.93 已下载的游戏数据。

已通过游戏菜单完成 English 和简中双向切换，确认各自的语言值被保存。冷启动后，设置页仍显示所选的「简体中文」。

启动页的「点击开始」、通用动画的「正在加载」与两种「点击」提示，以及下载界面的「正在下载」取自国服 `resources_pretutorial.cpk`。启动页沿用国际版标志与背景。「点击开始」的正文和闪光字样成对替换。进入首页前实测短暂出现英文 `Loading`，随后显示「正在加载」。

## 设置页简中文案

构建时用 `--options-text ../FFBE_localization/locales/zh-CN/options.json` 传入设置页词表。词表中的游戏文本键用于标题、说明和语言弹窗。以 `.png` 结尾的键用于按钮标签。客户端沿用原按钮并在运行时绘制中文标签，因此开关状态和按键行为仍由原按钮控制。

选中简体中文时，设置页、语言选择和确认框、数据下载通知设置优先读这份词表。English 模式和缺少译文的文本沿用英文资源。词表随测试 APK 构建，测试包可复用 v0.1.93 的已下载数据。

## 模拟器验收

1. 从 Options 选择「简体中文」，核对该页文案、字形和断行。切换一次「背景效果」并恢复原来的状态。打开「数据下载通知」，核对标题、说明和按钮。
2. 切回 English，核对同一页恢复原文，并确认设置值与切换前一致。
3. 选中「简体中文」后重启游戏，核对语言选择仍有效，缺少简中译文的条目显示英文。

已在 `FFBE_ZH_CN_TEST` 用 v0.1.93 的现有数据验证双向切换、重启后显示简中、「背景效果」开关以及数据下载通知弹窗。

## 一级界面简中

构建时加 `--navigation-text ../FFBE_localization/locales/zh-CN/navigation.json`。这份词表覆盖底栏六项、上方的等级和体力、主菜单，以及各一级页的常用标题和入口。底栏图标、触控范围和召唤标签的选中状态沿用客户端原有逻辑。界面标签按当前语言读取，存档中的页面筛选值和活动编号沿用原值。

已在 `FFBE_ZH_CN_TEST` 点开六个底栏页面和主菜单，核对首页「世界」入口、召唤标签和赛季下拉，并在第 1 季和第 4 季之间切换。通过设置切换回 English 后，一级界面恢复英文。

## 主线剧情简中

主线剧情正文来自 `common_lang/sd/event` 与 `common_lang/sd/map` 下 CPK 里的 `*_event_text_sg.txt`、`*_map_text_sg.txt` 和 `*_teller_sg.txt`。国服 APK 在同一行的第 3 个 `^` 字段提供简中文本。构建时把这列抄到固件行的**行尾第 10 列**（`^` 字段下标 9），英文、繁中和其它语言列保持不变。

`build_zh_cn_preview.py --story-column 8` 让 `LANGUAGE_SIMPLIFIED_CHINESE` 的剧情正文和说话人读取追加列。遇到未添加该列的资源，剧情对白和说话人标签各自回退到英文列。

剧情数据用下面的命令在本地处理。`--cn-apk` 指向国服 APK；`--source-root` 是已下载数据中 `common_lang/...` 的本地镜像；`--output-root` 只存补丁后的 CPK，均不提交。

```powershell
python FFBE_localization/scripts/patch_story_zh_cn.py `
  --cn-apk <国服 APK> `
  --source-root <本地 common_lang 镜像> `
  --output-root <补丁输出目录>
```

默认处理主线路场景目录（`event/11`…`event/92`、`event/sub*`、`event/floor*`）和 `map/11`，只取以 `1` 开头的 9 位以上场景 ID。`--dir` 可重复追加其它目录。输出目录的 `report.json` 记录每个 CPK 的译文数、回退数、缺口和回退行。

用 `ffbe-offline/source/exvius/deploy_zh_cn_story.py --patch-root <补丁输出目录>` 把补丁 CPK 写进已 root 的测试模拟器，脚本会先把原 CPK 备份到 `/data/local/tmp/zh_cn_story_original.tar`。构建 APK 时加 `--story-column 8`，安装后重启游戏。

2026-12-08 的本地素材结果：614 个主线路场景目标，605 个成功写入；12,343 行剧情，12,287 行有国服简中（99.5%），56 行回退英文。8 个场景在国服 APK 中没有对应 CPK，1 个场景没有 `_sg` 行。`map/11` 以外的地图包在国服 APK 中没有对应资源，正文回退英文。战斗脚本对白和角色名来自 MST/服务器文本，不在这批 CPK 内，仍显示英文或原文。`zh`（繁體中文）的列和资源没有改动。

已在 `FFBE_ZH_CN_TEST` 用新的语言列实播验收：新游戏序章的水晶场景、Earth Shrine 入口场景和 Latius Woods 前的对白显示简中；同一行切到 English 后显示原文。截图和录像保存在本地 `local-assets/zh-cn-options/test/story/`，不提交。
### 活动和战斗对白

对 r39 的活动 CPK 使用 `patch_story_zh_cn.py --story-events`。该模式只在对应的 `SP*`、`SPR*` 目录内查找国服同名包，检查除换行标签外的控制标签，无法安全匹配的行沿用英文。将生成的 CPK 与主线补丁放入同一个本地 TAR 后交给 APK 构建器。

战斗对白用 `patch_battle_zh_cn.py` 处理 r39 的 `Ver127_dhR7sSxt.dat`。把历史国际服 `localized_texts/zh/Ver131_dhR7sSxt.dat` 下载到本地，用 `--reference` 指向该文件，用 `--reference-apk` 指向原版离线 APK 以读取加密表清单。该模式需要 Python 的 `cryptography` 和 `opencc-python-reimplemented`。

生成器按脚本 ID、条件、命令和原英文匹配历史繁中资源并转简体。`locales/zh-CN/battle-dialogue.json` 补齐缺口并优先保留已验收的 Lasswell 译句，`sha256:` 键对应原英文 UTF-8 的摘要。输出统计将可识别的非空对白和无法解析的带引号命令分别计数。生成器保留原命令、英文和首通跳过标志，只在对应参数列里添加简中变体。构建 APK 时传入 `--battle-patch` 以启用语言选择。

### 对白说话人

对合并后的剧情 TAR 运行 `patch_teller_zh_cn.py --names locales/zh-CN/speaker-names.json --output ...`，保留已有国服姓名并填补缺失标签。为剧情里的 NPC 名单同时提供本地 `F_TEXT_NPC_NAME.ndjson`（`--npc-base`）、历史 `Ver32_A55coosK.dat`（`--npc-reference`）、用于读清单的 `--reference-apk` 和 `--npc-output`。APK 构建器用 `--npc-names` 接收生成的名单。

战斗对白构建器用 `--speakers locales/zh-CN/speaker-names.json` 启用姓名映射。它优先使用该名单中的译名，并按说话人 ID 和英文标签复用档案中唯一匹配的译名。战斗指令、角色 ID 和英文标签原样保留。

### 兵员详情和道具

#### r54 本地构建

本轮以简中独立包使用的 r54 为准。构建需要本机的完整导入包、国际服资料档案和上一轮保留的简中目录。游戏原始文件、存档、生成后的完整词表、图片包和 APK 均留在 Git 仓库外。脚本从压缩包中提取用到的表和图集，无需启动模拟器或重新联网下载游戏资料。

在三个仓库的共同父目录运行以下 PowerShell 命令。使用 Python 3.10 以上版本、UnRAR 和带简体中文字形的字体。Windows 实测使用 Python 3.12、Pillow 13.0.0 和 Noto Sans SC。换用其他字体时需要检查字形、字号和换行。macOS 上同样可以直接运行这三个 Python 脚本，将路径改成本机的档案、UnRAR 和字体路径。

```powershell
python -m pip install Pillow cryptography opencc-python-reimplemented==0.1.7
$locale = 'FFBE_localization'
$unit = 'local-assets/zh-cn-options/test/units-items'
$work = 'local-assets/offline/r54/development/zh-units'
$inputs = "$work/verified-inputs"
$out = "$work/out"

# 提取到新目录。已有相同版本且校验通过的输入时，直接从第二步开始。
python "$locale/scripts/prepare_unit_inputs.py" `
  --bundle 'local-assets/offline/r54/phone/Exvius-r54-full.zip' `
  --archive 'local-assets/global-archive/ffbe_gl_contentserver_archive.rar' `
  --unrar 'C:/Program Files/WinRAR/UnRAR.exe' `
  --manifest "$unit/reference/manifest_cache.json" --output $inputs

python "$locale/scripts/extend_unit_catalog.py" `
  --index "$inputs/mst_text.bin" --masters $inputs `
  --ui-en "$inputs/Ver265_0ThfQQWd.dat" --reference "$inputs/zh" `
  --manifest "$unit/reference/manifest_cache.json" `
  --previous-abilities "$unit/base/F_TEXT_ABILITY_EXPLAIN_SHORT.ndjson" `
  --mst-text "$unit/mst-with-tutorial-names-zh-cn.json" `
  --navigation-text "$unit/navigation-with-esper-reset.json" `
  --unit-ui "$locale/locales/zh-CN/unit-ui.json" --output $out

python "$locale/scripts/build_unit_captions.py" `
  --base "$unit/library-labels-ui.zip" --packs $inputs `
  --font 'C:/Windows/Fonts/NotoSansSC-VF.ttf' --output "$out/unit-captions.zip"

python -m unittest discover -s "$locale/scripts" -p 'test_*unit*.py'
```

将生成的 `unit-ui.json`、`mst-text.json`、`unit-captions.zip` 分别传给离线版构建器的 `--unit-ui`、`--mst-text`、`--ui-sprites`。继续沿用同一套设置、导航、剧情、说话人、战斗和任务资料。正式发布仍需按离线仓库的签名与版本规则处理。

构建 9149 时，在此基础上继续执行[商店与召唤简中增量步骤](zh-cn-shop.md)，使用合并后的词库和图集。

#### 增量翻译与校验

- 核对 r54 资源压缩包内所选文件的 SHA-256。国际服中文参考表优先匹配相同文本键和相同英文内容。对照上一轮英文短说明，先剔除已经改变的旧技能译文。无法确定对应关系时保留原文。
- `unit-ui.json` 存放按钮和界面提示。`unit-terms.json` 按字段记录术语及短说明，长原文使用 UTF-8 原文的 SHA-256 前 16 位加 `sha256:` 前缀匹配。`unit-details.json` 按字段记录详情和台词，用未经修改的 UTF-8 原文的 SHA-256 前 24 位匹配，完整原文留在本机。名称与说明可能来自国服、国际服中文档案或本项目补译。
- `unit-reviewed-items.json` 按编号绑定英文名、道具或装备主表名称及长短说明。`unit-reviewed-effects.json` 和 `unit-reviewed-abilities.json` 按实际授予的能力、效果和目标核对特殊说明。遇到冲突先核对同一编号，避免把上游的占位文案扩散到其他技能。只校正文案，保留装备条件、伤害数值、掉落与战斗逻辑。
- `unit-template-phrases.json` 只处理已识别的技能效果文字。保留变量、颜色、分支、计算和换行标签。简中显示文本中的半角字母、数字和标点转为全角。引擎运行时填入的数值、玩家名、队伍名和英文回退内容维持原样。
- `unit-captions.json` 按图集名和帧名绑定英文原图像素摘要。`unit-guides.json` 按原页面摘要绑定标题、说明、图例和注释位置。原始按钮、按下态和教学图内嵌的游戏截图需要分开核对。更换上游资源后先复核尺寸和内容，再更新摘要。
- 生成的 `coverage.json` 按数据表列出 `before`、`after`、`total`、`visible` 和 `visible_missing`。统计排除空值和已知哑值。`visible` 还排除仅含空白或标签的记录，`visible_missing` 是其余记录中缺少翻译键的数量。词表命中不能保证所有画面均调用了该文本，也不能代替实机抽查。
- 装备条件中的 `equip_cond`、`unit_name` 和 `item_name` 是客户端替换的变量，即使没有尖括号也保持半角。多值列表使用原始 `@` 分隔符。
- 部分联动条目只有占位符，这时显示对应兵员名。r54 的两条凯文简介误用了拉比兔的介绍，补写依据是同一兵员的其他台词。只有编号、名称和错配原文都吻合时才采用这项修正。遇到「羁绊技能」等道具的原名与实际授予技能不符时，保留道具身份，使用实际能力说明，不修改授予关系。

本轮 r54 核对范围共有 203,360 条含显示文字的记录。兵员名、普通道具名、装备名与普通技能名分别命中 3,937、5,222、4,449 和 51,847 条。图片包共 1,050 帧，包含原有 663 帧和新增的 339 个按钮或标签、48 页教学图。以上均按资源键或帧统计，同名兵员的多个形态、星级和按钮状态会单独计数。

建议在已有 r54 数据的隔离测试机里覆盖安装，检查兵员详情、右手和左手、魔法等级、最大属性预览、勇气转换、极限技长按详情、装备排序及物品详情。切到英文核对原图和原文，再切回简中复查。不要为验证汉化清除数据或覆盖个人存档。

#### 早期 r39 资料来源

早期 APK 构建器通过 `--unit-ui locales/zh-CN/unit-ui.json` 读取兵员页签、装备栏和详情按钮的简中标签。以下记录说明最初的资源匹配范围。r54 使用上面三个生成文件。

道具、素材、装备和能力列表的标题、空列表提示和排序标题取自国服 APK 的 `assets/cpk/Localized_Texts/text_Text_En.csv`。列表按钮文案以国服 `resources_pretutorial.cpk` 中的 `common_ext2` 图集为准。简中以外的语言及未匹配项继续读取客户端原文。

道具出售页的「出售多个」「出售一个」和确认前的「出售」使用国服 `common_ext2` 图块。「选择道具数」「售卖金币」和出售确认文案取自国服文本表，确认框保留所选数量和金额的占位符。

装备和能力筛选里的稀有度、种类、种别、元素与状态异常分组，以及更换装备时的「可否装备」，按对应文本键复用同一份国服词表。

制作菜单的装备、道具和能力按钮，以及武器、防具、首饰分类，使用国服 `create_ext2` 图集。配方持有数、缺少配方或素材的提示和制作筛选标题取自国服文本表。缺少对应素材的装备强化和幻兵卡强化入口沿用英文。

能力列表的「全部」「战斗辅助」「状态辅助」「特殊」「魔法」沿用国服排序图集的字样，按原按钮尺寸居中绘制。能力筛选的四种魔法和五种用途标签也取自国服图集。列表已选中的排序方式从国服文本表按键读取，未匹配的排序方式沿用英文。

兵员强化页按功能对应复用国服的「强化兵员」「能力」「兵员觉醒」「觉醒素材」以及基础属性用语。海外版合并的觉醒与领取奖励页签、批量强化、ＥＸ觉醒和上限突破沿用原显示。

排序筛选面板使用国服 `resources.cpk` 中可与 r39 对齐的图块。提取器要求两种按钮状态均能按资源名匹配。国服图块宽一像素时，只裁掉全透明的那一列。缺失或无法对齐的按钮继续使用原图。

```powershell
python -m pip install Pillow
python FFBE_localization/scripts/extract_sort_ui_zh_cn.py `
  --cn-apk <国服 APK> `
  --en-cpk <r39 的 en/sd/resources/Ver202_resources.cpk> `
  --en-unit-cpk <r39 的 en/sd/resources/Ver162_resources_tutorial.cpk> `
  --en-prompt-cpk <r39 的 en/sd/resources/Ver112_resources_pretutorial.cpk> `
  --output <本地 equipment-sort-ui.zip>
```

提供 `--en-unit-cpk` 时，提取器还从国服 `resources_tutorial.cpk` 匹配装备槽、战斗指令按钮和剧情的跳过与暂停图块。战斗按钮保留原版的普通和按下两种图块。国服未提供对应资源的控件沿用英文。
战斗队伍面板的「生命」「法力」「极限值」量表使用国服 `battle` 图集。「法力」包含短版和长版，「极限值」包含普通和满槽版本。数值和填充继续由客户端绘制。

战斗右上角的「回合」取自国服 `quest_ext3` 图集。当前回合数继续由客户端绘制。

普通关卡的结算页使用国服 `quest_ext3` 图集里的「等级经验」「金币」「兵员经验」和「距下一级还剩」。获得的金币与经验数值继续由客户端绘制。

r39 的结算汇总页使用文本标签。「结算」「等级经验」和「兵员经验」沿用国服结算素材的字样，「金币」和升级提示取自国服文本表。升级后的等级沿用客户端传入的占位符。

结算的「下一步」、体力上限增加提示、挑战任务标题和报酬说明使用国服文本表。兵员经验页的「还剩」使用国服 `unit_ext3` 图块。

「阶段完成」「结算」「等级提升」使用国服 `quest_result_animation` 图集同名动画单元的图块。播放器使用国际版动画、坐标和其他图块。
兵员升级、极限技等级提升、完全精通、奖励、获得道具及新能力／新魔法提示也使用该图集的同名国服单元。

战斗中的「任务完成」横幅和启用后的「自动」字样使用国服 `battle_animation` 图集的同名动画单元。

首领登场的「首领」「对战」按同名动画单元匹配，覆盖 `battle_animation` 和 `battle_animation_ext2` 两份图集。

战斗进度条的「开始」「首领」取自国服 `battle_wave` 图集，按源帧位置补回透明边缘。

累计伤害与连锁提示，以及「１回合 最大伤害」使用国服 `quest_ext3` 图集。攻击时的「连锁」「属性连锁」「同时连锁」「暴击」「未命中」「弱点」等提示匹配国服 `battle_chain_animation` 同名动画单元，伤害和连锁数继续由客户端绘制。

战斗菜单的「返回」「放弃」「对战」「回合」也来自这份国服图集。「对战」「回合」按照图集记录的原始位置补回被裁去的透明像素。`--en-prompt-cpk` 会另外匹配「设定」「是」「否」三张标签。战斗帮助、查看挑战任务和常规放弃确认取自国服文本表。

世界地图和出发页的「首页」「夹缝」「难易度」「战斗数」「消耗体力」「出发」沿用国服 `quest_ext3` 图集。国服解锁提示里能直接核对的地名以 r39 文本键写入 `navigation.json`。世界地图、城镇与迷宫各自按自己的编号读取，未匹配的地点和关卡名沿用英文。

地图的「下一个」及闪光动画逐字图块来自国服 `quest_animation`。兵员的「队长」「队伍」「等级最大值」与「专用装备未装备」图块来自国服 `unit_ext3`。

世界地图、关卡列表、次元夹缝、任务报告和帮助菜单的「新」标记使用国服的对应图块。图块沿用国际版的边界，次元夹缝和帮助菜单按源帧位置补回透明边缘。

菜单的「游戏方法」、子菜单的「帮助」「教程」和通用「游玩方式」标题取自国服文本表的对应键。

用 `build_cn_tutorial_names.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --story-master <r39 Ver89_PSDIR8b1.dat> --story-text <r39 英文 Ver17_j525zYCH.dat> --mst-text <已有主词表> --output <新的本地主词表>` 加入教程课程名。两服按课程编号、主表原名、触发场景、相关开关和插图列表核对。编号相同的国服专用插图也可用于确认课程。其余标题沿用英文。将新词表传给构建器的 `--mst-text`。

提取图块时传入 `--en-early-tutorial-cpk <r39 英文 Ver22_tuto_tutorial.cpk>` 和 `--en-tutorial-cpk <r39 英文 Ver92_tuto.cpk>`，可加入已有对应页的国服课件，包括「探索地图」「兵员③」「魔法钥匙」「异界」「回忆之屋」「移动至帕拉迪亚」「设定同行者」「斗技场②」和四组远征说明。整门课的页码、文件名和尺寸必须齐全，客户端沿用国际版分页和滑动操作。

队伍预设的读取、储存、确认和错误提示复用国服同名文本键，槽位名和队伍名继续由客户端填入。国际版槽位编号前缀 `SLOT #` 沿用英文，因为国服同名文本键的值是「排名」。

队伍预设确认页的「唤出」「保存」使用国服 `unit_ext3` 图集的同名图块，「取消」使用 `equipgrow` 图集的共用图块。

共斗活动的「召唤」「生命」「等级」「等级奖励」和消耗提示同样使用两服可按名称与尺寸匹配的 `quest_ext3` 图块。召唤按钮成组提取普通与按下两种状态。

召唤详情的「掉落比率」按钮使用国服 `gacha` 图集。货币持有标签使用国服文本键，`<param=name>` 继续由客户端填入货币名。
召唤券余额右侧的「详细」来自国服 `gacha2` 图集。只替换按钮区域，券图标和余额槽沿用国际版。
抽奖箱１至５的红、绿页签使用国服 `gacha2` 图集，按常态和选中态配对，统一适配国际版的页签尺寸。

提取时可用 `--en-summon-cpk` 传入国际版 `Ver58_gacha1.cpk`，与国服 `gacha1.cpk` 配对生成通用召唤按钮的常态和按下态。价格仍由客户端单独绘制。
阶梯召唤的大按钮纳入免费、２至７连和１１连的国服原图。国际服专用的小号金色按钮回退英文。

首页的「每日签到」「武具强化」来自国服 `mypage_ext3` 图集，「游戏方法」来自 `quest2`。武具强化图块保留离线版计数用的红色底图。任务窗口的标题、达成度和达成报酬采用国服文本。缺少对应素材的任务入口、冒险者报酬和面板任务按钮沿用原图。

任务界面的「领取报酬」「首页」「期间限定」「上限变更」「完成」和任务完成横幅取自国服 `mission` 图集。领取后播放的「完成」动画使用国服 `mission_animation` 的同名动画单元。

首页轮播的「制作」「远征」「召唤兽」采用国服 `mypage_ext2` 图集。普通、按下和锁定三种状态必须整组匹配。图块居中放进国际服原按钮尺寸。

首页「斗技场」使用国服 `mypage_ext3` 的三态图块。斗技场内的竞技场入口、对手选择、队伍编辑、开始战斗和排名标签使用国服 `rankingbattle` 图集。两版用语指向不同货币的图块沿用英文。

斗技场开战轮盘的「先攻」「后攻」使用国服 `rankingbattle_animation` 中的同名动画单元。两版胜负标题的分字和动画布局不同，胜负标题沿用英文。

规则与报酬页、自己和好友标签，以及「结算」「连胜奖励」「兵员奖励」使用国服 `rankingbattle` 图集的同名图块。规则和报酬页仅替换标题与按钮图块，保留客户端提供的活动日期、规则内容和奖励数值。

「次元夹缝」取自国服 `resources_special.cpk` 中 `home_animation` 的标题图块。提取器核对两版 SpriteStudio 的图集尺寸、素材名与矩形位置，只打包对应的中英文标题像素。语言切换时更新标题区域，传送门继续播放原动画。

用 `build_cn_special_quests.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 任务 DAT 目录> --mst-text <已有主词表> --output <新的本地主词表>` 加入匹配的新手等任务的名称和说明。DAT 目录需要 `files/mst` 下的 `Ver140_4b6NcpLo.dat` 和 `files/localized_texts/en` 下的 `Ver56_hge62ssc.dat`。按任务分组、编号、排序、条件、目标、进度和报酬交叉确认。两服条件或报酬有差异的条目沿用英文。任务的「详细」「领取报酬」图块来自国服 `mission` 图集。

增加 `--details-output <本地详情 JSON>` 生成详情页所用的双语数据。构建测试 APK 时将同一文件传给 `build_zh_cn_preview.py --quest-details`。打开任务的「详细」后，页面在本地按任务编号和当前语种读取标题、达成条件及说明，缺少简中文案的字段显示英文。

「区域数」「关卡数」和等级免体力提示也沿用国服 `quest_ext3` 图集。简中模式将客户端绘制的等级数字移到国服图块预留的位置，并按该位置缩放。

土之神殿和拉迪乌斯之森的名称来自国服剧情 `111010202`，用同一剧情行的国际服对白核对。格兰谢尔特城内、芙兰街道和雷吉奥斯丘陵来自国服解锁提示。「小鬼住处」「王座前」「盗贼大本营」按 r39 的具体关卡键登记，缺少对应国服名称的关卡仍使用英文。

用 `build_cn_quest_names.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 DAT 目录> --navigation locales/zh-CN/navigation.json --output <本地导航词表>` 批量加入国服迷宫和关卡名称。DAT 目录需要 `files/mst` 下的 `Ver422_1Bj4oy5Q.dat`、`Ver527_24Eka6wL.dat` 以及 `files/localized_texts/en` 下的 `Ver224_AyVqkz2B.dat`、`Ver241_pa6vblsG.dat`。迷宫按编号、所属区域、主表原名和首关编号核对。关卡还须对上所属迷宫、排序、通关标记和剧情引用。通过核对的官方名称优先，其余沿用原有导航词表或英文。把输出传给 APK 构建器的 `--navigation-text`。

追加 `--include-locations` 可同时加入区域名、城镇名和简介、商店名与店主称谓。DAT 目录再加入 `files/mst` 下的 `Ver611_Fvix6V0n.dat`、`Ver64_6P9XZ7ts.dat`、`Ver54_QJF37LcR.dat`、`Ver323_v34C8PdG.dat`，以及 `files/localized_texts/en` 下的 `Ver219_4qiOcmtJ.dat`、`Ver20_N12vEZpN.dat`、`Ver20_KLoYS0Tj.dat`、`Ver260_h23JuUGF.dat`、`Ver85_KFL34pbm.dat`。城镇简介还需对上原文和缩略图，商店需对上所属城镇、店名、店主原称谓与店铺类型。

使用 `--include-town-details` 可在地点文案的基础上加入传送点名称和店主对白。DAT 目录还需包含 `files/mst` 下的 `Ver63_zw0kb3To.dat`、`Ver322_ASh8IH0b.dat` 和 `files/localized_texts/en` 下的 `Ver24_ca5XNnWD.dat`、`Ver77_SZXTrTgq.dat`。传送点按城镇、目的地图、坐标和解锁开关核对，店主对白按店铺、对白槽位和主表原文核对。

两服编号不同的传送点还需核对日文原名，且完整目的地必须在两份表中都唯一。简中名称写入离线客户端使用的编号。

「城镇选项」「小地图」「选项」「世界」「攻略」使用国服 `quest_ext3` 图集，保留普通和按下两种状态。商店的「购买」「详情」「交换」取自 `town` 图集。

商店首页的「购买道具」「出售道具」和出售分类也取自国服 `town` 图集。购买按钮比离线版高一个像素，提取时裁去全透明的一行。出售标题、商品持有数、交易数量、合计金额和配方类型取自国服文本表。

商店和制作详情使用国服配方名称模板「`%s`的配方」，保留物品名占位符。用 `build_cn_recipe_names.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 配方 DAT 目录> --navigation <已有导航词表> --output <新的本地导航词表>` 加入配方书名称。DAT 目录需包含 `files/mst` 下的 `Ver318_yu5rvEI3.dat`、`Ver323_27pGMZDm.dat` 和 `files/localized_texts/en` 下的 `Ver166_tFnHkR8G.dat`。配方按产物种类、编号、数量和材料核对，配方书还需对上所指向的配方。物品名称缺少汉字时沿用完整的英文配方名。

制作页的配方获取说明可随配方名一并生成。运行 `build_cn_recipe_names.py` 时追加 `--acquisition-text`，并在 `--base` 目录中放入 r39 的 `files/localized_texts/en/Ver166_DS21iNC5.dat`。脚本核对成品、材料、制作时间、费用和获取开关。将结果传给 APK 构建器的 `--navigation-text`。

装备详情的「无特殊效果」、配方的「制作素材」「持有数」「所需金币」及开始制作的确认文字使用国服文本表。伤害、命中与回避率的英文标签由图块绘制，国服图集缺少对应项，沿用原图。

制作弹窗的「制作」按钮和道具、能力分类页签使用国服 `create_ext2` 图集。页签的选中与未选中状态成对提取，白魔法页签恢复原图后裁去一行透明像素。

入镇、返回地图和任务报告使用国服文本表。入镇提示沿用国服的「是否进入」，保留离线版传入镇名的 `%s`。任务报告保留进行中和已完成数量的参数标签，页签和切换按钮来自国服 `subquest` 图集。

关卡的「通关」和行动限制标记也来自 `quest_ext3`，关卡列表的小号通关标记按 r39 的图块尺寸缩放。编队的「唤出」和「保存」取自 `unit_ext3`，保留普通和按下两种状态。

出发页的「编辑道具」来自国服 `quest_ext3`，普通和斗技场队伍图标及读写预设的按钮来自 `unit_ext3`。读取和储存队伍的标题、提示取自国服文本表，保留预设名和队伍名占位符。存档中已有的队伍名按原样显示。国服缺少对应文案的自动周回设置沿用英文。

装备强化内的选择装备、出发、战斗、楼层、难易度、稀有能力和新增能力处理按钮使用国服 `equipgrow` 图集。两态按钮成对匹配，消耗和楼层数值继续由客户端绘制。未设定装备的提示、装备选择及确认标题、空能力和选择新增能力的说明取自国服文本表。

装备强化的装备、取舍能力、返回及放弃确认使用与普通模式规则一致的国服文本。「能力状况」采用国服 `equipgrow` 面板。国际版追加的活动积分和联动结算文案沿用客户端原文。

武具强化的「获得新能力」动画、稀有能力边框和动画中的「新」标记使用国服 `equipgrow_animation`。下一层卡片复用国服标题和难易度一栏，卡片下半部分保留国际版的项目。确认框的「取消」使用国服 `common_ext2` 共用按钮图块。

同行者列表的标题、排序和出发选项取自国服文本表。五个分类页签取自 `quest2`，国服素材比 r39 少的一行用透明像素补齐。

同行者列表的六项属性、好友与访客标记及等级标签使用国服 `quest_ext3`、`unit_ext3` 和 `common_ext2` 的同名图块。属性值和等级由客户端绘制。

好友列表、申请、检索和推荐的标题与提示按国服文本表匹配。排序按钮使用国服图集里的「上次游戏时间」「等级」「添加好友日」和「同行次数」标签，列表仍按原排序规则显示。

夹缝内的标题和空列表提示来自国服文本表。「活动」「养成」「特别」「强敌」使用国服 `special` 图集，按记录还原被裁切或旋转的图块。缺少对应素材的 Chronicle 页签和离线版专属活动分类继续使用英文。

玩家情报的三个操作按钮来自国服 `menu` 图集。勋章的六个分类页签和详细战绩、领取报酬入口来自 `achieve` 图集。两页的标题、等级与已匹配的战绩分组使用国服文本表。

详细战绩返回「勋章」的按钮和勋章详情的「领取报酬」按钮也来自国服 `achieve` 图集。领取确认标题取自国服文本表。

详细战绩的统计项取自国服 APK 内 `assets/adx/mstdata.zip` 的 `F_TEXT_ARCHIVE_NAME` 表。用 `build_cn_archive_zh_cn.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 英文 Ver5_QR3zeiJr.dat> --mst-text <已有主词表> --output <新的本地主词表>` 按统计项键合并。两份表中的键都必须有唯一文案，无法匹配的离线版统计项沿用英文。将输出传给 APK 构建器的 `--mst-text`。

追加 `--trophies-base <本地 DAT 目录>` 可同时加入勋章名称和说明。该目录需要 r39 的 `files/mst` 下的勋章和阶级配置（`Ver28_xH4WGNk8.dat`、`Ver28_9ZN4Eo1m.dat`）及 `files/localized_texts/en` 下的勋章名称和说明（`Ver2_mGPBqPdv.dat`、`Ver2_TlrlvFx5.dat`）。只有勋章编号、主表原名和每个阶级的计数键及门槛一致时才使用国服文案。

追加 `--emblems-base <本地 DAT 目录>` 可补充玩家资料的徽章名称和取得说明。该目录需要 r39 的 `files/mst/Ver158_SuM2XA05.dat` 和 `files/localized_texts/en/Ver107_qnfEz2Ah.dat`。徽章按编号、主表原名、取得说明、排序和图标资源核对。例外是清空当前徽章的「无徽章」选项，两版按固定的零号词条匹配。

图鉴首页的分类按钮来自国服 `dictionary` 图集，分类标题来自同版本的国服文本表。幻兵卡图鉴缺少对应资源，继续使用英文。图鉴列表的排序筛选按钮使用从 `common_ext2` 匹配的普通和筛选中图块。

用 `build_cn_monster_text.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 怪物 DAT 目录> --mst-text <已有主词表> --output <新的本地主词表>` 加入怪物名称和图鉴说明。DAT 目录需要 `files/mst` 下的 `Ver255_1r6jb9wB.dat`、`Ver251_Svq1K0rh.dat`，以及 `files/localized_texts/en` 下的 `Ver211_F1VQsGpG.dat`、`Ver227_0xkPiwVI.dat`、`Ver216_zf7USTwU.dat`、`Ver225_xe6RH45K.dat`。图鉴按编号、原名、种族和资源引用核对，说明还需对上主表原文。战斗变体必须在两服分别与所属图鉴条目同名。无法核对的词条沿用英文。

兵员列表与图鉴共用筛选面板。稀有度、基础稀有度、属性耐性等分组标题来自国服文本表，常用排序项和基础星级按钮来自 `sort_ext2`、`sort_ext3`、`sort_ext4` 图集。「清除选择」「全部选择」来自 `common_ext2`。三栏布局的「排序」「筛选」使用国服宽页签素材，压缩文字与边框之间的背景以适配窄页签。分类筛选和未匹配的新条件保留英文。

兵员详情的「属性耐性」和「状态异常耐性」来自国服 `unit` 图集。离线版的窄行背景保留原分隔线和图标位置，国服字样按原高度嵌入。

装备与能力选择页的部位标题和「排序」取自国服文本表。兵员属性的「极限突破」「好友等级奖励」及抗性「无效」「耐性」「弱点」使用国服 `unit_ext3` 图块。
装备与能力选择页也读取国服对应的空列表提示，沿用客户端对库存为空、筛选结果为空和当前部位无可装备条目的判断。

兵员详情的「极限技」标题复用国服 `unit` 面板字样，由 r39 的文字标签绘制。「等级」「熟练度」及能力来源的「信赖度」图块取自 `unit_ext3`。「熟练度」沿用原版左对齐位置，极限技名称、等级数值和说明继续由客户端绘制。

技能卡的「兵员」「能力」「潜在」「幻兽」「装备」「自动」「指令」沿用国服 `unit_ext3` 的同名图块。标签颜色和技能卡配置继续区分原有的技能来源与类型。

技能详情的类型、目标及用词表取自国服文本表。目标键带 `_DF` 时，仅在 r39 中与国服对应的基础键具有相同英文释义时复用译文。用词表保留原分隔符和条目顺序，习得等级保留客户端的等级参数。
等级和生命、法力、攻击、防御、魔力、精神标签来自国服 `unit_ext3` 图集。成对提取属性标签的亮态和暗态。

把生成的 ZIP 通过 `--ui-sprites` 传给 APK 构建器。`--sort-sprites` 是同一参数的旧名称。切换语言后重新进入面板时，预览包按当前语言使用对应的图块。提取产物留在本地。

通用原生弹窗的「确定」「关闭」使用国服 `common_ext2` 图集的同名图块。

挑战面板的页签和达成标记同样从国服图集提取，报酬标题和货币名取自国服文本表。用 `build_challenge_zh_cn.py --cn-apk <国服 APK> --master <F_CHALLENGE_MST.ndjson> --names <F_TEXT_CHALLENGE_NAME.ndjson> --mst-text <已有主词表> --output <新的本地主词表>` 加入常见挑战。脚本要求 r39 的任务编号、完整条件和英文标题一致。指定属性和魔法种类逐条核对编号。使用次数和总回合数逐条核对上下限。区服专属或无法核对的条件沿用英文。将新的本地主词表传给 APK 构建器的 `--mst-text`。
已有主词表包含已核对的怪物译名时，可加 `--monster-names <解码后的 r39 Ver227_0xkPiwVI.dat>`。脚本按条件里的怪物编号核对英文目标，再用国服终结模板和怪物译名补齐缺项，保留已有的整句官中。
禁止使用恢复魔法和指定颜色魔法的条件复用国服挑战表的完整文案，逐条核对英文标题和完整条件编号。
加 `--mission-master <解码后的 r39 Ver527_24Eka6wL.dat>` 可核对指定战斗的回合上限。脚本要求英文标题和上限一致，并用关卡表验证末场编号。只有单场关卡才将未指明场次的标题转成简中。
属性攻击次数按条件编号核对属性和下限。加 `--magic-names <解码后的 r39 Ver65_1ZqISaBp.dat>` 可匹配要求使用指定魔法的挑战，复用已有主词表中同编号的国服魔法名。
队伍人数逐条核对上下限和英文标题。标题注明包含同行者时，简中保留这项说明。
加 `--unit-names <解码后的 r39 Ver229_sZE3Lhgj.dat>` 可匹配指定兵员入队的挑战。脚本要求条件中的兵员编号、英文名称和已有官中译名一致，保留标题里的同行者说明。

同时提供 `--manifest <本地 manifest_cache.json>` 和 `--quest-base <r39 迷宫和关卡 DAT 目录>` 可从国服主数据补充更多挑战。所属关卡须通过迷宫和关卡身份核对，挑战编号、槽位和完整条件也须一致，包括条件内的编号和数值。优先使用已有译文，未通过核对且无已有译文的挑战沿用英文。

## 能力与能力道具

用 `build_cn_ability_text.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 DAT 目录> --mst-text <已有主词表> --output <新的本地主词表>` 补充技能名称和简述，以及可装备能力道具的名称、简述和详情。DAT 目录需要 `files/mst` 下的 `Ver669_TK61DudV.dat`、`Ver404_7FGj2bCh.dat`、`Ver274_Af46DrVW.dat`，以及 `files/localized_texts/en` 下的 `Ver252_eSB5Ry3E.dat`、`Ver269_8GJBzdQV.dat`、`Ver210_2Eg5s20D.dat`、`Ver214_8g18k8jD.dat`、`Ver214_QEbXmDTD.dat`。

脚本核对两版的共用技能配置和日文主表简述。可装备能力道具还须匹配道具编号、读音、类型、关联技能和图标资源。已有译文优先，缺少对应文案的条目沿用英文。将输出传给 APK 构建器的 `--mst-text`。

追加 `--magic-text` 可补充魔法及其对应能力道具的词条。将 r39 的 `files/mst/Ver170_6J8jwSDW.dat`、`files/mst/Ver106_8qbVQUx5.dat`、`files/localized_texts/en/Ver65_1ZqISaBp.dat` 和 `files/localized_texts/en/Ver69_Hs9KVVnj.dat` 放入同一个 `--base` 目录。名称按魔法编号、日文原名、类型、属性和图标核对，能力道具还须匹配魔法关联。说明另外核对两版效果配置及日文主表简述。

追加 `--limit-burst-base <r39 极限技 DAT 目录>` 可一并加入极限技名称和说明。该目录需要 `files/mst` 下的 `Ver351_c5T4PIyL.dat` 与 `Ver325_0EvyjKh8.dat`，以及 `files/localized_texts/en` 下的 `Ver228_XBS8hLZD.dat` 与 `Ver231_EUsG7rlQ.dat`。两版的极限技编号、主表配置和各等级参数须一致。

用 `build_cn_esper_text.py --cn-apk <国服 APK> --manifest <本地 manifest_cache.json> --base <r39 召唤兽 DAT 目录> --mst-text <已有主词表> --output <新的本地主词表>` 加入召唤兽名称和召唤技说明。DAT 目录需要 `files/mst` 下的 `Ver32_WF57bvfG.dat`、`Ver36_tWp7f5Ma.dat`、`Ver42_zE1hx53P.dat`，以及 `files/localized_texts/en` 下的 `Ver3_148O76GI.dat`、`Ver5_k51drhZ6.dat`、`Ver5_Yjq14lAB.dat`。召唤技按两服的召唤兽编号、星级、技能关联和效果配置核对。

召唤兽列表标题来自国服文本表。详情的耐性、魔法、特殊、育成板重置、强化幻兽、幻兽成长和等级字样来自 `summon_ext3` 图集，核对两版同名图块的尺寸。

选择、强化和魔法／特殊列表的标题、空列表提示，以及成长节点的属性、耐性和技能点不足提示，按国服文本表的同名键匹配。

用 `build_unit_item_zh_cn.py` 将 r39 本地 `text_decoded` 目录（`--base`）与封存国际服的繁中 `localized_texts/zh` 目录（`--reference`）对齐。传入基准 `--apk` 以读取清单，用 `--output` 生成本地 JSON，再传给 APK 构建器的 `--mst-text`。保留原版英文、控制标签和占位符，编号相同且原英文一致的唯一匹配可进入词库。构建需要 `cryptography` 和 `opencc-python-reimplemented`。
