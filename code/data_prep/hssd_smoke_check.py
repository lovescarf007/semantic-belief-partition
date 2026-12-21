#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""hssd_smoke_check.py — Step3/4: 在 habitat-sim 里加载 HSSD 场景，渲染 RGB+SEMANTIC，
并做决定性检查 sim.semantic_scene.regions 是否 > 0 (分区 ground truth 可用)。"""
import os, sys, glob, json

ROOT = os.path.expanduser("~/habitat-data/hssd-hab")
scene_json = sys.argv[1] if len(sys.argv) > 1 else glob.glob(ROOT + "/scenes/*.scene_instance.json")[0]
sid = os.path.basename(scene_json).replace(".scene_instance.json", "")
print("scene json:", scene_json)

import habitat_sim

cfg = habitat_sim.SimulatorConfiguration()
cfg.scene_dataset_config_file = os.path.join(ROOT, "hssd-hab.scene_dataset_config.json")
cfg.scene_id = scene_json
cfg.enable_physics = False
cfg.load_semantic_mesh = True
try:
    cfg.gpu_device_id = -1   # -1 = 让 EGL 自选设备 (WSL 无 CUDA 时避免 "CUDA device 0")
except Exception:
    pass

# RGB + 语义传感器
rgb = habitat_sim.CameraSensorSpec()
rgb.uuid = "rgb"; rgb.sensor_type = habitat_sim.SensorType.COLOR
rgb.resolution = [640, 480]
rgb.position = (0.0, 1.5, 0.0)

sem = habitat_sim.CameraSensorSpec()
sem.uuid = "semantic"; sem.sensor_type = habitat_sim.SensorType.SEMANTIC
sem.resolution = [640, 480]
sem.position = (0.0, 1.5, 0.0)

ag = habitat_sim.agent.AgentConfiguration()
ag.sensor_specifications = [rgb, sem]

print("building simulator ...", flush=True)
sim = habitat_sim.Simulator(habitat_sim.Configuration(cfg, [ag]))
obs = sim.get_sensor_observations()
print("rgb:", obs["rgb"].shape, "semantic:", obs["semantic"].shape)
import numpy as np
s = np.asarray(obs["semantic"])
print("semantic nonzero pixels:", int((s > 0).sum()), "unique ids:", len(np.unique(s)))

# 决定性检查: regions
ss = sim.semantic_scene
print("regions =", len(ss.regions))
print("objects =", len(ss.objects))
if len(ss.regions):
    for r in list(ss.regions)[:8]:
        cat = r.category.name() if getattr(r, "category", None) else None
        print("  region:", r.id, "|", cat, "| area=", round(float(getattr(r, "area", -1) or -1), 2))
else:
    print("!!! regions == 0 -> 分区真值须自建")

# 存一张语义图示例
try:
    import imageio
    imageio.imwrite(os.path.expanduser("~/habitat-data/_smoke_rgb.png"), obs["rgb"])
    print("saved rgb png")
except Exception as e:
    print("save png skipped:", e)

sim.close()
print("SMOKE OK")
