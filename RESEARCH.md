# 调研（只学思路，不抄代码）
| 搜了谁 | 抽什么优点 | 落地 | 没做及理由 |
|---|---|---|---|
| rembg（danielgatis/rembg，MIT） | 本地模型、CLI 单图/整文件夹批量、HTTP 服务、透明 PNG、模型可选、alpha matting 边缘 | 检测 rembg 命令真调用（i 子命令）、批量队列、端点对接、透明 PNG | 不内置 ONNX 模型（数百MB）；无模型用纯色算法兜底并诚实标注 |
| Remove.bg（商业） | 一键抠图、批量、换纯色/模板背景、擦除/恢复笔刷、API | 批量队列、换纯色背景、队列状态 | AI 生成背景/笔刷精修/会员高清：需云模型与付费，违背无会员 |
| Photoroom（对照） | 商品图批量白底、模板导出 | 白底合成一键 | 电商模板库不做 |

## 2026-12-23 本轮广搜（助手二，只学思路自写代码，不抄）
搜了谁（网络榜单/评测/官网/社区/GitHub，多轮 browser.search）：
- 商业/在线：remove.bg（已并入 Canva 背景移除）、Canva Background Remover、Photoroom（官网 API/白底页）、Adobe Express、Clipdrop、Pixelcut、Pixlr、Fotor、Picsart、Removal.AI、Claid、Apple Preview/Photos、Windows Paint/Photos
- 国内/商品图：抠图侠、FocoClipping、KiwiPix、Pixpipe
- 开源/GitHub：danielgatis/rembg、nadermx/backgroundremover、plemeri/transparent-background（InSPyReNet）、s3eidat/bg-remover、fhuayta/cleanbg、PentagonCassowary/CleanCut-OfflineBgRemover
- 模型/论文线：BiRefNet、U²-Net、MODNet、ISNet/DIS、InSPyReNet、BRIA RMBG（注意 CC BY-NC 商用限制，不内置）、ViTMatte/alpha matting、颜色去溢色（decontamination/despill）社区文章

| 学到的优点 | 本轮落地 | 没做及理由 |
|---|---|---|
| Photoroom/抠图侠/Pixpipe/KiwiPix：抠图后自动居中、留白 padding、固定方图画布（800/1000/1600）、批量同构导出 | `--trim --pad` 自动裁到主体包围盒；`--canvas 1000`（或 1000x800）主体等比缩放居中到统一画布，批量同规格 | AI 生成场景背景/虚拟模特：需云模型，违背本地无会员 |
| Photoroom/FocoClipping/Pixpipe/KiwiPix：柔和投影/接触阴影让商品落地，阴影可控 | `--shadow` 自写柔和投影（主体 alpha 平移+盒式模糊+半透明黑），透明底/白底/方图都可叠 | AI 光影/倒影/重打光：需模型 |
| rembg 新版 `-dc` 去溢色、alpha matting `-a/-ae` 腐蚀、只出蒙版 `-om`、多模型 `-m`（birefnet-general/portrait、isnet、u2net 等按主体选） | 纯色算法羽化边缘默认 despill 反解前景色 `F=(C-(1-α)B)/α`（只动半透明边缘、不动不透明内部）；`--erode` 收边；`--mask` 只出灰度蒙版；装了 rembg 时透传 `--model/--alpha-matting/--decontaminate` | 不内置 ONNX 权重（体积/许可，尤其 RMBG 非商用许可）；无 rembg 时诚实标注纯色算法 |
| transparent-background：rgba/map/blur/overlay 多种输出类型、fast/base 模式 | `--mask` 对应 map；输出信息带主体包围盒/占比/警告，方便检查 | 视频/摄像头抠图、模糊背景：超出本工具定位，后续轮次再议 |
| BackgroundRemover/cleanbg/CleanCut/bg-remover：整文件夹批量、本地离线不上传、原分辨率透明 PNG、换纯色/自定义图背景 | 批量递归 `--recursive`、同名主体文件防撞名、队列去重、汇总计数；BMP 改为标准库真解码（此前名义支持实则靠 Pillow） | 视频透明 MOV、浏览器 WASM 版：不做 |
| Canva/remove.bg：擦除/恢复笔刷精修、批量 | 以 `--erode/--tolerance/--no-despill` 参数化修边替代（CLI/GUI 均可调） | 画笔精修需画布交互，GUI 后续轮次 |
| 抠图侠/KiwiPix：边缘去溢色后在深/浅底预览核对、多主体挑选、点选修正 | 输出警告（几乎没去掉/几乎全去掉时提示调容差或装 rembg）；GUI 增加裁剪/方图/阴影/覆盖选项与清空队列 | 点选/多主体需分割模型或交互画布 |
| 榜单共识：免费额度/会员墙是痛点，本地离线+无水印是卖点 | 保持纯标准库、无广告无会员无水印；修复 rembg/端点路径忽略换底色的问题，后处理对所有引擎统一生效 | 云 API 按张计费不做；端点仅用户自备时调用 |
