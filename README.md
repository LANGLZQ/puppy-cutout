# 小狗抠图（puppy-cutout）v1.0.1

图片导入、批量队列、本地 rembg/端点对接、纯色/渐变背景抠图、透明 PNG 与商品方图导出

## 功能
- 图片导入批量队列（状态/失败原因/警告提示，重复导入自动去重，同名文件不撞名，支持递归子文件夹）
- 优先 rembg 命令/本地端点（可指定 `--model birefnet-general` 等模型、`--alpha-matting`、`--decontaminate`）；无模型时纯色/渐变背景洪水填充抠图（边框中位色估计，主体贴边也不误判；容差/羽化/边缘去溢色/收边）
- 透明 PNG 导出（标准库编码）、换纯色背景（`255,255,255` / `#ffffff` / `white`）、只出灰度蒙版
- 商品图后处理：`--trim` 自动裁到主体、`--canvas 1000` 统一方图居中留白、`--shadow` 柔和投影阴影（对 rembg/端点/纯色算法统一生效）
- PPM/PGM/PNG/BMP 输入纯标准库真解码；JPG/WebP 需 Pillow 可选依赖

## 运行
```bash
python puppy_cutout.py            # 图形界面（可勾选白底/自动裁剪/商品方图/阴影/覆盖）
python puppy_cutout.py --help     # 命令行
python puppy_cutout.py engines    # 查看可用引擎（rembg/Pillow/纯色算法）
python puppy_cutout.py demo -o demo.png --canvas 400 --bg white --shadow  # 演示商品方图
python puppy_cutout.py cut in.png -o out.png --no-rembg --force --trim    # 单图抠图并裁剪
python puppy_cutout.py cut in.png -o out.png --canvas 1000 --bg white --shadow  # 电商白底方图
python puppy_cutout.py batch 文件夹 -o cutouts --force --recursive --canvas 1000 --bg white --shadow
python -m unittest discover -s tests -v
```

纯标准库 + tkinter，无广告、无会员、无捆绑弹窗、无水印，本地处理不上传。打包：`pip install pyinstaller && python build.py`。

## 诚实说明
- 无 AI 模型时用纯色/渐变背景算法：边框中位色 + 邻域步进洪水填充（容差可调、边缘羽化并去溢色），适合纯色/渐变/证件/商品白底图；复杂照片（发丝、杂乱背景）请装 rembg（`pip install rembg[cpu]`）或设 PUPPY_CUTOUT_ENDPOINT，本软件自动优先调用。抠除比例异常时会给出警告提示。
- 输入：PPM/PGM/PNG/BMP 纯标准库真解码；JPG/WebP 等需可选依赖 Pillow（`pip install Pillow`），无 Pillow 会明确提示。输出透明 PNG 为标准库真编码。
- 大画布（如 1000×1000 方图+阴影）在纯 Python 下每张需数秒，批量大图请耐心等待或先用较小画布。
- 调研与竞品对照见 RESEARCH.md（只学思路，自写代码）。
