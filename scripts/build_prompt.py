#!/usr/bin/env python3
"""结构化提示词拼装器：从 JSON spec + palettes.json 自动生成无槽位残留的封面提示词。

用法：
  # 1. 导出空白示例配置（第一次用）：
  python scripts/build_prompt.py --init-spec cover_spec.json

  # 2. 按配置拼装 3:4 提示词：
  python scripts/build_prompt.py --spec cover_spec.json --out prompt_3x4.md

  # 3. 同一份配置切到 4:3 或 16:9 重排（无需改 JSON）：
  python scripts/build_prompt.py --spec cover_spec.json --ratio 4:3 --out prompt_4x3.md
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PALETTES_FILE = HERE.parent / "references" / "palettes.json"

RATIO_LABELS = {
    "3:4": "3:4 竖版（1086×1448）",
    "4:3": "4:3 横版（1448×1086）",
    "16:9": "16:9 横版（1920×1080）",
}

LAYOUT_POSITIONS = {
    ("A", "3:4"): {
        "title": "画布上方 40% 区域，横向几乎顶满左右边距（距外沿留 ≥ 6% 安全边距）",
        "subtitle": "主标题正下方，占宽约 80%",
        "kicker": "小标题下方偏右",
        "person": "画布左下角，占宽约 48%、高约 50%，下半身顺滑收在底边，底部 12% 不放关键文字",
        "proof": "画布右下角，紧邻人物右侧（距人物手势方向不遮挡，底部留白 ≥ 12% 避开平台标题栏）",
    },
    ("A", "4:3"): {
        "title": "画布顶部偏左 2/3 区域，占高约 35%，横向铺开（合并为最多 2 行，距外沿 ≥ 10% 安全边距防裁切）",
        "subtitle": "主标题正下方，占宽约 60%",
        "kicker": "小标题右侧或正下方",
        "person": "画布左下角（或手势若朝左可放右下），占高约 60%，脸部明显大于竖版",
        "proof": "画布右下角，一排 4 格或紧凑 2×2 排列在人物旁",
    },
    ("A", "16:9"): {
        "title": "画布左侧 60% 宽度的上半部（最多 2 行，上下各留 ≥ 12% 安全边距防横版裁切）",
        "subtitle": "主标题正下方，左对齐",
        "kicker": "小标题正下方",
        "person": "画布右侧约 35% 宽、高约 82%，底边切掉（尽量避开右下角 15% 时长角标区的关键信息）",
        "proof": "画布左下角，小标题下方一排 4 格横排",
    },
    ("B", "3:4"): {
        "title": "画布上方 40% 区域，横向几乎顶满左右边距（距外沿留 ≥ 6% 安全边距）",
        "subtitle": "主标题正下方",
        "kicker": "小标题下方偏左",
        "person": "画布右下角，占宽约 48%，手掌/视线朝左侧截图形成托举讲解关系",
        "proof": "画布左下角，略微倾斜（底部 12% 不放关键文字）",
    },
    ("B", "4:3"): {
        "title": "画布顶部区域，占高约 35%（合并为最多 2 行，左右各留 ≥ 10% 安全边距防裁切）",
        "subtitle": "主标题正下方",
        "kicker": "小标题右侧",
        "person": "画布右侧，占高约 65%，手掌托举左侧截图",
        "proof": "画布左下角，略微倾斜",
    },
    ("B", "16:9"): {
        "title": "画布左侧 55% 宽度的上半部（最多 2 行，上下留 ≥ 12% 安全边距防裁切）",
        "subtitle": "主标题正下方",
        "kicker": "小标题正下方",
        "person": "画布右侧约 35% 宽，底边切掉，朝左侧截图互动",
        "proof": "画布左下角，小标题下方（避开右下角 15% 时长角标）",
    },
    ("C", "3:4"): {
        "title": "画布上半部约 50% 高度，2–3 行巨幅顶满左右（距外沿留 ≥ 6% 安全边距）",
        "subtitle": "主标题正下方，占宽约 75%",
        "kicker": "小标题下方偏右",
        "person": "画布下半部居中（占宽约 62%、高约 46%，贴紧底边切掉腰部以下），大头特写半身构图",
        "proof": "画布下半部不画流程图或截图卡片（保留主角特写与极简气泡/微章）",
    },
    ("C", "4:3"): {
        "title": "画布左侧约 58% 宽度的上半部，占高约 55%，2 行巨幅排版（距外沿 ≥ 10% 安全边距）",
        "subtitle": "主标题正下方，左对齐占宽约 55%",
        "kicker": "小标题下方左对齐",
        "person": "画布右侧约 40% 宽度、占高约 82%，大头特写半身贴底边",
        "proof": "不画流程图，保持左大字、右大特写的强冲击力",
    },
    ("C", "16:9"): {
        "title": "画布左侧约 60% 宽度，居中偏上占高约 55%，最多 2 行巨字（上下留 ≥ 12% 安全边距）",
        "subtitle": "主标题正下方，左对齐",
        "kicker": "小标题下方",
        "person": "画布右侧约 38% 宽度、占高约 86%，大头特写半身贴底边（避开右下角 15% 时长角标关键信息）",
        "proof": "不画流程图，保持左大字、右特写纯视觉冲击",
    },
    ("D", "3:4"): {
        "title": "画布顶部约 32% 高度，紧凑 2 行横向铺开（距外沿 ≥ 6% 安全边距）",
        "subtitle": "主标题正下方，占宽约 75%",
        "kicker": "小标题下方偏左",
        "person": "画布最底部正中偏右（仅占宽约 30%、高约 28%），从底边探出半身/半颗头指向右侧新方案，不遮挡对比栏文字",
        "proof": "画布中下部约 56% 高度，左右并排 PK 对比分屏（底部留白避开平台标题栏）",
    },
    ("D", "4:3"): {
        "title": "画布顶部约 28% 高度，合并为最多 2 行横向铺开（距外沿 ≥ 10% 安全边距）",
        "subtitle": "主标题正下方，紧凑一条",
        "kicker": "小标题右侧",
        "person": "画布右下角（仅占宽约 24%、高约 38%），探头指向右侧高亮新方案",
        "proof": "画布中下部约 58% 高度，左右并排 PK 对比分屏（宽敞展开）",
    },
    ("D", "16:9"): {
        "title": "画布顶部偏左 70% 宽度，紧凑最多 2 行（上下留 ≥ 12% 安全边距）",
        "subtitle": "主标题正下方或右侧",
        "kicker": "小标题下方",
        "person": "画布最右侧边缘（占宽约 24%），探头朝左侧新方案互动（避开右下角 15% 角标）",
        "proof": "画布中下部左侧约 74% 宽度，左右并排 PK 对比分屏",
    },
    ("E", "3:4"): {
        "title": "画布顶部约 32% 高度，紧凑 2 行横向铺开（距外沿 ≥ 6% 安全边距）",
        "subtitle": "主标题正下方，占宽约 78%",
        "kicker": "小标题下方偏右",
        "person": "画布右下角（仅占宽约 34%、高约 36%），从最下方卡片右侧边缘探头托举/扒边",
        "proof": "画布中下部左侧及中央（占宽约 72%、高约 55%），错落叠放手绘便签清单卡片",
    },
    ("E", "4:3"): {
        "title": "画布左侧偏上约 42% 宽、或顶部左 2/3（最多 2 行，距外沿 ≥ 10% 安全边距）",
        "subtitle": "主标题正下方",
        "kicker": "小标题下方",
        "person": "画布左下角或右下角（占宽约 28%、高约 46%），趴边/探头指点清单卡片",
        "proof": "画布中右部/中下部，3–4 张错落倾斜的手绘便签清单卡片横向/阶梯铺开",
    },
    ("E", "16:9"): {
        "title": "画布左侧约 44% 宽度的上半部（最多 2 行，上下留 ≥ 12% 安全边距）",
        "subtitle": "主标题正下方，左对齐",
        "kicker": "小标题下方",
        "person": "画布左下角（占宽约 26%、高约 45%），探头指向右侧卡片清单",
        "proof": "画布右侧约 52% 宽度（避开右下角 15% 角标），错落叠放 3–4 张手绘便签清单卡片",
    },
}

POSE_KEEP_DEFAULTS = {
    "default": "右手竖起手指朝向佐证物的手势",
    "hold_left": "右手掌托向画面左侧截图的手势与微笑讲解表情",
    "hold_left_calm": "右手掌托向画面左侧截图的手势与沉稳讲解表情",
    "coding": "双手敲击键盘的动作与专注表情",
    "idea": "右手竖指与思考灵感的神态",
    "shocked": "惊讶流汗的表情与双手握拳动作",
    "thumbs_up": "眨眼微笑与竖大拇指点赞的手势",
    "sparkle": "微笑指点的手势与轻松神态",
    "shrug": "双手摊开的无奈对比动作",
    "fisheye_point": "右手食指朝镜头前方夸张伸出的鱼眼广角透视与自信挑眉表情",
    "low_angle_cool": "低角度仰拍抱胸或轻推额前配饰的酷炫自信姿态",
    "peek_edge": "从边框/底边向上探头扒边、一只手指点上方的好奇表情",
    "chibi_panic": "Q版二头身大头压缩、双手抱头抓狂吐槽表情",
    "dash_pixel": "身体斜向前倾冲刺、身后拖出速度线与粒子尾迹的动态动作",
}

PERSPECTIVE_CLAUSES = {
    "eye_level": "",
    "fisheye_hand": "采用强广角鱼眼透视（Extreme Foreshortening）：手部/前臂或指示动作贴近镜头显著放大，头部与躯干向后退缩形成强烈纵深感。",
    "low_angle": "采用低机位仰拍视角（Low-Angle Hero Shot）：镜头由下往上仰视角色，呈现硬核、霸气、极具气场的立体张力。",
    "high_angle": "采用微俯拍斜角视角（High-Angle / Dutch Tilt）：视角略微俯视并带一点漫画倾斜动势，生动活泼。",
}

DISTORTION_CLAUSES = {
    "normal": "",
    "chibi_squish": "采用夸张 Q 版二头身压缩变形（Chibi Big-Head Squash）：头部比例刻意放大，四肢短小 Q 弹，强化喜剧吐槽/震惊张力。",
    "dynamic_stretch": "采用漫画动态拉伸变形（Dynamic Stretch）：角色身体明显斜向前倾跃动，身后拖出大量速度线与粒子拖尾。",
    "peek_crop": "采用角落探头/扒框裁切形态（Edge Peeking）：角色缩小到辅助角落，只露半身或半颗脑袋扒在卡片/底边边缘偷看指点，不抢主体空间。",
}

FRAMING_CLAUSES = {
    "auto": "",
    "half_body": "取景为半身贴底构图。",
    "closeup_head": "取景为大头/胸像特写，五官与头部发型/配饰极具冲击力。",
    "peek": "取景为边缘局部探头特写。",
    "full_dynamic": "取景为带动态透视的全身/七分身动作构图。",
}

DEFAULT_SPEC = {
    "ratio": "3:4",
    "layout": "A",
    "topic": "code",
    "palette_id": "bangeren-teal-amber",
    "background": {
        "mode": "paper",
        "style": "sketch_scene",
        "scene_desc": "",
    },
    "title_lines": [
        {"text": "Cursor 这样配", "hook": "Cursor", "style": "inline_pop"},
        {"text": "写代码直接起飞", "hook": "直接起飞", "style": "full_pop"},
    ],
    "hook_emphasis": "underline",
    "subtitle": {
        "text": "3个可直接抄的规则文件模板",
        "highlight": "3个可直接抄",
        "style": "banner",
    },
    "kicker": "",
    "person": {
        "mode": "ip",
        "pose": "user",
        "identity": "",
        "outline": "POP",
        "perspective": "eye_level",
        "distortion": "normal",
        "framing": "auto",
        "keep": "",
    },
    "proof": {
        "type": "flow",
        "arrangement": "auto",
        "steps": ["写规则", "AI生成", "自动自检", "一次跑通"],
    },
    "has_shot": False,
    "decor": "",
    "extra_color": "",
}

ASCII_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9.+-]*")


def load_palette(palette_id):
    if not PALETTES_FILE.exists():
        sys.exit(f"❌ 找不到色卡文件：{PALETTES_FILE}")
    data = json.loads(PALETTES_FILE.read_text(encoding="utf-8"))
    for p in data.get("palettes", []):
        if p["id"] == palette_id:
            return p
    valid = ", ".join(p["id"] for p in data.get("palettes", []))
    sys.exit(f"❌ 未知 palette_id：{palette_id}\n可用色卡：{valid}")


def build_prompt(spec, ratio_override=None, has_shot_override=None, person_pose_hint=None):
    ratio = ratio_override or spec.get("ratio", "3:4")
    if ratio not in RATIO_LABELS:
        sys.exit(f"❌ 不支持的比例：{ratio}（可选 3:4 / 4:3 / 16:9）")

    layout = spec.get("layout", "A").upper()
    if layout not in ("A", "B", "C", "D", "E"):
        sys.exit(f"❌ 不支持的构图：{layout}（可选 A / B / C / D / E）")

    pal = load_palette(spec["palette_id"])
    bg = pal["bg"]
    ink = pal["ink"]
    ink2 = pal.get("ink2")
    pop = pal["pop"]
    pal_surface = pal.get("surface", "light")

    bg_cfg = spec.get("background") or {}
    bg_mode = (bg_cfg.get("mode") or "paper").strip().lower()
    bg_style = (bg_cfg.get("style") or "sketch_scene").strip().lower()
    scene_desc = (bg_cfg.get("scene_desc") or "").strip()
    if bg_mode not in ("paper", "scene"):
        sys.exit(f"❌ 不支持的 background.mode：{bg_mode}（可选 paper / scene）")
    if bg_mode == "scene":
        if bg_style not in ("sketch_scene", "halftone_collage", "dark_chalkboard"):
            sys.exit(f"❌ 不支持的 background.style：{bg_style}（可选 sketch_scene / halftone_collage / dark_chalkboard）")
        if not scene_desc:
            sys.exit("❌ 当 background.mode='scene' 时，必须填写 background.scene_desc 描述主题背景内容")
        if bg_style == "dark_chalkboard" and pal_surface != "dark":
            print("⚠️  提示：dark_chalkboard 建议选用 surface='dark' 色卡（如 bangeren-chalk-amber），以免深色文字糊在暗底上。", file=sys.stderr)
        if bg_style != "dark_chalkboard" and pal_surface == "dark":
            print("⚠️  提示：当前色卡为 surface='dark'，仅建议配合 background.style='dark_chalkboard' 使用。", file=sys.stderr)
    elif pal_surface == "dark":
        print("⚠️  提示：paper 纸底模式请勿搭配 surface='dark' 色卡。", file=sys.stderr)

    has_shot = spec.get("has_shot", False) if has_shot_override is None else has_shot_override
    extra_color = spec.get("extra_color", "").strip()
    extra_color_clause = f"、{extra_color}" if extra_color else ""

    title_lines = spec.get("title_lines", [])
    if not title_lines:
        sys.exit("❌ spec.title_lines 不能为空")
    if ratio in ("4:3", "16:9") and len(title_lines) > 2:
        print(
            f"⚠️  提示：{ratio} 横版建议合并成最多 2 行主标题（当前 {len(title_lines)} 行），"
            "请确认文字不会挤占画面。",
            file=sys.stderr,
        )

    pos = LAYOUT_POSITIONS[(layout, ratio)]

    # 1. 收集【文字准确性】和【主标题】逐行描述，确保 100% 一致
    text_items = []
    title_desc_lines = []
    english_tokens = []

    for idx, line in enumerate(title_lines, 1):
        txt = line["text"].strip()
        hook = (line.get("hook") or "").strip()
        style = line.get("style", "inline_pop" if hook else "ink")
        if not txt:
            sys.exit(f"❌ title_lines 第 {idx} 行为空")
        if hook and hook not in txt:
            sys.exit(f"❌ 第 {idx} 行标题「{txt}」中找不到钩子词「{hook}」")

        text_items.append(f"- 主标题第 {idx} 行：「{txt}」")
        for tok in ASCII_WORD_RE.findall(txt):
            if tok not in english_tokens:
                english_tokens.append(tok)

        line_ink = ink2 if (idx == 2 and ink2 and style == "ink2") else ink
        if style == "full_pop" or (hook and hook == txt):
            title_desc_lines.append(f"- 第 {idx} 行「{txt}」：整行使用 {pop}，字形更大更醒目。")
        elif hook:
            title_desc_lines.append(
                f"- 第 {idx} 行「{txt}」：非钩子部分用 {line_ink}，钩子词「{hook}」整段改用 {pop}，字更大更重。"
            )
        else:
            title_desc_lines.append(f"- 第 {idx} 行「{txt}」：整行使用 {line_ink}。")

    if english_tokens:
        quoted = "、".join(f"`{t}`" for t in english_tokens)
        title_desc_lines.append(f"- 英文词 {quoted} 必须拼写完全准确，用极粗手写连笔体呈现。")

    hook_emp_mode = spec.get("hook_emphasis", "underline")
    if hook_emp_mode == "highlight":
        hook_emphasis = f"钩子词底下垫一块浅亮黄荧光笔色块，不遮挡排线笔画。"
    elif hook_emp_mode == "none":
        hook_emphasis = "钩子词不额外加下划线或底块。"
    else:
        hook_emphasis = f"钩子词下方画一条 {pop} 粗手绘马克笔下划线（略微倾斜、有飞白）。"

    # 2. 小标题
    sub = spec.get("subtitle", {})
    sub_text = (sub.get("text") or "").strip()
    sub_hi = (sub.get("highlight") or "").strip()
    sub_style = sub.get("style", "banner")
    if not sub_text:
        sys.exit("❌ spec.subtitle.text 不能为空")
    if sub_hi and sub_hi not in sub_text:
        sys.exit(f"❌ 小标题「{sub_text}」中找不到高亮词「{sub_hi}」")
    text_items.append(f"- 小标题：「{sub_text}」")

    if sub_style == "highlighter":
        hi_clause = f"，其中「{sub_hi}」改用 {pop}" if sub_hi else ""
        if pal_surface == "dark":
            subtitle_block = f"一笔柔和暗青/琥珀半透荧光笔横扫过，上面写亮色（{ink}）粗体手写中文「{sub_text}」{hi_clause}。"
        else:
            subtitle_block = f"一笔浅黄荧光笔横扫过，上面写深色（{ink}）粗体手写中文「{sub_text}」{hi_clause}。"
    else:
        hi_clause = f"，其中「{sub_hi}」改用 {pop} 亮色突出" if sub_hi else ""
        banner_txt_color = "#12151C" if pal_surface == "dark" else "白色"
        subtitle_block = f"一条 {ink} 马克笔刷色横幅（边缘不规则、略微倾斜），横幅内写{banner_txt_color}粗体手写中文「{sub_text}」{hi_clause}。"

    # 3. 第三层小字条（可选）
    kicker = (spec.get("kicker") or "").strip()
    if kicker:
        text_items.append(f"- 第三层小字条：「{kicker}」")
        kicker_block = f"【第三层小字条】{pos['kicker']}\n一条浅黄荧光笔短条，上面写 {ink} 粗体手写中文「{kicker}」。\n"
    else:
        kicker_block = ""

    # 4. 人物 / IP 设定（支持透视、形体夸张与取景）
    person = spec.get("person", {})
    p_mode = person.get("mode", "ip")
    p_pose = person_pose_hint or person.get("pose", "default")
    p_keep = (person.get("keep") or "").strip() or POSE_KEEP_DEFAULTS.get(
        p_pose, "原始手势方向、服装细节与表情"
    )
    outline_choice = person.get("outline", "POP").upper()
    outline_color = ink if outline_choice == "INK" else pop
    sticker_px = "12–14px" if bg_mode == "scene" else "10px"

    persp_key = (person.get("perspective") or "eye_level").strip()
    dist_key = (person.get("distortion") or "normal").strip()
    frame_key = (person.get("framing") or "auto").strip()
    if persp_key not in PERSPECTIVE_CLAUSES:
        sys.exit(f"❌ 不支持的 person.perspective：{persp_key}")
    if dist_key not in DISTORTION_CLAUSES:
        sys.exit(f"❌ 不支持的 person.distortion：{dist_key}")
    if frame_key not in FRAMING_CLAUSES:
        sys.exit(f"❌ 不支持的 person.framing：{frame_key}")
    dyn_clauses = [
        c for c in (PERSPECTIVE_CLAUSES[persp_key], DISTORTION_CLAUSES[dist_key], FRAMING_CLAUSES[frame_key]) if c
    ]
    dyn_block = ("\n" + " ".join(dyn_clauses)) if dyn_clauses else ""

    if p_mode == "photo":
        fig3_desc = (
            "- 图 3：本期出镜的真人照片。严格保持本人脸型、五官、年龄感、发型、穿搭与手势，去掉图 3 的原有背景。"
        )
        person_desc = (
            f"使用图 3 的真人形象（{p_keep}全部严格保留，不美化、不换脸、不卡通化），去掉原背景。{dyn_block}\n"
            f"人物外轮廓两层描边：紧贴人物一圈明显的**白色贴纸边**（约 {sticker_px}，必须有），外面再一圈 {outline_color} 手绘虚线描边 —— 和图 1 一样。"
        )
        forbid_person = "卡通化人物、美化改脸、换衣服、改变手势方向"
    else:
        identity = (person.get("identity") or "").strip()
        identity_desc = identity or "角色的 2D 扁平画风、发型、服装、配色、配饰与所有标志性细节"
        fig3_desc = (
            f"- 图 3：本期出镜的 2D IP 角色。必须严格保持图 3 的角色设定与核心识别特征：{identity_desc}。"
            "只要角色本身，去掉图 3 的背景（纯黑/纯白/灰底全部去掉）。"
            "严禁水平镜像翻转角色，也严禁把角色身上的文字、字母或徽章写反。"
        )
        person_desc = (
            f"使用图 3 的 2D IP 角色，严格保留其 2D 扁平画风、核心识别特征（{identity_desc}）以及 {p_keep}，"
            f"去掉图 3 的原有背景，严禁水平镜像翻转角色。{dyn_block}\n"
            f"角色外轮廓两层描边：紧贴角色轮廓一圈明显的**白色贴纸边**（约 {sticker_px}，白边是本系列识别符号，必须有），外面再一圈 {outline_color} 手绘虚线描边 —— 和图 1 一样。"
        )
        forbid_person = "把角色改成 3D 渲染或写实真人、抹掉核心识别特征、水平镜像翻转角色或写反角色身上的文字/徽章"

    # 5. 佐证物
    proof = spec.get("proof", {})
    default_proof_type = "shot" if has_shot else (
        "none" if layout == "C" else ("compare" if layout == "D" else ("cards" if layout == "E" else "flow"))
    )
    p_type = proof.get("type", default_proof_type)
    card_fill = "#1D2432" if pal_surface == "dark" else "#FBF5E8"
    scene_card_note = f"每张卡片内部填充实心纸底（{card_fill}），确保文字与场景背景完全隔离清晰可读。" if bg_mode == "scene" else ""

    if p_type == "none":
        badge = (proof.get("badge") or "").strip()
        if badge:
            text_items.append(f"- 极简微章/气泡：「{badge}」")
            proof_desc = f"不画流程图或截图框；仅在人物旁点缀 1 个极简手绘对话气泡或小徽章「{badge}」（{pop} 描边，{card_fill} 实心底）。"
        else:
            proof_desc = "不画流程图、不画截图卡片，保持版面干净聚焦在超大主标题与人物特写上。"
    elif p_type == "cards":
        cards = proof.get("cards", [])
        if not (2 <= len(cards) <= 4):
            sys.exit(f"❌ 便签清单 cards 建议为 2–4 张（当前 {len(cards)} 张）")
        card_lines = []
        for idx, c in enumerate(cards, 1):
            num = f"{idx:02d}"
            c_title = (c.get("title") or "").strip()
            c_sub = (c.get("desc") or "").strip()
            if not c_title:
                sys.exit(f"❌ proof.cards 第 {idx} 张 title 不能为空")
            text_items.append(f"- 卡片 {num}：「{num}」「{c_title}」" + (f"「{c_sub}」" if c_sub else ""))
            is_last = (idx == len(cards))
            border = f"{pop} 粗手绘边框高亮" if is_last else f"{ink} 手绘边框"
            tilt = "微向左倾" if idx % 2 == 1 else "微向右倾"
            sub_part = f"，小字补充「{c_sub}」" if c_sub else ""
            card_lines.append(
                f"  - 第 {idx} 张（{tilt}）：{border}，实心底（{card_fill}），左侧圆形编号「{num}」+ 极简扁平小图标（浅色圆底），右侧粗手写字「{c_title}」{sub_part}。"
            )
        proof_desc = (
            f"错落叠放的 {len(cards)} 张手绘圆角手帐便签卡片（不要画成 2×2 方格）：\n"
            + "\n".join(card_lines)
            + (f"\n{scene_card_note}" if scene_card_note else "")
        )
    elif p_type == "shot":
        if not has_shot:
            sys.exit("❌ proof.type 为 'shot' 时，必须设置 has_shot=true 并通过 --shot 传入图 4")
        shot_caption = (proof.get("caption") or "").strip()
        if shot_caption:
            text_items.append(f"- 截图说明标签：「{shot_caption}」")
            cap_line = f"截图下方配一个极简手绘标签「{shot_caption}」。"
        else:
            cap_line = ""
        proof_desc = (
            f"放置图 4 的真实截图，界面与文字内容原样呈现，不要重绘或杜撰界面细节。"
            f"外面套一圈 {pop} 手绘虚线边框（若为场景背景可再垫一圈白色贴纸边隔离），略微倾斜，像贴在纸上。{cap_line}"
        )
    elif p_type == "compare":
        old_label = (proof.get("old_label") or "旧写法").strip()
        new_label = (proof.get("new_label") or "新模板").strip()
        b1 = (proof.get("bubble1") or "太啰嗦").strip()
        b2 = (proof.get("bubble2") or "老出错").strip()
        new_badge = (proof.get("new_badge") or "直接可用").strip()
        text_items.append("- 中间分隔标记：「VS」")
        for lbl in (old_label, new_label, b1, b2, new_badge):
            if lbl:
                text_items.append(f"- 对比卡片文字：「{lbl}」")
        badge_clause = f"，底部小标签「{new_badge}」" if new_badge else ""
        proof_desc = (
            f"左右 PK 对比分屏卡片：中央用一条粗手绘闪电锯齿线或弯箭头分隔并写手写体「VS」；\n"
            f"- 左栏（旧方案）：浅灰手绘边框卡片「{old_label}」（实心底 {card_fill}），内画凌乱斜线草稿，配两个浅灰手绘气泡「{b1}」「{b2}」与灰色叉号；\n"
            f"- 右栏（新方案）：{pop} 粗手绘边框高亮卡片「{new_label}」（实心底 {card_fill}），内画整齐模块化横线与 {pop} 大对勾{badge_clause}。"
        )
    else:
        steps = [s.strip() for s in proof.get("steps", []) if s.strip()]
        if not (3 <= len(steps) <= 4):
            sys.exit(f"❌ 流程图 steps 建议为 3–4 格（当前 {len(steps)} 格）")
        raw_arr = (proof.get("arrangement") or "auto").strip()
        if raw_arr == "auto":
            arr = "一排横排" if ratio in ("4:3", "16:9") else "2×2"
        else:
            arr = raw_arr
        for i, st in enumerate(steps, 1):
            text_items.append(f"- 流程图第 {i} 格：「{st}」")
        steps_str = " → ".join(f"「{s}」" for s in steps)
        z_rule = (
            "2×2 排列时严格按 Z 字形路线，**只画 3 个箭头**：左上 → 右上，右上斜向 ↙ 左下，左下 → 右下（绝不画多余双向箭头）。"
            if "2" in arr
            else "各格之间按阅读顺序用黑色小箭头依次连接。"
        )
        proof_desc = (
            f"和图 1、图 2 一样的手绘流程图：{len(steps)} 个手绘圆角方框（{arr} 排列），{ink} 手绘线框，{scene_card_note}"
            "每个框里画一个极简扁平小图标（图标下垫一块很浅的低饱和色圆底），图标下方是中文标签：\n"
            f"{steps_str}。\n{z_rule}\n"
            f"最后一格「{steps[-1]}」改用 {pop} 粗框强调（它是结论）。"
        )

    # 6. 背景块 & 装饰 & 图4说明
    if bg_mode == "scene":
        if bg_style == "halftone_collage":
            bg_block = (
                f"在暖米白纸底（{bg}）之上铺一层低对比度单色/双色半调网点（Halftone）印刷拼贴纹理背景，主题意象为「{scene_desc}」。"
                "背景必须显著淡化/柔焦处理（视觉权重低于 25%），严禁出现清晰背景文字、伪英文乱码或抢夺主标题注意力的高对比图案。"
            )
            title_contrast_note = "\n为保证文字从图像背景上炸出来，主标题文字可带极细的高对比手绘轮廓隔离或局部淡米白纸底衬托。"
            bg_label = f"半调印刷拼贴场景底（{bg} 基调）"
        elif bg_style == "dark_chalkboard":
            bg_block = (
                f"深色黑板/夜色纸面背景（{bg}），带有细腻磨砂纸纹与极淡的粉笔暗纹/场景氛围「{scene_desc}」。"
                "背景纹路保持极低对比度与暗部克制，严禁出现清晰背景文字或刺眼写实霓虹光晕。"
            )
            title_contrast_note = "\n主标题与线条采用高对比度粉笔马克笔质感，笔画内部保留平行排线笔触与飞白。"
            bg_label = f"深色黑板主题底（{bg}）"
        else:
            bg_block = (
                f"在暖米白奶油纸底（{bg}）之上绘制极低饱和度的淡彩手绘马克笔/水彩主题背景，内容意象为「{scene_desc}」。"
                "背景保持高明度洗淡与柔和虚化感（像垫在文字底下的淡彩铅笔草图），严禁背景中出现任何清晰文字、杂乱线条或写实 3D 照片感。"
            )
            title_contrast_note = "\n为确保主标题从淡彩场景底上清晰跳出，保持文字极粗笔画，必要时在笔画外沿加一圈轻微高对比轮廓线。"
            bg_label = f"淡彩手绘场景底（{bg} 基调）"
        forbid_bg = "写实摄影背景、高对比杂乱背景抢戏、背景里出现假英文/乱码"
    else:
        bg_block = f"暖米白奶油纸色背景（{bg}），有细微纸张颗粒。不要纯白、不要渐变、不要深色背景。"
        title_contrast_note = ""
        bg_label = f"暖米纸底（{bg}）"
        forbid_bg = "纯白或深色背景、杂乱背景图案"

    shot_line = (
        "\n- 图 4：真实产品/终端/新闻截图，内容原样放置，不要重绘或杜撰界面细节。"
        if has_shot
        else ""
    )
    decor = (spec.get("decor") or "").strip() or (
        f"极度克制：放射状短线只放 2 组（画布右上角一组、人物头部斜上方一组）；"
        f"主标题两侧完全不要放射短线；最多 1 个 {pop} 空心四角星；"
        f"一条从小标题弯向佐证物的 {ink} 手绘箭头；除此之外不要任何散落点点、小圆圈或多余星星。"
    )

    ip_color_exemption = (
        "；仅人物自身设定里的标志性配色（角色自带的高饱和点缀色）保留原色，不扩染到标题或流程图"
        if p_mode != "photo"
        else ""
    )

    layout_note = (
        "注意：这是从 3:4 竖版按横版重新排版（不是裁切或压扁竖版）。"
        if ratio in ("4:3", "16:9")
        else ""
    )

    prompt = f"""附件说明：
