"""小狗抠图核心：纯标准库图像 IO + 纯色/渐变背景抠图 + 边缘精修 + 商品图后处理。

引擎优先级：用户自备端点 > 本地 rembg 命令（可选）> 纯色背景算法（非 AI，诚实标注）。
后处理（裁剪/方图画布/阴影/换底/蒙版）对所有引擎统一生效。
"""
import json, os, shutil, struct, subprocess, tempfile, urllib.request, zlib
from itertools import accumulate, chain
from collections import deque

# ---- 图像 IO：PPM/PGM/PNG/BMP 纯标准库；其余格式走可选 Pillow ----
def read_pnm(data):
    tokens = []; i = 0
    while len(tokens) < 4:
        while i < len(data) and chr(data[i]) in " \t\r\n": i += 1
        if data[i:i+1] == b"#":
            while i < len(data) and data[i] not in (10, 13): i += 1
            continue
        j = i
        while j < len(data) and chr(data[j]) not in " \t\r\n": j += 1
        tokens.append(data[i:j].decode()); i = j
    magic, w, h, maxv = tokens[0], int(tokens[1]), int(tokens[2]), int(tokens[3])
    if magic not in ("P2", "P3", "P5", "P6"): raise ValueError("不是 PPM/PGM")
    ch = 3 if magic in ("P3", "P6") else 1
    scale = 255 // maxv if maxv else 1
    if magic in ("P2", "P3"):
        vals = [int(x) * scale for x in data[i:].split()]
    else:
        i += 1; raw = data[i:i + w * h * ch]; vals = [b * scale for b in raw]
    px = []
    for k in range(w * h):
        if ch == 3: px.append((vals[k*3], vals[k*3+1], vals[k*3+2], 255))
        else: v = vals[k]; px.append((v, v, v, 255))
    return w, h, px

