"""MJHWD 0.1 — 梦境护卫队风格卡牌塔防原型(pygame)

原型阶段:画面全部用色块,先跑通战斗逻辑,后期再换美术和特效。

已实现:
- 后排基地塔:1000 血,暂时不攻击;被敌人打到血量归零则失败。
- 3 名英雄(固定站位):
  - 肉盾(前排):高血量,站在最前面承伤;
  - 射手:攻速高,自动攻击范围内最近的敌人;
  - 辅助:不攻击,持续给血量最低的队友回血。
- 第一波开局直接出场;之后每 180 秒(3 分钟)出一波,共 5 波;第 5 波为 Boss:高攻击、高血量、移速慢。

操作:ESC 退出;失败/胜利后按 R 重开。
调难度:直接改下方常量(血量、攻击、攻速、移速、波次间隔等)。
"""

import random
import sys

import pygame

# ---------- 基础参数 ----------
WIDTH, HEIGHT = 960, 600
FPS = 60

WAVE_INTERVAL = 180.0   # 每波间隔(秒),180 = 3 分钟;测试时可改成 20 左右
TOTAL_WAVES = 5

# 颜色
BG = (24, 26, 32)
PATH = (40, 44, 54)
WHITE = (235, 235, 235)
GRAY = (120, 120, 120)
GREEN = (80, 220, 120)
RED = (230, 70, 70)
TOWER_COLOR = (150, 110, 220)

# 基地塔位置与血量(暂不攻击)
TOWER_X, TOWER_Y = 860, 300
TOWER_HP = 1000

