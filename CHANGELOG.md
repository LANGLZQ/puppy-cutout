# 更新日志

## 未发布（2026-12-23 本轮优化，助手二；小优化不升版本号，仍为 v1.0.1）
- 广搜竞品（remove.bg/Canva、Photoroom、Adobe Express、Clipdrop、Pixelcut、Pixlr、抠图侠、FocoClipping、KiwiPix、Pixpipe、rembg、BackgroundRemover、transparent-background/InSPyReNet、BiRefNet/U²-Net/MODNet/ISNet 等）并追加 RESEARCH.md
- 修复渐变背景抠不干净、主体贴角时整图抠除为 0：边框中位色估计 + 边框环段播种 + 邻域步进洪水填充
- 边缘精修：羽化边缘默认去溢色（反解前景色）、`--erode` 收边、抠除比例异常警告、输出主体包围盒
- 商品图后处理：`--trim/--pad` 自动裁剪、`--canvas` 统一方图居中、`--shadow` 柔和投影、`--mask` 灰度蒙版；后处理对 rembg/端点/纯色算法统一生效（修复旧版 rembg 路径忽略换底色）
- rembg 透传 `--model/--alpha-matting/--decontaminate`；端点返回非 PNG 时明确报错不写坏文件
- BMP 改为标准库真解码（8/24/32 位）；颜色参数支持 `#ffffff`/`white` 并校验范围
- 批量：递归子文件夹、队列去重、同 stem 防撞名、汇总计数与警告展示
- GUI：白底/自动裁剪/商品方图/阴影/覆盖选项、清空队列、后台线程处理不卡界面
- 新增 12 个单元测试（共 21 个）

## v1.0.1
- 修复 core.py 三处未关闭文件句柄（read_image、端点上传/下载），消除 ResourceWarning
- README 补齐 CLI 示例（engines/demo/cut/batch）

## v1.0.0
- 首版：图片导入、批量队列、本地 rembg/端点对接、纯色背景抠图、透明 PNG 导出
- 中文界面、命令行、单元测试、PyInstaller 打包与 GitHub Actions 三平台工作流。
