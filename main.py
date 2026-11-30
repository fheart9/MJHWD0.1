"""MJHWD 0.1 — 梦境护卫队风格卡牌塔防原型(pygame)

原型阶段:画面全部用色块,先跑通战斗逻辑,后期再换美术和特效。

已实现:
- 15 名英雄(固定站位,可在英雄图鉴里勾选上阵/下阵),每职业 3 名,名字取自三国:
  - 肉盾(前排·近战承伤):刘备、关羽、张飞;
  - 控制(前排·范围减速减攻):刘禅、司马懿、郭嘉;
  - 射手(后排·单体弹道 + 三发技能):孙尚香、黄忠、夏侯渊;
  - 辅助(后排·回血):虞姬、华佗、鲁肃;
  - 法师(后排·范围攻击):诸葛亮、周瑜、陆逊。
  同职业机制与基线数值一致;控制伤害为射手 70%,法师基础攻击为射手 130%、范围每只受自身攻击 60%。
- 失败条件:所有英雄全部阵亡;没有基地塔。
- 第一波开局直接出场;之后每 60 秒(1 分钟)出一波,共 5 波;每波 60 只怪,出场时间在这 1 分钟内均匀随机分布,Y 坐标随机;第 5 波为 Boss:高攻击、高血量、移速慢。
- 流程:主界面 → 开始挑战 / 关卡选择 / 英雄图鉴(勾选上阵阵容) → 进入第一关;战斗结束可再来一次或返回主菜单。

操作:鼠标点击按钮;战斗中 ESC 退出,结束后按 R 重开。
调难度:直接改下方常量(血量、攻击、攻速、移速、波次间隔等)。
"""

import os
import random
import sys

import pygame

# ---------- 基础参数 ----------
WIDTH, HEIGHT = 960, 900
FPS = 60

WAVE_INTERVAL = 60.0    # 每波间隔(秒);测试时可再调小
ENEMIES_PER_WAVE = 60   # 每波普通怪数量
TOTAL_WAVES = 5

# 关卡列表:目前只有第一关可用,其余为占位(锁定)
LEVELS = [
    {"id": 1, "name": "第一关", "desc": "5 波 · 每波 60 只 · 结尾魔王", "unlocked": True},
    {"id": 2, "name": "第二关", "desc": "敬请期待", "unlocked": False},
    {"id": 3, "name": "第三关", "desc": "敬请期待", "unlocked": False},
]

# 颜色
BG = (24, 26, 32)
PATH = (40, 44, 54)
WHITE = (235, 235, 235)
GRAY = (120, 120, 120)
GREEN = (80, 220, 120)
RED = (230, 70, 70)

# 品质分级:B 蓝 / A 紫 / S 橙;每职业各 1 名
GRADE_COLOR = {"B": (90, 140, 220), "A": (180, 120, 230), "S": (240, 160, 60)}
GRADE_LABEL = {"B": "B级", "A": "A级", "S": "S级"}

# 抽卡概率与价格(原型默认值,可在此调整)
RATE_S = 0.05            # S 级概率
RATE_A = 0.30            # A 级概率
RATE_B = 0.65            # B 级概率
COST_SINGLE = 100        # 单抽钻石
COST_TEN = 900           # 十连抽钻石(九折)
START_GEMS = 1000        # 初始钻石
MAX_PARTY = 5            # 上阵人数上限

