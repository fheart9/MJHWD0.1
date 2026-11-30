"""MJHWD 0.1 — 梦境护卫队风格卡牌塔防原型(pygame)

原型阶段:画面全部用色块,先跑通战斗逻辑,后期再换美术和特效。

已实现:
- 3 名英雄(固定站位):
  - 肉盾(前排):高血量,站在最前面承伤;
  - 射手:攻速高,自动攻击范围内最近的敌人;
  - 辅助:不攻击,持续给血量最低的队友回血。
- 失败条件:三名英雄全部阵亡;没有基地塔。
- 第一波开局直接出场;之后每 60 秒(1 分钟)出一波,共 5 波;每波 60 只怪,出场时间在这 1 分钟内均匀随机分布,Y 坐标随机;第 5 波为 Boss:高攻击、高血量、移速慢。

操作:ESC 退出;失败/胜利后按 R 重开。
调难度:直接改下方常量(血量、攻击、攻速、移速、波次间隔等)。
"""

import random
import sys

import pygame

# ---------- 基础参数 ----------
WIDTH, HEIGHT = 960, 600
FPS = 60

WAVE_INTERVAL = 60.0    # 每波间隔(秒);测试时可再调小
ENEMIES_PER_WAVE = 60   # 每波普通怪数量
TOTAL_WAVES = 5

# 颜色
BG = (24, 26, 32)
PATH = (40, 44, 54)
WHITE = (235, 235, 235)
GRAY = (120, 120, 120)
GREEN = (80, 220, 120)
RED = (230, 70, 70)

# 英雄初始配置:heal 为每次治疗量;atk=0 表示不攻击
# 站位在屏幕最右端(怪物从左端刷新),肉盾靠前(靠左)承伤
HERO_CONFIG = [
    {"name": "肉盾", "x": 600, "y": 300, "hp": 600, "atk": 30,
     "range": 200, "interval": 1.2, "speed": 0, "color": (90, 140, 220), "heal": 0},
    {"name": "射手", "x": 720, "y": 230, "hp": 200, "atk": 22,
     "range": 350, "interval": 0.35, "speed": 0, "color": (230, 180, 70), "heal": 0,
     "ranged": True,
     "skill": "寒冰箭", "skill_interval": 20.0, "skill_ratio": 0.8, "skill_shots": 3},
    {"name": "辅助", "x": 720, "y": 370, "hp": 180, "atk": 0,
     "range": 150, "interval": 1.0, "speed": 0, "color": (90, 210, 140), "heal": 22},
]


def load_font(size, bold=False):
    """优先用系统字体;枚举系统字体失败时退回 pygame 内置字体"""
    try:
        return pygame.font.SysFont("consolas", size, bold=bold)
    except Exception:
        return pygame.font.Font(None, size)


def dist(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2) ** 0.5


def make_unit(name, x, y, hp, atk, rng, interval, speed, color,
              heal=0, radius=18, boss=False,
              skill=None, skill_interval=0.0, skill_ratio=1.0, skill_shots=1):
    return {
        "name": name, "x": x, "y": y, "hp": hp, "max_hp": hp,
        "atk": atk, "range": rng, "interval": interval, "cooldown": 0.0,
        "speed": speed, "color": color, "heal": heal, "radius": radius,
        "boss": boss, "alive": True,
        "skill": skill, "skill_interval": skill_interval,
        "skill_ratio": skill_ratio, "skill_shots": skill_shots,
        "skill_cd": skill_interval,
    }


def make_normal_enemy(wave):
    """普通小怪:血量/攻击随波次小幅成长"""
    hp = int(60 * (1 + 0.25 * (wave - 1)))
    atk = 14 + 3 * (wave - 1)
    y = random.randint(220, 380)
    return make_unit(
        f"怪{wave}", 40, y, hp, atk, rng=34, interval=1.0,
        speed=14, color=(210, 90, 90), radius=16,
    )


def make_boss():
    """第 5 波 Boss:高攻击、高血量、移速慢"""
    return make_unit(
        "BOSS", 40, 300, hp=1500, atk=60, rng=40, interval=1.2,
        speed=5.3, color=(170, 60, 200), radius=30, boss=True,
    )


