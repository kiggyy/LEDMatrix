import os
os.environ['SDL_VIDEO_WINDOW_POS'] = '0,0'

import pygame

pygame.init()

# Размер LCD
WIDTH, HEIGHT = 320, 200
screen = pygame.display.set_mode(
    (WIDTH, HEIGHT),
    pygame.DOUBLEBUF | pygame.NOFRAME   
)

pygame.display.set_caption("LCD 320x200")

clock = pygame.time.Clock()

# ===== Спрайт =====
sprite = pygame.image.load("arrows.png").convert_alpha()
sprite_y = 100
sprite_x = 0


# ===== Шрифт и текст =====
font = pygame.font.SysFont("Arial", 30)

text_color = (255, 255, 255)
bg_color = (0, 0, 0)

# Статический текст (рендерится ОДИН раз)
static_text = font.render("Demo LCD 320x200", True, text_color)
static_text = static_text.convert_alpha()

# Динамический текст (обновляется при изменении)
def render_fps(fps):
    return font.render(f"FPS: {int(fps)}", True, text_color).convert_alpha()

fps_surface = render_fps(0)
fps_timer = 0

brightness_layer = pygame.Surface((WIDTH, HEIGHT)).convert()

# ===== Главный цикл =====
running = True
while running:
    dt = clock.tick(500)
    fps_timer += dt

    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

    # Анимация спрайта
    sprite_x = (sprite_x - 1) % WIDTH

    # Обновляем FPS-текст раз в 0.5 сек (не каждый кадр!)
    if fps_timer > 500:
        fps_surface = render_fps(clock.get_fps())
        fps_timer = 0

    # ===== Рендер =====
    screen.fill(bg_color)

    screen.blit(sprite, (sprite_x, sprite_y))
    screen.blit(static_text, (5, 5))
    screen.blit(fps_surface, (5, 30))

    brightness = 0.4 + 0.4 * abs(pygame.time.get_ticks() % 2000 - 1000) / 1000
    brightness_layer.fill((
     int(255 * brightness),
     int(255 * brightness),
     int(255 * brightness)
    ))
    screen.blit(brightness_layer, (0, 0), special_flags=pygame.BLEND_RGB_MULT)


    pygame.display.flip()

pygame.quit()

