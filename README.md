# ai-cover · 手绘风封面 Skill

> 把一段口播稿或一个选题，变成一张「暖米纸底 + 排线马克笔字 + 白边虚线人物」的手绘风封面。
> 先出 3:4 竖版，选定后再重排 4:3 横版，16:9 按需补 —— 每个尺寸自带 QA 清单，最多重出 2 次。

适配任何支持 `SKILL.md` 的 Agent（Claude Code、Codex、DeepSeek Harness 等）。全中文、纯本地、无需任何 API Key（生图交给你自己配置的 `image-gen`）。

> ⚠️ **本仓库不自带任何人物形象素材。** 出图前必须由你指定一张 IP 形象图或真人出镜照（本地路径或上传）。

---

## 为什么需要它

文生图做封面，90% 的失败都集中在三件事上：

| 痛点 | 这个 Skill 的做法 |
|---|---|
| **风格漂移**：每次生成的「手绘感」都不一样 | 固定传 **2 张同构图风格参考图 + 1 张人物图**，附顺序写死在提示词里 |
| **文字翻车**：中文字错字、多字、糊成一团 | 标题由用户选定后才出图，提示词里有独立的「文字准确性」清单，脚本出图前拦截未替换槽位 |
| **尺寸乱做**：横版直接把竖版压扁 | 横版按 `layout-recipes.md` **重新排版**，不是裁切；`--fit-mode smart` 检测边缘避免切掉标题/人物 |

## 样张

<table>
  <tr>
    <td align="center"><img src="examples/style-A_人左下_流程图.png" width="240"><br><sub><b>构图 A</b> · 人左下 + 流程图</sub></td>
    <td align="center"><img src="examples/style-B_人右下_截图.png" width="240"><br><sub><b>构图 B</b> · 人右下 + 截图框</sub></td>
    <td align="center"><img src="examples/style-C_大字报_情绪特写.png" width="240"><br><sub><b>构图 C</b> · 大字报情绪特写</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="examples/style-D_左右PK_对比分屏.png" width="240"><br><sub><b>构图 D</b> · 左右 PK 对比</sub></td>
    <td align="center"><img src="examples/style-E_便签清单_多卡合集.png" width="240"><br><sub><b>构图 E</b> · 便签多卡清单</sub></td>
    <td align="center"><sub>样张用灰色剪影占位，只示范「白边 + 虚线描边」画法；<br>人物永远来自你自己的那张图</sub></td>
  </tr>
</table>

## 核心能力

- **5 种构图**：A 流程图 / B 真实截图 / C 大字报 / D 左右 PK / E 便签清单，按选题自动推荐
- **人物随你给**：IP 形象图或真人照都行（`--person`）；文件名命中 14 种内置姿势（`default`、`hold_left`、`coding`、`chibi_panic` 等）时自动套用对应手势描述
- **27 组校验过的配色**：重击派 17 + 高级派 10（含 3 组深色黑板底），用 CIE Lab ΔE 感知色差把关，避免「米白底上贴浅黄字」
- **防撞脸**：`pick_palette.py --commit` 记录本期色卡，下 4 期自动回避
- **出图前后双保险**：拼装提示词时同步「文字准确性」清单；出图前拦截空文件、未替换占位符、图 4 序号错配
- **智能尺寸适配**：3:4 / 4:3 / 16:9 精确像素输出，`smart` 模式检测边缘背景色，避免居中硬裁切

## 工作流

```
口播稿 / 主题 + 你的一张人物图
   │
   ├─ 0. 确认素材：没有人物图就先要（路径或上传），拿不到不出图
   ├─ 1. 出 3 版标题 ──→ 用户选（文字是唯一不能靠重出解决的）
   ├─ 2. 核对人物识别锚点（写进 person.identity）+ 构图 + 透视
   ├─ 3. 设计佐证物（流程图 / 截图框 / 对比卡 / 便签），先给用户看一眼
   ├─ 4. 抽配色（--wardrobe 填衣服主色 + 防撞脸）
   ├─ 5. 3:4 出图 ──→ 自检（qa-checklist）──→ 最多重出 2 次 ──→ 用户确认
   └─ 6. 4:3 重排（复用同一份 cover_spec.json）；16:9 用户点了才出
```

## 快速开始

### 1. 安装到你的 Agent

```bash
git clone https://github.com/<your-name>/ai-cover.git

# Claude Code
cp -r ai-cover ~/.claude/skills/ai-cover
# DeepSeek Harness / magpie
cp -r ai-cover ~/.dsh/skills/ai-cover
```

放好后对 Agent 说「做封面」或「AI 封面」即会触发。

### 2. 装脚本依赖

```bash
python -m pip install pillow numpy
node -v   # 仅用于调用出图脚本
```

生图依赖本地的 **image-gen** 技能（`generate.mjs`）。脚本会按以下顺序自动探测：

1. `--generate-script <path>`
2. 环境变量 `IMAGE_GEN_SCRIPT`
3. 同级目录 `../image-gen/scripts/generate.mjs`
4. `~/.gemini/config/skills/image-gen/scripts/generate.mjs`、`~/.dsh/skills/image-gen/scripts/generate.mjs`

