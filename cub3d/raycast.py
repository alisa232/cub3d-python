from __future__ import annotations

import math
from dataclasses import dataclass

from cub3d.scene import CubError, Map, Player


@dataclass(frozen=True)
class RayHit:
    """Результат броска одного луча алгоритмом DDA."""

    distance: float
    side: int  # 0 — вертикальная граница (WE/EA), 1 — горизонтальная (NO/SO)
    facing: str  # "NO", "SO", "WE" или "EA"
    wall_x: float  # 0..1 — в какую точку по ширине стены попал луч
    map_x: int
    map_y: int
    cell: str


@dataclass(frozen=True)
class SpriteProjection:
    """Параметры проекции спрайта на экран."""

    depth: float
    screen_x: int
    size: int
    draw_top: int
    draw_bottom: int
    draw_left: int
    draw_right: int


def camera_x(screen_x: int, screen_width: int) -> float:
    """Переводит номер столбца экрана (0..W-1) в координату камеры (-1..+1)."""
    return 2.0 * screen_x / screen_width - 1.0


def ray_direction(player: Player, cam_x: float) -> tuple[float, float]:
    """Вычисляет вектор направления луча для заданной точки на плоскости камеры."""
    return (
        player.dir_x + player.plane_x * cam_x,
        player.dir_y + player.plane_y * cam_x,
    )


def wall_facing(side: int, ray_x: float, ray_y: float) -> str:
    """Определяет сторону света стены по пересечённой границе и направлению луча."""
    if side == 0:
        return "EA" if ray_x > 0 else "WE"
    return "SO" if ray_y > 0 else "NO"


def texture_column(
    wall_x: float,
    side: int,
    ray_x: float,
    ray_y: float,
    tex_size: int = 64,
) -> int:
    """Вычисляет номер столбца текстуры (0..63) с учётом зеркального отражения."""
    tex_x = int(wall_x * tex_size)
    tex_x = min(max(tex_x, 0), tex_size - 1)
    if (side == 0 and ray_x < 0) or (side == 1 and ray_y > 0):
        tex_x = tex_size - 1 - tex_x
    return tex_x


def strip_bounds(distance: float, screen_height: int) -> tuple[int, int, int]:
    """Возвращает (полная_высота, верх_на_экране, низ_на_экране) для полосы стены."""
    safe_dist = max(distance, 1e-6)
    line_height = max(1, int(screen_height / safe_dist))
    raw_top = (screen_height - line_height) // 2
    raw_bottom = raw_top + line_height
    draw_top = max(0, raw_top)
    draw_bottom = min(screen_height, raw_bottom)
    return line_height, draw_top, draw_bottom


def shade_factor(distance: float, side: int = 0) -> float:
    """Вычисляет коэффициент яркости (0..1) с затуханием по расстоянию и грани."""
    brightness = 1.0 / (1.0 + 0.12 * max(distance, 0.0))
    if side == 1:
        brightness *= 0.82
    return max(0.15, min(1.0, brightness))


def project_sprite(
    player: Player,
    sprite_x: float,
    sprite_y: float,
    screen_width: int,
    screen_height: int,
) -> SpriteProjection | None:
    """Проецирует спрайт в координаты экрана обратным преобразованием камеры."""
    sx = sprite_x - player.x
    sy = sprite_y - player.y
    det = player.plane_x * player.dir_y - player.dir_x * player.plane_y
    if abs(det) < 1e-9:
        return None

    depth = (-player.plane_y * sx + player.plane_x * sy) / det
    if depth <= 0.15:
        return None

    tx = (player.dir_y * sx - player.dir_x * sy) / det
    screen_x = int((screen_width / 2.0) * (1.0 + tx / depth))
    size = max(1, int(screen_height / depth))

    draw_top = max(0, (screen_height - size) // 2)
    draw_bottom = min(screen_height, (screen_height + size) // 2)
    draw_left = max(0, screen_x - size // 2)
    draw_right = min(screen_width, screen_x + size // 2)
    if draw_left >= draw_right or draw_top >= draw_bottom:
        return None

    return SpriteProjection(
        depth=depth,
        screen_x=screen_x,
        size=size,
        draw_top=draw_top,
        draw_bottom=draw_bottom,
        draw_left=draw_left,
        draw_right=draw_right,
    )


def cast_ray(
    game_map: Map,
    player: Player,
    ray_x: float,
    ray_y: float,
) -> RayHit:
    """Запускает луч из позиции игрока и ищет ближайшую стену алгоритмом DDA."""
    map_x = math.floor(player.x)
    map_y = math.floor(player.y)

    delta_x = abs(1.0 / ray_x) if ray_x != 0.0 else math.inf
    delta_y = abs(1.0 / ray_y) if ray_y != 0.0 else math.inf

    if ray_x < 0:
        step_x = -1
        side_x = (player.x - map_x) * delta_x
    else:
        step_x = 1
        side_x = (map_x + 1.0 - player.x) * delta_x

    if ray_y < 0:
        step_y = -1
        side_y = (player.y - map_y) * delta_y
    else:
        step_y = 1
        side_y = (map_y + 1.0 - player.y) * delta_y

    side = 0
    max_steps = 2 * (game_map.width + game_map.height) + 1
    hit_cell = " "
    found = False

    for _ in range(max_steps):
        if side_x < side_y:
            side_x += delta_x
            map_x += step_x
            side = 0
        else:
            side_y += delta_y
            map_y += step_y
            side = 1

        if game_map.is_blocking(map_x, map_y):
            hit_cell = game_map.cell(map_x, map_y)
            found = True
            break

    if not found:
        raise CubError("луч не встретил стену: карта не замкнута")

    distance = (side_x - delta_x) if side == 0 else (side_y - delta_y)
    hit_pos = player.y + distance * ray_y if side == 0 else player.x + distance * ray_x
    wall_x = hit_pos - math.floor(hit_pos)

    return RayHit(
        distance=distance,
        side=side,
        facing=wall_facing(side, ray_x, ray_y),
        wall_x=wall_x,
        map_x=map_x,
        map_y=map_y,
        cell=hit_cell,
    )
