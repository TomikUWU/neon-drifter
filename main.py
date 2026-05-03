import json
import math
import os
import random
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

import pygame

try:
    import numpy as np
except ImportError:
    np = None

from generate_sprites import ensure_assets


def app_dir():
    # Code location (or executable location in frozen builds).
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def user_data_dir():
    # Installed app must write to a user-writable location.
    if getattr(sys, "frozen", False):
        local_appdata = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
        return os.path.join(local_appdata, "NeonDrifter")
    return app_dir()


def runtime_path(*parts):
    return os.path.join(user_data_dir(), *parts)

WIDTH, HEIGHT = 1280, 720
FPS = 60
TITLE = "Neon Drifter"
APP_VERSION = "1.0.0"
SAVE_FILE = runtime_path("save_data.json")
UPDATE_MANIFEST_URL = "https://raw.githubusercontent.com/TomikUWU/neon-drifter/main/update_manifest.json"

CYAN = (72, 248, 255)
MAGENTA = (255, 62, 182)
YELLOW = (255, 205, 120)
WHITE = (235, 240, 255)
RED = (255, 88, 110)
GRID_COLOR = (40, 26, 66)

PLAYER_BASE_SPEED = 360
ENEMY_BASE_SPEED = 130
BULLET_SPEED = 880

WEAPONS = {
    "blaster": {"cooldown": 0.13, "pellets": 1, "spread": 0.0, "damage_mult": 1.0, "speed_mult": 1.0},
    "spread": {"cooldown": 0.21, "pellets": 5, "spread": 0.28, "damage_mult": 0.75, "speed_mult": 0.95},
    "rail": {"cooldown": 0.53, "pellets": 1, "spread": 0.0, "damage_mult": 4.5, "speed_mult": 1.35},
}


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_version(version_str):
    values = []
    for piece in str(version_str).split("."):
        try:
            values.append(int(piece))
        except ValueError:
            values.append(0)
    while len(values) < 3:
        values.append(0)
    return tuple(values[:3])


def show_update_message(text, title=TITLE):
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        pass


def check_and_apply_update():
    if not getattr(sys, "frozen", False):
        return False
    if "example.com/neondrifter" in UPDATE_MANIFEST_URL:
        return False

    try:
        with urllib.request.urlopen(UPDATE_MANIFEST_URL, timeout=4) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False

    latest_version = str(payload.get("version", "")).strip()
    installer_url = str(payload.get("installer_url", "")).strip()
    if not latest_version or not installer_url:
        return False
    if parse_version(latest_version) <= parse_version(APP_VERSION):
        return False

    installer_path = os.path.join(tempfile.gettempdir(), "NeonDrifterSetup.exe")
    try:
        with urllib.request.urlopen(installer_url, timeout=30) as response:
            installer_bytes = response.read()
        with open(installer_path, "wb") as installer_file:
            installer_file.write(installer_bytes)
    except (urllib.error.URLError, TimeoutError, OSError):
        return False

    show_update_message(f"Updating to version {latest_version}...")
    try:
        subprocess.Popen(
            [
                installer_path,
                "/VERYSILENT",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
                "/SP-",
                "/CLOSEAPPLICATIONS",
                "/FORCECLOSEAPPLICATIONS",
            ],
            close_fds=True,
        )
        return True
    except OSError:
        return False


class SpriteSheet:
    def __init__(self, path, frame_w, frame_h):
        self.sheet = pygame.image.load(path).convert_alpha()
        self.frame_w = frame_w
        self.frame_h = frame_h

    def frame(self, index_x, index_y=0, scale=1):
        rect = pygame.Rect(index_x * self.frame_w, index_y * self.frame_h, self.frame_w, self.frame_h)
        image = self.sheet.subsurface(rect).copy()
        if scale != 1:
            image = pygame.transform.scale(image, (self.frame_w * scale, self.frame_h * scale))
        return image


class Bullet:
    def __init__(self, pos, velocity, damage, from_enemy=False, radius=5):
        self.pos = pygame.Vector2(pos)
        self.velocity = pygame.Vector2(velocity)
        self.damage = damage
        self.from_enemy = from_enemy
        self.radius = radius
        self.alive = True

    def update(self, dt):
        self.pos += self.velocity * dt
        if self.pos.x < -80 or self.pos.x > WIDTH + 80 or self.pos.y < -80 or self.pos.y > HEIGHT + 80:
            self.alive = False


