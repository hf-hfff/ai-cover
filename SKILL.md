---
name: ai-cover
description: 手绘风封面 Skill（AI 代码 / AI 资讯 / 提示词分享博主适用）。输入口播稿/文章/主题 → 由用户提供 IP 形象图或真人照（本地路径或直接上传，仓库不自带任何形象素材）→ 出标题给用户选 → 设计 AI 工作流/对比图/Prompt 卡片 → 调用本地 image-gen（gpt-image-2.6）先出 3:4 竖版封面，选定后再重排生成 4:3 横版（16:9 横版作为可选项，用户选择后才生成）。每个尺寸自检→重新生成最多 2 次。触发词：做封面、AI封面、口播封面、视频封面、手绘封面、出三个尺寸封面、换个配色重做封面。
---

# 手绘风封面 Skill（ai-cover）

**最重要的一条：每次出图都要传 2 张风格参考图 + 1 张人物图。**
只靠文字描述，模型画不出这种「暖米纸底 + 排线马克笔字 + 白边虚线人物」的感觉；带上参考图，风格才能稳定对上。

## 前置依赖

- **Python 3.9+**，并装好 `Pillow`、`numpy`：`python -m pip install pillow numpy`
- **Node.js**（用于调用出图脚本）
- **image-gen 技能**（同目录下的 `image-gen/scripts/generate.mjs`，或已配置 `IMAGE_GEN_SCRIPT` 环境变量）。没有它也能用：加 `--dry-run` 只导出提示词，拿去即梦 / ChatGPT 手动画。
- **一张人物素材**（IP 形象图或真人出镜照）—— 没有它不要出图，见下一步。

## 动手前

1. 读 `references/style-dna.md`（手绘风格规则）。
2. **确认人物素材**（本仓库不自带任何 IP 形象）：
   - 看 `assets/persona/` 里有没有图。**有** → 直接用，`--person` 指向该文件。
   - **没有** → 必须向用户要：请用户**给一个本地文件路径，或直接上传图片**。IP 形象图、真人出镜照都可以；要求正脸或半身、背景干净、最好带手势。
   - **拿不到图就停下来**，不要让模型用文字凭空造一个人物。
3. 记住这张图的「识别锚点」（发型、服装、配饰、徽章、标志性配色/特效、手势方向），后面写进 `cover_spec.json` 的 `person.identity` 与 `person.keep`。

## 输入

| 输入 | 必给 | 没给怎么办 |
|---|---|---|
| 口播稿 / 视频主题 / 提示词内容 | ✅ | 问用户要 |
| **人物形象（IP 形象图 / 真人照）** | ✅ | 先查 `assets/persona/`；没有就**必须让用户给路径或上传**，拿不到不出图 |
| 封面标题 | ❌ | 第 1 步按 `references/title-extraction.md` 帮他出 3 版选 |
| 真实截图（IDE / 终端 / AI 界面 / 新闻卡） | ❌ | 有就放截图（构图 B），没有就画手绘流程图/Prompt 卡片（构图 A） |
| 额外参考封面 | ❌ | 默认用 `examples/` 自带样板；用户若给新参考图则替换 |

## 流程

### 0. 开头确认（一条消息问完，只问缺的信息）

- **已有可用人物素材**（`assets/persona/` 有图，或用户之前给过路径）：只问「这期讲什么（口播稿/主题）？」和「有没有想放的真实截图（如代码终端、AI 新闻图、Prompt 效果对比图）？」。
- **还没有人物素材**：先要素材 ——「请给我一张你的出镜照或 IP 形象图（正脸/半身，背景干净，最好带手势）；可以发本地文件路径，也可以直接上传」。可以同时把「这期讲什么」一起问掉。

### 1. 出标题 → 用户选
按 `references/title-extraction.md`（已针对 AI 代码 / AI 资讯 / 提示词分享优化）出封面大标题 3 版、小标题 3 版，标出推荐。
- 英文 AI 工具名（如 `Claude`、`Cursor`、`Prompt`、`Agent`）保留英文，用极粗手写连笔体。
- **用户选完再往下走。** 文字是唯一不能靠重新出图解决的东西。