def read_png(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError("不是 PNG")
    pos = 8; idat = b""; plte = None; trns = None
    w = h = depth = ctype = interlace = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos+4])[0]
        typ = data[pos+4:pos+8]; chunk = data[pos+8:pos+8+ln]; pos += 12 + ln
        if typ == b"IHDR": w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        elif typ == b"PLTE": plte = chunk
        elif typ == b"tRNS": trns = chunk
        elif typ == b"IDAT": idat += chunk
        elif typ == b"IEND": break
    if interlace: raise ValueError("交错 PNG 需 Pillow，请 pip install Pillow")
    if depth not in (8, 16): raise ValueError(f"位深 {depth} 的 PNG 需 Pillow")
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]; bpp = ch * (depth // 8); stride = w * bpp
    raw = zlib.decompress(idat); px = []; prev = bytearray(stride); p = 0
    for y in range(h):
        f = raw[p]; p += 1; line = bytearray(raw[p:p+stride]); p += stride
        for x in range(stride):
            a = line[x-bpp] if x >= bpp else 0; b = prev[x]; c = prev[x-bpp] if x >= bpp else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + b) & 255
            elif f == 3: line[x] = (line[x] + (a + b) // 2) & 255
            elif f == 4:
                pp = a + b - c; pa, pb, pc = abs(pp-a), abs(pp-b), abs(pp-c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        prev = line; step = depth // 8
        for x in range(w):
            o = x * bpp; v = [line[o + k * step] for k in range(ch)]
            if ctype == 0: px.append((v[0], v[0], v[0], 255))
            elif ctype == 2: px.append((v[0], v[1], v[2], 255))
            elif ctype == 3:
                idx = v[0]; r, g, b = plte[idx*3:idx*3+3]
                a = trns[idx] if trns and idx < len(trns) else 255
                px.append((r, g, b, a))
            elif ctype == 4: px.append((v[0], v[0], v[0], v[1]))
            else: px.append(tuple(v))
    return w, h, px

def read_bmp(data):
    """标准库解 BMP：8 位调色板 / 24 / 32 位 BI_RGB，自下而上与自上而下均可。"""
    if data[:2] != b"BM" or len(data) < 54: raise ValueError("不是 BMP")
    off = struct.unpack_from("<I", data, 10)[0]
    header = struct.unpack_from("<I", data, 14)[0]
    if header < 40: raise ValueError("旧版 BMP 头需 Pillow")
    w, h_raw = struct.unpack_from("<ii", data, 18)
    planes, bpp = struct.unpack_from("<HH", data, 26)
    compression = struct.unpack_from("<I", data, 30)[0]
    if compression != 0: raise ValueError("压缩 BMP 需 Pillow，请 pip install Pillow")
    if bpp not in (8, 24, 32): raise ValueError(f"{bpp} 位 BMP 需 Pillow")
    top_down = h_raw < 0; h = abs(h_raw)
    palette = []
    if bpp == 8:
        colors = struct.unpack_from("<I", data, 46)[0] or 256
        for k in range(colors):
            b, g, r, _a = data[14 + header + k*4: 14 + header + k*4 + 4]
            palette.append((r, g, b, 255))
    stride = ((bpp * w + 31) // 32) * 4
    px = [None] * (w * h)
    for row in range(h):
        y = row if top_down else h - 1 - row
        base = off + row * stride
        for x in range(w):
            if bpp == 24:
                b, g, r = data[base + x*3: base + x*3 + 3]; px[y*w+x] = (r, g, b, 255)
            elif bpp == 32:
                b, g, r, a = data[base + x*4: base + x*4 + 4]
                px[y*w+x] = (r, g, b, a if a else 255)
            else:
                px[y*w+x] = palette[data[base + x]]
    return w, h, px

def read_image(path):
    with open(path, "rb") as f: data = f.read()
    if data[:2] in (b"P2", b"P3", b"P5", b"P6"): return read_pnm(data)
    if data[:2] == b"BM":
        try: return read_bmp(data)
        except Exception: pass
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        try: return read_png(data)
        except Exception: pass
    try:
        from PIL import Image
    except ImportError:
        raise RuntimeError(f"{os.path.splitext(path)[1]} 格式需可选依赖 Pillow：pip install Pillow（PPM/PGM/PNG/BMP 无需）")
    import io
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    return im.width, im.height, list(im.getdata())

def _chunk(typ, data):
    return struct.pack(">I", len(data)) + typ + data + struct.pack(">I", zlib.crc32(typ + data) & 0xffffffff)

def write_png(path, w, h, px):
    raw = b"".join(b"\x00" + bytes(chain.from_iterable(px[y*w:(y+1)*w])) for y in range(h))
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))
    with open(path, "wb") as f: f.write(png)
    return path

def write_ppm(path, w, h, px):
    with open(path, "wb") as f:
        f.write(f"P6\n{w} {h}\n255\n".encode())
        f.write(bytes(v for p in px for v in p[:3]))
    return path

# ---- 颜色解析：255,255,255 / #fff / #ffffff / white 等 ----
_NAMED = {"white": (255,255,255), "black": (0,0,0), "red": (255,0,0), "green": (0,180,0),
          "blue": (0,0,255), "gray": (128,128,128), "grey": (128,128,128),
          "白": (255,255,255), "黑": (0,0,0)}
def parse_color(s):
    if s is None: return None
    if isinstance(s, (tuple, list)):
        if len(s) != 3 or any(not 0 <= int(v) <= 255 for v in s):
            raise ValueError(f"颜色须为 0-255 的 r,g,b：{s}")
        return tuple(int(v) for v in s)
    t = str(s).strip().lower()
    if t in ("", "transparent", "none", "透明"): return None
    if t in _NAMED: return _NAMED[t]
    if t.startswith("#"):
        hexpart = t[1:]
        if len(hexpart) == 3: hexpart = "".join(c * 2 for c in hexpart)
        if len(hexpart) != 6: raise ValueError(f"颜色格式不对：{s}（示例 255,255,255 或 #ffffff 或 white）")
        try: return tuple(int(hexpart[i:i+2], 16) for i in (0, 2, 4))
        except ValueError: raise ValueError(f"颜色格式不对：{s}（示例 255,255,255 或 #ffffff 或 white）")
    parts = t.replace("，", ",").split(",")
    if len(parts) != 3: raise ValueError(f"颜色格式不对：{s}（示例 255,255,255 或 #ffffff 或 white）")
    try: vals = tuple(int(p) for p in parts)
    except ValueError: raise ValueError(f"颜色格式不对：{s}（示例 255,255,255 或 #ffffff 或 white）")
    if any(not 0 <= v <= 255 for v in vals): raise ValueError(f"颜色分量须在 0-255：{s}")
    return vals

# ---- 纯色/渐变背景抠图：边框中位色 + 环段播种 + 邻域步进洪水 + 羽化去溢色 ----
def border_color(w, h, px):
    """边框像素逐通道中位数：主体贴住一角也不会污染背景色估计（旧版四角平均会）。"""
    ring = []
    for x in range(w): ring += [px[x], px[(h-1)*w + x]]
    for y in range(1, h - 1): ring += [px[y*w], px[y*w + w - 1]]
    opaque = [p for p in ring if p[3] >= 16] or ring
    step = max(1, len(opaque) // 2000); sample = opaque[::step]
    out = []
    for i in range(3):
        vals = sorted(p[i] for p in sample)
        out.append(vals[len(vals) // 2])
    return tuple(out)

def corner_color(w, h, px):  # 兼容旧名，现为稳健的边框中位色
    return border_color(w, h, px)

def _dist(p, bg):
    return max(abs(p[0]-bg[0]), abs(p[1]-bg[1]), abs(p[2]-bg[2]))

def alpha_bbox(w, h, px, threshold=16):
    minx, miny, maxx, maxy = w, h, -1, -1
    for y in range(h):
        row = y * w
        for x in range(w):
            if px[row + x][3] > threshold:
                if x < minx: minx = x
                if x > maxx: maxx = x
                if y < miny: miny = y
                if y > maxy: maxy = y
    if maxx < 0: return None
    return (minx, miny, maxx, maxy)

def cutout_solid(w, h, px, tolerance=32, feather=True, despill=True, erode=0, gradient=True):
    if not 0 <= tolerance <= 255: raise ValueError("容差须在 0-255")
    if w <= 0 or h <= 0 or len(px) != w * h: raise ValueError("图像尺寸不对")
    bg = border_color(w, h, px)
    step_tol = max(6, tolerance // 3)          # 相邻像素色差步进上限（渐变背景）
    global_cap = tolerance * 4 + 32            # 渐变也不能离背景中位色太远，防漏进主体
    # 边框环按顺序切段：相邻边框像素突变处断开；含“近背景色/已透明”像素的段才是背景段，
    # 主体贴边形成的段没有锚点，不会被误播种。
    ring = ([(x, 0) for x in range(w)] + [(w-1, y) for y in range(1, h)]
            + [(x, h-1) for x in range(w-2, -1, -1)] + [(0, y) for y in range(h-2, 0, -1)])
    seen = [False] * (w * h); dq = deque()
    if ring:
        segments = [[ring[0]]]
        for prev, cur in zip(ring, ring[1:]):
            p, c = px[prev[1]*w+prev[0]], px[cur[1]*w+cur[0]]
            jump = _dist(c, p[:3]) > step_tol and c[3] >= 16 and p[3] >= 16
            if jump: segments.append([cur])
            else: segments[-1].append(cur)
        # 环首尾相接：首尾段颜色接近则合并判断
        if len(segments) > 1:
            a, b = px[segments[0][0][1]*w+segments[0][0][0]], px[segments[-1][-1][1]*w+segments[-1][-1][0]]
            if _dist(a, b[:3]) <= step_tol:
                segments[0] = segments[-1] + segments[0]; segments.pop()
        for seg in segments:
            anchored = any(px[y*w+x][3] < 16 or _dist(px[y*w+x], bg) <= tolerance for x, y in seg)
            if anchored:
                for x, y in seg:
                    if not seen[y*w+x]: seen[y*w+x] = True; dq.append((x, y))
    while dq:
        x, y = dq.popleft(); parent = px[y*w+x]
        for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            if not (0 <= nx < w and 0 <= ny < h): continue
            idx = ny*w+nx
            if seen[idx]: continue
            p = px[idx]
            if (p[3] < 16 or _dist(p, bg) <= tolerance
                    or (gradient and _dist(p, parent[:3]) <= step_tol and _dist(p, bg) <= global_cap)):
                seen[idx] = True; dq.append((nx, ny))
    # alpha 图：背景 0，主体原 alpha，邻接背景的过渡像素按距离羽化
    alpha = [0] * (w * h)
    for i, p in enumerate(px):
        if seen[i]: alpha[i] = 0
        elif feather and _dist(p, bg) <= tolerance * 2 and any(
                0 <= i % w + dx < w and 0 <= i // w + dy < h and seen[i + dy*w + dx]
                for dx, dy in ((1,0),(-1,0),(0,1),(0,-1))):
            a = int(255 * (_dist(p, bg) - tolerance) / max(1, tolerance))
            alpha[i] = max(0, min(p[3], a))
        else: alpha[i] = p[3]
    for _ in range(max(0, int(erode))):  # 收边：alpha 取邻域最小，削掉最外圈污染像素
        src = alpha[:]
        for y in range(h):
            for x in range(w):
                i = y*w+x
                alpha[i] = min(src[i],
                               src[i-1] if x > 0 else 0, src[i+1] if x < w-1 else 0,
                               src[i-w] if y > 0 else 0, src[i+w] if y < h-1 else 0)
    out = []
    for i, p in enumerate(px):
        a = alpha[i]
        if a == 0:
            out.append((p[0], p[1], p[2], 0))
        elif despill and 5 < a < 242:
            # 去溢色：观测色 = α·前景 + (1-α)·背景，反解前景色，只动半透明边缘
            t = a / 255
            out.append(tuple(max(0, min(255, round((p[k] - (1-t) * bg[k]) / t))) for k in range(3)) + (a,))
        else:
            out.append((p[0], p[1], p[2], a))
    removed = sum(seen); ratio = removed / (w * h)
    warning = None
    if ratio < 0.01:
        warning = "几乎没去掉背景：背景可能非纯色或容差太小，可调大容差，或装 rembg（pip install rembg[cpu]）用 AI 模型"
    elif ratio > 0.98:
        warning = "几乎全图被去掉：容差可能太大，或主体与背景同色，请调小容差检查原图"
    return out, {"bg": bg, "removed": removed, "total": w*h, "removed_ratio": round(ratio, 4),
                 "bbox": alpha_bbox(w, h, out), "warning": warning}

def composite(w, h, px, bg=(255, 255, 255)):
    bg = parse_color(bg)
    out = []
    for r, g, b, a in px:
        t = a / 255
        out.append((int(r*t + bg[0]*(1-t)), int(g*t + bg[1]*(1-t)), int(b*t + bg[2]*(1-t)), 255))
    return out

def mask_pixels(w, h, px):
    return [(p[3], p[3], p[3], 255) for p in px]

# ---- 商品图后处理：裁剪 / 缩放 / 方图画布 / 柔和阴影 ----
def trim(w, h, px, pad=8):
    box = alpha_bbox(w, h, px)
    if box is None: return w, h, list(px), None
    pad = max(0, int(pad))
    x0 = max(0, box[0] - pad); y0 = max(0, box[1] - pad)
    x1 = min(w - 1, box[2] + pad); y1 = min(h - 1, box[3] + pad)
    nw, nh = x1 - x0 + 1, y1 - y0 + 1
    out = [px[(y0 + y) * w + x0 + x] for y in range(nh) for x in range(nw)]
    return nw, nh, out, (x0, y0, x1, y1)

def resize_bilinear(w, h, px, nw, nh):
    """预乘 alpha 双线性缩放（横/纵两趟可分离），避免透明区脏色形成光晕。"""
    if (nw, nh) == (w, h): return list(px)
    if nw <= 0 or nh <= 0: raise ValueError("目标尺寸须为正")
    def mapping(src, dst):
        m = []
        for i in range(dst):
            s = (i + 0.5) * src / dst - 0.5
            i0 = max(0, min(src - 1, int(s // 1))); i1 = min(src - 1, i0 + 1)
            f = max(0.0, min(1.0, s - i0)); m.append((i0, i1, f, 1 - f))
        return m
    # 横趟：存预乘值 (r*a, g*a, b*a, a)
    xmap = mapping(w, nw); tmp = [None] * (nw * h)
    for y in range(h):
        row = y * w; base = y * nw
        for x, (x0, x1, fx, gx) in enumerate(xmap):
            p, q = px[row+x0], px[row+x1]
            tmp[base+x] = (p[0]*p[3]*gx + q[0]*q[3]*fx, p[1]*p[3]*gx + q[1]*q[3]*fx,
                           p[2]*p[3]*gx + q[2]*q[3]*fx, p[3]*gx + q[3]*fx)
    ymap = mapping(h, nh); out = [None] * (nw * nh)
    for y, (y0, y1, fy, gy) in enumerate(ymap):
        r0, r1, base = y0 * nw, y1 * nw, y * nw
        for x in range(nw):
            p, q = tmp[r0+x], tmp[r1+x]
            a = p[3]*gy + q[3]*fy; ai = round(a)
            if ai <= 0:
                out[base+x] = (0, 0, 0, 0)
            else:
                out[base+x] = (max(0, min(255, round((p[0]*gy + q[0]*fy) / a))),
                               max(0, min(255, round((p[1]*gy + q[1]*fy) / a))),
                               max(0, min(255, round((p[2]*gy + q[2]*fy) / a))),
                               min(255, ai))
    return out

def _blur_line(vals, radius):
    n = len(vals)
    prefix = [0.0] + list(accumulate(vals))
    return [(prefix[min(n, x + radius + 1)] - prefix[max(0, x - radius)])
            / (min(n, x + radius + 1) - max(0, x - radius)) for x in range(n)]

def _box_blur(w, h, vals, radius):
    if radius <= 0: return list(vals)
    tmp = [0.0] * (w * h)
    for y in range(h):
        tmp[y*w:(y+1)*w] = _blur_line(vals[y*w:(y+1)*w], radius)
    out = [0.0] * (w * h)
    for x in range(w):
        out[x::w] = _blur_line(tmp[x::w], radius)
    return out

def add_shadow(w, h, px, offset=(6, 8), blur=6, opacity=0.35):
    """柔和投影：主体 alpha 平移后模糊成半透明黑，垫在主体下（透明底也保留阴影 alpha）。
    只在主体包围盒外扩区域计算，大画布不做全图模糊。"""
    box = alpha_bbox(w, h, px, threshold=0)
    if box is None: return list(px)
    ox, oy = offset; blur = max(0, int(blur))
    x0 = max(0, box[0] + min(0, ox) - blur); x1 = min(w - 1, box[2] + max(0, ox) + blur)
    y0 = max(0, box[1] + min(0, oy) - blur); y1 = min(h - 1, box[3] + max(0, oy) + blur)
    rw, rh = x1 - x0 + 1, y1 - y0 + 1
    shadow = [0.0] * (rw * rh)
    for y in range(box[1], box[3] + 1):
        for x in range(box[0], box[2] + 1):
            a = px[y*w+x][3]
            if a:
                sx, sy = x + ox - x0, y + oy - y0
                if 0 <= sx < rw and 0 <= sy < rh:
                    v = a * opacity
                    if v > shadow[sy*rw+sx]: shadow[sy*rw+sx] = v
    shadow = _box_blur(rw, rh, shadow, blur)
    out = list(px)
    for y in range(rh):
        for x in range(rw):
            sa = shadow[y*rw+x]
            if sa < 0.5: continue
            i = (y0 + y) * w + x0 + x; p = out[i]
            if p[3] == 255: continue
            t = p[3] / 255; sv = min(255.0, sa) / 255
            a_out = t + sv * (1 - t)
            if a_out <= 0: out[i] = (0, 0, 0, 0)
            else: out[i] = tuple(max(0, min(255, round(p[k] * t / a_out))) for k in range(3)) + (round(a_out * 255),)
    return out

def parse_canvas(s):
    if s is None: return None
    if isinstance(s, (tuple, list)):
        if len(s) != 2: raise ValueError(f"画布尺寸不对：{s}")
        cw, ch = int(s[0]), int(s[1])
    else:
        t = str(s).strip().lower().replace("×", "x").replace("*", "x")
        parts = t.split("x")
        try:
            cw = int(parts[0]); ch = int(parts[1]) if len(parts) > 1 else cw
        except (ValueError, IndexError):
            raise ValueError(f"画布尺寸不对：{s}（示例 1000 或 1000x800）")
    if not (16 <= cw <= 8000 and 16 <= ch <= 8000):
        raise ValueError("画布边长须在 16-8000")
    return (cw, ch)

def fit_canvas(w, h, px, canvas, bg_color=None, padding_ratio=0.08, shadow=False):
    """主体裁剪后等比缩放居中到统一画布（电商方图），可选纯色底与柔和阴影。"""
    cw, ch = parse_canvas(canvas)
    tw, th, subject, _ = trim(w, h, px, pad=0)
    avail_w = max(1, round(cw * (1 - 2 * padding_ratio)))
    avail_h = max(1, round(ch * (1 - 2 * padding_ratio)))
    scale = min(avail_w / tw, avail_h / th)
    nw = max(1, round(tw * scale)); nh = max(1, round(th * scale))
    subject = resize_bilinear(tw, th, subject, nw, nh)
    bg = parse_color(bg_color)
    base = (bg + (255,)) if bg else (0, 0, 0, 0)
    out = [base] * (cw * ch)
    ox, oy = (cw - nw) // 2, (ch - nh) // 2
    if shadow:
        # 在主体尺寸的图层上生成阴影，再整体粘贴（阴影可超出主体框，图层四周留边）
        margin = max(8, min(cw, ch) // 40)
        lw, lh = nw + 2 * margin, nh + 2 * margin
        layer = [(0, 0, 0, 0)] * (lw * lh)
        for y in range(nh):
            layer[(y + margin) * lw + margin:(y + margin) * lw + margin + nw] = subject[y*nw:(y+1)*nw]
        layer = add_shadow(lw, lh, layer,
                           offset=(max(2, cw // 100), max(3, ch // 80)),
                           blur=max(2, min(cw, ch) // 80))
        paste, pw, ph, px0, py0 = layer, lw, lh, ox - margin, oy - margin
    else:
        paste, pw, ph, px0, py0 = subject, nw, nh, ox, oy
    for y in range(ph):
        cy = py0 + y
        if not 0 <= cy < ch: continue
        for x in range(pw):
            cx = px0 + x
            if not 0 <= cx < cw: continue
            p = paste[y*pw+x]
            if p[3] == 0: continue
            i = cy * cw + cx
            if p[3] == 255 or base[3] == 0:
                out[i] = p
            else:
                t = p[3] / 255
                out[i] = tuple(round(p[k] * t + base[k] * (1 - t)) for k in range(3)) + (255,)
    return cw, ch, out

def postprocess(w, h, px, bg_color=None, trim_flag=False, pad=8, canvas=None,
                shadow=False, mask_only=False):
    meta = {}
    if canvas:
        w, h, px = fit_canvas(w, h, px, canvas, bg_color=bg_color, shadow=shadow)
        meta["canvas"] = [w, h]
    else:
        if trim_flag:
            w, h, px, box = trim(w, h, px, pad=pad); meta["trim_box"] = box
        if shadow: px = add_shadow(w, h, px)
        if bg_color is not None: px = composite(w, h, px, bg_color)
    if mask_only: px = mask_pixels(w, h, px)
    meta["width"] = w; meta["height"] = h
    return w, h, px, meta

# ---- 引擎调度 ----
def detect_rembg(): return shutil.which("rembg")

def cutout_file(in_path, out_path, tolerance=32, bg_color=None, endpoint=None,
                prefer_rembg=True, overwrite=False, trim_flag=False, pad=8, canvas=None,
                shadow=False, erode=0, despill=True, mask_only=False,
                model=None, alpha_matting=False, decontaminate=False):
    if os.path.exists(out_path) and not overwrite:
        raise FileExistsError(f"输出已存在（防覆盖）: {out_path}，加 overwrite/--force")
    if not os.path.isfile(in_path):
        raise FileNotFoundError(f"输入不存在: {in_path}")
    bg_color = parse_color(bg_color)
    canvas = parse_canvas(canvas)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    endpoint = endpoint or os.environ.get("PUPPY_CUTOUT_ENDPOINT", "")
    needs_post = bool(bg_color is not None or trim_flag or canvas or shadow or mask_only or erode)
    info = {}
    if endpoint or (prefer_rembg and detect_rembg()):
        # 先落临时文件，再统一后处理——旧版 rembg/端点路径会忽略换底色，现已修复
        fd, tmp = tempfile.mkstemp(suffix=".png", dir=os.path.dirname(os.path.abspath(out_path)))
        os.close(fd)
        try:
            if endpoint:
                with open(in_path, "rb") as f: payload = f.read()
                req = urllib.request.Request(endpoint, data=payload,
                                             headers={"Content-Type": "application/octet-stream"})
                with urllib.request.urlopen(req, timeout=180) as r: result = r.read()
                if result[:8] != b"\x89PNG\r\n\x1a\n":
                    raise RuntimeError("端点返回的不是 PNG（可能返回了错误页），未写出文件")
                with open(tmp, "wb") as f: f.write(result)
                engine = "endpoint"
            else:
                cmd = [detect_rembg(), "i"]
                if model: cmd += ["-m", model]
                if alpha_matting: cmd += ["-a"]
                if decontaminate: cmd += ["-dc"]
                cmd += [in_path, tmp]
                subprocess.run(cmd, check=True, timeout=600)
                engine = "rembg" + (f"({model})" if model else "")
            if needs_post:
                w, h, px = read_image(tmp)
                if erode and not canvas:
                    # 对 AI 结果收边：借 alpha 腐蚀（复用 add_shadow 前的同类操作）
                    for _ in range(int(erode)):
                        alpha = [p[3] for p in px]; src = alpha[:]
                        for y in range(h):
                            for x in range(w):
                                i = y*w+x
                                alpha[i] = min(src[i], src[i-1] if x > 0 else 0,
                                               src[i+1] if x < w-1 else 0,
                                               src[i-w] if y > 0 else 0,
                                               src[i+w] if y < h-1 else 0)
                        px = [(p[0], p[1], p[2], alpha[i]) for i, p in enumerate(px)]
                w, h, px, meta = postprocess(w, h, px, bg_color, trim_flag, pad, canvas, shadow, mask_only)
                write_png(out_path, w, h, px); info.update(meta)
            else:
                shutil.move(tmp, out_path); tmp = None
                w, h, px = read_image(out_path)
                info.update(width=w, height=h, bbox=alpha_bbox(w, h, px))
        finally:
            if tmp and os.path.exists(tmp): os.remove(tmp)
        return {"engine": engine, "path": out_path, **info}
    w, h, px = read_image(in_path)
    out, info = cutout_solid(w, h, px, tolerance, despill=despill, erode=erode)
    w, h, out, meta = postprocess(w, h, out, bg_color, trim_flag, pad, canvas, shadow, mask_only)
    write_png(out_path, w, h, out)
    return {"engine": "solid-color（纯色背景算法，非AI模型）", "path": out_path, **info, **meta}

class BatchQueue:
    def __init__(self): self.items = []
    def add(self, path):
        key = os.path.abspath(path)
        for item in self.items:
            if os.path.abspath(item["input"]) == key: return item  # 去重，重复导入不重复处理
        item = {"input": path, "status": "待处理", "output": "", "error": ""}
        self.items.append(item); return item
    def clear(self):
        n = len(self.items); self.items = []; return n
    def add_folder(self, folder, recursive=False):
        exts = {".png", ".jpg", ".jpeg", ".ppm", ".pgm", ".webp", ".bmp"}
        n = 0
        if recursive:
            paths = []
            for root, _dirs, names in os.walk(folder):
                for name in sorted(names):
                    if os.path.splitext(name)[1].lower() in exts:
                        paths.append(os.path.join(root, name))
        else:
            paths = [os.path.join(folder, name) for name in sorted(os.listdir(folder))
                     if os.path.splitext(name)[1].lower() in exts
                     and os.path.isfile(os.path.join(folder, name))]
        before = len(self.items)
        for p in paths: self.add(p)
        return len(self.items) - before
    def summary(self):
        counts = {}
        for i in self.items: counts[i["status"]] = counts.get(i["status"], 0) + 1
        return counts
    def run(self, out_dir, tolerance=32, bg_color=None, overwrite=False, **opts):
        os.makedirs(out_dir, exist_ok=True); done = 0; used = set()
        for item in self.items:
            stem = os.path.splitext(os.path.basename(item["input"]))[0]
            name = stem + "_cutout.png"; k = 2
            while name.lower() in used:  # a.png 与 a.ppm 同批不撞名
                name = f"{stem}_{k}_cutout.png"; k += 1
            used.add(name.lower())
            out = os.path.join(out_dir, name)
            try:
                r = cutout_file(item["input"], out, tolerance, bg_color,
                                overwrite=overwrite, **opts)
                item.update(status="完成", output=out, engine=r["engine"],
                            warning=r.get("warning") or "", error="")
                done += 1
            except Exception as e:
                item.update(status="失败", error=str(e))
        return done