def reset_game():
    """初始化/重置整局状态"""
    heroes = []
    for cfg in HERO_CONFIG:
        h = make_unit(
            name=cfg["name"], x=cfg["x"], y=cfg["y"], hp=cfg["hp"],
            atk=cfg["atk"], rng=cfg["range"], interval=cfg["interval"],
            speed=cfg["speed"], color=cfg["color"], heal=cfg["heal"],
            skill=cfg.get("skill"), skill_interval=cfg.get("skill_interval", 0.0),
            skill_ratio=cfg.get("skill_ratio", 1.0), skill_shots=cfg.get("skill_shots", 1))
        h["ranged"] = cfg.get("ranged", False)
        heroes.append(h)
    state = {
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


def fire_projectile(state, hero, target, damage, color):
    """从英雄位置向目标发射一支可见弹道"""
    state["projectiles"].append({
        "x": hero["x"], "y": hero["y"],
        "tx": target["x"], "ty": target["y"],
        "target": target, "speed": 420,
        "damage": damage, "color": color, "alive": True,
    })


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
        hero = nearest_in_range(enemy, heroes, enemy["range"])
        if hero:  # 近身攻击英雄
            if enemy["cooldown"] <= 0:
                hero["hp"] -= enemy["atk"]
                add_floater(state, hero["x"], hero["y"], f"-{enemy['atk']}", (255, 110, 110))
                enemy["cooldown"] = enemy["interval"]
                if hero["hp"] <= 0:
                    hero["hp"] = 0
                    hero["alive"] = False
        else:  # 无近身目标则继续向右行进,走出屏幕后离场
            enemy["x"] += enemy["speed"] * dt

    # 清理阵亡或走出屏幕的敌人
    state["enemies"] = [e for e in enemies if e["alive"] and e["x"] <= WIDTH + 40]

    # ---- 弹道飞行:追踪目标,命中后结算伤害 ----
    for p in state["projectiles"]:
        if p["target"] and p["target"]["alive"]:
            p["tx"], p["ty"] = p["target"]["x"], p["target"]["y"]
        dx, dy = p["tx"] - p["x"], p["ty"] - p["y"]
        d = (dx * dx + dy * dy) ** 0.5
        if d <= 8:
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
    pygame.draw.rect(screen, PATH, (0, 180, WIDTH, 240))

    for hero in state["heroes"]:
        draw_unit(screen, hero, font_small)
    for enemy in state["enemies"]:
        draw_unit(screen, enemy, font_small)

    # 弹道颜色标记(普通攻击/技能)
    for p in state["projectiles"]:
        pygame.draw.circle(screen, p["color"], (int(p["x"]), int(p["y"])), 5)
        dx, dy = p["tx"] - p["x"], p["ty"] - p["y"]
        d = (dx * dx + dy * dy) ** 0.5
        if d > 0:
            tail = (p["x"] - dx / d * 12, p["y"] - dy / d * 12)
            pygame.draw.line(screen, p["color"], (p["x"], p["y"]), tail, 2)

    # 伤害/治疗飘字
    for f in state["floaters"]:
        surf = font_small.render(f["text"], True, f["color"])
        surf.set_alpha(int(255 * f["life"] / f["max_life"]))
        screen.blit(surf, (f["x"] - 12, f["y"]))

    # HUD
    mins, secs = divmod(max(0, WAVE_INTERVAL - state["wave_timer"]), 60)
    if state["wave"] < TOTAL_WAVES:
        hud = f"波次 {state['wave']}/{TOTAL_WAVES}   下一波 {int(mins):02d}:{int(secs):02d}"
    else:
        hud = f"波次 {state['wave']}/{TOTAL_WAVES}   最终波"
    screen.blit(font.render(hud, True, WHITE), (16, 16))

    if state["state"] != "running":
        big = load_font(44, bold=True)
        small = load_font(20)
        if state["state"] == "victory":
            title, tip = "VICTORY 通关!", "Press R to restart, ESC to quit"
        else:
            title, tip = "DEFEAT 队伍全灭", "Press R to restart, ESC to quit"
        t = big.render(title, True, GREEN if state["state"] == "victory" else RED)
        s = small.render(tip, True, GRAY)
        screen.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        screen.blit(s, s.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("MJHWD 0.1")
    clock = pygame.time.Clock()
    font = load_font(24)
    font_small = load_font(16)

    state = reset_game()

    while True:
        dt = clock.tick(FPS) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if state["state"] != "running" and event.key == pygame.K_r:
                    state = reset_game()

        update(state, dt)
        draw(screen, state, font, font_small)
        pygame.display.flip()


if __name__ == "__main__":
    main()
