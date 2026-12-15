# 从投影误差到实际打印网格

以下命令从 `skills/three-view-character` 运行，输出路径须新建。场景检查和路径检测运行在 Blender 内。其他脚本使用本地 Python 以及 NumPy、SciPy、Matplotlib、manifold3d。示例使用毫米，真实尺寸按项目决定。不要把凭证、用户原图或工程绑定到通用 Skill。

## 1　锁定标定并留出验证点

```powershell
python scripts/fit_view.py references/view-example.json view-report.json
```

按 [示例](view-example.json) 记录每个观察的 `[横向, 纵深, 向下, u, v, 分组]`。前三项已扣除局部原点。分组 0 参与拟合，分组 1 留作验证。相机按 `u = cx + s (x cos θ + y sin θ)` 和 `v = offset_y + s z` 投影。输入角度用度。统一比例和高度，只拟合水平中心与偏航角。脚本输入至少三个拟合点和两个独立留出点。避免纵深、横向都集中的标点。

触及边界、秩不足、任一组误差恶化时，程序写报告并返回 2。若候选合格，再用共同的冻结参考掩膜比较轮廓 IoU 和边界 F1，记录像素容差。画布裁切时保留原分数，再在掩膜周围留空并单独复测。若侧面生成图只有头部偏转，不要把该角度强加到双翼与尾部。

## 2　检查导出后的 STL

```powershell
python scripts/section_probe.py model.stl probes.json section.json
```

读取闭合的二进制 STL。测线输入为数组。下面的坐标配合 `smoke.py` 的双立方体样件，可直接读取 12 mm 实体弦和 4 mm 空气段。

```json
[
  {"region":"pair","mode":"chord","center_inside":true,"points":[[-12,0.14,0.05],[12,0.14,0.05]]},
  {"region":"pair","mode":"gap","endpoints_inside":true,"points":[[0,0.17,0.2],[16,0.17,0.2]]}
]
```

先由可靠的实体占用场或点内外测试确认取样前提。`chord` 要求中心在实体中并让线段穿出两面。`gap` 要求两端在材料中，按先出后入累加空气段。标志由调用方提供，脚本不会自动推定。擦边、共面或命中共享顶点时，轻移测线重复验证。`null` 单独报告。空气段为零只说明当前测线穿过连续材料，弯指可能被掌心或道具遮挡。用多个远端截面并结合剖面判断。弦长不能代替全局最小壁厚。

## 3　检查局部实模小样

```powershell
python scripts/slice_layers.py fixture/pair.stl layers.json --step 0.05
```

示例数据由下一节的 `smoke.py` 生成。输入毫米单位的二进制 STL。建议从已验证的最终网格截取手指、发梢与饰品，沿根部封口，在小样和原网格上使用同一组有效测线复核，确认关键区域未因封口改变。

脚本面向小件，将全部三角面载入内存。按原方向沿 Z 轴取各层中点，末层不足时也取中点。端点沿共享边以统一顺序计算，检测断环、分叉和面序不一致。每层记录高度、闭环数、段数与有向面积之和的绝对值。面积假设外壳和孔面序正确。空层单独统计。穿过顶点时会轻移采样平面。两立方体在 0.05 mm 层高应有 240 层，每层两个环、288 mm²。

仅能发现穿过采样平面的异常。全局连通性、自交、孔洞、支撑、曝光和收缩仍需独立复核。使用设备切片软件检查支撑，再做试打。

## 4　按连通区域分件和加榫

输入 NPZ 的 `v` 是 float32 毫米坐标，`f` 是零起始三角面索引，要求单个闭合网格。先使用 [切面示例](joint-example.json) 和合成网格，再把参数替换为真实截面数据。

```powershell
python scripts/smoke.py fixture
python scripts/split_joint.py fixture/cube.npz references/joint-example.json split-check
```

- `axis` 为 0、1、2 中的一个，对应 X、Y、Z。`at` 是有符号平面坐标。`sign` 为 1 或 −1，沿该方向拔出。`anchor` 是目标部件靠外表面的点。
- `keys` 每行是 `[U,V,半径,长度,单边余量]`。X 切面用 YZ，Y 切面用 ZX，Z 切面用 XY。D 形扁位限制转动，孔比榫深 0.25 mm。示例为试配起点。
- 选用始终处于实体内的孔中心。扫描从接缝到孔底的所有截面，确保有足够的孔壁和底厚。选错点或在薄膜上开孔时应停止。
- 按锚点和连通分量选面。切面遇到发束回弯时要保留嵌套内环。每片分别进行边界、连通性、退化面及非邻接三角面自交检查。脚本只做基础流形和闭合位置体积检查，还需对实际输出检查自交。
- 输出 `pin.npz` 为可拔出件，`socket.npz` 为带孔主体。两者保留装配坐标。超大网格先估算内存，避免直接对整模做高开销布尔。

## 5　验证装配方向

```powershell
blender -b --factory-startup --python-exit-code 1 -P scripts/check_path.py -- fixture/assembly/motion.json good.json
blender -b --factory-startup --python-exit-code 1 -P scripts/check_path.py -- fixture/assembly/bad.json bad.json
```

第二条应报告相交并返回非零。输入文件放在网格同一目录，格式为 `[{"fixed":["socket"],"moving":["pin"],"offsets_mm":[[0,0,0.5],[0,0,3]]}]`。多个移动件会按同一偏移同步运动，只测试与固定件的表面相交。组内接触、完全包裹、采样点之间的运动和材料变形需另测。避开零位的设计共面，单独验收就位接触和插入深度。

## 6　先打小样

```powershell
python scripts/fit_coupon.py references/fit-example.json coupons
```

每份 STL 中有两块独立的小样，榫头朝上，试配时绕 X 轴旋转榫块 180° 对孔。按 [参数示例](fit-example.json) 选择余量梯度，在同一材料、摆放角度、固化及补偿设置下测试。保存设备、树脂、层厚、XY 补偿和实际试插结果。若更改比例，应重新设计榫孔公差。没有实体数据时标为数字检查通过、实物待验。
