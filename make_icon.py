"""生成 StudyFlow 高清图标，输出 assets/icon.ico

风格：现代扁平化 + 轻微立体感，暖琥珀色调怀表
支持尺寸：16/24/32/48/64/128/256/512
"""

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def draw_icon(size: int) -> Image.Image:
    S = size
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = S / 2, S / 2
    r = S / 2 - max(1, S * 0.02)   # 留一点边距避免裁切

    # ── 投影层（仅大尺寸有效）──────────────────────────
    if S >= 48:
        shadow = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sr = r * 0.96
        sd.ellipse([cx - sr + 2, cy - sr + 3, cx + sr + 2, cy + sr + 3],
                   fill=(120, 60, 0, 80))
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, S // 24)))
        img = Image.alpha_composite(img, shadow)
        draw = ImageDraw.Draw(img)

    # ── 外边框：深琥珀金属环 ──────────────────────────
    border_w = max(2, int(S * 0.045))
    draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                 fill=(160, 80, 5, 255))

    # ── 表盘：暖奶油渐变（多层同心圆模拟） ──────────
    face_r = r - border_w
    steps = 48
    for i in range(steps, 0, -1):
        t = i / steps
        ir = face_r * t
        # 中心偏米白，边缘偏暖黄
        red   = int(255 * (0.85 + 0.15 * t))
        green = int(255 * (0.78 + 0.18 * t))
        blue  = int(255 * (0.50 + 0.35 * t))
        alpha = 255
        draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir],
                     fill=(min(255,red), min(255,green), min(255,blue), alpha))

    # ── 内装饰圆环 ────────────────────────────────────
    if S >= 32:
        ring_r = face_r * 0.90
        draw.ellipse([cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
                     outline=(200, 130, 30, 140),
                     width=max(1, int(S * 0.018)))

    # ── 刻度 ──────────────────────────────────────────
    if S >= 24:
        for i in range(12):
            angle = math.radians(i * 30 - 90)
            is_major = (i % 3 == 0)
            outer_r  = face_r * 0.87
            if is_major:
                inner_r2 = face_r * 0.72
                tick_w   = max(2, int(S * 0.04))
                color    = (140, 65, 5, 230)
            else:
                inner_r2 = face_r * 0.80
                tick_w   = max(1, int(S * 0.022))
                color    = (180, 110, 20, 170)
            x1 = cx + math.cos(angle) * outer_r
            y1 = cy + math.sin(angle) * outer_r
            x2 = cx + math.cos(angle) * inner_r2
            y2 = cy + math.sin(angle) * inner_r2
            draw.line([x1, y1, x2, y2], fill=color, width=tick_w)

    # ── 时针（指向 10:10，经典展示角度） ─────────────
    def draw_hand(angle_deg, length_ratio, width_ratio, color):
        angle = math.radians(angle_deg - 90)
        hand_len = face_r * length_ratio
        tail_len = face_r * 0.12
        hx = cx + math.cos(angle) * hand_len
        hy = cy + math.sin(angle) * hand_len
        tx = cx - math.cos(angle) * tail_len
        ty = cy - math.sin(angle) * tail_len
        w = max(1, int(S * width_ratio))
        draw.line([tx, ty, hx, hy], fill=color, width=w)
        # 端点圆角
        er = w // 2
        draw.ellipse([hx - er, hy - er, hx + er, hy + er], fill=color)

    if S >= 24:
        # 时针 10点
        draw_hand(300, 0.48, 0.07, (80, 35, 5, 240))
        # 分针 10点（10:10效果）
        draw_hand(60,  0.62, 0.05, (80, 35, 5, 220))

    if S >= 48:
        # 秒针：细红针
        draw_hand(180, 0.70, 0.025, (200, 40, 20, 200))

    # ── 中心轴钉 ──────────────────────────────────────
    nail_r = max(2, int(S * 0.055))
    draw.ellipse([cx - nail_r, cy - nail_r, cx + nail_r, cy + nail_r],
                 fill=(130, 55, 5, 255))
    inner_nail = max(1, nail_r - max(1, int(S * 0.02)))
    draw.ellipse([cx - inner_nail, cy - inner_nail,
                  cx + inner_nail, cy + inner_nail],
                 fill=(255, 210, 100, 255))

    # ── 高光：左上角柔和反光 ──────────────────────────
    hl = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hl_cx = cx - face_r * 0.22
    hl_cy = cy - face_r * 0.22
    hl_r2  = face_r * 0.52
    hd.ellipse([hl_cx - hl_r2, hl_cy - hl_r2,
                hl_cx + hl_r2 * 0.6, hl_cy + hl_r2 * 0.6],
               fill=(255, 252, 235, 55))
    if S >= 48:
        hl = hl.filter(ImageFilter.GaussianBlur(max(1, S // 20)))
    img = Image.alpha_composite(img, hl)

    return img


def main():
    assets = Path(__file__).parent / 'assets'
    assets.mkdir(exist_ok=True)

    sizes = [16, 24, 32, 48, 64, 128, 256, 512]
    frames = [draw_icon(s) for s in sizes]

    ico_path = assets / 'icon.ico'
    # ICO 格式最大支持 256，512 只存 PNG 预览
    ico_sizes = [s for s in sizes if s <= 256]
    ico_frames = [draw_icon(s) for s in ico_sizes]
    ico_frames[0].save(
        ico_path,
        format='ICO',
        sizes=[(s, s) for s in ico_sizes],
        append_images=ico_frames[1:]
    )
    print(f'图标已生成：{ico_path}')

    png_path = assets / 'icon_preview.png'
    frames[-1].save(png_path)   # 512px 高清预览
    print(f'预览图已生成：{png_path}  (512x512)')


if __name__ == '__main__':
    main()
