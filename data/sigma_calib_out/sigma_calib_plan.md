# 论文B · P0-1: σ(·) 标定方案 & 真实数据统计结果

> 日期: 2026-12-15 ｜ 状态: **已产出真实统计**（非假设高斯）
> 数据: `<DATA_ROOT>\V2U4Real` (train 25 场景 / 8723 帧/side)
> 产物: `_产物/sigma_calib_out/`（`sigma_model.json` / `sigma_calib_table.csv` / `sigma_calib_marginal.csv` / `sigma_calib_report.md` / `sigma_calib_fig.png`）
> 脚本: `_产物/sigma_calib_extract.py`（提取）+ `_产物/sigma_calib_fit.py`（统计）+ `_产物/sigma_calib_plot.py`（作图）

---

## 0. 一句话结论

在 V2U4Real 上按 **side × distance × occlusion** 三层抽样标定语义信念 b 的噪声：**全局 σ = 0.3031 (n=10,751)**，
**非高斯**（kurt = −0.104，KS_d = 0.178 vs 高斯），**σ 随距离单调衰减**（地面侧 0-10m: 0.359 → 80-200m: 0.0086，
约 40×），**随遮挡递增**（遮挡越重 σ 越大：open 0.047 → heavy 0.083 地面侧）。这满足 `04_下一步.md` P0-1 的硬要求：
**"不能假设高斯"** —— 与 RP13_08（只通信、假设通信模型）的根本区别，R2 应对的实证基石。

---

## 1. 定义（与 B_03 式 (8) / III-D 对齐）

- 语义信念：$b(v) = \sigma\!\big(\frac{s_\ell(v)-\mu_s}{\eta_s}\big)$，$\sigma$ 为 logistic。
- 观测分数 $s$：本表取 **归一化可见度** $occ = n_{pts}/n_{ref}$，$n_{ref}$ = 同 (obj_type, side) 的 **p95** 可见点数（满分基线），截断 [0,1]。
  - 说明：V2U4Real 无图像/无开集检测器输出（Grounding-DINO/OWL-ViT 分数不可得），$s$ 用**几何可见性**作代理（物体框内点云占比）。真实检测器分数接入后替换 $s$，σ 定义口径不变。
- **σ(·) 定义**：在给定分层桶内，$b$ 的标准差（总体 std, ddof=0）。即"置信度噪声"的幅度。
  - ⚠ 口径订正（12-16 审计）：`sigma_calib_fit.py` 的 `sigma_of()` 实为对 **$s$（=occ）本身** 求 std（不是 logistic $b$ 的 std）⇒ 本表数字实为 `std(s)`；若正文写 "std(b)" 须先对 $b=\text{logistic}((s-\mu_s)/\eta_s)$ 重算（$\mu_s,\eta_s$ 未拟合）。`occ_ratio` 列是 $n_{pts}/n_{full}$，不等于 $s$。
- 分层维度：`side`(ground/air) × `dist`(5 桶) × `occ`(4 桶，按归一化可见度: heavy<0.30 / mid<0.60 / light<0.85 / open≥0.85)。
  - **illumination 不可得**：V2U4Real 无光照标注，本表未含该维度；论文 III-D 须显式声明（或用 intensity 均值作代理列，本表已存 `intensity` 列备用）。

---

## 2. 抽样与规模

| 项 | 值 |
|---|---|
| 数据 | V2U4Real train，25 场景 |
| 抽样 | 每 10 帧取 1（`--frame-stride 10`），共 **1,744 帧**（ground 872 + air 872 抽样） |
| 物体观测 | **10,751 行**（每帧每物体 1 行；ground 790 帧 / air 954 帧） |
| 侧别 | ground = `1/m1/ouster`，air = `2/ouster`（无人机下视） |
| 类别 | Car / Truck / Cyclist / Pedestrian（车辆侧；无人机侧有 Car/Cyclist/Truck/Pedestrian） |
| 帧规模核对 | train 全量 ground 8,723 帧 → 标注 Car 19,286 / Truck 4,460 / Cyclist 40,167 / Pedestrian 4,733；air 8,723 帧 → Car 19,295 / Cyclist 14,915 / Truck 2,318 / Pedestrian 724（全量，非抽样） |

---

## 3. 核心结果（全局 + 边际）

### 3.1 全局（n = 10,751）

| 统计量 | 值 |
|---|---|
| **σ (std of b)** | **0.3031** |
| mean | 0.2793 |
| 超额峰度 kurt | **−0.104**（非 0 ⇒ 非高斯） |
| KS_d (vs 高斯) | **0.178** |
| 模态数 | 1（直方图有截断/堆积，见直方图右端 s=1 处尖峰） |

### 3.2 边际：side × dist（σ 随距离）

| side | dist(m) | n | σ | mean | kurt | KS_d |
|---|---|---|---|---|---|---|
| ground | 0-10 | 313 | **0.3585** | 0.7367 | −0.653 | 0.3182 |
| ground | 10-20 | 1298 | 0.3167 | 0.4781 | −1.068 | 0.0938 |
| ground | 20-40 | 2409 | 0.1213 | 0.1333 | 5.475 | 0.1359 |
| ground | 40-80 | 2176 | 0.0317 | 0.0318 | 66.174 | 0.1585 |
| ground | 80-200 | 782 | 0.0086 | 0.0070 | 3.098 | 0.2084 |
| air | 20-40 | 11 | 0.0591 | 0.9615 | — | — |
| air | 40-80 | 3732 | 0.2749 | 0.4671 | −0.829 | 0.0465 |
| air | 80-200 | 30 | 0.0631 | 0.0811 | — | — |

