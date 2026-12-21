import os, json, csv, re
from collections import Counter

os.environ.setdefault("HABITAT_SIM_LOG", "quiet")
import numpy as np
import habitat_sim
import magnum

ROOT = os.path.expanduser("~/habitat-data/hssd-hab")

# 1) 物体语义表 object hash -> semantic category
sem = {}
for row in csv.reader(open(os.path.join(ROOT, "metadata/hssd_obj_semantics_condensed.csv"),
                           newline="", encoding="utf-8", errors="replace")):
    if len(row) >= 4 and len(row[0]) == 40:
        sem[row[0]] = row[3]


def cat_of(name):
    b = re.sub(r"_part_\d+$", "", name)
    return sem.get(b)


d = json.load(open(os.path.join(ROOT, "scenes/102343992.scene_instance.json")))
inst = d["object_instances"]
missing = [o["template_name"] for o in inst if cat_of(o["template_name"]) is None]
print("instances:", len(inst), "with cat:", len(inst) - len(missing), "unknown:", len(missing))
print("unknown templates:", Counter(missing).most_common(6))
print("top cats:", Counter(cat_of(o["template_name"]) for o in inst).most_common(8))

# 2) region 指派
cfg = habitat_sim.SimulatorConfiguration()
cfg.scene_dataset_config_file = os.path.join(ROOT, "hssd-hab.scene_dataset_config.json")
cfg.scene_id = os.path.join(ROOT, "scenes/102343992_test.scene_instance.json")
cfg.enable_physics = False
cfg.load_semantic_mesh = True
cfg.gpu_device_id = -1

sem_s = habitat_sim.CameraSensorSpec()
sem_s.uuid = "semantic"
sem_s.sensor_type = habitat_sim.SensorType.SEMANTIC
sem_s.resolution = [160, 120]
sem_s.position = (0.0, 1.5, 0.0)
ag = habitat_sim.agent.AgentConfiguration()
ag.sensor_specifications = [sem_s]
sim = habitat_sim.Simulator(habitat_sim.Configuration(cfg, [ag]))

V = magnum.Vector3
ss = sim.semantic_scene
stats = Counter()
no_region = []
for o in inst:
    t = o["translation"]
    try:
        regs = ss.get_regions_for_point(V(float(t[0]), float(t[1]), float(t[2])))
    except Exception as e:
        no_region.append((o["template_name"], "err", str(e)[:40]))
        continue
    if not regs:
        no_region.append((o["template_name"], "none"))
        continue
    stats[regs[0]] += 1

print("objects mapped to a region:", sum(stats.values()), "/", len(inst))
print("top regions:", [(ss.regions[r].id, c) for r, c in stats.most_common(6)])
print("no region:", len(no_region), no_region[:5])

sim.close()