# 英雄初始配置:heal 为每次治疗量;atk=0 表示不攻击
# 两排站位:前排 x=600(离怪近),后排 x=760;怪物从左端刷新
# kind: melee 近战 / ranged 远程单体 / control 控制 / mage 范围法师 / support 治疗
# 每职业 3 名:现有 1 名 + 新增 2 名三国人物;同职业机制与基线数值一致,仅颜色/名字不同
HERO_CONFIG = [
    # ---- 前排:肉盾(melee) 3 名 ----
    {"name": "刘备", "x": 600, "y": 300, "hp": 600, "atk": 30, "on": True, "grade": "B", "owned": True,
     "range": 200, "interval": 1.2, "speed": 0, "color": (90, 140, 220), "heal": 0,
     "kind": "melee"},
    {"name": "关羽", "x": 600, "y": 360, "hp": 640, "atk": 32, "on": False, "grade": "A", "owned": False,
     "range": 200, "interval": 1.2, "speed": 0, "color": (70, 110, 200), "heal": 0,
     "kind": "melee"},
    {"name": "张飞", "x": 600, "y": 420, "hp": 680, "atk": 28, "on": False, "grade": "S", "owned": False,
     "range": 200, "interval": 1.3, "speed": 0, "color": (110, 160, 230), "heal": 0,
     "kind": "melee"},
    # ---- 前排:控制(control) 3 名 ----
    {"name": "刘禅", "x": 600, "y": 480, "hp": 220, "atk": round(22 * 0.70, 1), "on": True, "grade": "B", "owned": True,
     "range": 300, "interval": 1.4, "speed": 0, "color": (180, 120, 230), "heal": 0,
     "kind": "control", "debuff_radius": 60, "debuff_slow": 0.5,
     "debuff_atk": 0.7, "debuff_duration": 3.0},
    {"name": "司马懿", "x": 600, "y": 540, "hp": 210, "atk": round(22 * 0.70, 1), "on": False, "grade": "S", "owned": False,
     "range": 300, "interval": 1.4, "speed": 0, "color": (150, 90, 200), "heal": 0,
     "kind": "control", "debuff_radius": 60, "debuff_slow": 0.5,
     "debuff_atk": 0.7, "debuff_duration": 3.0},
    {"name": "郭嘉", "x": 600, "y": 600, "hp": 200, "atk": round(22 * 0.70, 1), "on": False, "grade": "A", "owned": False,
     "range": 300, "interval": 1.3, "speed": 0, "color": (200, 150, 240), "heal": 0,
     "kind": "control", "debuff_radius": 60, "debuff_slow": 0.5,
     "debuff_atk": 0.7, "debuff_duration": 3.0},
    # ---- 后排:射手(ranged) 3 名 ----
    {"name": "孙尚香", "x": 760, "y": 280, "hp": 200, "atk": 22, "on": False, "grade": "A", "owned": False,
     "range": 350, "interval": 0.35, "speed": 0, "color": (230, 180, 70), "heal": 0,
     "kind": "ranged", "ranged": True,
     "skill": "寒冰箭", "skill_interval": 20.0, "skill_ratio": 0.8, "skill_shots": 3},
    {"name": "黄忠", "x": 760, "y": 320, "hp": 190, "atk": 23, "on": False, "grade": "S", "owned": False,
     "range": 360, "interval": 0.38, "speed": 0, "color": (210, 160, 50), "heal": 0,
     "kind": "ranged", "ranged": True,
     "skill": "烈弓", "skill_interval": 20.0, "skill_ratio": 0.8, "skill_shots": 3},
    {"name": "夏侯渊", "x": 760, "y": 360, "hp": 190, "atk": 21, "on": True, "grade": "B", "owned": True,
     "range": 350, "interval": 0.33, "speed": 0, "color": (240, 200, 100), "heal": 0,
     "kind": "ranged", "ranged": True,
     "skill": "疾影箭", "skill_interval": 20.0, "skill_ratio": 0.8, "skill_shots": 3},
    # ---- 后排:辅助(support) 3 名 ----
    {"name": "虞姬", "x": 760, "y": 400, "hp": 180, "atk": 0, "on": False, "grade": "A", "owned": False,
     "range": 150, "interval": 1.0, "speed": 0, "color": (90, 210, 140), "heal": 22,
     "kind": "support"},
    {"name": "华佗", "x": 760, "y": 440, "hp": 170, "atk": 0, "on": False, "grade": "S", "owned": False,
     "range": 150, "interval": 0.9, "speed": 0, "color": (70, 190, 120), "heal": 26,
     "kind": "support"},
    {"name": "鲁肃", "x": 760, "y": 480, "hp": 190, "atk": 0, "on": True, "grade": "B", "owned": True,
     "range": 150, "interval": 1.1, "speed": 0, "color": (120, 220, 160), "heal": 20,
     "kind": "support"},
    # ---- 后排:法师(mage) 3 名 ----
    {"name": "诸葛亮", "x": 760, "y": 520, "hp": 180, "atk": round(22 * 1.30, 1), "on": False, "grade": "S", "owned": False,
     "range": 320, "interval": 1.6, "speed": 0, "color": (240, 110, 90), "heal": 0,
     "kind": "mage", "aoe_radius": 70, "aoe_ratio": 0.6},
    {"name": "周瑜", "x": 760, "y": 560, "hp": 170, "atk": round(22 * 1.30, 1), "on": False, "grade": "A", "owned": False,
     "range": 320, "interval": 1.5, "speed": 0, "color": (220, 80, 70), "heal": 0,
     "kind": "mage", "aoe_radius": 70, "aoe_ratio": 0.6},
    {"name": "陆逊", "x": 760, "y": 600, "hp": 175, "atk": round(22 * 1.30, 1), "on": True, "grade": "B", "owned": True,
     "range": 320, "interval": 1.7, "speed": 0, "color": (250, 140, 110), "heal": 0,
     "kind": "mage", "aoe_radius": 70, "aoe_ratio": 0.6},
]


