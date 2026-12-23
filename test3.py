import os
import pygame
import sys

WIDTH, HEIGHT = 320, 200

def create_window(x, y):
    os.environ['SDL_VIDEO_WINDOW_POS'] = f"{x},{y}"
    return pygame.display.set_mode(
        (WIDTH, HEIGHT),
        pygame.NOFRAME | pygame.DOUBLEBUF
    )

pygame.init()

# ===== Определяем дисплеи =====
display_sizes = pygame.display.list_modes()

# Обычно первый монитор — самый большой
display_sizes = sorted(display_sizes, reverse=True)

# Считаем X-смещения
display_positions = []
x_offset = 0
for w, h in display_sizes:
    display_positions.append((x_offset, 0))
    x_offset += w

current = 0
screen = create_window(*display_positions[current])

clock = pygame.time.Clock()
font = pygame.font.SysFont(None, 14)

running = True
while running:
    clock.tick(60)

    for e in pygame.event.get():
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                running = False
            if e.key == pygame.K_SPACE:
                current = (current + 1) % len(display_positions)
                pygame.display.quit()
                pygame.display.init()
                screen = create_window(*display_positions[current])

    screen.fill((0, 0, 0))
    screen.blit(font.render("Switch display", False, (255,255,255)), (5, 5))
    pygame.display.flip()

pygame.quit()
sys.exit()