### 2. 核对人物特征（姿势、透视、识别锚点）
- **以用户给的那张图为准**：手势方向、服装、发型、配色、配饰/徽章/文字全部照搬，不美化、不卡通化、不换脸、不改动作。
- **识别锚点写进 spec**：把要保住的特征逐条写进 `person.identity`（例：`黑色短发、圆框眼镜、深灰卫衣、胸口圆形徽章、右半身像素格解构`，或真人版的 `短发、黑框眼镜、深灰卫衣`），把本期手势/表情写进 `person.keep`。
- **需要更多姿势**：请用户再补一张同一角色的图（同一角色不同动作最好），或沿用现有图；**不要自行改写角色长相**。`assets/persona/` 里文件名命中姿势库（`default`、`hold_left`、`hold_left_calm`、`coding`、`idea`、`shocked`、`thumbs_up`、`sparkle`、`shrug`、`fisheye_point`、`low_angle_cool`、`peek_edge`、`chibi_panic`、`dash_pixel`，共 14 个）时会自动套用对应手势描述，详见 `assets/persona/README.md`。
- **按构图挑图**：构图 B（人右下、截图在左）优先选「手掌托向左侧」的图；构图 C 优先鱼眼/仰拍/Q 版大特写；构图 D / E 优先探头扒框的图。
- **透视与形体多样性**：`cover_spec.json` 的 `person.perspective`（`eye_level` / `fisheye_hand` / `low_angle` / `high_angle`）、`person.distortion`（`normal` / `chibi_squish` / `dynamic_stretch` / `peek_crop`）、`person.framing` 可调整镜头感与夸张度。
- **绝对不镜像翻转**：不水平翻转人物，不把角色身上的文字、徽章、字母写反。

### 3. 设计佐证物 → 给用户看一眼
根据选题与构图选择最合适的佐证物（先给用户看一眼再出图）：
- **构图 A · AI 工作流流程图**（默认 `flow`，3–4 格，每格 2–5 字，最后一格是结论）：如 `写规则 → AI 生成 → 自动自检 → 一次跑通`。
- **构图 B · 真实界面 / 资讯截图**（`shot`）：真实 IDE/终端/跑分/新闻卡截图 + POP 手绘虚线框。
- **构图 C · 大字报情绪特写**（`none`）：不画流程图与截图框，专注超大主标题 + 强透视人物特写（可选 1 个极简小徽章）。
- **构图 D · 左右 PK 对比分屏**（`compare`）：左旧方案（吐槽气泡 ❌）`VS` 右高亮新方案（对勾 ✅）。
- **构图 E · 手帐便签多卡清单**（`cards`）：3 张错落叠放的编号便签卡片（`01`/`02`/`03`），适合多技巧盘点/MCP 合集。

### 4. 选背景样式、配色和构图
- **构图选型（A–E）**：流程图选 **A**；主截图选 **B**；锐评/强结论特写选 **C**；前后对比/评测 PK 选 **D**；多条技巧/工具清单选 **E**。
- **背景样式（`background`）**：默认 `mode: "paper"`（纯色暖米纸底）；可选 `mode: "scene"`（内容关联图像背景）：`sketch_scene`（淡彩手绘场景底，最推荐）、`halftone_collage`（半调网点印刷拼贴底）、`dark_chalkboard`（深色黑板/夜色底，须配 `--surface dark` 色卡）。
- **抽配色**（`--wardrobe` 填你人物图里的衣服主色，如 `黑白`、`灰绿`、`牛仔蓝`、`深灰`）：
```bash
python scripts/pick_palette.py --wardrobe 黑白 -n 3
# 若用 dark_chalkboard 深色黑板底，追加 --surface dark：
python scripts/pick_palette.py --wardrobe 黑白 --surface dark -n 3
```
浅底优先推荐：`bangeren-teal-amber`（代码/教程主力）、`bangeren-pine-gold`（Prompt/工作流）、`bangeren-indigo-coral`（模型评测/拆解）、`bangeren-ink-orange`（资讯/强结论）；深底推荐 `bangeren-chalk-amber`、`bangeren-chalk-coral`、`bangeren-chalk-cyan`。

