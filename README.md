# 三视图角色建模与验收

一个可复用的 Codex Skill，指导从角色立绘、转面参考图和现有 Blender 工程出发，完成标定、分件造型、可回退装配和多视角检查。

**第一次接手项目**　先读 [Skill 入口](skills/three-view-character/SKILL.md)。已有模型需要验收时，可直接使用 [Blender 场景检查](skills/three-view-character/references/verification.md)。准备参考图或修复头手时，参见 [标定、造型和提示词](skills/three-view-character/references/modeling.md)。

```mermaid
flowchart TD
  A["立绘、参考图、成功模型"] --> B["归档输入和生成参数"]
  B --> C["统一像素与世界尺度，锁定各视角"]
  C --> D["先验收无发头和面部标点"]
  D --> E["头发跟随头部局部坐标"]
  C --> F["手掌、五指源、腕部接口"]
  C --> G["躯干、下肢、服装、饰品"]
  E --> H["统一根节点装配"]
  F --> H
  G --> H
  H --> I["存盘，另启进程回读"]
  I --> J{"变换、轮廓、关键点、接缝"}
  J -->|超限| K["只修对应部件，再组装"]
  K --> H
  J -->|达标| L["渲染交付或独立打印验证"]
```

## 如何使用

将 `skills/three-view-character` 整个文件夹复制到个人或项目的 Skills 目录，保留 `SKILL.md`、`agents`、`scripts` 和 `references`。也可以在对话中明确指定本仓库内的 Skill 路径。建议先在项目副本验证。

> 请用 $three-view-character 审计我已有的三视图和 Blender 角色。保留原版，只修头发跟随和腕部穿插。给我修改前后相同机位的三视图、检查报告、失败项和回滚路径。

### 独立运行场景检查

1. 在仓库根目录复制 [示例配置](skills/three-view-character/references/scene.json) 为 `scene.local.json`。按项目实际名称填写控制器和双手对象名。先确认场景单位及五个互斥检查组。
2. 运行以下命令。若 Blender 未加入 PATH，将 `blender` 换为实际可执行文件。
3. 阅读输出 JSON 的 `errors`、`axis`、`hands` 和 `objects`。第二次检查请指定新的输出文件名。

```powershell
blender -b --factory-startup --python-exit-code 1 ./character.blend -P ./skills/three-view-character/scripts/check_scene.py -- ./scene.local.json ./scene-qa.json
```

脚本使用 Blender 内置 Python，在 Blender 5.3 的静态网格工程上做过正反例测试。已分级模型的 1,472 个网格及控制器记录通过，缺少根、头和发控制器的旧工程返回失败。该检查覆盖控制器、对象变换与手指分组。几何间距、轮廓评分、实体连接、打印壁厚仍需结合具体项目测量。

## 打印分件与验证

[完整操作手册](skills/three-view-character/references/print.md) 提供六个可以单独复用的步骤。

|任务|脚本|结果|
|---|---|---|
|侧背视角标定|[fit_view.py](skills/three-view-character/scripts/fit_view.py)|固定比例，分开报告拟合点和留出点误差|
|真实 STL 测线|[section_probe.py](skills/three-view-character/scripts/section_probe.py)|实体弦长、空气段以及输入哈希|
|小样逐层检查|[slice_layers.py](skills/three-view-character/scripts/slice_layers.py)|按层高追踪实际 STL 轮廓，拒绝断环并统计材料截面积|
|局部拆件|[split_joint.py](skills/three-view-character/scripts/split_joint.py)|按连通区域切分，添加 D 形定位榫和配套孔|
|装配路径|[check_path.py](skills/three-view-character/scripts/check_path.py)|用 Blender 逐位置检查表面相交|
|公差试配|[fit_coupon.py](skills/three-view-character/scripts/fit_coupon.py)|生成可独立打印的试配小样|

[离线测试](skills/three-view-character/scripts/smoke.py) 只使用合成几何，可验证 12 mm 弦长、4 mm 空气间隙、240 层双闭环和开口截面的拒绝逻辑，并生成正常插入与横向错位两组路径。辅助脚本需要 NumPy、SciPy、Matplotlib、manifold3d。数字检查通过后仍需实物试装。

## 使用范围

仓库只包含流程、通用提示片段、示例配置和场景检查脚本。没有绑定在线模型、API、特定角色、训练数据或商业使用授权。生成新角色需要准备参考素材和相应建模工具。原工程保留在本地。

## 许可 / License

本仓库中由 phhde2006 持有版权的原创内容采用 [MITNC-1.0](LICENSE)（MIT + NO CLAUDE）。第三方代码、依赖、数据和素材仍按原许可使用，原有署名与声明保留。
