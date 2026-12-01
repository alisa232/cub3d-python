from __future__ import annotations

import time

import pygame

from cub3d.raycast import (
    camera_x,
    cast_ray,
    ray_direction,
    strip_bounds,
    texture_column,
)
from cub3d.scene import Scene

MOVE_SPEED: float = 3.0
ROT_SPEED: float = 2.2


class Renderer:
    """Отрисовывает кадр сцены с текстурами стен на поверхность pygame."""

    def __init__(
        self,
        scene: Scene,
        width: int = 960,
        height: int = 600,
        column_width: int = 1,
    ) -> None:
        self.scene = scene
        self.width = width
        self.height = height
        self.column_width = column_width
        self._raw_textures: dict[str, pygame.Surface] = {
            "NO": pygame.image.load(str(scene.textures.north)),
            "SO": pygame.image.load(str(scene.textures.south)),
            "WE": pygame.image.load(str(scene.textures.west)),
            "EA": pygame.image.load(str(scene.textures.east)),
        }
        self._columns: dict[str, list[pygame.Surface]] = self._slice_all()

    def _slice_all(self) -> dict[str, list[pygame.Surface]]:
        """Нарезает каждую текстуру на вертикальные полосы шириной 1 пиксель."""
        sliced: dict[str, list[pygame.Surface]] = {}
        for key, surf in self._raw_textures.items():
            tex_w, tex_h = surf.get_size()
            sliced[key] = [
                surf.subsurface(pygame.Rect(x, 0, 1, tex_h)) for x in range(tex_w)
            ]
        return sliced

    def prepare_display(self) -> None:
        """Конвертирует текстуры под формат экрана для ускорения отрисовки."""
        self._raw_textures = {
            key: surf.convert() for key, surf in self._raw_textures.items()
        }
        self._columns = self._slice_all()

    def render(self, surface: pygame.Surface) -> None:
        """Рисует потолок, пол и текстурированные вертикальные полосы стен."""
        width = self.width
        height = self.height
        half_h = height // 2

        surface.fill(self.scene.ceiling_color, pygame.Rect(0, 0, width, half_h))
        surface.fill(
            self.scene.floor_color,
            pygame.Rect(0, half_h, width, height - half_h),
        )

        game_map = self.scene.game_map
        player = self.scene.player
        col_w = self.column_width
        columns = self._columns
        scale = pygame.transform.scale
        blit = surface.blit

        for x in range(0, width, col_w):
            cam_x = camera_x(x, width)
            ray_x, ray_y = ray_direction(player, cam_x)
            hit = cast_ray(game_map, player, ray_x, ray_y)
            line_height, draw_top, draw_bottom = strip_bounds(hit.distance, height)

            strip_h = draw_bottom - draw_top
            if strip_h <= 0:
                continue

            tex_cols = columns[hit.facing]
            tex_w = len(tex_cols)
            tex_x = texture_column(hit.wall_x, hit.side, ray_x, ray_y, tex_w)
            column = tex_cols[tex_x]

            if line_height > height:
                tex_h = column.get_height()
                raw_top = (height - line_height) // 2
                src_y = max(0, min(tex_h - 1, int((-raw_top) * tex_h / line_height)))
                src_h = max(1, min(tex_h - src_y, round(height * tex_h / line_height)))
                column = column.subsurface(pygame.Rect(0, src_y, 1, src_h))

            scaled = scale(column, (col_w, strip_h))
            blit(scaled, (x, draw_top))

    def render_headless(self) -> pygame.Surface:
        """Строит один кадр в памяти без создания окна (нужно для тестов)."""
        surface = pygame.Surface((self.width, self.height))
        self.render(surface)
        return surface


class App:
    """Главное окно приложения и игровой цикл."""

    def __init__(
        self,
        scene: Scene,
        title: str = "cub3D",
        width: int = 960,
        height: int = 600,
        column_width: int = 1,
    ) -> None:
        self.scene = scene
        self.title = title
        self.width = width
        self.height = height
        self.renderer = Renderer(
            scene=scene,
            width=width,
            height=height,
            column_width=column_width,
        )

    def run(self) -> None:
        """Запускает окно, обработку клавиш и цикл отрисовки."""
        pygame.init()
        try:
            screen = pygame.display.set_mode((self.width, self.height))
            self.renderer.prepare_display()
            pygame.display.set_caption(f"cub3D — {self.title}")
            clock = pygame.time.Clock()
            last_time = time.perf_counter()
            caption_timer = 0.0
            running = True

            while running:
                now = time.perf_counter()
                dt = min(now - last_time, 0.1)
                last_time = now

                for event in pygame.event.get():
                    if event.type == pygame.QUIT or (
                        event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE
                    ):
                        running = False

                keys = pygame.key.get_pressed()
                forward = (1.0 if keys[pygame.K_w] else 0.0) - (
                    1.0 if keys[pygame.K_s] else 0.0
                )
                strafe = (1.0 if keys[pygame.K_d] else 0.0) - (
                    1.0 if keys[pygame.K_a] else 0.0
                )
                turn = (1.0 if keys[pygame.K_RIGHT] else 0.0) - (
                    1.0 if keys[pygame.K_LEFT] else 0.0
                )

                if turn != 0.0:
                    self.scene.player.rotate(turn * ROT_SPEED * dt)
                if forward != 0.0 or strafe != 0.0:
                    self.scene.player.move(
                        self.scene.game_map,
                        forward=forward,
                        strafe=strafe,
                        dt=dt,
                        speed=MOVE_SPEED,
                    )

                self.renderer.render(screen)
                pygame.display.flip()
                clock.tick()

                caption_timer += dt
                if caption_timer >= 0.25:
                    fps = clock.get_fps()
                    pygame.display.set_caption(f"cub3D — {self.title} · {fps:.0f} FPS")
                    caption_timer = 0.0
        finally:
            pygame.quit()