没有 image-gen 也能用：加 `--dry-run`，只导出提示词和上传顺序，拿去即梦 / ChatGPT / 其他生图工具手动跑。

### 3. 准备你的人物素材（必做）

仓库**不带任何人物形象**，你必须提供一张：

| 类型 | 要求 |
|---|---|
| IP 形象（2D 角色立绘） | 全身或半身，线条与配色清楚，背景干净；识别锚点（发型、配饰、徽章、服装、特效）越明确越好 |
| 真人出镜照 | 正脸清晰、背景干净、最好带手势，少滤镜 |

两种给法，任选其一：

```bash
# A. 直接指路径（推荐，素材不用搬）
--person "D:/素材/我的IP.png"

# B. 放到 assets/persona/ 里复用，文件名可用姿势库命名（default / hold_left / coding …）
--person "assets/persona/我的IP.png"
```

> 没有素材时，Agent 会停下来向你要图，不会用文字凭空造一个角色。详见 [`assets/persona/README.md`](assets/persona/README.md)。

### 4. 试跑（不花钱、不出图）

```bash
python scripts/pick_palette.py --wardrobe 黑白 -n 3
python scripts/build_prompt.py --init-spec cover_spec.json
python scripts/gen_cover.py --ratio 3:4 --spec cover_spec.json \
  --person "<你的形象图.png>" --dry-run --out out/demo_3x4.png
```

## 脚本用法

| 脚本 | 作用 | 常用参数 |
|---|---|---|
| `scripts/build_prompt.py` | 把 `cover_spec.json` 拼成提示词，自动查色卡 + 同步文字清单 + 防错校验 | `--init-spec` 导出模板、`--spec` 输入、`--ratio` 覆盖尺寸 |
| `scripts/gen_cover.py` | 调 image-gen 出图 + 精确尺寸适配 | `--person`（**必填**）、`--ratio 3:4\|4:3\|16:9`、`--spec`/`--prompt`、`--style`（省略则按构图自动配 2 张）、`--shot`、`--fit-mode smart\|crop\|pad\|none`、`--bg-mode auto\|paper\|scene`、`--dry-run`、`--timeout` |
| `scripts/pick_palette.py` | 抽配色 / 校验 / 记录历史 | `--wardrobe 黑白`（换你衣服的主色）、`--surface light\|dark`、`--family 重击派\|高级派`、`-n 3`、`--audit`、`--commit <id> --slug <YYYYMMDD_主题>` |

完整出图：

```bash
python scripts/gen_cover.py --ratio 3:4 --spec cover_spec.json \
  --person "D:/素材/我的IP.png" \
  --out out/20261127_主题_封面_v1_3x4.png
```

> `--person` 缺失时脚本会直接报错并提示你怎么要图；image-gen 网关**不支持并发**，一张一张顺序跑，单张约 40–180 秒。

## 目录结构

```
ai-cover/
├── SKILL.md                    # Agent 读取的主流程（素材确认 → 6 步 → 交付 → 边界）
├── references/
│   ├── style-dna.md            # 风格 DNA：笔触、纸底、白边、人物规范、装饰克制度
│   ├── title-extraction.md     # 从口播稿提炼 3 版大标题 + 小标题（AI 赛道钩子库）
│   ├── prompt-template.md      # 提示词骨架与槽位说明（手动写提示词时用）
│   ├── layout-recipes.md       # 3:4 / 4:3 / 16:9 的排版与安全边距配方
│   ├── qa-checklist.md         # 出图后自查清单（文字/人物/风格/颜色/缩略图）
│   ├── palette.md              # 配色三元组模型与 ΔE 阈值说明
│   ├── palettes.json           # 27 组色卡（唯一数据源）
│   └── used.json               # 本地防撞脸历史（默认不提交）
├── scripts/                    # 3 个 Python 脚本
├── assets/persona/             # 你的形象图放这里（仓库不自带任何人物素材）
└── examples/                   # 5 张构图样张（同时作为风格参考图）+ cover_spec.example.json
```

## cover_spec.json 关键字段

```json
{
  "ratio": "3:4",
  "layout": "A",
  "topic": "code",
  "palette_id": "bangeren-teal-amber",
  "background": { "mode": "paper", "style": "sketch_scene", "scene_desc": "" },
  "title_lines": [
    { "text": "Cursor 这样配", "hook": "Cursor", "style": "inline_pop" },
    { "text": "写代码直接起飞", "hook": "直接起飞", "style": "full_pop" }
  ],
  "hook_emphasis": "underline",
  "subtitle": { "text": "3个可直接抄的规则文件模板", "highlight": "3个可直接抄", "style": "banner" },
  "person": { "mode": "ip", "identity": "黑色短发、圆框眼镜、深灰卫衣、胸口圆形徽章、右半身像素格解构",
              "pose": "default", "keep": "右手托举左侧的手势", "outline": "POP",
              "perspective": "eye_level", "distortion": "normal", "framing": "auto" },
  "proof": { "type": "flow", "steps": ["写规则", "AI生成", "自动自检", "一次跑通"] }
}
```

