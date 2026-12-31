# r54 简中版 9150 的国服资源接入

当前开发分支的增量、校验和复测说明见 [9151 简中构建](zh-cn-9151.md)。本页的覆盖量保留为 9150 发布基线。

本流程接续 [9149 商店和召唤构建](zh-cn-shop.md)，使用本地小米渠道国服 APK、国际服中文档案和 r54 原版数据，在简体中文模式下显示译文。保留原始英文、存档、安装包身份以及资源版本。原始游戏素材和构建输出留在工作区的 `local-assets/`。

## 准备与生成

以下 PowerShell 命令在三个仓库的共同父目录运行。沿用原有的 Python 3.10 以上环境、Pillow、OpenCC、UnRAR 和兵员资料。macOS 使用同样的脚本，改用本地的 `python3`、UnRAR 及相同字体文件。换用其他字体时要重新确认字宽和换行。

```powershell
$scriptDir = 'FFBE_localization/scripts'
$root = 'local-assets/offline/r54/development'
$test = 'local-assets/zh-cn-options/test'
$unit = "$test/units-items"
$packs = "$root/zh-units/verified-inputs"
$base = "$root/zh-shop/out"
$dest = "$root/zh-official"
$manifest = "$unit/reference/manifest_cache.json"
$cn = 'local-assets/cn/apk/com.seasun.ffbecn.mi.apk'
$bundle = 'local-assets/offline/r54/phone/Exvius-r54-full.zip'

# 仅在首次准备或更换原件后执行，目标目录须为新路径。
python "$scriptDir/prepare_official_inputs.py" `
  --apk "$cn" --bundle "$bundle" --manifest "$manifest" `
  --archive 'local-assets/global-archive/ffbe_gl_contentserver_archive.rar' `
  --unrar 'C:/Program Files/WinRAR/UnRAR.exe' --output "$dest/ready"

python "$scriptDir/build_official_catalog.py" `
  --packs "$packs" --inputs "$dest/ready" --manifest "$manifest" --base "$base" `
  --navigation "$unit/navigation-with-esper-reset.json" `
  --npc-names "$test/story/activities-battle/global/dialogue-npc-names.json" `
  --quest-details "$unit/quest-details.json" `
  --summon-index 'ffbe-offline/source/server/summon/index.json' --output "$dest/out"

python "$scriptDir/build_official_frames.py" `
  --packs "$packs" --inputs "$dest/ready" --base "$base/shop-captions.zip" `
  --font 'C:/Windows/Fonts/NotoSansSC-VF.ttf' --output "$dest/out/official-captions.zip"

python "$scriptDir/build_official_scenes.py" `
  --apk "$cn" --bundle "$bundle" `
  --base "$test/story/activities-battle/global/dialogue-speakers.tar" `
  --output "$dest/out/official-story.tar"

python -m unittest discover -s "$scriptDir" -p 'test_*.py'
```

## 交给游戏构建器

沿用 `ffbe-offline/source/exvius/build_zh_cn_preview.py` 的 r54 简中构建参数，调整以下输入。保留原有设置、导航、说话人、战斗、修改器、离线资源清单和签名配置。

| 参数 | 输入 |
| --- | --- |
| `--unit-ui` | `$base/unit-ui.json` |
| `--official-ui` | `$dest/out/official-ui.json` |
| `--mst-text` | `$dest/out/mst-text.json` |
| `--ui-sprites` | `$dest/out/official-captions.zip` |
| `--story-patch` | `$dest/out/official-story.tar` |
| `--story-column` | `8`，不含行号的语言列序号 |
| `--quest-details` | `$dest/out/quest-details.json` |

## 如何判断能否复用

- 国服表中同名键存在不同译文时不取最后一项。先校验英文版本、语义、数字和控制符，再选择确定的译文。单纯相同的编号可能在不同地区指向完全不同的任务。以离线版的挑战条件、星级、票券、活动内容和道具关联为准。
- `official-terms.json` 按数据表分别保存英文、既有译名和国服译名的 SHA-256 前 16 位。只复用已核对过的配对。人名和魔法名另查英文词界与中文旧译，离线版自建兑换表仅接受能唯一匹配完整兵员名的记录。不要全局替换短词。
- 界面、主表、对话字段和任务详情页分别校验。任务列表和详情页从同一份词库生成，原有英语详情原样保留，补入新版任务。原文为 `N/A` 的四个说明字段仍保留原值。色彩、字体样式损坏的攻略仅对双语原文均已核对的记录修正。
- 国服本身含繁体标题、旧活动和历史购买示例。英、中像素摘要和原始画布必须匹配。保留原生按钮位置、票券图标、原版奖励及页码，必要时按照 r54 版式重排标题和说明。旧版功能示例注明原版规则。图块布局有改动时复核输出的 `layout`，再同步游戏构建器的 `OFFICIAL_LAYOUT_SHA256`。
- 剧情文件按版本路径、文件名与行号定位。对照国服时仅移除文件名中的版本前缀。额外等待和说话人标记仅按已校验的脚本处理，最终控制符序列必须与 r54 一致。写入后重新读取每行，核对已有语言列未变。旧剧情包逐个保留，非文字文件不参与翻译。
- 简中显示文本的半角字母、数字和标点转成全角。保留换行、占位符、控制参数、分隔符、网址、资源键及英文回退。`BATTLE_TEXT_ELEMENT_RESIST_LIST` 使用八个 ASCII 冒号分隔九个元素标签。改动后在战斗中右滑兵员面板，检查耐性名称是否与各自百分比同行。时间和正文里可见的冒号仍使用全角。

## 核验 9150

本轮 `official-coverage.json` 使用键数统计。新增 88,037 个主表键和 3,766 个界面键，共 91,803 个。复用已有词条、修订 44,446 个既有主表键和生成详情页均单列。国服主表中 125,242 个键与当前数据同名，其中 113,512 个采用了与本地国服文本完全一致的显示值。其余包括历史译文、适配、补译和保留项。该分母只涵盖可以对上键的两版主表。

合并输出有 2,668 个双语图块和 940 个剧情包。新增 71 个场景包，共 2,318 条非空记录，含人名、选项和重复版本。1,768 条沿用国服措辞，550 条经过适配或补译。场景范围、记录数、文本键数不能相加推算整部游戏的汉化率。

在已安装原签名 r54 的隔离测试机上覆盖升级。对照中英文的好友页、次元夹缝、莫古利大臣兑换页、特殊任务详情、土之神殿挑战条件和攻略页。确认语言切换后图片与文字一起切换，重启保留选择。发布前另核对 APK 身份、46 个资源包的清单、既有存档及真机显示。

在上述目录和 PowerShell 环境中，将 `$apk` 设为本次构建的 APK 路径。以下命令用上一版简中包和本轮本地输入复核签名包内的文本目录、中英文图块、任务详情、剧情文件及资源清单。另用 Android SDK 的 `apksigner verify --print-certs` 对照签名证书。

```powershell
python ffbe-offline/source/exvius/verify_zh_cn_resources.py `
  --apk "$apk" --previous 'local-assets/offline/r54/zh-cn5/exvius-offline-v0.2.11-zh-cn.5.apk' `
  --inputs "$dest/out" --unit-ui "$base/unit-ui.json" `
  --options 'FFBE_localization/locales/zh-CN/options.json' `
  --navigation "$unit/navigation-with-esper-reset.json" `
  --npc-names "$test/story/activities-battle/global/dialogue-npc-names.json"
```