- 图 1、图 2：风格参考，**只学它们的风格**（排线马克笔字体笔触、配色方式、人物白色贴纸边+虚线描边、手绘卡片画法、装饰克制度、排版比例），不要照抄它们的文字和内容。如果参考图里人物是灰色剪影或别人，**一律不要画出来**，人物只用图 3。
{fig3_desc}{shot_line}

---

一张 {RATIO_LABELS[ratio]} 中文自媒体口播视频封面（构图 {layout}），整体手绘贴纸海报风格和图 1、图 2 一致。{layout_note}

【文字准确性 —— 最重要】
画面里只允许出现下面这些文字，每个字和英文拼写必须一模一样，不得增删改写，不要出现任何其他文字或英文乱码：
{chr(10).join(text_items)}

【底】
{bg_block}

【主标题】{pos['title']}
和图 1、图 2 一样：粗马克笔反复涂出来的字，笔画内部能看到一道道平行的排线笔触，边缘毛糙、有飞白。{title_contrast_note}
{chr(10).join(title_desc_lines)}
{hook_emphasis}

【小标题】{pos['subtitle']}
{subtitle_block}

{kicker_block}【人物】{pos['person']}
{person_desc}

【佐证物】{pos['proof']}
{proof_desc}

【装饰】
{decor}