| 字段 | 可选值 | 说明 |
|---|---|---|
| `layout` | `A` `B` `C` `D` `E` | 构图；B 需要 `--shot` 真实截图 |
| `proof.type` | `flow` `shot` `none` `compare` `cards` | 佐证物：流程图 / 截图 / 无 / 左右 PK / 便签清单 |
| `background.mode` | `paper` `scene` | 纯色暖米纸底 / 内容关联图像底 |
| `background.style` | `sketch_scene` `halftone_collage` `dark_chalkboard` | 仅 `scene` 生效；深色底须配 `--surface dark` 色卡 |
| `person.mode` | `ip` `photo` | 2D 角色 / 真人出镜 |
| `person.identity` | 自由文本 | **人物识别锚点**，逐条列出必须保住的特征；留空则用通用描述 |
| `person.pose` | `default` `hold_left` `coding` … 或任意 | 命中内置姿势库会自动套手势描述 |
| `person.perspective` | `eye_level` `fisheye_hand` `low_angle` `high_angle` | 镜头视角 |
| `person.distortion` | `normal` `chibi_squish` `dynamic_stretch` `peek_crop` | 形体夸张度 |

## 配色系统（为什么不用 WCAG）

封面标题是巨字，靠的是**彩度撞击**而不是亮度对比：米白底上的亮黄毛刷字，WCAG 对比度只有 1.67 会判「不可读」，但它恰恰是点击率最高的那种。所以这里改用 **CIE Lab ΔE 感知色差**，阈值取自 5 张实战封面的实测下界：

| 指标 | 阈值 |
|---|---|
| ΔE(INK, BG) / ΔE(POP, BG) / ΔE(INK, POP) | ≥ 55 / ≥ 52 / ≥ 55 |
| POP 饱和度 | ≥ 0.55 |
| INK 明度 L* | ≤ 45 |
| L*(POP) − L*(INK) | ≥ 12 |

改色卡要改 `references/palettes.json`，然后跑 `python scripts/pick_palette.py --audit`。

## 常见问题

**Q：我没有 IP 形象图怎么办？**
给一张真人出镜照也能用（`person.mode = photo`）。两个都要没有？先去做一张，或用任意 2D 立绘代替 —— 但**不要指望模型凭空生成一个稳定的人物**，每期长相都会变。

**Q：想换姿势，但没有同一角色的第二张图？**
用现有这张，靠 `person.perspective` / `person.distortion` 制造镜头变化；想真正换动作，请补一张同角色不同姿势的图（同一套设定最好）。

**Q：Agent 说找不到 `image-gen`？**
装好 image-gen 技能，或用 `--generate-script` / `IMAGE_GEN_SCRIPT` 指路；只想拿提示词就加 `--dry-run`。

**Q：出图中文有错字？**
在 `cover_spec.json` 里改字后重跑，不要改图。重出前把错的那条在「文字准确性」里单独再强调一次（见 `references/qa-checklist.md` 的「重出的判断」表）。

**Q：横版被压扁了？**
别直接改尺寸。用同一份 spec 传 `--ratio 4:3` 重排，风格参考换成本期 3:4 成品。

**Q：16:9 为什么没出？**
默认不出。它会额外消耗一次生图配额，只在用户明确要的时候用 `--ratio 16:9` 生成。

**Q：`references/used.json` 需要提交吗？**
不需要，已在 `.gitignore` 里。它是本地防撞脸历史，公开仓库里保持空数组即可。

## 隐私与安全说明

本仓库开源前做过一次敏感信息排查，结论：

- ✅ 无 API Key / Token / 密码 / 私钥，无任何 `.env`、日志或缓存文件
- ✅ 文档里的绝对路径（`C:/Users/...`、`E:/...`）已全部改为仓库内相对路径
- ✅ 图片无 EXIF / PNG 文本块（无相机型号、软件、作者、GPS）
- ✅ 示例封面为灰色剪影占位，未包含真实截图、真实账号名或个人信息
- ✅ **仓库不包含任何作者本人的 IP 形象素材**；`assets/persona/` 只保留一份「怎么放你自己的图」说明，且该目录下的图片默认被 `.gitignore` 忽略（防止把本人照片误推上公开仓库）
- ✅ 个人配色历史 `references/used.json` 已重置为空

提交前建议自己再扫一遍：

```bash
grep -rniE 'sk-|api[_-]?key|secret|token|password|Users/' .
```

## 素材与授权

- **代码与文档**：MIT，见 [LICENSE](LICENSE)
- **`examples/` 中的样张**：作者原创美术资产，随仓库提供仅供学习、试用与二次创作参考；如需商用或公开发布，请替换为你自己的素材。
- **人物形象**：由使用者自行提供，版权与使用范围由使用者负责。

## 贡献

欢迎提 Issue / PR：新的构图配方、色卡（记得跑 `--audit`）、或针对其他生图后端的适配（`gen_cover.py` 里的 `find_generate_script()` 已支持环境变量覆盖）。

---

如果这个 Skill 帮你省下了画封面的时间，给个 ⭐ 就是最好的支持。