### 5. 出 3:4 竖版
1. **推荐用脚本拼装提示词**（自动查 `palettes.json`、同步 `【文字准确性】` 清单并做防错校验，避免手填漏槽位）：
   - 将本期结构化配置存为 `<工作目录>/cover_spec.json`（可用 `python scripts/build_prompt.py --init-spec cover_spec.json` 生成模板；`examples/cover_spec.example.json` 是一份可参考的完整示例）。
   - 或手动按 `references/prompt-template.md` 填好 `<工作目录>/prompt_3x4.md`（UTF-8）。
2. 调用 `scripts/gen_cover.py`（自动探测本地 `image-gen`，支持省略 `--style` 按 `layout` 自动匹配 2 张同风格样板，并在出图前拦截未替换的 `{{...}}` 占位符和附件序号错配）：
```bash
python scripts/gen_cover.py --ratio 3:4 --spec cover_spec.json \
  --person <你的形象图.png> [--shot <截图路径>] --out <工作目录>/<主题>_封面_v1_3x4.png
```
   - `--person` **必填**：用户给的那张 IP 图或真人照。没有就先回去要（脚本也会直接报错提醒）。
   - 也可把 `--spec cover_spec.json` 换成 `--prompt prompt_3x4.md`。
   - 参考图顺序：**和本期构图相同的那张放第一张**（构图 B 时 `style-B` 放第一张）。
   - 单张生图耗时约 40–180 秒，且 **`image-gen` 网关不支持并发请求**，务必单张顺序运行，不要并发。
   - 若只想导出提示词手动去即梦/ChatGPT 生成，加 `--dry-run`。
3. 看图，按 `references/qa-checklist.md` 自查：**每个尺寸「自检 → 重新生成」最多 2 次**（即最多出 `_v1`、`_v2`；若 `_v2` 仍有小瑕疵也直接呈现并如实说明，不再自动重跑）。
4. 发给用户确认。

### 6. 补 4:3 横版（16:9 为可选项，用户选择后才生成）
用户确认 `3:4` 后，按 `references/layout-recipes.md` 重排生成 **`4:3` 横版**（直接复用同一份 `cover_spec.json` 传 `--ratio 4:3` 即可，主标题合并成 2 行），风格参考换成 **本期 3:4 成品 + 1 张同构图样板**。
- **重跑上限**：同样遵循**自检 → 重新生成最多 2 次**（最多到 `_v2`）。
- **智能尺寸适配**：`gen_cover.py` 默认使用 `--fit-mode smart`，在 `4:3` / `16:9` 适配目标像素时会检测边缘是否有文字/人物，避免居中硬裁切掉标题或人物。
- **`16:9` 横版**：默认**不生成**，仅在用户明确选择或要求补 `16:9` 时，才用 `--ratio 16:9` 顺序重排生成（`image-gen` 网关不支持并发，切勿并发调用）。

## 交付

- `<主题>_封面_v<N>_3x4.png` / `_4x3.png`（以及用户选择时才出的 `_16x9.png`）
- 本期 `cover_spec.json` 与各尺寸对应的 `prompt_*.md`（下次改字直接修改重跑）
- **记录本期色卡（防下 4 期撞脸）**：
```bash
python scripts/pick_palette.py --commit <palette_id> --slug <YYYYMMDD_主题>
```
- 一句话说明：用了哪组配色、哪个构图、哪张人物图、哪两张风格参考

> 每次 `--commit` 都会写入 `references/used.json`（本地防撞脸历史）。这份记录属于个人工作日志，默认已在 `.gitignore` 的忽略清单里，不会推到公开仓库。

## 边界

- **不改用户选定的文字。**
- **不覆盖旧版本**，每次出新图加版本号（脚本会拒绝覆盖）。
- **一张封面只讲一件事。**
- **不杜撰界面**：用真实截图时不让模型重绘 UI。
- **不魔改人物**：2D 角色不 3D 化、不写实化、不抹掉标志性特征；真人照不美化、不卡通化、不换脸、不改手势；任何情况都不水平镜像翻转。
- **没有人物素材就不出图**：先向用户要路径或上传，别用文字糊一个角色出来。
