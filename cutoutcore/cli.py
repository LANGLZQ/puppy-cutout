import argparse, json, os, sys
from . import core

def _tolerance(s):
    v = int(s)
    if not 0 <= v <= 255: raise argparse.ArgumentTypeError("容差须在 0-255")
    return v

def _add_post_options(p):
    p.add_argument("--bg", help="换背景色：255,255,255 / #ffffff / white（默认透明）")
    p.add_argument("--trim", action="store_true", help="自动裁到主体包围盒")
    p.add_argument("--pad", type=int, default=8, help="裁剪时四周留白像素（默认 8）")
    p.add_argument("--canvas", help="统一画布：1000 或 1000x800，主体等比缩放居中（电商方图）")
    p.add_argument("--shadow", action="store_true", help="加柔和投影阴影")
    p.add_argument("--erode", type=int, default=0, help="收边像素数，削掉最外圈污染边缘")
    p.add_argument("--no-despill", action="store_true", help="关闭边缘去溢色（默认开启）")
    p.add_argument("--mask", action="store_true", help="只输出灰度蒙版")
    p.add_argument("--model", help="rembg 模型名，如 birefnet-general / birefnet-portrait / isnet-general-use / u2net")
    p.add_argument("--alpha-matting", action="store_true", help="rembg alpha matting 精修发丝边缘（慢）")
    p.add_argument("--decontaminate", action="store_true", help="rembg 边缘去溢色 -dc")

def _opts(a):
    return dict(bg_color=core.parse_color(a.bg), trim_flag=a.trim, pad=a.pad,
                canvas=core.parse_canvas(a.canvas), shadow=a.shadow, erode=a.erode,
                despill=not a.no_despill, mask_only=a.mask, model=a.model,
                alpha_matting=a.alpha_matting, decontaminate=a.decontaminate)

def main(argv=None):
    ap = argparse.ArgumentParser(prog="puppy-cutout", description="小狗抠图")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("engines", help="查看可用引擎")
    p = sub.add_parser("cut", help="单图抠图"); p.add_argument("input")
    p.add_argument("-o", "--out", default="cutout.png")
    p.add_argument("--tolerance", type=_tolerance, default=32, help="纯色背景容差 0-255（默认 32）")
    p.add_argument("--force", action="store_true"); p.add_argument("--no-rembg", action="store_true")
    _add_post_options(p)
    p = sub.add_parser("batch", help="批量抠图"); p.add_argument("folder")
    p.add_argument("-o", "--out-dir", default="cutouts")
    p.add_argument("--tolerance", type=_tolerance, default=32)
    p.add_argument("--force", action="store_true")
    p.add_argument("--recursive", action="store_true", help="递归处理子文件夹")
    p.add_argument("--no-rembg", action="store_true")
    _add_post_options(p)
    p = sub.add_parser("demo", help="演示图抠图"); p.add_argument("-o", "--out", default="demo_cutout.png")
    p.add_argument("--canvas", help="统一画布，如 400"); p.add_argument("--shadow", action="store_true")
    p.add_argument("--bg", help="换背景色，如 white")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "engines":
            print("rembg:", core.detect_rembg() or "未安装（pip install rembg[cpu]，装后自动优先用 AI 模型）")
            if core.detect_rembg():
                print("可用模型示例: birefnet-general（通用最佳）/ birefnet-portrait（人像）/ isnet-general-use（快）/ u2net（经典），用 --model 指定")
            try:
                import PIL; print("Pillow:", PIL.__version__)
            except ImportError: print("Pillow: 未安装（JPG/WebP 需它，PPM/PGM/PNG/BMP 不需）")
            print("纯色背景算法: 可用（非AI，适合纯色/渐变底图，含边缘去溢色）")
            print("后处理: --trim 自动裁剪 / --canvas 1000 商品方图 / --shadow 柔和阴影 / --mask 蒙版")
        elif a.cmd == "cut":
            r = core.cutout_file(a.input, a.out, a.tolerance, prefer_rembg=not a.no_rembg,
                                 overwrite=a.force, **_opts(a))
            print(json.dumps(r, ensure_ascii=False, default=str))
            if r.get("warning"): print("提示:", r["warning"], file=sys.stderr)
        elif a.cmd == "batch":
            if not os.path.isdir(a.folder): raise FileNotFoundError(f"文件夹不存在: {a.folder}")
            q = core.BatchQueue(); n = q.add_folder(a.folder, recursive=a.recursive)
            opts = _opts(a); bg = opts.pop("bg_color")
            done = q.run(a.out_dir, a.tolerance, bg, overwrite=a.force,
                         prefer_rembg=not a.no_rembg, **opts)
            print(f"共 {n} 张，完成 {done} 张 -> {a.out_dir}（汇总 {q.summary()}）")
            for i in q.items:
                line = f"{i['status']} {i['input']}"
                if i.get("error"): line += f"  错误: {i['error']}"
                if i.get("warning"): line += f"  提示: {i['warning']}"
                print(line)
            if done < n: return 1
        elif a.cmd == "demo":
            w, h = 160, 120; px = []
            for y in range(h):
                for x in range(w):
                    bgv = 255 - int(x / w * 40)  # 渐变白底，演示渐变背景也能抠干净
                    inside = 45 <= x < 115 and 30 <= y < 95
                    px.append((220, 60, 60, 255) if inside else (bgv, bgv, bgv, 255))
            stem = os.path.splitext(a.out)[0]
            demo_in = stem + "_input.ppm"
            core.write_ppm(demo_in, w, h, px)
            r = core.cutout_file(demo_in, a.out, prefer_rembg=False, overwrite=True,
                                 bg_color=core.parse_color(a.bg), canvas=a.canvas,
                                 shadow=a.shadow, trim_flag=bool(a.canvas))
            print(json.dumps(r, ensure_ascii=False, default=str))
            print(f"演示原图: {demo_in}")
    except Exception as e:
        print("错误:", e, file=sys.stderr); return 1
    return 0