class Enemy:
    def __init__(self, pos, hp, speed, sprite_idx):
        self.pos = pygame.Vector2(pos)
        self.hp = hp
        self.max_hp = hp
        self.speed = speed
        self.sprite_idx = sprite_idx
        self.radius = 24
        self.alive = True

    def update(self, target, dt):
        delta = target - self.pos
        if delta.length_squared() > 0:
            self.pos += delta.normalize() * self.speed * dt

    def hit(self, dmg):
        self.hp -= dmg
        if self.hp <= 0:
            self.alive = False
            return True
        return False


class BaseBoss:
    def __init__(self, hp, speed, sprite_col, name):
        self.hp = hp
        self.max_hp = hp
        self.speed = speed
        self.sprite_col = sprite_col
        self.name = name
        self.pos = pygame.Vector2(WIDTH * 0.5, -120)
        self.radius = 75
        self.alive = True
        self.arrived = False
        self.attack_timer = 0.8
        self.phase = 0

    def update_phase(self):
        ratio = self.hp / self.max_hp
        self.phase = 2 if ratio < 0.33 else (1 if ratio < 0.66 else 0)

    def hit(self, dmg):
        self.hp -= dmg
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            return True
        return False

    def update(self, game, dt):
        if not self.arrived:
            self.pos.y += self.speed * dt
            if self.pos.y >= 160:
                self.arrived = True
                self.pos.y = 160
            return
        self.update_phase()
        self.attack_timer -= dt
        self.attack(game, dt)

    def attack(self, game, dt):
        raise NotImplementedError

    def hit_positions(self):
        return [(self.pos, self.radius)]


class NovaBoss(BaseBoss):
    def __init__(self, level):
        super().__init__(int(220 * level), 120 + 26 * level, 0, "NOVA")

    def attack(self, game, dt):
        self.pos.x = WIDTH * 0.5 + math.sin(game.time_alive * 0.9) * 320
        if self.attack_timer > 0:
            return
        self.attack_timer = 1.15 - 0.18 * self.phase
        shots = 8 + self.phase * 4
        for i in range(shots):
            ang = i * math.tau / shots + game.time_alive * 0.7
            vel = pygame.Vector2(math.cos(ang), math.sin(ang)) * (200 + self.phase * 70)
            game.enemy_bullets.append(Bullet(self.pos, vel, 10 + self.phase * 2, from_enemy=True, radius=8))


class TwinBoss(BaseBoss):
    def __init__(self, level):
        super().__init__(int(250 * level), 130 + 20 * level, 1, "TWIN FORGE")
        self.orbit = 0

    def hit_positions(self):
        off = pygame.Vector2(math.cos(self.orbit) * 48, math.sin(self.orbit) * 18)
        return [(self.pos + off, 52), (self.pos - off, 52)]

    def attack(self, game, dt):
        self.orbit += dt * 1.9
        self.pos.x = WIDTH * 0.5 + math.sin(game.time_alive * 1.4) * 250
        if self.attack_timer > 0:
            return
        self.attack_timer = 0.9 - 0.14 * self.phase
        for center, _ in self.hit_positions():
            aim = (game.player_pos - center).normalize() if (game.player_pos - center).length_squared() > 0 else pygame.Vector2(0, 1)
            for spread in (-0.32, -0.12, 0, 0.12, 0.32):
                angle = math.atan2(aim.y, aim.x) + spread
                vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * (230 + self.phase * 80)
                game.enemy_bullets.append(Bullet(center, vel, 10 + self.phase, from_enemy=True, radius=7))


