import pygame

pygame.init()
screen = pygame.display.set_mode((320, 200), pygame.DOUBLEBUF)
clock = pygame.time.Clock()

pygame.display.set_caption("LCD 320x200")
sprite = pygame.image.load("arrows.png").convert_alpha()
x = 0

font = pygame.font.SysFont("Arial", 14)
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

running = True
while running:
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            running = False

    x = (x - 1) % 320
    screen.fill((0, 0, 0))
    screen.blit(sprite, (x, 100))
    x1 = (x + 200) % 320

    screen.blit(sprite, (x1, 0))

    pygame.display.flip()
    clock.tick(100)

