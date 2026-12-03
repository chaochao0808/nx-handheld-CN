# 中文本地化（i18n）

本项目是 NX Redux 的简体中文分支。界面翻译**不在每个调用点改文案**，而是在绘制阶段查表：
所有文字最终都会经过 `workspace/all/common/api.c` 里的 `GFX_renderText` /
`GFX_measureText` / `GFX_getCachedText` / `GFX_renderTextWrapped` / `GFX_truncateText` /
`GFX_fitTextCached`，在这些入口调用 `I18N_tr()` 即可让**整个系统**（主菜单、设置、
模拟器内菜单、Tool、pak 脚本的对话框）一起变成中文，且与上游代码的冲突面积最小
——思路取自 [NextUI-CN](https://github.com/PandaQuQ/NextUI-CN)，但因为它已经和上游
分叉很多，这里改成"绘制期查表"而不是逐处包 `TR()`。

翻译同时作用在测量上，所以列表宽度、截断、"..." 的位置都是按中文算的。

## 词典

`skeleton/SYSTEM/i18n/zh_CN.lang`（装机后是 `SD 卡/.system/i18n/zh_CN.lang`）：

```
# 英文原文=中文   （左边必须与代码里的英文一字不差，区分大小写）
Settings=设置
Save State=保存即时存档
Achievement Unlocked: %s=成就解锁：%s
```

匹配规则（见 `api.c` 的 `I18N_tr`）：

1. **整串匹配**：`"Settings"` 直接命中；
2. **词组替换**：只对**标签型**文本生效——不含 `. ! ? ;`、不超过 4 个词、
   不超过 40 字节（`I18N_LABEL_*`），按"最长优先、按词边界"替换，所以
   `"Battery: 85%"`、`"DAC Volume"` 这类拼接标签能变成 `"电池: 85%"`、`"DAC 音量"`；
3. **整条译完才采用**：替换后若还剩带小写字母的英文单词（`"Failed to load"`
   → `"失败 to load"`），就整条放弃、保持英文；全大写缩写（`DAC`/`USB`/`SD`）
   和带数字的单位（`12h`、`85%`）允许保留；
4. 已经含非 ASCII 字符的文本原样返回（避免译文被二次翻译）；
5. 值是 UTF-8，可以写 `\n` 指定换行（消息框/说明文字会按行拆分）。

第 2、3 条是有意为之：句子半中半英（`"连接 to WiFi and try again."`）比整句英文
更难读，所以长句只能靠"整串"条目翻译——收集长句见下面的 `list_missing.ps1`。

改完词典**不需要重新编译**：把新的 `zh_CN.lang` 拷到卡上的 `.system/i18n/` 重
启程序即可。也可以用环境变量 `NX_I18N_LANG` 指定别的词表做测试。

## 工具（仓库根目录下运行）

Python 部分（推荐，Windows 上装好 python 即可）：

| 脚本 | 用途 |
| --- | --- |
| `tools/i18n/check_lang.py` | **提交前必跑**：重复键、printf 占位符不匹配、源码里不存在的键（还会指出"源码里其实是大写"这类写法差异） |
| `tools/i18n/list_todo.py` | 生成待译清单 `i18n_todo.tsv`，带 `文件:行号` 出处；`--dir settings` 只看一个模块 |
| `tools/i18n/i18n_sim.py` | 用 Python 逐字节复刻 `I18N_tr`，26 条回归断言 + 覆盖率/耗时统计（本机没有 C 工具链时靠它验证行为） |
| `tools/i18n/syntax_check.py` | 用 tree-sitter 解析 `api.c` 中的本地化代码块，查语法错误（不需要编译器） |
| `tools/i18n/i18n_extract.py` | 上面两个脚本共用的提取器：合并 C 相邻字面量、跳过日志/注释行 |

PowerShell 部分（早期版本，仍可用；索引不含跨行合并句，可能误报）：

| 脚本 | 用途 |
| --- | --- |
| `tools/i18n/extract_strings.ps1` | 扫全树，导出所有候选英文字面量 → `i18n_candidates.txt` |
| `tools/i18n/list_ui_text.ps1` | 只导出"像界面文案"的多词字符串 → `i18n_ui.tsv` |
| `tools/i18n/list_missing.ps1` | 列出源码里还是英文的界面文案 |
| `tools/i18n/check_lang.ps1` | 同 `check_lang.py`，但索引按单行取，跨行拼接句会误报 |
| `tools/i18n/build_lang.ps1` / `pair_upstream.ps1` | 用 NextUI-CN 的 `zh_CN.lang` 做初始对照（已经用过，键名归一化后匹配） |

```powershell
python tools/i18n/check_lang.py
# entries: 1107
# all good
```

`check_lang.py` 报"not found in the sources"说明左边的英文写错了（或大小写不符），
那种键在设备上永远不会命中——这是最常见的问题，务必保持干净。

## 扩充翻译

1. `python tools/i18n/list_todo.py --dir settings` 生成待译清单（带出处，方便判断语境）；
2. 把清单里的条目按 `英文=中文` 追加到 `zh_CN.lang`；
3. `python tools/i18n/check_lang.py`；
4. 打包/装机，重启进入界面确认（无需改代码）。

注意两种"看起来简单其实会踩坑"的键：

- **跨行拼接的句子**要写成拼接后的完整一句（`i18n_extract.py` 已经这么抽取了）；
- **界面标签常常是全大写**（`BACK`、`GAMES`、`MENU`），写成 `Back` 永远不会命中。

## 换字体（中文字库）

界面字体就是 `.system/res` 里的一个 TTF：

- 出厂是 `font1.ttf`（MiSans，含中文字形），由 `Makefile` 在构建时下载到
  `build/SYSTEM/res/`，仓库里不存这个文件；
- **想换字体**：把任意 `.ttf` / `.otf`（必须含中文字形）丢进 SD 卡的
  `.system/res/`，然后进 **设置 ＞ 外观 ＞ 字体** 选择即可，选中立即生效，
  选择结果写进 `minuisettings.txt` 的 `fontfile=`；
- 配置里存的是**文件名**而不是全路径，所以整张卡换设备也不用改；
- 选中的文件被删掉时会自动回落到 `font1.ttf`，`font1.ttf` 也没了则自动挑目录里
  第一个可用字体，避免界面无字；
- 扫描时跳过 `font1-arabic.ttf`（阿拉伯语配套字面，不是 UI 字体）。

实现落点：`config.c` 的 `CFG_getFontFile` / `CFG_setFontFile`（路径拼接与回落）、
`settings.c` 的 `init_font_choices`（扫描 `RES_PATH`）+ 外观页第一项。
`ui_font.c` 的运行时字体缓存通过 `GFX_setFontReloadHook` 自动失效，换字体不需要
重启程序。

## 开机 / 加载画面（show2）

`workspace/all/show2` 是独立程序（开机 splash、安装进度、PortMaster/Splore 启动提示），
不链接 `api.c`，所以它自己带了一份精简的查表逻辑：

- **字体**：先试 `.system/res/font1.ttf`（中文字形），失败才用编译进去的 28KB ASCII 子集。
  只有用上系统字体时才会翻译——否则出现方块字，比英文更糟；
- **文案**：整串查 `.system/i18n/zh_CN.lang`（不搞词组替换，这里的消息都是完整句）；
- **超宽自动缩字号**：中文比 ASCII 宽，一行放不下时用 0.7 倍字号重画，不会溢屏；
- 文案来源是 shell 脚本（`show2.elf --text="Installing..."`）和 PortMaster 的
  `install.sh` 经 FIFO 推来的进度行，所以这些键登记在 `tools/i18n/extra_keys.txt`，
  `check_lang.py` 不会把它们当成写错的键。

## 已知限制

- **控制台名称（Game Boy / Atari 2600 …）保持英文**，与 NextUI-CN 一致。
- 配置文件、存档、金手指文件里的值仍是英文键名（翻译只发生在绘制阶段，不影响功能）。
- 设置页、模拟器内菜单、工具界面、开机/加载画面都已覆盖；`nextui` 的动态提示和
  少数低层错误信息还有英文，用 `list_todo.py` 继续补，未译的保持英文原文
  （不会出现半中半英）。
