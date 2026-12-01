from __future__ import annotations

import time

import pygame

from cub3d.raycast import camera_x, cast_ray, ray_direction, strip_bounds
from cub3d.scene import Color, Scene

MOVE_SPEED: float = 3.0
ROT_SPEED: float = 2.2
WALL_COLOR_SIDE_0: Color = (115, 50, 45)  # вертикальные стены (темнее)
WALL_COLOR_SIDE_1: Color = (165, 75, 65)  # горизонтальные стены (светлее)


class Renderer:
    """Отрисовывает кадр сцены на переданную поверхность pygame."""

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

    def render(self, surface: pygame.Surface) -> None:
        """Рисует потолок, пол и вертикальные полосы стен."""
        half_h = self.height // 2
        surface.fill(self.scene.ceiling_color, pygame.Rect(0, 0, self.width, half_h))
        surface.fill(
            self.scene.floor_color,
            pygame.Rect(0, half_h, self.width, self.height - half_h),
        )

        game_map = self.scene.game_map
        player = self.scene.player
        width = self.width
        height = self.height
        col_w = self.column_width

        for x in range(0, width, col_w):
            cam_x = camera_x(x, width)
            ray_x, ray_y = ray_direction(player, cam_x)
            hit = cast_ray(game_map, player, ray_x, ray_y)
            _, draw_top, draw_bottom = strip_bounds(hit.distance, height)

            strip_h = draw_bottom - draw_top
            if strip_h > 0:
                color = WALL_COLOR_SIDE_0 if hit.side == 0 else WALL_COLOR_SIDE_1
                surface.fill(color, pygame.Rect(x, draw_top, col_w, strip_h))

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
                    if (
                        event.type == pygame.QUIT
                        or event.type == pygame.KEYDOWN
                        and event.key == pygame.K_ESCAPE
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
