from __future__ import annotations

import math
import time

import pygame

from cub3d.raycast import (
    camera_x,
    cast_ray,
    project_sprite,
    ray_direction,
    shade_factor,
    strip_bounds,
    texture_column,
)
from cub3d.scene import Scene

MOVE_SPEED: float = 3.0
ROT_SPEED: float = 2.2
MOUSE_SENSITIVITY: float = 0.0025


class Renderer:
    """Отрисовывает кадр сцены с текстурами, затенением, спрайтами и мини-картой."""

    def __init__(
        self,
        scene: Scene,
        width: int = 960,
        height: int = 600,
        column_width: int = 1,
        show_minimap: bool = True,
        enable_shading: bool = True,
    ) -> None:
        self.scene = scene
        self.width = width
        self.height = height
        self.column_width = column_width
        self.show_minimap = show_minimap
        self.enable_shading = enable_shading

        self._raw_textures: dict[str, pygame.Surface] = {
            "NO": pygame.image.load(str(scene.textures.north)),
            "SO": pygame.image.load(str(scene.textures.south)),
            "WE": pygame.image.load(str(scene.textures.west)),
            "EA": pygame.image.load(str(scene.textures.east)),
        }
        if scene.textures.door is not None:
            self._raw_textures["DO"] = pygame.image.load(str(scene.textures.door))

        self._raw_sprite: pygame.Surface | None = (
            pygame.image.load(str(scene.textures.sprite))
            if scene.textures.sprite is not None
            else None
        )
        self._columns: dict[str, list[pygame.Surface]] = self._slice_all()
        self._sprite_columns: list[pygame.Surface] = self._slice_sprite()

    def _slice_all(self) -> dict[str, list[pygame.Surface]]:
        """Нарезает каждую текстуру стен и двери на полосы шириной 1 пиксель."""
        sliced: dict[str, list[pygame.Surface]] = {}
        for key, surf in self._raw_textures.items():
            tex_w, tex_h = surf.get_size()
            sliced[key] = [
                surf.subsurface(pygame.Rect(x, 0, 1, tex_h)) for x in range(tex_w)
            ]
        return sliced

    def _slice_sprite(self) -> list[pygame.Surface]:
        """Нарезает текстуру спрайта с прозрачностью на полосы шириной 1 пиксель."""
        if self._raw_sprite is None:
            return []
        tex_w, tex_h = self._raw_sprite.get_size()
        return [
            self._raw_sprite.subsurface(pygame.Rect(x, 0, 1, tex_h))
            for x in range(tex_w)
        ]

    def prepare_display(self) -> None:
        """Конвертирует текстуры под формат экрана для ускорения отрисовки."""
        self._raw_textures = {
            key: surf.convert() for key, surf in self._raw_textures.items()
        }
        if self._raw_sprite is not None:
            self._raw_sprite = self._raw_sprite.convert_alpha()
        self._columns = self._slice_all()
        self._sprite_columns = self._slice_sprite()

    def render(self, surface: pygame.Surface) -> None:
        """Рисует потолок, пол, стены, двери, спрайты и мини-карту."""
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
        shading = self.enable_shading
        z_buffer: list[float] = [math.inf] * width

        for x in range(0, width, col_w):
            cam_x = camera_x(x, width)
            ray_x, ray_y = ray_direction(player, cam_x)
            hit = cast_ray(game_map, player, ray_x, ray_y)

            end_x = min(x + col_w, width)
            for zx in range(x, end_x):
                z_buffer[zx] = hit.distance

            line_height, draw_top, draw_bottom = strip_bounds(hit.distance, height)
            strip_h = draw_bottom - draw_top
            if strip_h <= 0:
                continue

            tex_key = "DO" if hit.cell == "D" and "DO" in columns else hit.facing
            tex_cols = columns[tex_key]
            tex_w = len(tex_cols)
            tex_x = texture_column(hit.wall_x, hit.side, ray_x, ray_y, tex_w)
            column = tex_cols[tex_x]

            if line_height > height:
                tex_h = column.get_height()
                raw_top = (height - line_height) // 2
                src_y = max(0, min(tex_h - 1, int((-raw_top) * tex_h / line_height)))
                src_h = max(1, min(tex_h - src_y, round(height * tex_h / line_height)))
                column = column.subsurface(pygame.Rect(0, src_y, 1, src_h))

            scaled = scale(column, (end_x - x, strip_h))
            if shading:
                lvl = int(255 * shade_factor(hit.distance, hit.side))
                scaled.fill((lvl, lvl, lvl), special_flags=pygame.BLEND_MULT)
            blit(scaled, (x, draw_top))

        if self._sprite_columns and game_map.sprites:
            self._render_sprites(surface, z_buffer)
        if self.show_minimap:
            self._render_minimap(surface)

    def _render_sprites(self, surface: pygame.Surface, z_buffer: list[float]) -> None:
        """Отрисовывает спрайты от дальних к ближним с проверкой z-буфера стен."""
        player = self.scene.player
        sprite_cols = self._sprite_columns
        tex_w = len(sprite_cols)
        tex_h = sprite_cols[0].get_height()
        scale = pygame.transform.scale
        blit = surface.blit
        col_w = self.column_width
        shading = self.enable_shading

        ordered = sorted(
            self.scene.game_map.sprites,
            key=lambda pos: (pos[0] - player.x) ** 2 + (pos[1] - player.y) ** 2,
            reverse=True,
        )

        for sx, sy in ordered:
            proj = project_sprite(player, sx, sy, self.width, self.height)
            if proj is None:
                continue

            strip_h = proj.draw_bottom - proj.draw_top
            start_x = proj.screen_x - proj.size // 2
            crop = proj.size > self.height
            src_y = 0
            src_h = tex_h
            if crop:
                raw_top = (self.height - proj.size) // 2
                src_y = max(0, min(tex_h - 1, int((-raw_top) * tex_h / proj.size)))
                src_h = max(
                    1, min(tex_h - src_y, round(self.height * tex_h / proj.size))
                )

            lvl = int(255 * shade_factor(proj.depth, side=0)) if shading else 255

            for x in range(proj.draw_left, proj.draw_right, col_w):
                if proj.depth >= z_buffer[x]:
                    continue
                tex_x = int((x - start_x) * tex_w / proj.size)
                tex_x = min(max(tex_x, 0), tex_w - 1)
                column = sprite_cols[tex_x]
                if crop:
                    column = column.subsurface(pygame.Rect(0, src_y, 1, src_h))
                strip_w = min(col_w, proj.draw_right - x)
                scaled = scale(column, (strip_w, strip_h))
                if shading:
                    scaled.fill(
                        (lvl, lvl, lvl, 255),
                        special_flags=pygame.BLEND_RGBA_MULT,
                    )
                blit(scaled, (x, proj.draw_top))

    def _render_minimap(self, surface: pygame.Surface) -> None:
        """Рисует мини-карту в левом верхнем углу: стены, двери, игрок и поле зрения."""
        game_map = self.scene.game_map
        player = self.scene.player

        max_w = int(self.width * 0.28)
        max_h = int(self.height * 0.28)
        cell_px = max(
            3,
            min(
                14,
                max_w // max(1, game_map.width),
                max_h // max(1, game_map.height),
            ),
        )
        pad = 12
        map_px_w = game_map.width * cell_px
        map_px_h = game_map.height * cell_px

        bg_rect = pygame.Rect(pad - 2, pad - 2, map_px_w + 4, map_px_h + 4)
        pygame.draw.rect(surface, (42, 54, 72), bg_rect)
        pygame.draw.rect(surface, (185, 200, 218), bg_rect, 1)

        gap = 1 if cell_px >= 5 else 0
        for row in range(game_map.height):
            for col in range(game_map.width):
                ch = game_map.grid[row][col]
                rect = pygame.Rect(
                    pad + col * cell_px,
                    pad + row * cell_px,
                    cell_px - gap,
                    cell_px - gap,
                )
                if ch == "1":
                    pygame.draw.rect(surface, (210, 218, 228), rect)
                elif ch == "D":
                    if game_map.is_door_open(col, row):
                        pygame.draw.rect(surface, (95, 170, 120), rect, 1)
                    else:
                        pygame.draw.rect(surface, (185, 118, 62), rect)

        for sx, sy in game_map.sprites:
            pygame.draw.circle(
                surface,
                (235, 190, 75),
                (int(pad + sx * cell_px), int(pad + sy * cell_px)),
                max(2, cell_px // 4),
            )

        px = pad + player.x * cell_px
        py = pad + player.y * cell_px

        # Границы поля зрения (левый и правый крайние лучи)
        for cam in (-1.0, 1.0):
            rx, ry = ray_direction(player, cam)
            hit = cast_ray(game_map, player, rx, ry)
            end_x = pad + (player.x + rx * hit.distance) * cell_px
            end_y = pad + (player.y + ry * hit.distance) * cell_px
            pygame.draw.line(surface, (115, 180, 250), (px, py), (end_x, end_y), 1)

        pygame.draw.circle(
            surface,
            (235, 95, 85),
            (int(px), int(py)),
            max(2, cell_px // 3),
        )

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
        """Запускает окно, захват мыши, обработку клавиш и цикл отрисовки."""
        pygame.init()
        try:
            screen = pygame.display.set_mode((self.width, self.height))
            self.renderer.prepare_display()
            pygame.display.set_caption(f"cub3D — {self.title}")

            mouse_grabbed = True
            pygame.event.set_grab(True)
            pygame.mouse.set_visible(False)
            pygame.mouse.get_rel()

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
                    elif event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_m:
                            self.renderer.show_minimap = not self.renderer.show_minimap
                        elif event.key == pygame.K_f:
                            self.renderer.enable_shading = (
                                not self.renderer.enable_shading
                            )
                        elif event.key == pygame.K_e:
                            self.scene.game_map.toggle_door_in_front(self.scene.player)
                        elif event.key == pygame.K_TAB:
                            mouse_grabbed = not mouse_grabbed
                            pygame.event.set_grab(mouse_grabbed)
                            pygame.mouse.set_visible(not mouse_grabbed)
                    elif event.type == pygame.MOUSEMOTION and mouse_grabbed:
                        rel_x = event.rel[0]
                        if rel_x != 0:
                            self.scene.player.rotate(rel_x * MOUSE_SENSITIVITY)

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
            pygame.event.set_grab(False)
            pygame.mouse.set_visible(True)
            pygame.quit()
