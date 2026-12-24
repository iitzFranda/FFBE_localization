# r54 商店与召唤简中

游戏构建号 9149 沿用 r54 的存档和资源。先按 [兵员与道具构建说明](zh-cn-options.md) 生成 `zh-units/verified-inputs` 和 `zh-units/out`，再生成本轮增量。只在本地读取已有的完整 ZIP、国际服档案和上一步的产物。新生成的图集和词库只用于打包。

## Windows PowerShell

在三个仓库的共同父目录运行。沿用兵员构建的 Python、Pillow、OpenCC、UnRAR 和字体。macOS 使用相同的 Python 脚本，将路径、命令续行符和字体改为本机对应项。更换字体后重新核对排版。

```powershell
$locale = 'FFBE_localization'
$unit = 'local-assets/zh-cn-options/test/units-items'
$base = 'local-assets/offline/r54/development/zh-units'
$shop = 'local-assets/offline/r54/development/zh-shop'
$manifest = "$unit/reference/manifest_cache.json"

# 只提取一次。已有同版输入时从下一条命令继续。
python "$locale/scripts/prepare_shop_inputs.py" `
  --bundle 'local-assets/offline/r54/phone/Exvius-r54-full.zip' `
  --archive 'local-assets/global-archive/ffbe_gl_contentserver_archive.rar' `
  --unrar 'C:/Program Files/WinRAR/UnRAR.exe' `
  --manifest $manifest --output "$shop/inputs"

python "$locale/scripts/build_shop_catalog.py" `
  --packs "$base/verified-inputs" --inputs "$shop/inputs" --base "$base/out" `
  --shops 'ffbe-offline/source/server/content/permanent_shops.json' `
  --manifest $manifest --navigation "$unit/navigation-with-esper-reset.json" `
  --output "$shop/out"

python "$locale/scripts/build_shop_captions.py" `
  --base "$base/out/unit-captions.zip" --packs "$base/verified-inputs" `
  --inputs "$shop/inputs" --font 'C:/Windows/Fonts/NotoSansSC-VF.ttf' `
  --output "$shop/out/shop-captions.zip"

python -m unittest discover -s "$locale/scripts" -p 'test_*.py'
```

将 `$shop/out` 下的 `unit-ui.json`、`mst-text.json`、`shop-captions.zip` 分别传给游戏构建器的 `--unit-ui`、`--mst-text`、`--ui-sprites`。保留原有语言选项、导航、剧情、战斗、说话人及任务参数。

## 覆盖与校验

- `shop-coverage.json` 按键统计本次新增的显示文案。同一商品的名称、长说明和短说明分开计数。排除已由旧词库接管的键、空白、占位行和含义不明确的记录。统计值不代表所有图片和场景都经过实机验收。
- `shop-ui.json` 以界面键和对应英文的 SHA-256 前 16 位绑定补译。`shop-terms.json` 保存本地礼包名、术语和按原文摘要匹配的整句译文。国际服中文表需同时匹配键及英文内容。复用兵员、道具和技能名时，英文对应多个不同译名的记录交给明确的术语或单条补译处理。
- 常驻商店按离线引擎的商店和商品顺序生成编号。先校验 `permanent_shops.json` 全文摘要，统一换行后计算。源表变动时，先核对新版本的编号算法、奖励类型、道具编号、数量与信赖度。只为原表未收录的编号补文案。兑换条件、消耗和存档保持原逻辑。
- `shop-captions.json` 绑定原图像素摘要、译文和绘制方式。按原始尺寸生成中英两套图块。切换语言时保留按钮位置、按下态、价格和图标。新增或移动图块后核对输出 ZIP 内 `frames.json` 中 `scope` 为 `shop` 的各项，同步检查游戏侧 `SHOP_LAYOUT_SHA256`。
- 切换语言后分别回到首页、礼包详情、素材四页、兑换筛选、常驻与限时召唤。核对筛选数量、单抽／连抽／用券按钮、阶数和奖励说明。含英文的活动宣传图按实际素材另行处理。