【颜色纪律】
只用 {ink}（主色）、{pop}（撞色）{extra_color_clause}、白色、{bg_label}{ip_color_exemption}；流程图/卡片图标底可用很浅的低饱和色。
{pop} 用在钩子词、下划线、描边、强调框和少量装饰上，总面积约 20–35%，不要超过 {ink}。不要出现其他显眼杂色。

【禁止】
规整印刷体中文（如黑体/宋体）、3D 图标、玻璃拟态、霓虹发光、{forbid_person}、{forbid_bg}、多余文字、照抄参考图的文字、主标题两侧散落点点。
"""
    leftover = re.findall(r"\{\{[^{}\n]+\}\}", prompt)
    if leftover:
        sys.exit(f"❌ 内部拼装异常，残留未替换槽位：{leftover}")
    return prompt


def build_prompt_from_file(spec_path, ratio_override=None, has_shot_override=None, person_pose_hint=None):
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    return build_prompt(
        spec,
        ratio_override=ratio_override,
        has_shot_override=has_shot_override,
        person_pose_hint=person_pose_hint,
    )


def main():
    ap = argparse.ArgumentParser(description="从 JSON 配置拼装 ai-cover 提示词")
    ap.add_argument("--init-spec", help="导出示例 JSON 配置文件路径")
    ap.add_argument("--spec", help="输入 JSON 配置文件路径")
    ap.add_argument("--ratio", choices=["3:4", "4:3", "16:9"], help="覆盖 spec 中的尺寸比例")
    ap.add_argument("--has-shot", action="store_true", help="强制启用图 4 截图说明")
    ap.add_argument("--out", help="输出 prompt_*.md 路径（不传则打印到 stdout）")
    a = ap.parse_args()

    if a.init_spec:
        dest = Path(a.init_spec)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(DEFAULT_SPEC, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"✅ 已生成示例配置：{dest}")
        return 0

    if not a.spec:
        ap.error("请提供 --spec <配置文件> 或 --init-spec <输出路径>")

    prompt = build_prompt_from_file(
        a.spec,
        ratio_override=a.ratio,
        has_shot_override=True if a.has_shot else None,
    )
    if a.out:
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(prompt, encoding="utf-8")
        print(f"✅ 已拼装并校验通过：{out}")
    else:
        print(prompt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
