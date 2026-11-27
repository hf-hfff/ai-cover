#!/usr/bin/env python3
"""手绘风 AI 封面出图脚本：对接本地 image-gen (generate.mjs)，内置提示词防错校验与智能尺寸适配。

用法：
  # 直接用提示词文件出图：
  python scripts/gen_cover.py --prompt prompt_3x4.md --ratio 3:4 \
      --style examples/style-A_人左下_流程图.png --style examples/style-B_人右下_截图.png \
      --person assets/persona/你的形象图.png --out ./主题_封面_v1_3x4.png

  # 或直接用结构化 spec JSON 自动拼装提示词并出图：
  python scripts/gen_cover.py --spec cover_spec.json --ratio 3:4 \
      --style examples/style-A_人左下_流程图.png --style examples/style-B_人右下_截图.png \
      --person assets/persona/你的形象图.png --out ./主题_封面_v1_3x4.png

  # 只打印提示词 + 上传顺序，拿去别的生图工具用：
  python scripts/gen_cover.py --dry-run ...（参数同上）

附件顺序固定：先 --style，再 --person，再 --shot。提示词里的「图 1/图 2/图 3…」按这个顺序写。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# 最终交付的精确像素尺寸（对齐 layout-recipes.md）
EXACT_SIZES = {
    "3:4": (1086, 1448),
    "4:3": (1448, 1086),
    "16:9": (1920, 1080),
}

# 传给 image-gen (gpt-image-2.6) 的生图画布尺寸
GEN_SIZES = {
    "3:4": "1152x1536",
    "4:3": "1536x1024",
    "16:9": "1536x1024",
}

PLACEHOLDER_RE = re.compile(r"\{\{[^{}\n]+\}\}")
TEMPLATE_MARKER_RE = re.compile(r"^##\s+(提示词骨架|槽位怎么填|为什么一定要带参考图)", re.MULTILINE)


def find_generate_script(explicit=None):
    """按优先级自动探测 image-gen 的 generate.mjs 路径。"""
    if explicit:
        return explicit if os.path.exists(explicit) else None

    here = Path(__file__).resolve()
    candidates = [
        os.environ.get("IMAGE_GEN_SCRIPT"),
        str(here.parents[2] / "image-gen" / "scripts" / "generate.mjs"),
        str(Path.home() / ".gemini" / "config" / "skills" / "image-gen" / "scripts" / "generate.mjs"),
        str(Path.home() / ".dsh" / "skills" / "image-gen" / "scripts" / "generate.mjs"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def find_node():
    node = shutil.which("node")
    if node:
        return node
    candidates = [
        r"C:\Program Files\nodejs\node.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\nodejs\node.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def validate_prompt(body, has_shot, style_count):
    """出图前防错校验：拦截未替换槽位、空文件、附件序号错配。"""
    stripped = body.strip()
    if not stripped:
        sys.exit("❌ 提示词文件为空，已中止出图。")

    if TEMPLATE_MARKER_RE.search(stripped):
        sys.exit("❌ 传入的是提示词模板说明文档（含 '## 提示词骨架' 等标题），请先用 build_prompt.py 拼装后再出图。")

    placeholders = sorted(set(PLACEHOLDER_RE.findall(stripped)))
    if placeholders:
        sys.exit(f"❌ 提示词中存在未替换的槽位占位符：{', '.join(placeholders)}。请补全后再出图。")

    mentions_fig4 = ("图 4" in stripped) or ("图4" in stripped)
    if has_shot and not mentions_fig4:
        print("⚠️  警告：传入了 --shot（图 4），但提示词正文中未提及「图 4」。", file=sys.stderr)
    if not has_shot and mentions_fig4:
        sys.exit("❌ 提示词中引用了「图 4」，但未传入 --shot 截图文件。请检查附件或删掉图 4 说明。")

    if style_count != 2:
        print(f"⚠️  提示：当前传入了 {style_count} 张风格参考图（建议固定传 2 张以保证风格稳定）。", file=sys.stderr)


def _sample_edge_bg(arr, edge="all"):
    """从图像边缘采样纸底中位数颜色，失败时兜底暖米白。"""
    import numpy as np

    h, w, _ = arr.shape
    patches = []
    m = max(4, min(16, h // 40, w // 40))
    if edge in ("all", "corners"):
        patches = [arr[:m, :m], arr[:m, -m:], arr[-m:, :m], arr[-m:, -m:]]
    elif edge == "lr":
        patches = [arr[:, :m], arr[:, -m:]]
    elif edge == "top":
        patches = [arr[:m, :]]
    pixels = np.concatenate([p.reshape(-1, 3) for p in patches], axis=0)
    # 过滤掉明显非米白纸底的深色像素（优先取亮度较高的纸底像素）
    luma = pixels.mean(axis=1)
    bright = pixels[luma >= 200]
    chosen = bright if len(bright) >= max(8, len(pixels) // 4) else pixels
    return tuple(int(round(v)) for v in np.median(chosen, axis=0))


def _is_clean_strip(strip_arr, bg_rgb, tol=28, max_fg_ratio=0.025):
    """判断待裁切边缘条带是否几乎全为背景色，避免切掉文字或人物。"""
    import numpy as np

    if strip_arr.size == 0:
        return True
    diff = np.abs(strip_arr.astype(np.int16) - np.array(bg_rgb, dtype=np.int16))
    fg = (diff.max(axis=2) > tol)
    return float(fg.mean()) <= max_fg_ratio


def find_default_styles(layout="A"):
    """按构图 A-E 自动从 examples/ 挑选 2 张风格参考（同构图放图 1）。"""
    ex_dir = Path(__file__).resolve().parent.parent / "examples"
    layout = (layout or "A").upper()
    primary = sorted(ex_dir.glob(f"style-{layout}_*.png"))
    fallback_a = sorted(ex_dir.glob("style-A_*.png"))
    fallback_b = sorted(ex_dir.glob("style-B_*.png"))
    picks = []
    for cand in primary + fallback_a + fallback_b:
        s = str(cand)
        if s not in picks:
            picks.append(s)
        if len(picks) >= 2:
            break
    return picks


def _pad_reflect_feather(resized, tw, th, paste_x, paste_y):
    """非纯色背景补边：对画布做镜像延展并在延展区柔化过渡，避免出现纯色死边。"""
    import numpy as np
    from PIL import Image, ImageFilter

    src = np.array(resized)
    sh, sw, _ = src.shape
    pad_top = max(0, paste_y)
    pad_bottom = max(0, th - (paste_y + sh))
    pad_left = max(0, paste_x)
    pad_right = max(0, tw - (paste_x + sw))

    padded = np.pad(src, ((pad_top, pad_bottom), (pad_left, pad_right), (0, 0)), mode="reflect")
    padded = padded[:th, :tw, :]
    blurred = np.array(Image.fromarray(padded).filter(ImageFilter.GaussianBlur(radius=6)))

    # 仅在扩展边界处融合轻微柔化，保持原图区域锐利无损
    mask = np.ones((th, tw, 1), dtype=np.float32)
    mask[pad_top:pad_top + sh, pad_left:pad_left + sw, :] = 0.0
    out = (src_full := padded.astype(np.float32)) * (1.0 - mask) + blurred.astype(np.float32) * mask
    del src_full
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def fit_exact(path, size, mode="smart", bg_mode="paper"):
    """将生成图精确适配到目标交付尺寸。

    mode:
      - smart（默认）：同比例直接缩放；横版差异比例优先检查是否会切到前景，
        若会切字/切人物则：纯色纸底用采样纸底色补边；非纯色场景底（bg_mode='scene'）用镜像柔化延展补边。
      - crop：强制居中裁切
      - pad：强制四周补底色
      - none：保持模型原生输出尺寸
    """
    if mode == "none":
        return False, "none"
    try:
        from PIL import Image
        import numpy as np
    except ImportError:
        print("  （未安装 Pillow/numpy，保留模型原生输出尺寸；如需精确适配请运行：pip install pillow numpy）")
        return False, "no-pillow"

    im = Image.open(path).convert("RGB")
    if im.size == size:
        return False, "exact"

    tw, th = size
    src_ratio = im.width / im.height
    dst_ratio = tw / th

    if mode == "smart" and abs(src_ratio - dst_ratio) <= 0.015:
        im.resize((tw, th), Image.LANCZOS).save(path)
        return True, "resize-exact"

    if mode == "crop":
        scale = max(tw / im.width, th / im.height)
        im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
        left, top = (im.width - tw) // 2, (im.height - th) // 2
        im.crop((left, top, left + tw, top + th)).save(path)
        return True, "crop-center"

    if mode == "pad":
        arr = np.array(im)
        bg = _sample_edge_bg(arr, "corners")
        scale = min(tw / im.width, th / im.height)
        nw, nh = round(im.width * scale), round(im.height * scale)
        resized = im.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGB", (tw, th), bg)
        canvas.paste(resized, ((tw - nw) // 2, (th - nh) // 2))
        canvas.save(path)
        return True, "pad-center"

    # smart 模式：尽量不切文字和人物
    arr = np.array(im)
    bg = _sample_edge_bg(arr, "corners")

    if dst_ratio > src_ratio:
        # 目标更宽（如 1536x1024 -> 1920x1080 16:9）
        # 先检查居中裁切上下是否干净
        scale_crop = tw / im.width
        nh_crop = round(im.height * scale_crop)
        cut_tb = max(0, (nh_crop - th) // 2)
        src_cut = round(cut_tb / scale_crop)
        if src_cut > 0 and _is_clean_strip(arr[:src_cut, :], bg) and _is_clean_strip(arr[-src_cut:, :], bg):
            resized = im.resize((tw, nh_crop), Image.LANCZOS)
            top = (nh_crop - th) // 2
            resized.crop((0, top, tw, top + th)).save(path)
            return True, "smart-crop-tb"

        # 上下有字或人物 -> 按高缩放并在左右补纸底，保留上下完整画面
        scale = th / im.height
        nw = round(im.width * scale)
        resized = im.resize((nw, th), Image.LANCZOS)
        lr_bg = _sample_edge_bg(arr, "lr")
        left_clean = _is_clean_strip(arr[:, :6], lr_bg)
        right_clean = _is_clean_strip(arr[:, -6:], lr_bg)
        if not right_clean and left_clean:
            paste_x = tw - nw  # 右侧人物贴边时锚定右边
        elif not left_clean and right_clean:
            paste_x = 0        # 左侧内容贴边时锚定左边
        else:
            paste_x = (tw - nw) // 2
        if bg_mode != "paper":
            _pad_reflect_feather(resized, tw, th, paste_x, 0).save(path)
            return True, "smart-reflect-lr"
        canvas = Image.new("RGB", (tw, th), lr_bg)
        canvas.paste(resized, (paste_x, 0))
        canvas.save(path)
        return True, "smart-pad-lr"
    else:
        # 目标更方/更高（如 1536x1024 -> 1448x1086 4:3）
        scale_crop = th / im.height
        nw_crop = round(im.width * scale_crop)
        cut_lr = max(0, (nw_crop - tw) // 2)
        src_cut = round(cut_lr / scale_crop)
        if src_cut > 0 and _is_clean_strip(arr[:, :src_cut], bg) and _is_clean_strip(arr[:, -src_cut:], bg):
            resized = im.resize((nw_crop, th), Image.LANCZOS)
            left = (nw_crop - tw) // 2
            resized.crop((left, 0, left + tw, th)).save(path)
            return True, "smart-crop-lr"

        # 左右有内容会被切 -> 按宽缩放并补上下底（优先补顶部，保住底边贴边人物）
        scale = tw / im.width
        nh = round(im.height * scale)
        resized = im.resize((tw, nh), Image.LANCZOS)
        top_bg = _sample_edge_bg(arr, "top")
        bottom_clean = _is_clean_strip(arr[-6:, :], bg)
        top_clean = _is_clean_strip(arr[:6, :], bg)
        if not bottom_clean and top_clean:
            paste_y = th - nh  # 人物贴底边时把补白全放顶部
        else:
            paste_y = (th - nh) // 2
        if bg_mode != "paper":
            _pad_reflect_feather(resized, tw, th, 0, paste_y).save(path)
            return True, "smart-reflect-tb"
        canvas = Image.new("RGB", (tw, th), top_bg)
        canvas.paste(resized, (0, paste_y))
        canvas.save(path)
        return True, "smart-pad-tb"


def main():
    ap = argparse.ArgumentParser(description="AI 博主手绘风封面出图")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--prompt", help="提示词文件（UTF-8，按 prompt-template.md 或 build_prompt.py 组装）")
    group.add_argument("--spec", help="结构化 JSON 配置文件（自动调用 build_prompt.py 生成提示词）")
    ap.add_argument("--ratio", required=True, choices=EXACT_SIZES.keys())
    ap.add_argument("--style", action="append", default=[], help="风格参考图，传 2 张（配合 --spec 时可省略以按构图自动匹配）")
    ap.add_argument("--person", help="出镜人物照或 IP 形象（必填；用户没提供就先向用户要）")
    ap.add_argument("--shot", action="append", default=[], help="可选：真实产品/终端/新闻截图")
    ap.add_argument("--out", required=True, help="输出 PNG 的路径")
    ap.add_argument("--prompt-out", help="配合 --spec 使用：保存生成的提示词路径（默认写到输出同目录）")
    ap.add_argument("--fit-mode", default="smart", choices=["smart", "crop", "pad", "none"], help="尺寸适配策略（默认 smart，避免切字）")
    ap.add_argument("--bg-mode", default="auto", choices=["auto", "paper", "scene"], help="背景模式（auto 从 spec 读取；scene 启用镜像柔化补边）")
    ap.add_argument("--model", default="gpt-image-2.6", help="image-gen 模型名称")
    ap.add_argument("--generate-script", default=None, help="手动指定 image-gen 的 generate.mjs 路径")
    ap.add_argument("--dry-run", action="store_true", help="不出图，只校验证件、打印提示词和上传顺序")
    ap.add_argument("--timeout", type=int, default=300, help="单次生图超时秒数（默认 300s）")
    a = ap.parse_args()

    if not a.person:
        sys.exit(
            "❌ 缺少人物 / IP 形象图。\n"
            "   请用 --person <图片路径> 指定（IP 形象图或真人出镜照；正脸/半身，背景干净，最好带手势）。\n"
            "   用户没有现成素材时，先向他索取本地路径或让他上传图片，不要凭空生成人物。"
        )

    out = os.path.abspath(a.out)
    styles = list(a.style)
    bg_mode = "paper" if a.bg_mode == "auto" else a.bg_mode

    if a.spec:
        spec_path = os.path.abspath(a.spec)
        if not os.path.exists(spec_path):
            sys.exit(f"❌ 找不到配置文件：{spec_path}")
        with open(spec_path, encoding="utf-8") as f:
            spec_data = json.load(f)
        if not styles:
            styles = find_default_styles(spec_data.get("layout", "A"))
        if a.bg_mode == "auto":
            bg_mode = (spec_data.get("background") or {}).get("mode", "paper")
        from build_prompt import build_prompt_from_file
        ratio_tag = a.ratio.replace(":", "x")
        prompt_path = os.path.abspath(a.prompt_out) if a.prompt_out else os.path.join(os.path.dirname(out), f"prompt_{ratio_tag}.md")
        pose_hint = Path(a.person).stem
        body = build_prompt_from_file(
            spec_path,
            ratio_override=a.ratio,
            has_shot_override=bool(a.shot),
            person_pose_hint=pose_hint,
        )
        os.makedirs(os.path.dirname(prompt_path), exist_ok=True)
        with open(prompt_path, "w", encoding="utf-8") as f:
            f.write(body)
        print(f"📝 已由 {os.path.basename(spec_path)} 拼装提示词 -> {prompt_path}")
    else:
        if not os.path.exists(a.prompt):
            sys.exit(f"❌ 找不到提示词文件：{a.prompt}")
        prompt_path = os.path.abspath(a.prompt)
        with open(prompt_path, encoding="utf-8") as f:
            body = f.read()

    images = [os.path.abspath(p) for p in styles + [a.person] + a.shot]
    for p in images:
        if not os.path.exists(p):
            sys.exit(f"❌ 找不到附件：{p}")

    validate_prompt(body, has_shot=bool(a.shot), style_count=len(styles))

    w, h = EXACT_SIZES[a.ratio]
    gen_size = GEN_SIZES[a.ratio]

    if a.dry_run:
        roles = (["风格参考"] * len(styles)) + ["人物/IP"] + (["截图"] * len(a.shot))
        print("=== 按这个顺序上传图片 ===")
        for i, (p, r) in enumerate(zip(images, roles), 1):
            print(f"图 {i}（{r}）：{p}")
        print(f"\n=== 然后粘贴下面的提示词（目标 {a.ratio}，{w}×{h}）===\n")
        print(f"目标尺寸：{a.ratio}，{w}×{h}。\n\n{body}")
        return

    if os.path.exists(out):
        sys.exit(f"❌ {out} 已存在。不覆盖旧版本，请换个版本号（如 _v2）再跑。")

    generate_script = find_generate_script(a.generate_script)
    if not generate_script:
        sys.exit(
            "❌ 未找到 image-gen 的 generate.mjs 脚本。"
            "请确认已安装 image-gen 技能，或通过 --generate-script / 环境变量 IMAGE_GEN_SCRIPT 指定，或使用 --dry-run。"
        )

    node_bin = find_node()
    if not node_bin:
        sys.exit("❌ 未找到 node，请确认 Node.js 已安装或加入 PATH。")

    os.makedirs(os.path.dirname(out), exist_ok=True)

    # 组装包含尺寸导向的临时提示词文件，避免命令行编码问题
    prompt_with_size = f"目标尺寸：{a.ratio}（{w}×{h}），请严格按该横竖比例构图。\n\n{body}"
    merged_prompt_path = os.path.join(os.path.dirname(out), f".tmp_prompt_{os.path.basename(out)}.md")
    with open(merged_prompt_path, "w", encoding="utf-8") as f:
        f.write(prompt_with_size)

    cmd = [
        node_bin,
        generate_script,
        "--prompt-file", merged_prompt_path,
        "--size", gen_size,
        "--model", a.model,
        "--out", out,
        "--timeout", str(a.timeout * 1000),
    ]
    for img in images:
        cmd.extend(["--ref", img])

    print(f"→ 调用 image-gen 出图中（{a.ratio} / 画布 {gen_size} -> 交付 {w}×{h}，参考图 {len(images)} 张，模型 {a.model}）...", flush=True)
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=a.timeout + 30,
        )
    except subprocess.TimeoutExpired:
        sys.exit(f"❌ 生图超时（>{a.timeout}s）")
    finally:
        if os.path.exists(merged_prompt_path):
            try:
                os.remove(merged_prompt_path)
            except OSError:
                pass

    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        sys.exit(f"❌ image-gen 执行失败（退出码 {proc.returncode}）：{proc.stdout}")

    last_line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    try:
        res = json.loads(last_line)
        if not res.get("ok"):
            sys.exit(f"❌ 生图返回失败：{last_line}")
    except json.JSONDecodeError:
        pass

    if not os.path.exists(out):
        sys.exit(f"❌ 未在目标路径生成图片：{out}\n输出：{proc.stdout}")

    adjusted, how = fit_exact(out, (w, h), mode=a.fit_mode, bg_mode=bg_mode)
    if adjusted:
        print(f"  已适配到精确尺寸 {w}×{h}（策略：{how}）")
    print(f"✅ {out}")


if __name__ == "__main__":
    main()