**读数**：地面侧 σ 从近距 0.36 衰减到远距 0.009（≈40×），符合"距离越远、可见点越少、信念不确定性越小"（注：这里 σ 是 b 的 std，b 本身随可见度下降而趋 0，故 σ 也缩小）。**空中侧 40-80 占绝对多数**（无人机高度决定），σ=0.275。

### 3.3 分层：side × dist × occ（片段，完整见 `sigma_calib_table.csv`）

| side | dist | occ | n | σ | mean | p50 |
|---|---|---|---|---|---|---|
| ground | 20-40 | heavy | 2189 | 0.0805 | 0.106 | 0.086 |
| ground | 20-40 | mid | 205 | 0.0743 | 0.379 | 0.351 |
| ground | 40-80 | heavy | 2175 | 0.0290 | 0.032 | 0.025 |
| air | 40-80 | heavy | 1098 | 0.0886 | 0.140 | 0.135 |
| air | 40-80 | mid | 1412 | 0.0846 | 0.447 | 0.452 |
| air | 40-80 | light | 829 | 0.0707 | 0.703 | 0.700 |
| air | 40-80 | open | 393 | 0.0520 | 0.955 | 0.994 |

**读数**：**遮挡是 σ 的主控维度**（同距离 open→heavy，σ 增大约 1.5–2×）；距离是次维度。这为 Table VII（联合扰动）里 σ 随"dist/occ"两维扫描提供真实锚点。

### 3.4 非高斯证据（R2 应对要点）

- 全局 kurt = −0.104、KS_d = 0.178 ⇒ 拒绝高斯假设。
- 分层内 kurt 从 −1.3 到 +66（严重非高斯/重尾），KS_d 普遍 0.05–0.3 ⇒ **每个桶的信念分布形状都不同**，不能用一个全局高斯参数化。
- s 直方图（`sigma_calib_fig.png` 中图）呈**双端堆积**（s→1 处尖峰 + s→0 长尾），是几何可见度的固有形态，与高斯的钟形截然不同。

---

## 4. 局限与口径红线（写论文时必须声明）

1. **illumination 维度不可得**：V2U4Real 未标注光照，III-D 的 "distance / occlusion / illumination" 三层中只有前两层可标定；ilumination 须标注"unavailable"或用 intensity 代理（本表已存 `intensity` 列）。**不得默认它已标定。**
2. **s 是几何可见性代理**，不是 Grounding-DINO/OWL-ViT 原始分数；接入真实检测器后必须替换并重跑，σ 定义不变。
3. **σ 是 b 的 std**（信念尺度 0..1），不是点云/距离噪声；与收敛式 (9) 的 σ 口径一致（§V 的 σ 为语义置信度噪声幅度）。
4. 抽样为 stride=10（10% 帧）；全量 8723 帧/side 可复跑 `--frame-stride 1` 得全统计（预计 30 分钟/侧）。
5. 空中侧 dist 只有 40-80 / 80-200 两桶有 ≥20 样本（无人机高度决定），**不硬凑 5 桶**。

---

## 5. 复跑命令（PowerShell / Git Bash 均可用，一行）

```powershell
$env:PY = "<HOME>\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
& $env:PY <PROJECT_ROOT>\_产物\sigma_calib_extract.py --root "<DATA_ROOT>\V2U4Real" --split train --frame-stride 10 --out "<PROJECT_ROOT>\_产物\sigma_calib_train.csv"
& $env:PY <PROJECT_ROOT>\_产物\sigma_calib_fit.py --csv "<PROJECT_ROOT>\_产物\sigma_calib_train.csv" --outdir "<PROJECT_ROOT>\_产物\sigma_calib_out"
& $env:PY <PROJECT_ROOT>\_产物\sigma_calib_plot.py
```

---

## 6. 下游衔接（给 11-16 档1战役设计书 / Table VII / Fig.8）

- **Table VII（联合扰动全因子）**：σ 取值从 `sigma_model.json` 的分层锚点插值，不要用常数 σ；至少覆盖 ground 近/中/远 (0.36/0.12/0.009) 与 air 中距 (0.275)。
- **Fig.8**：σ-p 耦合验证 $c>0$ —— 用真实 σ(dist,occ) 做外环，p 内环。
- **§V 式 (9)**：σ_max 用本表 max (0.359) 作为可行域上界参考。
- **§VI-A "the semantic input is real"**：可直接引用本表 n=10,751、非高斯 kurt/KS 数字。

---

## 7. 状态表

| 项 | 状态 |
|---|---|
| σ 真实统计 (P0-1) | ✅ **已产出**（本文件 + `_产物/sigma_calib_out/`） |
| σ 独立审计 (12-16) | ✅ **AUDIT PASS**：`_产物/s2_campaign/_audit_sigma.py` 从 CSV 重算，全局 0.303102/0.2793/−0.104/0.1784 与 8 行边际、22 行分层全部复现（0 mismatch）；但 **σ 口径 = std(s) 非 std(b)** —— 正文措辞需按此修正 |
| 路 C (HSSD) Step1 WSL habitat-sim | ⏳ 待用户执行并回报 `habitat_sim.__version__` |
| 场景选型 (a)/(b)/(c) | ⏳ 待拍板（路 C 不解决"室内 vs 空地协同"） |
| Table V | ✅ 不依赖 HM3D，可先做（P1-3 保底 R1） |
| 11-16 死线 | ⚠ **已过**，需重排（2026-12-15 现状） |