class HydraBoss(BaseBoss):
    def __init__(self, level):
        super().__init__(int(270 * level), 110 + 24 * level, 2, "HYDRA CORE")
        self.spawn_timer = 2.4

    def attack(self, game, dt):
        self.pos.x = WIDTH * 0.5 + math.sin(game.time_alive * 0.7) * 360
        self.pos.y = 160 + math.sin(game.time_alive * 2.0) * 30
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            self.spawn_timer = 2.3 - self.phase * 0.4
            for _ in range(2 + self.phase):
                game.spawn_enemy(extra_scale=0.5)
        if self.attack_timer > 0:
            return
        self.attack_timer = 0.8 - 0.1 * self.phase
        fan_center = math.atan2(game.player_pos.y - self.pos.y, game.player_pos.x - self.pos.x)
        count = 5 + self.phase * 2
        for i in range(count):
            spread = (i - (count - 1) / 2) * 0.14
            angle = fan_center + spread
            vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * (250 + self.phase * 85)
            game.enemy_bullets.append(Bullet(self.pos, vel, 9 + self.phase * 2, from_enemy=True, radius=6))


class Game:
    def __init__(self):
        os.makedirs(user_data_dir(), exist_ok=True)
        os.chdir(user_data_dir())
        ensure_assets()
        pygame.init()
        self.audio_enabled = True
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        except pygame.error:
            self.audio_enabled = False
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.world = pygame.Surface((WIDTH, HEIGHT))
        self.glow = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.scan = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.vignette = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.clock = pygame.time.Clock()

        self.ui_font = pygame.font.SysFont("consolas", 24)
        self.big_font = pygame.font.SysFont("consolas", 64, bold=True)
        self.title_font = pygame.font.SysFont("consolas", 36, bold=True)

        self.load_sprites()
        self.build_fx_layers()

        self.upgrades = {"damage": 0, "firerate": 0, "speed": 0, "max_hp": 0}
        self.owned_weapons = ["blaster"]
        self.selected_weapon = "blaster"
        self.meta_scrap = 0
        self.high_score = 0
        self.load_progress()

        self.shop_index = 0
        self.in_shop = True
        self.last_run_scrap = 0
        self.boss_intro = 0
        self.screen_flash = 0
        self.screen_shake = 0
        self.time_alive = 0
        self.music_timer = 0
        self.music_step = 0

        self.stars = [(random.randint(0, WIDTH), random.randint(0, HEIGHT), random.randint(1, 3)) for _ in range(300)]
        self.rain = [
            [random.randint(0, WIDTH), random.randint(0, HEIGHT), random.randint(10, 26), random.uniform(280, 580)]
            for _ in range(140)
        ]
        self.city_blocks = []
        self.make_city_blocks()
        self.sfx = {}
        self.build_audio()
        self.reset_run()

    def make_city_blocks(self):
        x = -20
        while x < WIDTH + 40:
            w = random.randint(36, 88)
            h = random.randint(110, 310)
            neon = random.choice([(255, 62, 182), (72, 248, 255), (188, 122, 255)])
            self.city_blocks.append((x, h, w, neon))
            x += w + random.randint(6, 20)

    def load_sprites(self):
        player_sheet = SpriteSheet(os.path.join("assets", "player_sheet.png"), 16, 16)
        enemy_sheet = SpriteSheet(os.path.join("assets", "enemy_sheet.png"), 16, 16)
        weapon_sheet = SpriteSheet(os.path.join("assets", "weapon_sheet.png"), 16, 16)
        boss_sheet = SpriteSheet(os.path.join("assets", "boss_sheet.png"), 32, 32)

        self.player_frames = [player_sheet.frame(i, 0, 3) for i in range(4)]
        self.enemy_frames = [enemy_sheet.frame(i, 0, 3) for i in range(4)]
        self.weapon_icons = [weapon_sheet.frame(i, 0, 2) for i in range(3)]
        self.boss_frames = [[boss_sheet.frame(col, row, 4) for row in range(2)] for col in range(3)]

    def build_fx_layers(self):
        self.scan.fill((0, 0, 0, 0))
        for y in range(0, HEIGHT, 4):
            a = 12 if y % 8 == 0 else 6
            pygame.draw.line(self.scan, (20, 12, 30, a), (0, y), (WIDTH, y), 1)
        self.vignette.fill((0, 0, 0, 0))
        for i in range(16):
            t = i / 15
            alpha = int(150 * t * t)
            pygame.draw.rect(self.vignette, (0, 0, 0, alpha), (i * 6, i * 4, WIDTH - i * 12, HEIGHT - i * 8), width=4)

    def load_progress(self):
        if not os.path.exists(SAVE_FILE):
            self.save_progress()
            return
        try:
            with open(SAVE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            self.save_progress()
            return
        self.meta_scrap = max(0, safe_int(data.get("meta_scrap", 0)))
        self.high_score = max(0, safe_int(data.get("high_score", 0)))
        upgrades = data.get("upgrades", {})
        for key in self.upgrades:
            self.upgrades[key] = max(0, safe_int(upgrades.get(key, 0)))
        owned = data.get("owned_weapons", ["blaster"])
        self.owned_weapons = [w for w in owned if w in WEAPONS] or ["blaster"]
        self.selected_weapon = data.get("selected_weapon", self.owned_weapons[0])
        if self.selected_weapon not in self.owned_weapons:
            self.selected_weapon = self.owned_weapons[0]

    def save_progress(self):
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "meta_scrap": self.meta_scrap,
                    "high_score": self.high_score,
                    "upgrades": self.upgrades,
                    "owned_weapons": self.owned_weapons,
                    "selected_weapon": self.selected_weapon,
                },
                f,
                indent=2,
            )

    def build_audio(self):
        if np is None or not self.audio_enabled:
            return
        self.sfx["shot"] = self.tone(650, 0.05, "triangle", 0.2)
        self.sfx["hit"] = self.tone(180, 0.08, "square", 0.18)
        self.sfx["boom"] = self.tone(100, 0.24, "noise", 0.32)
        self.sfx["buy"] = self.tone(910, 0.06, "triangle", 0.15)

    def tone(self, freq, duration, wave, vol):
        sr = 44100
        samples = int(sr * duration)
        t = np.linspace(0, duration, samples, endpoint=False)
        if wave == "square":
            y = np.sign(np.sin(2 * np.pi * freq * t))
        elif wave == "triangle":
            y = (2 / np.pi) * np.arcsin(np.sin(2 * np.pi * freq * t))
        elif wave == "noise":
            y = np.random.uniform(-1, 1, samples)
        else:
            y = np.sin(2 * np.pi * freq * t)
        env = np.linspace(1, 0, samples)
        audio = (y * env * vol * 32767).astype(np.int16)
        return pygame.sndarray.make_sound(np.column_stack((audio, audio)))

    def play_sfx(self, key):
        if key in self.sfx and self.audio_enabled:
            self.sfx[key].play()

    def step_music(self, dt):
        if np is None or not self.audio_enabled:
            return
        self.music_timer -= dt
        if self.music_timer > 0:
            return
        self.music_timer = 0.25
        scale = [220, 247, 277, 330, 370, 440, 494]
        idx = (self.music_step // 2) % len(scale)
        freq = scale[idx] * (0.5 if self.boss else 1.0)
        self.tone(freq, 0.18, "triangle", 0.08).play()
        self.music_step += 1

    def player_max_hp(self):
        return 100 + self.upgrades["max_hp"] * 18

    def player_damage(self):
        return 1 + self.upgrades["damage"]

    def player_speed(self):
        return PLAYER_BASE_SPEED + self.upgrades["speed"] * 30

    def weapon_cooldown(self):
        base = WEAPONS[self.selected_weapon]["cooldown"]
        return max(0.04, base - self.upgrades["firerate"] * 0.01)

    def reset_run(self):
        self.player_pos = pygame.Vector2(WIDTH * 0.5, HEIGHT * 0.7)
        self.player_hp = self.player_max_hp()
        self.dead = False
        self.score = 0
        self.time_alive = 0
        self.level_scale = 1.0
        self.spawn_timer = 0.6
        self.shoot_timer = 0
        self.run_scrap = 0
        self.frame_timer = 0
        self.frame_idx = 0
        self.bullets = []
        self.enemy_bullets = []
        self.enemies = []
        self.particles = []
        self.boss = None
        self.next_boss_score = 260

    def spawn_enemy(self, extra_scale=0):
        edge = random.randint(0, 3)
        if edge == 0:
            pos = (random.randint(0, WIDTH), -40)
        elif edge == 1:
            pos = (WIDTH + 40, random.randint(0, HEIGHT))
        elif edge == 2:
            pos = (random.randint(0, WIDTH), HEIGHT + 40)
        else:
            pos = (-40, random.randint(0, HEIGHT))
        hp = max(1, int((1 + self.level_scale + extra_scale) * random.uniform(0.8, 1.3)))
        speed = ENEMY_BASE_SPEED * random.uniform(0.9, 1.35) * (1 + extra_scale)
        self.enemies.append(Enemy(pos, hp, speed, random.randint(0, 3)))

    def spawn_boss(self):
        level = self.level_scale + 0.45
        boss_cls = random.choice([NovaBoss, TwinBoss, HydraBoss])
        self.boss = boss_cls(level)
        self.boss_intro = 3.0
        self.screen_shake = 0.35

    def fire_weapon(self):
        if self.shoot_timer > 0:
            return
        mouse = pygame.Vector2(pygame.mouse.get_pos())
        direction = mouse - self.player_pos
        if direction.length_squared() <= 0:
            return
        direction = direction.normalize()
        conf = WEAPONS[self.selected_weapon]
        damage = self.player_damage() * conf["damage_mult"]
        for i in range(conf["pellets"]):
            offset = 0
            if conf["pellets"] > 1:
                offset = (i - (conf["pellets"] - 1) / 2) * conf["spread"]
            ang = math.atan2(direction.y, direction.x) + offset
            vel = pygame.Vector2(math.cos(ang), math.sin(ang)) * BULLET_SPEED * conf["speed_mult"]
            radius = 8 if self.selected_weapon == "rail" else 5
            self.bullets.append(Bullet(self.player_pos, vel, damage, radius=radius))
        self.shoot_timer = self.weapon_cooldown()
        self.play_sfx("shot")

    def handle_player(self, dt):
        keys = pygame.key.get_pressed()
        move = pygame.Vector2(
            float(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - float(keys[pygame.K_a] or keys[pygame.K_LEFT]),
            float(keys[pygame.K_s] or keys[pygame.K_DOWN]) - float(keys[pygame.K_w] or keys[pygame.K_UP]),
        )
        if move.length_squared() > 0:
            move = move.normalize() * self.player_speed()
        self.player_pos += move * dt
        self.player_pos.x = clamp(self.player_pos.x, 24, WIDTH - 24)
        self.player_pos.y = clamp(self.player_pos.y, 24, HEIGHT - 24)
        if pygame.mouse.get_pressed()[0]:
            self.fire_weapon()
        self.shoot_timer -= dt

    def damage_player(self, amount):
        self.player_hp -= amount
        self.screen_flash = 0.5
        self.screen_shake = max(self.screen_shake, 0.2)
        self.play_sfx("hit")
        if self.player_hp <= 0:
            self.player_hp = 0
            self.dead = True
            self.finish_run()

    def finish_run(self):
        earned = self.score // 7 + int(self.time_alive * 0.8)
        self.last_run_scrap = earned
        self.meta_scrap += earned
        self.high_score = max(self.high_score, self.score)
        self.save_progress()
        self.in_shop = True

    def update_game(self, dt):
        self.time_alive += dt
        self.level_scale = 1 + self.time_alive * 0.023
        self.step_music(dt)
        self.handle_player(dt)
        self.spawn_timer -= dt
        self.screen_flash = max(0, self.screen_flash - dt * 1.2)
        self.screen_shake = max(0, self.screen_shake - dt * 1.8)
        self.frame_timer += dt
        if self.frame_timer > 0.12:
            self.frame_idx = (self.frame_idx + 1) % 4
            self.frame_timer = 0

        if self.boss_intro > 0:
            self.boss_intro -= dt
        if self.boss is None and self.score >= self.next_boss_score:
            self.spawn_boss()

        if self.boss is None and self.spawn_timer <= 0:
            self.spawn_enemy()
            self.spawn_timer = max(0.24, 0.7 - self.time_alive * 0.004)

        for bullet in self.bullets + self.enemy_bullets:
            bullet.update(dt)
        for enemy in self.enemies:
            enemy.update(self.player_pos, dt)
        if self.boss and self.boss.alive:
            self.boss.update(self, dt)
        elif self.boss and not self.boss.alive:
            self.score += 220
            self.next_boss_score += 340
            self.boss = None
            self.screen_shake = 0.45
            self.play_sfx("boom")

        for enemy in self.enemies:
            if not enemy.alive:
                continue
            if (enemy.pos - self.player_pos).length() <= enemy.radius + 20:
                enemy.alive = False
                self.damage_player(16)
            for bullet in self.bullets:
                if bullet.alive and (enemy.pos - bullet.pos).length() <= enemy.radius + bullet.radius:
                    bullet.alive = False
                    if enemy.hit(bullet.damage):
                        self.score += 10
                        self.play_sfx("boom")

        if self.boss and self.boss.alive:
            for center, radius in self.boss.hit_positions():
                if (center - self.player_pos).length() <= radius + 20:
                    self.damage_player(28)
                for bullet in self.bullets:
                    if bullet.alive and (center - bullet.pos).length() <= radius + bullet.radius:
                        bullet.alive = False
                        self.boss.hit(bullet.damage)

        for bullet in self.enemy_bullets:
            if bullet.alive and (bullet.pos - self.player_pos).length() <= bullet.radius + 20:
                bullet.alive = False
                self.damage_player(bullet.damage)

        self.bullets = [b for b in self.bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.enemies = [e for e in self.enemies if e.alive]

    def upgrade_cost(self, key):
        return 80 + self.upgrades[key] * 70

    def weapon_cost(self, key):
        return {"spread": 260, "rail": 420}[key]

    def shop_items(self):
        return [
            ("upgrade", "damage"),
            ("upgrade", "firerate"),
            ("upgrade", "speed"),
            ("upgrade", "max_hp"),
            ("weapon", "spread"),
            ("weapon", "rail"),
        ]

    def buy_shop_item(self):
        item_type, key = self.shop_items()[self.shop_index]
        if item_type == "upgrade":
            cost = self.upgrade_cost(key)
            if self.meta_scrap >= cost:
                self.meta_scrap -= cost
                self.upgrades[key] += 1
                self.save_progress()
                self.play_sfx("buy")
        else:
            if key in self.owned_weapons:
                self.selected_weapon = key
                self.save_progress()
                return
            cost = self.weapon_cost(key)
            if self.meta_scrap >= cost:
                self.meta_scrap -= cost
                self.owned_weapons.append(key)
                self.selected_weapon = key
                self.save_progress()
                self.play_sfx("buy")

    def draw_background(self):
        self.world.fill((6, 6, 18))
        pygame.draw.rect(self.world, (14, 10, 32), (0, HEIGHT // 2, WIDTH, HEIGHT // 2))
        pygame.draw.rect(self.world, (20, 10, 44), (0, HEIGHT // 2 + 110, WIDTH, HEIGHT // 2))

        # Distant cyberpunk skyline with neon trims.
        for x, h, w, neon in self.city_blocks:
            top = HEIGHT - h
            pygame.draw.rect(self.world, (12, 12, 24), (x, top, w, h))
            pygame.draw.rect(self.world, neon, (x, top, w, 2))
            for wy in range(top + 10, HEIGHT - 8, 14):
                if random.random() < 0.55:
                    wx = x + random.randint(4, max(4, w - 8))
                    pygame.draw.rect(self.world, (255, 228, 140), (wx, wy, 2, 4))

        for x, y, s in self.stars:
            wobble = int(math.sin(self.time_alive + x * 0.01) * 3)
            c = 38 + s * 36
            pygame.draw.circle(self.world, (c + 30, c, c + 56), (x, y + wobble), s)
        grid = 58
        ox = int((self.time_alive * 44) % grid)
        oy = int((self.time_alive * 20) % grid)
        for x in range(-grid, WIDTH + grid, grid):
            pygame.draw.line(self.world, GRID_COLOR, (x + ox, HEIGHT // 2), (x + ox, HEIGHT), 1)
        for y in range(HEIGHT // 2, HEIGHT, grid):
            pygame.draw.line(self.world, GRID_COLOR, (0, y + oy), (WIDTH, y + oy), 1)

        # Neon rain streaks.
        for drop in self.rain:
            drop[1] += drop[3] / FPS
            if drop[1] > HEIGHT + 20:
                drop[0] = random.randint(0, WIDTH)
                drop[1] = random.randint(-200, -20)
            x, y, ln = int(drop[0]), int(drop[1]), int(drop[2])
            rain_color = (120, 220, 255, 90)
            pygame.draw.line(self.world, rain_color, (x, y), (x - 4, y + ln), 1)

    def draw_sprite_centered(self, image, pos):
        r = image.get_rect(center=(int(pos.x), int(pos.y)))
        self.world.blit(image, r)

    def draw_game(self):
        self.draw_background()
        player_img = self.player_frames[self.frame_idx]
        self.draw_sprite_centered(player_img, self.player_pos)

        for enemy in self.enemies:
            self.draw_sprite_centered(self.enemy_frames[enemy.sprite_idx], enemy.pos)
        if self.boss and self.boss.alive:
            row = 0 if int(self.time_alive * 8) % 2 == 0 else 1
            boss_img = self.boss_frames[self.boss.sprite_col][row]
            self.draw_sprite_centered(boss_img, self.boss.pos)

        for bullet in self.bullets:
            pygame.draw.circle(self.world, CYAN, (int(bullet.pos.x), int(bullet.pos.y)), bullet.radius)
        for bullet in self.enemy_bullets:
            pygame.draw.circle(self.world, RED, (int(bullet.pos.x), int(bullet.pos.y)), bullet.radius)

        hp_max = self.player_max_hp()
        self.world.blit(self.ui_font.render(f"HP {self.player_hp}/{hp_max}", True, WHITE), (20, 16))
        self.world.blit(self.ui_font.render(f"SCORE {self.score}", True, WHITE), (20, 44))
        self.world.blit(self.ui_font.render(f"WEAPON {self.selected_weapon.upper()} (1-3)", True, YELLOW), (20, 72))
        pygame.draw.rect(self.world, (25, 25, 45), (WIDTH - 320, 16, 280, 20), border_radius=10)
        pygame.draw.rect(self.world, MAGENTA, (WIDTH - 320, 16, int(280 * self.player_hp / hp_max), 20), border_radius=10)
        if self.boss and self.boss.alive:
            pygame.draw.rect(self.world, (34, 16, 20), (WIDTH // 2 - 240, 16, 480, 14), border_radius=8)
            pygame.draw.rect(self.world, RED, (WIDTH // 2 - 240, 16, int(480 * self.boss.hp / self.boss.max_hp), 14), border_radius=8)
            self.world.blit(self.ui_font.render(self.boss.name, True, WHITE), (WIDTH // 2 - 60, 34))
        if self.boss_intro > 0:
            msg = self.title_font.render("BOSS INCOMING", True, (255, 115, 120))
            self.world.blit(msg, (WIDTH // 2 - msg.get_width() // 2, HEIGHT // 2 - 240))

    def draw_shop(self):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((8, 8, 22, 230))
        self.world.blit(overlay, (0, 0))
        title = self.big_font.render("HANGAR", True, WHITE)
        self.world.blit(title, (WIDTH // 2 - title.get_width() // 2, 60))
        self.world.blit(self.ui_font.render("ENTER: start run | B: buy/select", True, CYAN), (WIDTH // 2 - 220, 132))
        self.world.blit(self.ui_font.render(f"SCRAP {self.meta_scrap}   HIGH SCORE {self.high_score}", True, YELLOW), (WIDTH // 2 - 220, 166))
        self.world.blit(self.ui_font.render(f"LAST RUN +{self.last_run_scrap}", True, MAGENTA), (WIDTH // 2 - 220, 198))

        names = {
            "damage": "Upgrade Damage",
            "firerate": "Upgrade Fire Rate",
            "speed": "Upgrade Speed",
            "max_hp": "Upgrade Max HP",
            "spread": "Unlock Spread Cannon",
            "rail": "Unlock Rail Lance",
        }
        for idx, (item_type, key) in enumerate(self.shop_items()):
            y = 260 + idx * 62
            selected = idx == self.shop_index
            col = (34, 42, 70) if selected else (18, 22, 38)
            pygame.draw.rect(self.world, col, (WIDTH // 2 - 330, y, 660, 50), border_radius=10)
            if item_type == "upgrade":
                cost = self.upgrade_cost(key)
                lvl = self.upgrades[key]
                right = f"LVL {lvl}  COST {cost}"
            else:
                owned = key in self.owned_weapons
                right = "OWNED" if owned else f"COST {self.weapon_cost(key)}"
            self.world.blit(self.ui_font.render(names[key], True, WHITE), (WIDTH // 2 - 300, y + 12))
            self.world.blit(self.ui_font.render(right, True, YELLOW), (WIDTH // 2 + 120, y + 12))

    def draw_postfx(self):
        self.screen.blit(self.world, (0, 0))
        magenta_pass = self.world.copy()
        magenta_pass.fill((255, 70, 188, 45), special_flags=pygame.BLEND_RGBA_MULT)
        cyan_pass = self.world.copy()
        cyan_pass.fill((72, 248, 255, 34), special_flags=pygame.BLEND_RGBA_MULT)
        self.screen.blit(magenta_pass, (2, 0), special_flags=pygame.BLEND_ADD)
        self.screen.blit(cyan_pass, (-2, 0), special_flags=pygame.BLEND_ADD)
        self.screen.blit(self.scan, (0, 0), special_flags=pygame.BLEND_ALPHA_SDL2)
        self.screen.blit(self.vignette, (0, 0))

        # Glitch bars for cyberpunk camera feel.
        if random.random() < 0.2:
            for _ in range(2):
                gy = random.randint(10, HEIGHT - 20)
                gh = random.randint(2, 6)
                shift = random.randint(-14, 14)
                rect = pygame.Rect(0, gy, WIDTH, gh)
                section = self.screen.subsurface(rect).copy()
                self.screen.blit(section, (shift, gy))

        if self.screen_flash > 0:
            flash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            flash.fill((255, 80, 170, int(130 * self.screen_flash)))
            self.screen.blit(flash, (0, 0))
        sx = int(random.uniform(-1, 1) * 12 * self.screen_shake)
        sy = int(random.uniform(-1, 1) * 8 * self.screen_shake)
        if sx or sy:
            temp = self.screen.copy()
            self.screen.fill((0, 0, 0))
            self.screen.blit(temp, (sx, sy))

    def draw(self):
        if self.in_shop:
            self.draw_game()
            self.draw_shop()
        else:
            self.draw_game()
            if self.dead:
                self.world.blit(self.big_font.render("RUN FAILED", True, WHITE), (WIDTH // 2 - 180, HEIGHT // 2 - 100))
                self.world.blit(self.ui_font.render("Press R to return to hangar", True, YELLOW), (WIDTH // 2 - 170, HEIGHT // 2 - 30))
        self.draw_postfx()
        pygame.display.flip()

    def handle_keydown(self, key):
        if key == pygame.K_ESCAPE:
            pygame.quit()
            sys.exit()
        if self.in_shop:
            if key in (pygame.K_UP, pygame.K_w):
                self.shop_index = (self.shop_index - 1) % len(self.shop_items())
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.shop_index = (self.shop_index + 1) % len(self.shop_items())
            elif key == pygame.K_b:
                self.buy_shop_item()
            elif key == pygame.K_RETURN:
                self.reset_run()
                self.in_shop = False
        else:
            if key == pygame.K_r and self.dead:
                self.in_shop = True
            if key == pygame.K_1 and "blaster" in self.owned_weapons:
                self.selected_weapon = "blaster"
            if key == pygame.K_2 and "spread" in self.owned_weapons:
                self.selected_weapon = "spread"
            if key == pygame.K_3 and "rail" in self.owned_weapons:
                self.selected_weapon = "rail"

    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.KEYDOWN:
                    self.handle_keydown(event.key)
            if self.in_shop:
                self.step_music(1 / FPS)
            elif not self.dead:
                self.update_game(dt)
            self.draw()


if __name__ == "__main__":
    if check_and_apply_update():
        sys.exit(0)
    Game().run()
