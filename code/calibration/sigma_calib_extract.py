# -*- coding: utf-8 -*-
"""
sigma_calib_extract.py  —  论文B P0-1: 用 V2U4Real 真实检测统计标定语义噪声模型 sigma(.)

产出: 每个物体观测一行 -> CSV (每帧 1 条), 列:
  split, scene, side, frame, obj_id, obj_type,
  dist, n_pts, occ_ratio, hit, miss, score,
  az_deg, el_deg, z_center, slane(dry-run)

分层维度(论文 III-D / VI-A 'distance / occlusion / illumination groups'):
  dist 分箱: [0,10) [10,20) [20,40) [40,80) [80,200)
  occlusion 分箱: n_pts 占"完整可见点数"的比例
                   occ = n_points / n_full ; bins: <0.3(重遮挡) 0.3-0.6 0.6-0.85 >0.85(近乎完整)
  (illumination 不可得 -> 明确标注 unavailable, 用 intensity 均值作代理列)

用法:
  python sigma_calib_extract.py --root <DATA_ROOT>/V2U4Real \
       --split train --frame-stride 20 --out _产物/sigma_calib_train.csv
"""
import argparse, csv, os, sys, glob, time
import numpy as np
import yaml

def load_yaml(p):
    with open(p, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---- 自写 PCD 解析 (同时支持 ascii / binary) ----
_PCD_LUT = {"F": {4: "f4", 8: "f8"},
            "U": {1: "u1", 2: "u2", 4: "u4", 8: "u8"},
            "I": {1: "i1", 2: "i2", 4: "i4", 8: "i8"}}


def read_pcd(path):
    """读 pcd -> (N, M) float32, 取 x,y,z + 第一个数值列(intensity 或其等价).
    支持 ascii / binary / binary_compressed 回退 binary."""
    with open(path, "rb") as f:
        raw = f.read()
    # 分隔符定位: 头部以 \n 分行, 直到 DATA 行结束
    idx = 0
    hdr = {}
    data_start = None
    while True:
        nl = raw.find(b"\n", idx)
        if nl < 0:
            break
        line = raw[idx:nl].decode("ascii", errors="ignore").strip()
        idx = nl + 1
        if line.startswith("#"):
            continue
        parts = line.split()
        if not parts:
            continue
        key = parts[0].upper()
        if key == "DATA":
            hdr["DATA"] = parts[1].lower() if len(parts) > 1 else "ascii"
            data_start = idx
            break
        hdr[key] = parts[1:]
    if data_start is None:
        return np.zeros((0, 3), np.float32)

    fields = hdr.get("FIELDS", ["x", "y", "z"])
    sizes = [int(s) for s in hdr.get("SIZE", ["4"] * len(fields))]
    types = hdr.get("TYPE", ["F"] * len(fields))
    counts = [int(c) for c in hdr.get("COUNT", ["1"] * len(fields))]
    npts = int(hdr.get("POINTS", ["0"])[0])
    if npts == 0:
        return np.zeros((0, 3), np.float32)

    mode = hdr.get("DATA", "ascii")
    if mode == "ascii":
        body = raw[data_start:]
        try:
            arr = np.loadtxt(body, dtype=np.float32, ndmin=2)
        except Exception:
            # 容错: 逐行解析
            out = []
            for ln in body.split(b"\n"):
                toks = ln.split()
                if len(toks) >= 3:
                    try:
                        out.append([float(t) for t in toks[:len(fields)]])
                    except Exception:
                        pass
            arr = np.asarray(out, dtype=np.float32)
    elif mode == "binary_compressed":
        # binary_compressed 结构复杂, 罕见; 回退到 binary 布局假设
        arr = _parse_binary(raw[data_start:], fields, sizes, types, counts, npts)
    else:  # binary
        arr = _parse_binary(raw[data_start:], fields, sizes, types, counts, npts)
    if arr.size == 0:
        return np.zeros((0, 3), np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    # 取 x,y,z 列
    try:
        ix = fields.index("x"); iy = fields.index("y"); iz = fields.index("z")
    except ValueError:
        return np.zeros((0, 3), np.float32)
    pts = np.stack([arr[:, ix], arr[:, iy], arr[:, iz]], axis=1).astype(np.float32)
    # 附加第一个额外数值列 (intensity / 等价) 作为第 4 列
    extra_idx = None
    for j, f in enumerate(fields):
        if j not in (ix, iy, iz) and arr.shape[1] > j:
            extra_idx = j
            break
    if extra_idx is not None:
        pts = np.concatenate([pts, arr[:, extra_idx:extra_idx + 1].astype(np.float32)], axis=1)
    else:
        pts = np.concatenate([pts, np.zeros((pts.shape[0], 1), np.float32)], axis=1)
    fin = np.isfinite(pts[:, :3]).all(axis=1)
    return pts[fin]


def _parse_binary(body, fields, sizes, types, counts, npts):
    """binary pcd 布局: 按 fields 顺序拼接, (N, total_cols) 记录."""
    dt_list = []
    for f, s, t, c in zip(fields, sizes, types, counts):
        fmt = _PCD_LUT.get(t.upper(), {4: "f4"}).get(s, "f4")
        dt_list.append((f, fmt, (c,) if c > 1 else ()))
    dt = np.dtype(dt_list)
    rec = np.frombuffer(body, dtype=dt, count=npts, offset=0)
    if rec.size == 0:
        return np.zeros((0, 1), np.float32)
    cols = []
    for f in fields:
        a = rec[f]
        if a.ndim > 1:
            a = a[:, 0]
        cols.append(a.astype(np.float32))
    return np.stack(cols, axis=1)


def rot_y(angle):
    a = float(angle[1]) if isinstance(angle, (list, tuple, np.ndarray)) else float(angle)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float32)


def box_contains(pts, center, extent, ry):
    """点在旋转框内 (物体局部系 z 垂直, 绕 y 轴偏航)."""
    d = pts[:, :3] - center[None, :].astype(np.float32)
    # 撤销偏航: 世界系 -> 局部
    R = ry.T
    local = d @ R.T
    ext = np.abs(np.asarray(extent, dtype=np.float32))
    return (np.abs(local[:, 0]) <= ext[0] / 2) & \
           (np.abs(local[:, 1]) <= ext[1] / 2) & \
           (np.abs(local[:, 2]) <= ext[2] / 2)


def list_scene_frames(root, split, side, sensor):
    """返回该 split/side 下所有 scene 的 [(scene, yaml_path, pcd_path)]."""
    out = []
    for scene in sorted(os.listdir(os.path.join(root, split))):
        ydir = os.path.join(root, split, scene, side, "yaml", sensor)
        pdir = os.path.join(root, split, scene, side, sensor)
        if not os.path.isdir(ydir):
            continue
        for yf in sorted(glob.glob(os.path.join(ydir, "*.yaml"))):
            stem = os.path.splitext(os.path.basename(yf))[0]
            pf = os.path.join(pdir, stem + ".pcd")
            if os.path.exists(pf):
                out.append((scene, yf, pf))
    return out


# 完整可见基线点数: 取 1.6m 球体内的点数 (与距离无关的经验上界)
def full_point_count(pts, center, radius=1.6):
    d = np.linalg.norm(pts[:, :3] - center[None, :].astype(np.float32), axis=1)
    return int((d <= radius).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--split", default="train")
    ap.add_argument("--frame-stride", type=int, default=20,
                    help="每 N 帧取 1 帧 (加速抽样)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sides", default="1:m1,2:ouster")
    args = ap.parse_args()

    sides = [(s.split(":")[0], s.split(":")[1]) for s in args.sides.split(",")]
    rows = []
    t0 = time.time()
    nfile = 0
    for side, sensor in sides:
        frames = []
        for scene in sorted(os.listdir(os.path.join(args.root, args.split))):
            ydir = os.path.join(args.root, args.split, scene, side, "yaml", sensor)
            pdir = os.path.join(args.root, args.split, scene, side, sensor)
            if not os.path.isdir(ydir):
                continue
            yfs = sorted(glob.glob(os.path.join(ydir, "*.yaml")))
            for i, yf in enumerate(yfs):
                if args.frame_stride > 1 and (i % args.frame_stride) != 0:
                    continue
                stem = os.path.splitext(os.path.basename(yf))[0]
                pf = os.path.join(pdir, stem + ".pcd")
                if os.path.exists(pf):
                    frames.append((scene, yf, pf))
        for scene, yf, pf in frames:
            try:
                y = load_yaml(yf)
            except Exception as e:
                print("YAML fail", yf, e); continue
            veh = y.get("vehicles") or {}
            if not veh:
                continue
            try:
                pts = read_pcd(pf)
            except Exception as e:
                print("PCD fail", pf, e); continue
            if pts.shape[0] == 0:
                continue
            nfile += 1
            stem = os.path.splitext(os.path.basename(yf))[0]
            for oid, o in veh.items():
                loc = np.asarray(o.get("location", [0, 0, 0]), dtype=np.float32)
                ext = np.asarray(o.get("extent", [1, 1, 1]), dtype=np.float32)
                ang = o.get("angle", [0.0, 0.0, 0.0])
                ry = rot_y(ang)
                inside = box_contains(pts, loc, ext, ry)
                n_in = int(inside.sum())
                n_full = full_point_count(pts, loc)
                occ = (n_in / n_full) if n_full > 0 else np.nan
                # 半球可见比例(命中/未命中): 以框内命中数为 hit, 框外但该距离环为 miss 近似
                r = float(np.linalg.norm(pts[:, :3] - loc[None, :], axis=1).min()) if pts.shape[0] else np.nan
                dist = float(np.linalg.norm(loc))
                az = float(np.degrees(np.arctan2(loc[1], loc[0])))
                el = float(np.degrees(np.arctan2(loc[2], np.hypot(loc[0], loc[1]))))
                inten = float(pts[inside, 3].mean()) if n_in > 0 else np.nan
                hit = 1 if n_in > 0 else 0
                rows.append(dict(
                    split=args.split, scene=scene, side=side, frame=stem,
                    obj_id=str(oid), obj_type=str(o.get("obj_type")),
                    dist=round(dist, 3), n_pts=n_in, n_full=n_full,
                    occ_ratio=(round(occ, 4) if occ == occ else ""),
                    hit=hit, miss=(1 if n_in == 0 else 0),
                    min_dist=round(r, 3) if r == r else "",
                    az_deg=round(az, 2), el_deg=round(el, 2),
                    z_center=round(float(loc[2]), 2),
                    intensity=round(inten, 2) if inten == inten else "",
                ))
            if nfile % 50 == 0:
                print(f"  [{side}] processed {nfile} frames, rows={len(rows)}, {time.time()-t0:.1f}s", flush=True)

    os.makedirs(os.path.dirname(args.out), exist_ok=True) if os.path.dirname(args.out) else None
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else
                           ["split", "scene", "side", "frame", "obj_id", "obj_type",
                            "dist", "n_pts", "n_full", "occ_ratio", "hit", "miss",
                            "min_dist", "az_deg", "el_deg", "z_center", "intensity"])
        w.writeheader()
        w.writerows(rows)
    print(f"DONE rows={len(rows)} frames={nfile} -> {args.out} ({time.time()-t0:.1f}s)")


if __name__ == "__main__":
    main()