# 英雄初始配置:heal 为每次治疗量;atk=0 表示不攻击
HERO_CONFIG = [
    {"name": "肉盾", "x": 320, "y": 300, "hp": 600, "atk": 30,
     "range": 100, "interval": 1.2, "speed": 0, "color": (90, 140, 220), "heal": 0},
    {"name": "射手", "x": 470, "y": 230, "hp": 200, "atk": 22,
     "range": 170, "interval": 0.35, "speed": 0, "color": (230, 180, 70), "heal": 0},
    {"name": "辅助", "x": 470, "y": 370, "hp": 180, "atk": 0,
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
              heal=0, radius=18, boss=False):
    return {
        "name": name, "x": x, "y": y, "hp": hp, "max_hp": hp,
        "atk": atk, "range": rng, "interval": interval, "cooldown": 0.0,
        "speed": speed, "color": color, "heal": heal, "radius": radius,
        "boss": boss, "alive": True,
    }


def make_normal_enemy(wave):
    """普通小怪:血量/攻击随波次小幅成长"""
    hp = int(60 * (1 + 0.25 * (wave - 1)))
    atk = 14 + 3 * (wave - 1)
    y = random.randint(220, 380)
    return make_unit(
        f"怪{wave}", 40, y, hp, atk, rng=34, interval=1.0,
        speed=42, color=(210, 90, 90), radius=16,
    )


def make_boss():
    """第 5 波 Boss:高攻击、高血量、移速慢"""
    return make_unit(
        "BOSS", 40, 300, hp=1500, atk=60, rng=40, interval=1.2,
        speed=16, color=(170, 60, 200), radius=30, boss=True,
    )


def reset_game():
    """初始化/重置整局状态"""
    heroes = []
    for cfg in HERO_CONFIG:
        heroes.append(make_unit(
            name=cfg["name"], x=cfg["x"], y=cfg["y"], hp=cfg["hp"],
            atk=cfg["atk"], rng=cfg["range"], interval=cfg["interval"],
            speed=cfg["speed"], color=cfg["color"], heal=cfg["heal"]))
    tower = make_unit("基地塔", TOWER_X, TOWER_Y, TOWER_HP, atk=0,
                      rng=0, interval=999, speed=0, color=TOWER_COLOR, radius=30)
    state = {
        "heroes": heroes,
        "tower": tower,
        "enemies": [],          # 场上敌人
        "pending": [],          # 待出场敌人 (单位, 剩余延迟秒)
        "wave": 0,              # 已出场波数
        "wave_timer": 0.0,      # 距下一波的计时
        "state": "running",     # running / victory / defeat
    }
    # 第一波直接出场,不等待 3 分钟;后续波次仍按 WAVE_INTERVAL 间隔刷新
    state["wave"] = 1
    spawn_wave(state)
    return state


def spawn_wave(state):
    """生成指定波次的敌人,加入待出场队列(错峰出场)"""
    wave = state["wave"]
    if wave == TOTAL_WAVES:
        state["pending"].append((make_boss(), 0.0))
        return
    count = 2 + wave
    for i in range(count):
        state["pending"].append((make_normal_enemy(wave), i * 1.5))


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


def update(state, dt):
    heroes, tower, enemies = state["heroes"], state["tower"], state["enemies"]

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

        if hero["heal"] > 0:  # 辅助:给范围内血量最低的队友回血
            allies = [h for h in heroes if h["alive"] and h["hp"] < h["max_hp"]]
            ally = min(allies, key=lambda h: h["hp"] / h["max_hp"], default=None)
            if ally and dist(hero, ally) <= hero["range"] and hero["cooldown"] <= 0:
                ally["hp"] = min(ally["max_hp"], ally["hp"] + hero["heal"])
                hero["cooldown"] = hero["interval"]
        else:  # 肉盾/射手:攻击范围内最近敌人
            target = nearest_in_range(hero, enemies, hero["range"])
            if target and hero["cooldown"] <= 0:
                target["hp"] -= hero["atk"]
                hero["cooldown"] = hero["interval"]
                if target["hp"] <= 0:
                    target["alive"] = False

    # ---- 敌人行动 ----
    for enemy in enemies:
        if not enemy["alive"]:
            continue
        enemy["cooldown"] -= dt
        hero = nearest_in_range(enemy, heroes, enemy["range"])
        if hero:  # 近身攻击英雄
            if enemy["cooldown"] <= 0:
                hero["hp"] -= enemy["atk"]
                enemy["cooldown"] = enemy["interval"]
                if hero["hp"] <= 0:
                    hero["hp"] = 0
                    hero["alive"] = False
        elif enemy["x"] >= TOWER_X - 50:  # 走到塔前,攻击基地塔
            if enemy["cooldown"] <= 0:
                tower["hp"] -= enemy["atk"]
                enemy["cooldown"] = enemy["interval"]
                if tower["hp"] <= 0:
                    tower["hp"] = 0
                    state["state"] = "defeat"
        else:  # 向基地塔移动
            enemy["x"] += enemy["speed"] * dt

    # 清理阵亡敌人
    state["enemies"] = [e for e in enemies if e["alive"]]

    # ---- 胜负判定 ----
    if tower["hp"] <= 0:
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

    tower = state["tower"]
    # 基地塔(方块)
    pygame.draw.rect(screen, tower["color"],
                     (TOWER_X - 30, TOWER_Y - 40, 60, 80), border_radius=6)
    ratio = tower["hp"] / tower["max_hp"]
    pygame.draw.rect(screen, (60, 60, 60), (TOWER_X - 30, TOWER_Y - 56, 60, 8))
    pygame.draw.rect(screen, GREEN if ratio > 0.4 else RED,
                     (TOWER_X - 30, TOWER_Y - 56, 60 * ratio, 8))
    screen.blit(font_small.render(f"基地 {int(tower['hp'])}/{tower['max_hp']}",
                                  True, WHITE), (TOWER_X - 40, TOWER_Y + 48))

    for hero in state["heroes"]:
        draw_unit(screen, hero, font_small)
    for enemy in state["enemies"]:
        draw_unit(screen, enemy, font_small)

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
            title, tip = "DEFEAT 基地被摧毁", "Press R to restart, ESC to quit"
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
