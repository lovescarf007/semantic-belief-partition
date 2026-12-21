# HSSD <-> V2U4Real 语义类别对照表

> 用法: **V2U4Real 的 4 个 obj_type (Car/Truck/Cyclist/Pedestrian) 是 σ(·) 的分层键**；
> HSSD 的 404 个室内类别需要归并后才能进同一个分层体系。
> ⚠ 本表是 **类比映射**, 不是同一分布; 正文必须声明『室内外语义不同, 只作分层骨架』。
>
> 类别数 404 · L1 8 · L2 6 · L3(未匹配) 390 · L1 实例覆盖 192/16013 (1.2%) · L1+L2 覆盖 1064/16013 (6.6%)

## ⚠ 结论先行（读表前必看）

- **室外 4 类 vs 室内 404 类几乎不可对齐**：L1+L2 只覆盖 6.6% 的实例（1064/16013），Truck 在 HSSD 里 **0 个**。
- ⇒ **不要把 HSSD 物体硬塞进 Car/Truck/Cyclist/Pedestrian 四类**去套 σ 表；
  这会造出一个假的『同类分布』。
- ✅ 推荐做法（论文 §III-D 就按这个写）：
  1. **σ(·) 只在 V2U4Real 上标定**（真实统计，n=10,751，4 类 × side × 遮挡）；
  2. **HSSD 只提供分区/物体/区域 ground truth**（region 多边形 + 物体→region 指派）；
  3. 两边的「语义」不做拼接，只在 **分层骨架** 上对齐：HSSD 侧按 `region_label`
     （bedroom/kitchen/bathroom/hallway/outdoor…）做空间层级，V2U4Real 侧按 obj_type 做物体层级；
  4. 若必须做物体级对照，只用 **L1 高置信子集**（conf ≥ 0.5，person/car/cart/bicycle/skateboard/wheelbarrow），
     并在正文写明是「形态类比，非同一分布」。

## 按 obj_type 的实例覆盖（L1+L2）

| obj_type | 覆盖实例 | 覆盖类别数 |
|---|---|---|
| Car | 894 | 6 |
| Truck | 0 | 0 |
| Cyclist | 96 | 6 |
| Pedestrian | 74 | 2 |

## 映射表

| HSSD cat | count | obj_type | tier | conf | note |
|---|---|---|---|---|---|
| bed | 442 | Car | L2 | 0.25 | 大型家具, 仅作『大而低』的尺度类比, 勿单独引用 |
| couch | 356 | Car | L2 | 0.25 | 同上 |
| toy | 82 | Cyclist | L1 | 0.25 | 玩具, 弱类比, 勿单独引用 |
| gym_equipment | 65 | Car | L2 | 0.2 | 健身器材, 大型可动设备类比 |
| person | 45 | Pedestrian | L1 | 0.7 | HSSD 的 person = 静态人形模型(人台), 不是真人 |
| statue | 29 | Pedestrian | L1 | 0.4 | 雕像, 人形类比 |
| cart | 20 | Car | L1 | 0.5 | 手推车 |
| car | 10 | Car | L1 | 0.6 | 室内极少: 玩具车/模型车 |
| treadmill | 4 | Cyclist | L2 | 0.3 | 跑步机, 形态类比 |
| bicycle | 4 | Cyclist | L1 | 0.6 | 自行车, 室内可出现的两轮载具 |
| motorcycle | 3 | Cyclist | L2 | 0.5 | 摩托, 室内几乎无 |
| workout_bike | 2 | Cyclist | L2 | 0.35 | 健身车, 形态类比 |
| skateboard | 1 | Cyclist | L1 | 0.4 | 滑板, 小型运动体 |
| wheelbarrow | 1 | Car | L1 | 0.5 | 独轮车 |

## 口径红线（写 §III-D 时必须带上）

1. **V2U4Real 4 类 = 室外道路语义（Car/Truck/Cyclist/Pedestrian）**，HSSD 是室内 404 类；
   两套不能 1:1 对齐，只能做「类比/分层骨架」。
2. **σ(·) 的数值来自 V2U4Real（真实统计，n=10,751），不是 HSSD 上的估计**；
   HSSD 只提供 **分区/物体/区域 ground truth**，不提供观测分数 s。
3. 在 HSSD 上跑 Table III–X 时，s 仍走「几何可见度代理」口径（occ = n_pts/n_ref），
   `n_ref` 的归一化要么沿用 V2U4Real 的 (obj_type × side)，要么在 HSSD 端另取全类 p95 —— 
   **两种口径不得混用**；推荐：V2U4Real 定 σ 表，HSSD 端只做层级/分区变量。
4. L3（未匹配，占实例 96.5%）只能进「unknown/背景」桶，**不得**强行塞进 4 类里。
5. 若审稿人要求「同一数据集内标定 σ」，则需要 HSSD 端自带观测分数（本数据集没有）——
   此时只能换 V2U4Real 做标定、HSSD 做验证，这一点要在 Limitations 明确写。