# 中文字体候选:(常规体, 粗体),按顺序尝试,保证中文能正常显示(不出方框)
_CN_FONT_FILES = [
    (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc"),
    (r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simhei.ttf"),
    (r"C:\Windows\Fonts\simsun.ttc", r"C:\Windows\Fonts\simsun.ttc"),
]


def load_font(size, bold=False):
    """优先加载系统中文宋体/黑体字体文件;失败再退回系统字体名,最后用内置字体"""
    for regular, boldf in _CN_FONT_FILES:
        path = boldf if bold and os.path.exists(boldf) else regular
        if os.path.exists(path):
            try:
                return pygame.font.Font(path, size)
            except Exception:
                continue
    try:
        return pygame.font.SysFont("microsoftyahei", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size)


def dist(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5


def make_unit(name, x, y, hp, atk, rng, interval, speed, color,
              heal=0, radius=18, boss=False,
              skill=None, skill_interval=0.0, skill_ratio=1.0, skill_shots=1,
              kind="melee", aoe_radius=0, aoe_ratio=1.0,
              debuff_radius=0, debuff_slow=1.0, debuff_atk=1.0, debuff_duration=0.0):
    return {
        "name": name, "x": x, "y": y, "hp": hp, "max_hp": hp,
        "atk": atk, "range": rng, "interval": interval, "cooldown": 0.0,
        "speed": speed, "color": color, "heal": heal, "radius": radius,
        "boss": boss, "alive": True,
        "skill": skill, "skill_interval": skill_interval,
        "skill_ratio": skill_ratio, "skill_shots": skill_shots,
        "skill_cd": skill_interval,
        "kind": kind, "aoe_radius": aoe_radius, "aoe_ratio": aoe_ratio,
        "debuff_radius": debuff_radius, "debuff_slow": debuff_slow,
        "debuff_atk": debuff_atk, "debuff_duration": debuff_duration,
        # 敌人身上的减速/减攻状态(剩余时间与系数)
        "debuff_t": 0.0, "debuff_slow_mul": 1.0, "debuff_atk_mul": 1.0,
    }


def make_normal_enemy(wave):
    """普通小怪:血量/攻击随波次小幅成长"""
    hp = int(120 * (1 + 0.25 * (wave - 1)))
    atk = 14 + 3 * (wave - 1)
    y = random.randint(300, 600)
    return make_unit(
        f"怪{wave}", 40, y, hp, atk, rng=34, interval=1.0,
        speed=14, color=(210, 90, 90), radius=16,
    )


def make_boss():
    """第 5 波 Boss:高攻击、高血量、移速慢"""
    return make_unit(
        "魔王", 40, 450, hp=3000, atk=60, rng=40, interval=1.2,
        speed=5.3, color=(170, 60, 200), radius=30, boss=True,
    )


def reset_game(level_id=1):
    """初始化/重置指定关卡的整局状态"""
    level = next((lv for lv in LEVELS if lv["id"] == level_id), LEVELS[0])
    heroes = []
    for cfg in HERO_CONFIG:
        if not cfg.get("owned", False) or not cfg.get("on", True):
            continue
        h = make_unit(
            name=cfg["name"], x=cfg["x"], y=cfg["y"], hp=cfg["hp"],
            atk=cfg["atk"], rng=cfg["range"], interval=cfg["interval"],
            speed=cfg["speed"], color=cfg["color"], heal=cfg["heal"],
            skill=cfg.get("skill"), skill_interval=cfg.get("skill_interval", 0.0),
            skill_ratio=cfg.get("skill_ratio", 1.0), skill_shots=cfg.get("skill_shots", 1),
            kind=cfg.get("kind", "melee"),
            aoe_radius=cfg.get("aoe_radius", 0), aoe_ratio=cfg.get("aoe_ratio", 1.0),
            debuff_radius=cfg.get("debuff_radius", 0),
            debuff_slow=cfg.get("debuff_slow", 1.0),
            debuff_atk=cfg.get("debuff_atk", 1.0),
            debuff_duration=cfg.get("debuff_duration", 0.0))
        h["ranged"] = cfg.get("ranged", False)
        heroes.append(h)
    state = {
        "level_id": level["id"],
        "level_name": level["name"],
        "heroes": heroes,
        "enemies": [],          # 场上敌人
        "pending": [],          # 待出场敌人 (单位, 剩余延迟秒)
        "projectiles": [],      # 飞行弹道
        "floaters": [],         # 伤害/治疗飘字
        "wave": 0,              # 已出场波数
        "wave_timer": 0.0,      # 距下一波的计时
        "state": "running",     # running / victory / defeat
    }
    # 第一波直接出场;后续波次按 WAVE_INTERVAL 间隔刷新
    state["wave"] = 1
    spawn_wave(state)
    return state


def spawn_wave(state):
    """生成指定波次的敌人,加入待出场队列;
    普通怪在本波间隔内均匀随机时间出场,Y 坐标在怪物生成时随机"""
    wave = state["wave"]
    if wave == TOTAL_WAVES:
        state["pending"].append((make_boss(), 0.0))
        return
    for _ in range(ENEMIES_PER_WAVE):
        delay = random.uniform(0, WAVE_INTERVAL)
        state["pending"].append((make_normal_enemy(wave), delay))


def nearest_in_range(unit, targets, rng):
    """范围内最近的存活目标"""
    best, best_d = None, rng
    for t in targets:
        if not t["alive"]:
            continue
        d = dist(unit, t)
        if d <= rng and d < best_d:
            best, best_d = t, d
    return best


def nearest_in_range_list(unit, targets, rng, n):
    """范围内最近的最多 n 个存活目标,按距离从近到远排序"""
    in_range = [t for t in targets if t["alive"] and dist(unit, t) <= rng]
    in_range.sort(key=lambda t: dist(unit, t))
    return in_range[:n]


def fire_projectile(state, hero, target, damage, color, kind="single",
                    aoe_radius=0, aoe_ratio=1.0,
                    debuff_radius=0, debuff_slow=1.0, debuff_atk=1.0, debuff_duration=0.0):
    """从英雄位置向目标发射一支可见弹道
    kind: single 单体 / aoe 范围伤害 / control 命中后范围减速减攻"""
    state["projectiles"].append({
        "x": hero["x"], "y": hero["y"],
        "tx": target["x"], "ty": target["y"],
        "target": target, "speed": 420,
        "damage": damage, "color": color, "alive": True, "kind": kind,
        "aoe_radius": aoe_radius, "aoe_ratio": aoe_ratio,
        "debuff_radius": debuff_radius, "debuff_slow": debuff_slow,
        "debuff_atk": debuff_atk, "debuff_duration": debuff_duration,
    })


def apply_debuff(enemy, p):
    """给敌人挂上减速/减攻状态(刷新持续时间)"""
    enemy["debuff_t"] = p["debuff_duration"]
    enemy["debuff_slow_mul"] = p["debuff_slow"]
    enemy["debuff_atk_mul"] = p["debuff_atk"]


def deal_damage(state, target, damage, floater_color):
    """对目标造成伤害并弹出伤害数字"""
    target["hp"] -= damage
    add_floater(state, target["x"], target["y"],
                f"-{int(round(damage))}", floater_color)
    if target["hp"] <= 0:
        target["alive"] = False


def add_floater(state, x, y, text, color):
    """生成一条向上飘的伤害/治疗数字"""
    state["floaters"].append({
        "x": x, "y": y - 22, "text": text, "color": color,
        "life": 0.9, "max_life": 0.9,
    })


def update(state, dt):
    heroes, enemies = state["heroes"], state["enemies"]

    if state["state"] != "running":
        return

    # ---- 波次计时 ----
    state["wave_timer"] += dt
    if state["wave"] < TOTAL_WAVES and state["wave_timer"] >= WAVE_INTERVAL:
        state["wave"] += 1
        state["wave_timer"] = 0.0
        spawn_wave(state)

    # ---- 待出场敌人倒计时 ----
    still_pending = []
    for enemy, delay in state["pending"]:
        delay -= dt
        if delay <= 0:
            enemies.append(enemy)
        else:
            still_pending.append((enemy, delay))
    state["pending"] = still_pending

    # ---- 英雄行动 ----
    for hero in heroes:
        if not hero["alive"]:
            continue
        hero["cooldown"] -= dt
        hero["skill_cd"] -= dt

        if hero["heal"] > 0:  # 辅助:给范围内血量最低的队友回血
            allies = [h for h in heroes if h["alive"] and h["hp"] < h["max_hp"]]
            ally = min(allies, key=lambda h: h["hp"] / h["max_hp"], default=None)
            if ally and dist(hero, ally) <= hero["range"] and hero["cooldown"] <= 0:
                ally["hp"] = min(ally["max_hp"], ally["hp"] + hero["heal"])
                add_floater(state, ally["x"], ally["y"], f"+{hero['heal']}", (120, 255, 150))
                hero["cooldown"] = hero["interval"]
        elif hero["kind"] == "control":  # 控制:弹道命中后范围减速+减攻
            target = nearest_in_range(hero, enemies, hero["range"])
            if target and hero["cooldown"] <= 0:
                fire_projectile(
                    state, hero, target, hero["atk"], hero["color"],
                    kind="control", debuff_radius=hero["debuff_radius"],
                    debuff_slow=hero["debuff_slow"], debuff_atk=hero["debuff_atk"],
                    debuff_duration=hero["debuff_duration"])
                hero["cooldown"] = hero["interval"]
        elif hero["kind"] == "mage":  # 法师:弹道命中后范围伤害(自身攻击的 aoe_ratio)
            target = nearest_in_range(hero, enemies, hero["range"])
            if target and hero["cooldown"] <= 0:
                dmg = hero["atk"] * hero["aoe_ratio"]
                fire_projectile(
                    state, hero, target, dmg, hero["color"],
                    kind="aoe", aoe_radius=hero["aoe_radius"], aoe_ratio=hero["aoe_ratio"])
                hero["cooldown"] = hero["interval"]
        elif hero.get("ranged"):  # 射手:弹道攻击 + 寒冰箭技能
            # 技能:寒冰箭,每 skill_interval 秒射出 skill_shots 支,伤害为攻击力的 skill_ratio
            if hero["skill"] and hero["skill_cd"] <= 0:
                skill_targets = nearest_in_range_list(
                    hero, enemies, hero["range"], hero["skill_shots"])
                if skill_targets:
                    dmg = hero["atk"] * hero["skill_ratio"]
                    for t in skill_targets:
                        fire_projectile(state, hero, t, dmg, (120, 220, 255))
                    hero["skill_cd"] = hero["skill_interval"]
            # 普通攻击:发射一支颜色弹道
            target = nearest_in_range(hero, enemies, hero["range"])
            if target and hero["cooldown"] <= 0:
                fire_projectile(state, hero, target, hero["atk"], hero["color"])
                hero["cooldown"] = hero["interval"]
        else:  # 肉盾:近战即时伤害
            target = nearest_in_range(hero, enemies, hero["range"])
            if target and hero["cooldown"] <= 0:
                deal_damage(state, target, hero["atk"], (255, 230, 130))
                hero["cooldown"] = hero["interval"]

    # ---- 敌人行动 ----
    for enemy in enemies:
        if not enemy["alive"]:
            continue
        enemy["cooldown"] -= dt
        enemy["debuff_t"] -= dt
        slow_mul = enemy["debuff_slow_mul"] if enemy["debuff_t"] > 0 else 1.0
        atk_mul = enemy["debuff_atk_mul"] if enemy["debuff_t"] > 0 else 1.0
        eff_atk = enemy["atk"] * atk_mul
        hero = nearest_in_range(enemy, heroes, enemy["range"])
        if hero:  # 近身攻击英雄
            if enemy["cooldown"] <= 0:
                hero["hp"] -= eff_atk
                add_floater(state, hero["x"], hero["y"], f"-{int(round(eff_atk))}", (255, 110, 110))
                enemy["cooldown"] = enemy["interval"]
                if hero["hp"] <= 0:
                    hero["hp"] = 0
                    hero["alive"] = False
        else:  # 无近身目标则继续向右行进(受减速影响),走出屏幕后离场
            enemy["x"] += enemy["speed"] * slow_mul * dt

    # 清理阵亡或走出屏幕的敌人
    state["enemies"] = [e for e in enemies if e["alive"] and e["x"] <= WIDTH + 40]

    # ---- 弹道飞行:追踪目标,命中后结算伤害 ----
    for p in state["projectiles"]:
        if p["target"] and p["target"]["alive"]:
            p["tx"], p["ty"] = p["target"]["x"], p["target"]["y"]
        dx, dy = p["tx"] - p["x"], p["ty"] - p["y"]
        d = (dx * dx + dy * dy) ** 0.5
        if d <= 8:
            if p["kind"] == "aoe":  # 法师:范围伤害
                for e in enemies:
                    if e["alive"] and dist(e, p) <= p["aoe_radius"]:
                        deal_damage(state, e, p["damage"], p["color"])
            elif p["kind"] == "control":  # 控制:主目标受伤,范围内挂减速/减攻
                if p["target"] and p["target"]["alive"]:
                    deal_damage(state, p["target"], p["damage"], p["color"])
                for e in enemies:
                    if e["alive"] and dist(e, p) <= p["debuff_radius"]:
                        apply_debuff(e, p)
            else:  # 单体弹道
                if p["target"] and p["target"]["alive"]:
                    deal_damage(state, p["target"], p["damage"], p["color"])
            p["alive"] = False
        else:
            p["x"] += dx / d * p["speed"] * dt
            p["y"] += dy / d * p["speed"] * dt
    state["projectiles"] = [p for p in state["projectiles"] if p["alive"]]

    # ---- 飘字更新:上浮并淡出 ----
    for f in state["floaters"]:
        f["life"] -= dt
        f["y"] -= 26 * dt
    state["floaters"] = [f for f in state["floaters"] if f["life"] > 0]

    # ---- 胜负判定 ----
    if not any(h["alive"] for h in heroes):
        state["state"] = "defeat"
    elif state["wave"] == TOTAL_WAVES and not state["enemies"] and not state["pending"]:
        state["state"] = "victory"


def draw_button(screen, rect, text, font, text_color=WHITE,
                bg=(60, 64, 76), hover=False):
    """绘制一个按钮,返回其矩形区域"""
    bg = (82, 88, 104) if hover else bg
    pygame.draw.rect(screen, bg, rect, border_radius=10)
    surf = font.render(text, True, text_color)
    screen.blit(surf, surf.get_rect(center=rect.center))
    return rect


def draw_menu(screen, font, font_big, font_small, mouse):
    """主界面:开始挑战 / 关卡选择,返回按钮矩形"""
    screen.fill(BG)
    title = font_big.render("梦境护卫队", True, WHITE)
    sub = font.render("卡牌塔防原型 0.1", True, GRAY)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 240)))
    screen.blit(sub, sub.get_rect(center=(WIDTH // 2, 305)))

    start_rect = pygame.Rect(WIDTH // 2 - 150, 320, 300, 60)
    select_rect = pygame.Rect(WIDTH // 2 - 150, 400, 300, 60)
    heroes_rect = pygame.Rect(WIDTH // 2 - 150, 480, 300, 60)
    shop_rect = pygame.Rect(WIDTH // 2 - 150, 560, 300, 60)
    draw_button(screen, start_rect, "开始挑战", font, hover=start_rect.collidepoint(mouse))
    draw_button(screen, select_rect, "关卡选择", font, hover=select_rect.collidepoint(mouse))
    draw_button(screen, heroes_rect, "英雄图鉴", font, hover=heroes_rect.collidepoint(mouse))
    draw_button(screen, shop_rect, "商城抽卡", font, hover=shop_rect.collidepoint(mouse))

    tip = font_small.render("ESC 退出游戏", True, GRAY)
    screen.blit(tip, tip.get_rect(center=(WIDTH // 2, 650)))
    return {"start": start_rect, "select": select_rect, "heroes": heroes_rect, "shop": shop_rect}


def draw_select(screen, font, font_big, font_small, mouse):
    """关卡选择界面,返回(关卡, 矩形)列表与返回按钮"""
    screen.fill(BG)
    title = font_big.render("关卡选择", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 120)))

    level_rects = []
    y = 220
    for lv in LEVELS:
        rect = pygame.Rect(WIDTH // 2 - 200, y, 400, 72)
        text_color = WHITE if lv["unlocked"] else GRAY
        bg = (60, 64, 76) if lv["unlocked"] else (40, 42, 50)
        label = f"{lv['name']}    {lv['desc']}"
        draw_button(screen, rect, label, font, text_color=text_color, bg=bg,
                    hover=lv["unlocked"] and rect.collidepoint(mouse))
        level_rects.append((lv, rect))
        y += 96

    back_rect = pygame.Rect(40, 40, 130, 46)
    draw_button(screen, back_rect, "返回", font, hover=back_rect.collidepoint(mouse))
    return {"levels": level_rects, "back": back_rect}


def draw_shop(screen, font, font_big, font_small, mouse, gems, last_draws):
    """商城抽卡界面:钻石余额、单抽/十连按钮、抽取结果;返回按钮矩形"""
    screen.fill(BG)
    title = font_big.render("商城 · 抽卡", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 50)))

    back_rect = pygame.Rect(40, 26, 130, 46)
    draw_button(screen, back_rect, "返回", font, hover=back_rect.collidepoint(mouse))

    gems_text = font.render(f"钻石：{gems}", True, (240, 210, 90))
    screen.blit(gems_text, gems_text.get_rect(topright=(WIDTH - 40, 36)))

    # 抽卡按钮
    single_rect = pygame.Rect(WIDTH // 2 - 320, 130, 280, 84)
    ten_rect = pygame.Rect(WIDTH // 2 + 40, 130, 280, 84)
    single_ok = gems >= COST_SINGLE
    ten_ok = gems >= COST_TEN
    draw_button(screen, single_rect, f"单抽（{COST_SINGLE} 钻）", font,
                bg=(60, 64, 76) if single_ok else (40, 42, 50),
                hover=single_ok and single_rect.collidepoint(mouse))
    draw_button(screen, ten_rect, f"十连抽（{COST_TEN} 钻）", font,
                bg=(60, 64, 76) if ten_ok else (40, 42, 50),
                hover=ten_ok and ten_rect.collidepoint(mouse))

    rate_tip = font_small.render(
        f"概率：S 级 {int(RATE_S * 100)}%  /  A 级 {int(RATE_A * 100)}%  /  B 级 {int(RATE_B * 100)}%",
        True, GRAY)
    screen.blit(rate_tip, rate_tip.get_rect(center=(WIDTH // 2, 238)))

    # 结果面板
    panel = pygame.Rect(50, 270, 860, 580)
    pygame.draw.rect(screen, (34, 37, 45), panel, border_radius=12)
    screen.blit(font.render("本次抽取结果", True, WHITE), (panel.x + 24, panel.y + 16))

    if last_draws:
        # 两列排布,每列最多 5 条
        col_w = (panel.width - 48) // 2
        for i, (cfg, is_new) in enumerate(last_draws):
            col = i // 5
            row = i % 5
            rx = panel.x + 24 + col * (col_w + 0)
            ry = panel.y + 64 + row * 96
            card = pygame.Rect(rx, ry, col_w - 12, 84)
            grade = cfg.get("grade", "B")
            gc = GRADE_COLOR.get(grade, WHITE)
            pygame.draw.rect(screen, (50, 54, 64), card, border_radius=10)
            pygame.draw.circle(screen, gc, (card.x + 30, card.y + 42), 18)
            screen.blit(font.render(cfg["name"], True, WHITE), (card.x + 64, card.y + 16))
            screen.blit(font_small.render(GRADE_LABEL.get(grade, ""), True, gc),
                        (card.x + 64, card.y + 46))
            tag = "新获得" if is_new else "已拥有"
            tag_color = GREEN if is_new else GRAY
            screen.blit(font_small.render(tag, True, tag_color),
                        (card.x + col_w - 90, card.y + 30))
    else:
        empty = font_small.render("暂无抽取记录，点击上方按钮抽卡", True, GRAY)
        screen.blit(empty, empty.get_rect(center=panel.center))

    return {"single": single_rect, "ten": ten_rect, "back": back_rect}


# 英雄定位标签(图鉴展示用)
KIND_LABEL = {
    "melee": "前排 · 肉盾",
    "control": "前排 · 控制",
    "ranged": "后排 · 射手",
    "support": "后排 · 辅助",
    "mage": "后排 · 法师",
}


def party_count():
    """当前勾选上阵的英雄数量"""
    return sum(1 for c in HERO_CONFIG if c.get("on", True))


def roll_grade():
    """按概率随机一个品质:S 橙 / A 紫 / B 蓝"""
    r = random.random()
    if r < RATE_S:
        return "S"
    if r < RATE_S + RATE_A:
        return "A"
    return "B"


def draw_one():
    """单抽:先 roll 品质,再在该品质英雄中随机;返回(英雄配置, 是否新获得)"""
    grade = roll_grade()
    pool = [c for c in HERO_CONFIG if c.get("grade") == grade]
    cfg = random.choice(pool)
    is_new = not cfg.get("owned", False)
    if is_new:
        cfg["owned"] = True
    return cfg, is_new


def draw_gacha(times):
    """连续抽 times 次,返回 [(英雄配置, 是否新获得), ...]"""
    return [draw_one() for _ in range(times)]


def hero_detail_rows(cfg):
    """返回图鉴中该英雄的(标签, 数值)明细行:基础数值 + 职业特性"""
    rows = [
        ("品质", GRADE_LABEL.get(cfg.get("grade"), "")),
        ("生命", str(cfg["hp"])),
        ("攻击", str(cfg["atk"]) if cfg["atk"] > 0 else "—（不攻击）"),
        ("射程", str(cfg["range"])),
        ("攻击间隔", f"{cfg['interval']} 秒"),
    ]
    kind = cfg.get("kind")
    if cfg.get("heal", 0) > 0:
        rows.append(("治疗量", f"{cfg['heal']} / 次"))
        rows.append(("治疗目标", "范围内血量最低的队友"))
    if kind == "control":
        rows.append(("命中范围", str(cfg["debuff_radius"])))
        rows.append(("减速", f"{int((1 - cfg['debuff_slow']) * 100)}%"))
        rows.append(("减攻", f"{int((1 - cfg['debuff_atk']) * 100)}%"))
        rows.append(("持续时间", f"{cfg['debuff_duration']} 秒"))
    elif kind == "ranged":
        if cfg.get("skill"):
            rows.append(("技能", cfg["skill"]))
            rows.append(("技能间隔", f"{cfg['skill_interval']} 秒"))
            rows.append(("技能伤害", f"自身攻击 {int(cfg['skill_ratio'] * 100)}%"))
            rows.append(("技能发射", f"{cfg['skill_shots']} 支弹道"))
    elif kind == "mage":
        rows.append(("范围半径", str(cfg["aoe_radius"])))
        rows.append(("范围伤害", f"自身攻击 {int(cfg['aoe_ratio'] * 100)}%"))
    elif kind == "melee":
        rows.append(("攻击方式", "近战单体"))
    return rows


def draw_heroes(screen, font, font_big, font_small, mouse, selected):
    """英雄图鉴界面:上方上阵阵容(固定 5 槽),下方英雄列表 + 右侧详情;返回卡片与返回按钮"""
    screen.fill(BG)
    title = font_big.render("英雄图鉴", True, WHITE)
    screen.blit(title, title.get_rect(center=(WIDTH // 2, 44)))

    back_rect = pygame.Rect(40, 26, 130, 46)
    draw_button(screen, back_rect, "返回", font, hover=back_rect.collidepoint(mouse))

    party = [cfg for cfg in HERO_CONFIG if cfg.get("on", True)]

    # 上方:上阵阵容(固定 MAX_PARTY 个槽位)
    party_panel = pygame.Rect(50, 84, 860, 110)
    pygame.draw.rect(screen, (34, 37, 45), party_panel, border_radius=12)
    screen.blit(font.render(f"上阵阵容（{len(party)}/{MAX_PARTY}）", True, WHITE),
                (party_panel.x + 24, party_panel.y + 12))

    slot_w, slot_gap = 150, 15
    slot_x0 = party_panel.x + 24
    slot_y = party_panel.y + 48
    for i in range(MAX_PARTY):
        sx = slot_x0 + i * (slot_w + slot_gap)
        slot = pygame.Rect(sx, slot_y, slot_w, 48)
        if i < len(party):
            cfg = party[i]
            gc = GRADE_COLOR.get(cfg.get("grade"), WHITE)
            pygame.draw.rect(screen, (50, 54, 64), slot, border_radius=8)
            pygame.draw.circle(screen, gc, (slot.x + 26, slot.y + 24), 14)
            screen.blit(font_small.render(cfg["name"], True, WHITE),
                        (slot.x + 50, slot.y + 6))
            screen.blit(font_small.render(GRADE_LABEL.get(cfg.get("grade"), ""), True, gc),
                        (slot.x + 50, slot.y + 26))
        else:
            pygame.draw.rect(screen, (40, 42, 50), slot, border_radius=8)
            empty = font_small.render("空", True, GRAY)
            screen.blit(empty, empty.get_rect(center=slot.center))

    # 下方:左侧紧凑英雄列表
    cards = []
    y = 214
    card_h, card_step = 36, 42
    for idx, cfg in enumerate(HERO_CONFIG):
        rect = pygame.Rect(50, y, 290, card_h)
        is_sel = idx == selected
        owned = cfg.get("owned", False)
        is_on = cfg.get("on", True)
        grade = cfg.get("grade", "B")
        gc = GRADE_COLOR.get(grade, WHITE)
        if not owned:
            bg = (38, 40, 48)
        elif is_sel:
            bg = (70, 76, 92)
        else:
            bg = (50, 54, 64)
        if owned and rect.collidepoint(mouse) and not is_sel:
            bg = (62, 67, 80)
        pygame.draw.rect(screen, bg, rect, border_radius=8)
        dot_color = gc if owned else (70, 72, 80)
        pygame.draw.circle(screen, dot_color, (rect.x + 22, rect.y + 18), 12)
        name_color = WHITE if owned else GRAY
        screen.blit(font_small.render(cfg["name"], True, name_color), (rect.x + 42, rect.y + 3))
        screen.blit(font_small.render(KIND_LABEL.get(cfg["kind"], ""), True, GRAY),
                    (rect.x + 42, rect.y + 20))
        # 品质徽章
        screen.blit(font_small.render(GRADE_LABEL.get(grade, ""), True, gc if owned else GRAY),
                    (rect.x + 150, rect.y + 10))
        # 状态标签
        if not owned:
            tag, tag_color = "未拥有", GRAY
        elif is_on:
            tag, tag_color = "上阵中", GREEN
        else:
            tag, tag_color = "未上阵", GRAY
        screen.blit(font_small.render(tag, True, tag_color), (rect.x + 205, rect.y + 10))
        cards.append((idx, rect))
        y += card_step

    # 右侧详情面板
    cfg = HERO_CONFIG[selected]
    panel = pygame.Rect(380, 214, 530, 636)
    pygame.draw.rect(screen, (34, 37, 45), panel, border_radius=12)

    gc = GRADE_COLOR.get(cfg.get("grade"), WHITE)
    pygame.draw.circle(screen, gc, (panel.x + 62, panel.y + 62), 32)

    screen.blit(font_big.render(cfg["name"], True, WHITE), (panel.x + 120, panel.y + 34))
    screen.blit(font.render(KIND_LABEL.get(cfg["kind"], ""), True, cfg["color"]),
                (panel.x + 120, panel.y + 86))
    if not cfg.get("owned", False):
        lock = font_small.render("未拥有 · 可在商城抽取", True, GRAY)
        screen.blit(lock, (panel.x + 120, panel.y + 116))

    ry = panel.y + 150
    for lab, val in hero_detail_rows(cfg):
        screen.blit(font.render(lab, True, GRAY), (panel.x + 34, ry))
        screen.blit(font.render(str(val), True, WHITE), (panel.x + 260, ry))
        ry += 44

    return {"cards": cards, "back": back_rect}


def draw_unit(screen, unit, font_small):
    x, y, r = int(unit["x"]), int(unit["y"]), unit["radius"]
    color = unit["color"] if unit["alive"] else GRAY
    pygame.draw.circle(screen, color, (x, y), r)
    # 血条
    w = r * 2
    ratio = max(0, unit["hp"] / unit["max_hp"])
    pygame.draw.rect(screen, (60, 60, 60), (x - r, y - r - 12, w, 6))
    pygame.draw.rect(screen, GREEN if ratio > 0.4 else RED,
                     (x - r, y - r - 12, w * ratio, 6))
    label = f"{unit['name']} {int(unit['hp'])}/{unit['max_hp']}"
    screen.blit(font_small.render(label, True, WHITE), (x - r, y + r + 4))


def draw(screen, state, font, font_small):
    screen.fill(BG)
    # 行进路线
    pygame.draw.rect(screen, PATH, (0, 250, WIDTH, 400))

    for hero in state["heroes"]:
        draw_unit(screen, hero, font_small)
    for enemy in state["enemies"]:
        draw_unit(screen, enemy, font_small)

    # 弹道颜色标记(普通攻击/技能/范围/控制)
    for p in state["projectiles"]:
        pygame.draw.circle(screen, p["color"], (int(p["x"]), int(p["y"])), 5)
        dx, dy = p["tx"] - p["x"], p["ty"] - p["y"]
        d = (dx * dx + dy * dy) ** 0.5
        if d > 0:
            tail = (p["x"] - dx / d * 12, p["y"] - dy / d * 12)
            pygame.draw.line(screen, p["color"], (p["x"], p["y"]), tail, 2)
        # 范围/控制弹道:在目标点画出影响范围圈
        if p["kind"] == "aoe":
            pygame.draw.circle(screen, p["color"], (int(p["tx"]), int(p["ty"])),
                               p["aoe_radius"], 1)
        elif p["kind"] == "control":
            pygame.draw.circle(screen, p["color"], (int(p["tx"]), int(p["ty"])),
                               p["debuff_radius"], 1)

    # 被减速/减攻的敌人画一圈紫色标记
    for e in state["enemies"]:
        if e["alive"] and e["debuff_t"] > 0:
            pygame.draw.circle(screen, (180, 120, 230),
                               (int(e["x"]), int(e["y"])), e["radius"] + 4, 1)

    # 伤害/治疗飘字
    for f in state["floaters"]:
        surf = font_small.render(f["text"], True, f["color"])
        surf.set_alpha(int(255 * f["life"] / f["max_life"]))
        screen.blit(surf, (f["x"] - 12, f["y"]))

    # HUD
    mins, secs = divmod(max(0, WAVE_INTERVAL - state["wave_timer"]), 60)
    if state["wave"] < TOTAL_WAVES:
        hud = f"{state['level_name']}   波次 {state['wave']}/{TOTAL_WAVES}   下一波 {int(mins):02d}:{int(secs):02d}"
    else:
        hud = f"{state['level_name']}   波次 {state['wave']}/{TOTAL_WAVES}   最终波"
    screen.blit(font.render(hud, True, WHITE), (16, 16))

    end_buttons = {}
    if state["state"] != "running":
        big = load_font(44, bold=True)
        if state["state"] == "victory":
            title, color = "胜利！通关！", GREEN
        else:
            title, color = "失败！队伍全灭", RED
        t = big.render(title, True, color)
        screen.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40)))

        retry_rect = pygame.Rect(WIDTH // 2 - 170, HEIGHT // 2 + 30, 150, 48)
        menu_rect = pygame.Rect(WIDTH // 2 + 20, HEIGHT // 2 + 30, 150, 48)
        draw_button(screen, retry_rect, "再来一次", font_small)
        draw_button(screen, menu_rect, "主菜单", font_small)
        end_buttons = {"retry": retry_rect, "menu": menu_rect}
    return end_buttons


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("梦境护卫队")
    clock = pygame.time.Clock()
    font = load_font(24)
    font_small = load_font(16)
    font_big = load_font(44, bold=True)

    mode = "menu"           # menu / select / heroes / shop / battle
    current_level = 1
    selected_hero = 0       # 图鉴当前选中的英雄下标
    gems = START_GEMS       # 抽卡钻石
    last_draws = []         # 最近一次抽卡结果 [(英雄配置, 是否新获得), ...]
    state = reset_game(current_level)
    ui = {}                 # 当前界面的按钮矩形(供点击判定)

    while True:
        dt = clock.tick(FPS) / 1000.0
        mouse = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if mode in ("select", "heroes", "shop"):
                        mode = "menu"
                    else:
                        pygame.quit()
                        sys.exit()
                # 战斗结束后按 R 重开当前关卡
                if mode == "battle" and state["state"] != "running" and event.key == pygame.K_r:
                    state = reset_game(current_level)

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                pos = event.pos
                if mode == "menu":
                    if ui.get("start") and ui["start"].collidepoint(pos):
                        if party_count() > 0:
                            current_level = 1
                            state = reset_game(1)
                            mode = "battle"
                    elif ui.get("select") and ui["select"].collidepoint(pos):
                        mode = "select"
                    elif ui.get("heroes") and ui["heroes"].collidepoint(pos):
                        mode = "heroes"
                    elif ui.get("shop") and ui["shop"].collidepoint(pos):
                        mode = "shop"
                elif mode == "select":
                    picked = False
                    for lv, rect in ui.get("levels", []):
                        if lv["unlocked"] and rect.collidepoint(pos):
                            if party_count() > 0:
                                current_level = lv["id"]
                                state = reset_game(lv["id"])
                                mode = "battle"
                            picked = True
                            break
                    if not picked and ui.get("back") and ui["back"].collidepoint(pos):
                        mode = "menu"
                elif mode == "shop":
                    if ui.get("single") and ui["single"].collidepoint(pos):
                        if gems >= COST_SINGLE:
                            gems -= COST_SINGLE
                            last_draws = draw_gacha(1)
                    elif ui.get("ten") and ui["ten"].collidepoint(pos):
                        if gems >= COST_TEN:
                            gems -= COST_TEN
                            last_draws = draw_gacha(10)
                    elif ui.get("back") and ui["back"].collidepoint(pos):
                        mode = "menu"
                elif mode == "heroes":
                    picked = False
                    for idx, rect in ui.get("cards", []):
                        if rect.collidepoint(pos):
                            selected_hero = idx
                            cfg = HERO_CONFIG[idx]
                            if cfg.get("owned", False):
                                if cfg.get("on", True):
                                    cfg["on"] = False
                                elif party_count() < MAX_PARTY:
                                    cfg["on"] = True
                            picked = True
                            break
                    if not picked and ui.get("back") and ui["back"].collidepoint(pos):
                        mode = "menu"
                elif mode == "battle" and state["state"] != "running":
                    if ui.get("retry") and ui["retry"].collidepoint(pos):
                        state = reset_game(current_level)
                    elif ui.get("menu") and ui["menu"].collidepoint(pos):
                        mode = "menu"

        if mode == "menu":
            ui = draw_menu(screen, font, font_big, font_small, mouse)
        elif mode == "select":
            ui = draw_select(screen, font, font_big, font_small, mouse)
        elif mode == "heroes":
            ui = draw_heroes(screen, font, font_big, font_small, mouse, selected_hero)
        elif mode == "shop":
            ui = draw_shop(screen, font, font_big, font_small, mouse, gems, last_draws)
        else:
            update(state, dt)
            ui = draw(screen, state, font, font_small)

        pygame.display.flip()


if __name__ == "__main__":
    main()
