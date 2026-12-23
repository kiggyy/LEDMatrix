"""Independent pygame clock windows configured with a JSON file."""

import argparse
from bisect import bisect_right
from datetime import datetime
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import random
import sys

import pygame
from PIL import Image, ImageFilter
from pygame._sdl2.video import Renderer, Texture, Window


WIDTH, HEIGHT = 240, 80
RACE_DEFAULTS = {
    "car_speed": 200,
    "car_y": 60,
    "car_interval_min": 0.5,
    "car_interval_max": 2,
    "lights_x": 76,
    "lights_y": 70,
    "lights_spacing": 22,
    "lights_radius": 7,
    "lights_box_padding": 3,
    "lights_box_delay_seconds": 1,
    "lights_step_seconds": 1,
    "lights_hold_min": 0,
    "lights_hold_max": 2,
    "race_pause_seconds": 0,
    "race_message_seconds": 2,
    "race_message_font_size": 26,
    "race_message_padding_x": 12,
    "race_message_car_gap": 8,
    "race_message_background_alpha": 120,
}


def save_config(path, config):
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
    except OSError as error:
        print(f"Не удалось сохранить конфиг: {error}", file=sys.stderr)


def desktop_mouse():
    """Read Windows desktop coordinates even after the cursor leaves a window."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    point = wintypes.POINT()
    if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
        return None
    return (point.x, point.y), bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)


class WindowControls:
    def __init__(self, windows, config, path):
        self.windows = windows
        self.config = config
        self.path = path
        self.drag = None
        self.dirty = False

    def persist(self):
        for (window, _, _), item in zip(self.windows, self.config["windows"]):
            item["x"], item["y"] = window.position
        save_config(self.path, self.config)

    def finish_drag(self):
        if self.drag is not None:
            self.drag = None
            self.dirty = True
            self.persist()

    def handle(self, event):
        target = getattr(event, "window", None)
        target_id = getattr(target, "id", target)
        index = next((i for i, (w, _, _) in enumerate(self.windows) if w.id == target_id), None)
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.finish_drag()
        elif index is not None and event.type == pygame.MOUSEBUTTONDOWN:
            window, renderer, rotation = self.windows[index]
            if event.button == 1:
                mouse = desktop_mouse()
                origin = mouse[0] if mouse else None
                self.drag = (index, origin, window.position, event.pos)
            elif event.button == 3:
                self.finish_drag()
                rotation = (rotation + 90) % 360
                position = window.position
                window.size = (HEIGHT, WIDTH) if rotation in (90, 270) else (WIDTH, HEIGHT)
                window.position = position
                self.windows[index] = (window, renderer, rotation)
                self.config["windows"][index]["rotation"] = rotation
                self.dirty = True
                self.persist()
        elif event.type == pygame.MOUSEMOTION and self.drag is not None:
            drag_index, origin, _, anchor = self.drag
            if origin is None and index == drag_index:
                window = self.windows[index][0]
                x, y = window.position
                window.position = (x + event.pos[0] - anchor[0], y + event.pos[1] - anchor[1])

    def update_drag(self):
        if self.drag is None:
            return
        index, origin, position, _ = self.drag
        mouse = desktop_mouse()
        if origin is not None and mouse is not None:
            (x, y), pressed = mouse
            self.windows[index][0].position = (position[0] + x - origin[0], position[1] + y - origin[1])
            if not pressed:
                self.finish_drag()


def load_config(path):
    with path.open(encoding="utf-8") as source:
        config = json.load(source)
    if not isinstance(config.get("race_message", "мир гонок"), str):
        raise ValueError("race_message должен быть строкой")
    for key, default in RACE_DEFAULTS.items():
        value = config.get(key, default)
        if key in ("car_y", "lights_x", "lights_y", "lights_spacing", "lights_radius",
                   "lights_box_padding", "race_message_font_size", "race_message_padding_x",
                   "race_message_background_alpha", "race_message_car_gap"):
            if type(value) is not int:
                raise ValueError(f"{key} должен быть целым числом")
        elif type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{key} должен быть конечным числом")
        if key in ("car_speed", "lights_spacing", "lights_radius", "lights_step_seconds",
                   "race_message_font_size"):
            if value <= 0:
                raise ValueError(f"{key} должен быть больше нуля")
        elif key not in ("car_y", "lights_x", "lights_y") and value < 0:
            raise ValueError(f"{key} не может быть отрицательным")
    if config.get("race_message_padding_x", 12) > (WIDTH - 9) // 2:
        raise ValueError("race_message_padding_x должен быть не больше 115")
    if config.get("race_message_background_alpha", 120) > 255:
        raise ValueError("race_message_background_alpha должен быть от 0 до 255")
    for prefix in ("car_interval", "lights_hold"):
        if config.get(prefix + "_min", RACE_DEFAULTS[prefix + "_min"]) > config.get(
                prefix + "_max", RACE_DEFAULTS[prefix + "_max"]):
            raise ValueError(f"{prefix}_min не может быть больше {prefix}_max")
    if type(config.get("car_count", 5)) is not int or config.get("car_count", 5) < 1:
        raise ValueError("car_count должен быть положительным целым числом")
    if type(config.get("car_mirror", True)) is not bool:
        raise ValueError("car_mirror должен быть true или false")
    if not isinstance(config.get("car_sprite_path", "f1_red_20px.png"), str) or not config.get(
            "car_sprite_path", "f1_red_20px.png").strip():
        raise ValueError("car_sprite_path должен содержать непустой путь")
    for key in ("text_x", "text_y"):
        if key in config and type(config[key]) is not int:
            raise ValueError(f"{key} должен быть целым числом")
    for key, default in (("background_path", "racing_flag_240x80.gif"),
                         ("race_background_path", "sky_clouds_240x80.gif")):
        background_path = config.get(key, default)
        if not isinstance(background_path, str) or not background_path.strip():
            raise ValueError(f"{key} должен содержать непустой путь к фону")
    padding = config.get("text_dimming_padding", 20)
    if type(padding) is not int or not 0 <= padding <= max(WIDTH, HEIGHT):
        raise ValueError("text_dimming_padding должен быть целым числом от 0 до 240")
    intensity = config.get("text_dimming_intensity", 50)
    if type(intensity) is not int or not 0 <= intensity <= 100:
        raise ValueError("text_dimming_intensity должен быть целым числом от 0 до 100")
    for key, default in (("text_color", [255, 0, 0]), ("outline_color", [0, 0, 0]),
                         ("race_message_color", [255, 165, 0])):
        color = config.get(key, default)
        if (not isinstance(color, list) or len(color) != 3
                or any(type(channel) is not int or not 0 <= channel <= 255 for channel in color)):
            raise ValueError(f"{key} должен содержать три целых числа RGB от 0 до 255")
    windows = config.get("windows")
    if not isinstance(windows, list) or not windows:
        raise ValueError("В конфиге требуется хотя бы одно окно в списке windows")
    for index, item in enumerate(windows, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Окно {index}: требуется объект")
        for key in ("x", "y", "rotation"):
            if type(item.get(key)) is not int:
                raise ValueError(f"Окно {index}: {key} должно быть целым числом")
        if item["rotation"] not in (0, 90, 180, 270):
            raise ValueError(f"Окно {index}: rotation должно быть 0, 90, 180 или 270")
    return config


def load_background(path):
    frames = []
    frame_ends = []
    elapsed = 0
    with Image.open(path) as animation:
        for index in range(animation.n_frames):
            animation.seek(index)
            rgba = animation.convert("RGBA")
            frame = pygame.image.frombytes(rgba.tobytes(), rgba.size, "RGBA")
            frame = pygame.transform.smoothscale(frame, (WIDTH, HEIGHT))
            frames.append(frame)
            elapsed += max(1, animation.info.get("duration", 100))
            frame_ends.append(elapsed)
    return frames, frame_ends


@lru_cache(maxsize=4)
def text_dimming(value, font, padding, intensity=50, text_position=None):
    glyphs = font.render(value, True, (255, 255, 255))
    mask_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    position = text_position if text_position is not None else glyphs.get_rect(
        center=(WIDTH // 2, HEIGHT // 2)).topleft
    mask_surface.blit(glyphs, position)
    mask = Image.frombytes("RGBA", (WIDTH, HEIGHT),
                           pygame.image.tobytes(mask_surface, "RGBA")).getchannel("A")
    if padding:
        mask = mask.filter(ImageFilter.MaxFilter(padding * 2 + 1))
    mask = mask.point(lambda alpha: round(alpha * intensity / 100))
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    overlay.putalpha(mask)
    return pygame.image.frombytes(overlay.tobytes(), overlay.size, "RGBA")


def clock_surface(value, font, background, text_color=(255, 0, 0), outline_color=(0, 0, 0),
                  dimming_padding=20, dimming_intensity=50, text_position=None):
    surface = background.copy()
    surface.blit(text_dimming(value, font, dimming_padding, dimming_intensity,
                              text_position), (0, 0))
    text = font.render(value, True, text_color)
    shadow = font.render(value, True, outline_color)
    position = text.get_rect(center=(WIDTH // 2, HEIGHT // 2))
    if text_position is not None:
        position.topleft = text_position
    for dx, dy in ((-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0),
                   (-1, 1), (0, 1), (1, 1)):
        surface.blit(shadow, position.move(dx, dy))
    surface.blit(text, position)
    return surface


def draw_coordinates(surface, window, cursor, font):
    x, y = window.position
    lines = [font.render(f"X: {x}", True, (255, 255, 0)),
             font.render(f"Y: {y}", True, (255, 255, 0))]
    width = max(line.get_width() for line in lines) + 8
    height = font.get_linesize() * 2 + 6
    left = max(0, min(cursor[0] + 12, surface.get_width() - width))
    top = max(0, min(cursor[1] + 12, surface.get_height() - height))
    pygame.draw.rect(surface, (30, 30, 30), (left, top, width, height))
    for index, line in enumerate(lines):
        surface.blit(line, (left + 4, top + 3 + index * font.get_linesize()))


class RaceAnimation:
    def __init__(self, sprite_path, count, mirror, now, rng=None, settings=None):
        self.settings = {**RACE_DEFAULTS, **(settings or {})}
        self.rng = rng or random.Random()
        self.sprite = pygame.image.load(str(sprite_path))
        if mirror:
            self.sprite = pygame.transform.flip(self.sprite, True, False)
        font = pygame.font.SysFont("Arial", self.settings["race_message_font_size"], bold=True)
        self.message_surface = font.render(self.settings.get("race_message", "мир гонок"),
                                           True, self.settings.get("race_message_color", [255, 165, 0]))
        padding = self.settings["race_message_padding_x"]
        max_text_width = WIDTH - 8 - padding * 2
        if self.message_surface.get_width() > max_text_width:
            self.message_surface = pygame.transform.smoothscale(
                self.message_surface, (max_text_width, self.message_surface.get_height()))
        padded_text = pygame.Surface((self.message_surface.get_width() + padding * 2,
                                      self.message_surface.get_height()), pygame.SRCALPHA)
        padded_text.blit(self.message_surface, (padding, 0))
        self.message_surface = padded_text
        self.message_target = self.message_surface.get_rect(center=(WIDTH // 2,
            self.settings["car_y"] + self.sprite.get_height() // 2))
        self.message_target.clamp_ip(pygame.Rect(0, 0, WIDTH, HEIGHT))
        self.message_backing = pygame.Surface(self.message_surface.get_size(), pygame.SRCALPHA)
        self.message_backing.fill((0, 0, 0, self.settings["race_message_background_alpha"]))
        self.count = count
        self.reset(now)

    def colored_sprite(self, color):
        sprite = self.sprite.copy()
        # Replace only red paint, preserving shading, other details and alpha.
        for x in range(sprite.get_width()):
            for y in range(sprite.get_height()):
                r, g, b, a = sprite.get_at((x, y))
                if r > max(g, b) * 1.3 and r > 40:
                    base = max(g, b)
                    sprite.set_at((x, y), (
                        *(round(base + (r - base) * channel / 255) for channel in color), a))
        return sprite

    def reset(self, now):
        self.started = now
        settings = self.settings
        self.first_light = now + settings["lights_box_delay_seconds"]
        self.lights_out = self.first_light + 4 * settings["lights_step_seconds"] + self.rng.uniform(
            settings["lights_hold_min"], settings["lights_hold_max"])
        self.boxes_out = self.lights_out + settings["lights_box_delay_seconds"]
        red_index = self.rng.randrange(self.count)
        self.cars = []
        departure = self.boxes_out
        for index in range(self.count):
            if index:
                departure += self.rng.uniform(settings["car_interval_min"],
                                              settings["car_interval_max"])
            color = pygame.Color(255, 0, 0)
            if index != red_index:
                color.hsva = (self.rng.uniform(15, 345), 85, 100, 100)
            sprite = self.sprite if index == red_index else self.colored_sprite(color[:3])
            self.cars.append((departure, sprite))
        self.finished = departure + (WIDTH + self.sprite.get_width()) / settings["car_speed"]
        self.message_start = departure + (self.sprite.get_width()
            + settings["race_message_car_gap"]) / settings["car_speed"]
        self.message_arrived = self.message_start + (
            self.message_target.x + self.message_surface.get_width()) / settings["car_speed"]
        self.message_end = self.message_arrived + settings["race_message_seconds"]
        self.next_cycle = max(self.finished, self.message_end) + settings["race_pause_seconds"]

    def update(self, now):
        if now >= self.next_cycle:
            self.reset(now)

    def is_active(self, now):
        return now < max(self.finished, self.message_end)

    def message_position(self, now):
        position = self.message_target.copy()
        position.x = round(min(position.x, -self.message_surface.get_width()
                               + (now - self.message_start) * self.settings["car_speed"]))
        return position

    def draw(self, surface, now):
        self.update(now)
        if now < self.boxes_out:
            lit = (min(5, 1 + int((now - self.first_light) / self.settings["lights_step_seconds"]))
                   if self.first_light <= now < self.lights_out else 0)
            for index in range(5):
                center = (self.settings["lights_x"] + index * self.settings["lights_spacing"],
                          self.settings["lights_y"])
                radius = self.settings["lights_radius"]
                half_size = radius + self.settings["lights_box_padding"]
                # Keep the entire housing visible, moving the circle with it.
                center = (max(half_size, min(center[0], WIDTH - half_size)),
                          max(half_size, min(center[1], HEIGHT - half_size)))
                pygame.draw.rect(surface, (15, 15, 15),
                                 (center[0] - half_size, center[1] - half_size,
                                  half_size * 2, half_size * 2))
                pygame.draw.circle(surface, (255, 0, 0) if index < lit else (30, 0, 0),
                                   center, radius)
        elif now < self.finished:
            for departure, sprite in self.cars:
                x = -sprite.get_width() + (now - departure) * self.settings["car_speed"]
                if departure <= now and x < WIDTH:
                    surface.blit(sprite, (round(x), self.settings["car_y"]))
        if self.message_start <= now < self.message_end:
            position = self.message_position(now)
            surface.blit(self.message_backing, position)
            surface.blit(self.message_surface, position)


def run(config, config_path=None):
    config_path = config_path or Path(__file__).with_name("clock_config.json")
    pygame.init()
    windows = []
    try:
        background_animations = {}
        for active, key, default in (
                (False, "background_path", "racing_flag_240x80.gif"),
                (True, "race_background_path", "sky_clouds_240x80.gif")):
            background_path = Path(config.get(key, default))
            if not background_path.is_absolute():
                background_path = config_path.parent / background_path
            background_animations[active] = load_background(background_path)
        animation_start = pygame.time.get_ticks()
        sprite_path = Path(config.get("car_sprite_path", "f1_red_20px.png"))
        if not sprite_path.is_absolute():
            sprite_path = config_path.parent / sprite_path
        race = RaceAnimation(sprite_path, config.get("car_count", 5),
                             config.get("car_mirror", True), animation_start / 1000,
                             settings=config)
        for index, item in enumerate(config["windows"], 1):
            rotation = item["rotation"]
            size = (HEIGHT, WIDTH) if rotation in (90, 270) else (WIDTH, HEIGHT)
            window = Window(
                f"Clock {index}", size=size, position=(item["x"], item["y"]),
                borderless=True,
            )
            windows.append((window, Renderer(window), rotation))

        # Fit the widest possible time into the logical clock canvas.
        font_size = 80
        font = pygame.font.SysFont("Consolas", font_size)
        while font.size("88:88:88")[0] > WIDTH - 16 or font.get_linesize() > HEIGHT - 8:
            font_size -= 1
            font = pygame.font.SysFont("Consolas", font_size)

        timer = pygame.time.Clock()
        centered_position = font.render("88:88:88", True, (255, 255, 255)).get_rect(
            center=(WIDTH // 2, HEIGHT // 2)).topleft
        text_position = (config.get("text_x", centered_position[0]),
                         config.get("text_y", centered_position[1]))
        coordinates_font = pygame.font.SysFont("Consolas", 12)
        previous = None
        textures = []
        controls = WindowControls(windows, config, config_path)
        running = True
        while running:
            for event in pygame.event.get():
                controls.handle(event)
                if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
            controls.update_drag()
            if not running:
                controls.finish_drag()
                break

            value = datetime.now().strftime("%H:%M:%S")
            now = pygame.time.get_ticks() / 1000
            race.update(now)
            active = race.is_active(now)
            backgrounds, frame_ends = background_animations[active]
            phase_start = race.started if active else race.message_end
            elapsed = max(0, round((now - phase_start) * 1000)) % frame_ends[-1]
            background_index = bisect_right(frame_ends, elapsed)
            current = (value, active, background_index, now)
            if current != previous or controls.dirty or controls.drag is not None:
                surface = clock_surface(
                    value, font, backgrounds[background_index],
                    config.get("text_color", [255, 0, 0]),
                    config.get("outline_color", [0, 0, 0]),
                    config.get("text_dimming_padding", 20),
                    config.get("text_dimming_intensity", 50),
                    text_position,
                )
                race.draw(surface, now)
                textures = []
                for index, (window, renderer, rotation) in enumerate(windows):
                    frame = pygame.transform.rotate(surface, -rotation)
                    if controls.drag is not None and controls.drag[0] == index:
                        mouse = desktop_mouse()
                        wx, wy = window.position
                        cursor = (mouse[0][0] - wx, mouse[0][1] - wy) if mouse else controls.drag[3]
                        draw_coordinates(frame, window, cursor, coordinates_font)
                    textures.append(Texture.from_surface(renderer, frame))
                previous = current
                controls.dirty = False
            for (_, renderer, _), texture in zip(windows, textures):
                renderer.clear()
                texture.draw()
                renderer.present()
            timer.tick(30)
    finally:
        textures = []
        for window, _, _ in reversed(windows):
            window.destroy()
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description="Часы в независимых окнах pygame")
    parser.add_argument(
        "--config", type=Path, default=Path(__file__).with_name("clock_config.json"),
        help="Путь к JSON-конфигу",
    )
    args = parser.parse_args()
    try:
        config = load_config(args.config)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    run(config, args.config)


if __name__ == "__main__":
    main()
