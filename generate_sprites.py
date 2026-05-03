import os

import pygame


ASSET_DIR = "assets"


def draw_outline(surface, color=(8, 10, 18)):
    w, h = surface.get_size()
    pygame.draw.rect(surface, color, (0, 0, w, h), width=1)


def make_player_sheet(path):
    frame = 16
    sheet = pygame.Surface((frame * 4, frame), pygame.SRCALPHA)
    for i in range(4):
        s = pygame.Surface((frame, frame), pygame.SRCALPHA)
        body = (255, 50 + i * 18, 188 + i * 10)
        glow = (90, 255, 245)
        cockpit = (255, 245, 188)
        pygame.draw.polygon(s, body, [(8, 1), (2, 12), (14, 12)])
        pygame.draw.polygon(s, glow, [(8, 3), (5, 11), (11, 11)])
        pygame.draw.rect(s, cockpit, (7, 6 + (i % 2), 2, 4))
        pygame.draw.rect(s, (90, 255, 245), (3, 12, 10, 2))
        draw_outline(s)
        sheet.blit(s, (i * frame, 0))
    pygame.image.save(sheet, path)


def make_enemy_sheet(path):
    frame = 16
    sheet = pygame.Surface((frame * 4, frame), pygame.SRCALPHA)
    colors = [(255, 56, 170), (98, 244, 255), (196, 102, 255), (255, 132, 82)]
    for i in range(4):
        s = pygame.Surface((frame, frame), pygame.SRCALPHA)
        c = colors[i]
        pygame.draw.rect(s, c, (2, 2, 12, 12), border_radius=2)
        pygame.draw.rect(s, (255, 245, 255), (5, 5, 6, 6))
        pygame.draw.rect(s, (32, 16, 44), (7, 7, 2, 2))
        if i % 2 == 0:
            pygame.draw.rect(s, (255, 70, 178), (0, 7, 2, 2))
            pygame.draw.rect(s, (255, 70, 178), (14, 7, 2, 2))
        else:
            pygame.draw.rect(s, (85, 245, 255), (7, 0, 2, 2))
            pygame.draw.rect(s, (85, 245, 255), (7, 14, 2, 2))
        draw_outline(s)
        sheet.blit(s, (i * frame, 0))
    pygame.image.save(sheet, path)


def make_weapon_sheet(path):
    frame = 16
    sheet = pygame.Surface((frame * 3, frame), pygame.SRCALPHA)

    blaster = pygame.Surface((frame, frame), pygame.SRCALPHA)
    pygame.draw.rect(blaster, (93, 245, 255), (2, 6, 12, 4))
    pygame.draw.rect(blaster, (255, 245, 255), (10, 7, 3, 2))
    draw_outline(blaster)
    sheet.blit(blaster, (0, 0))

    spread = pygame.Surface((frame, frame), pygame.SRCALPHA)
    pygame.draw.polygon(spread, (255, 84, 198), [(3, 12), (8, 1), (13, 12)])
    pygame.draw.rect(spread, (255, 255, 255), (7, 7, 2, 4))
    draw_outline(spread)
    sheet.blit(spread, (frame, 0))

    rail = pygame.Surface((frame, frame), pygame.SRCALPHA)
    pygame.draw.rect(rail, (185, 114, 255), (1, 7, 13, 2))
    pygame.draw.rect(rail, (255, 245, 255), (10, 6, 4, 4))
    pygame.draw.rect(rail, (80, 245, 255), (4, 5, 2, 6))
    draw_outline(rail)
    sheet.blit(rail, (frame * 2, 0))

    pygame.image.save(sheet, path)


def make_boss_sheet(path):
    frame = 32
    cols = 3
    rows = 2
    sheet = pygame.Surface((frame * cols, frame * rows), pygame.SRCALPHA)
    base_colors = [(255, 56, 170), (90, 245, 255), (255, 142, 80)]

    for col, base in enumerate(base_colors):
        for row in range(rows):
            s = pygame.Surface((frame, frame), pygame.SRCALPHA)
            pulse = row * 2
            pygame.draw.circle(s, base, (16, 16), 12 + pulse + col)
            pygame.draw.circle(s, (255, 245, 255), (16, 16), 8, width=2)
            pygame.draw.circle(s, (18, 10, 28), (13, 13), 2)
            pygame.draw.circle(s, (18, 10, 28), (19, 13), 2)

            if col == 1:
                pygame.draw.rect(s, (85, 250, 255), (5, 15, 22, 3))
            if col == 2:
                pygame.draw.polygon(s, (255, 208, 160), [(16, 2), (4, 26), (28, 26)])

            draw_outline(s)
            sheet.blit(s, (col * frame, row * frame))
    pygame.image.save(sheet, path)


def ensure_assets():
    pygame.init()
    os.makedirs(ASSET_DIR, exist_ok=True)
    outputs = {
        "player_sheet.png": make_player_sheet,
        "enemy_sheet.png": make_enemy_sheet,
        "weapon_sheet.png": make_weapon_sheet,
        "boss_sheet.png": make_boss_sheet,
    }
    for filename, builder in outputs.items():
        path = os.path.join(ASSET_DIR, filename)
        builder(path)
    pygame.quit()


if __name__ == "__main__":
    ensure_assets()
