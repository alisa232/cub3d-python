from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

FOV_DEGREES: float = 66.0
PLANE_LENGTH: float = math.tan(math.radians(FOV_DEGREES) / 2.0)

Color = tuple[int, int, int]


class CubError(Exception):
    """Базовое исключение для ошибок cub3D."""


class SceneFormatError(CubError):
    """Ошибка формата файла сцены .cub."""


@dataclass(frozen=True)
class Textures:
    """Пути к файлам текстур сцены."""

    north: Path
    south: Path
    west: Path
    east: Path
    door: Path | None = None
    sprite: Path | None = None


@dataclass
class Player:
    """Состояние игрока: позиция, направление взгляда и плоскость камеры."""

    x: float
    y: float
    dir_x: float
    dir_y: float
    plane_x: float
    plane_y: float

    @classmethod
    def from_spawn(cls, col: int, row: int, facing: str) -> Player:
        """Создаёт игрока в центре клетки (col, row) с заданным направлением."""
        directions: dict[str, tuple[float, float]] = {
            "N": (0.0, -1.0),
            "S": (0.0, 1.0),
            "E": (1.0, 0.0),
            "W": (-1.0, 0.0),
        }
        if facing not in directions:
            raise SceneFormatError(f"неизвестное направление игрока: '{facing}'")
        dir_x, dir_y = directions[facing]
        # Плоскость камеры — вектор взгляда, повёрнутый на 90° вправо (ось Y вниз)
        plane_x = -dir_y * PLANE_LENGTH
        plane_y = dir_x * PLANE_LENGTH
        return cls(
            x=col + 0.5,
            y=row + 0.5,
            dir_x=dir_x,
            dir_y=dir_y,
            plane_x=plane_x,
            plane_y=plane_y,
        )

    def rotate(self, angle: float) -> None:
        """Поворачивает вектор взгляда и плоскость камеры на угол angle (в радианах)."""
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)

        old_dir_x = self.dir_x
        self.dir_x = old_dir_x * cos_a - self.dir_y * sin_a
        self.dir_y = old_dir_x * sin_a + self.dir_y * cos_a

        old_plane_x = self.plane_x
        self.plane_x = old_plane_x * cos_a - self.plane_y * sin_a
        self.plane_y = old_plane_x * sin_a + self.plane_y * cos_a

    def move(
        self,
        game_map: Map,
        forward: float,
        strafe: float,
        dt: float,
        speed: float = 3.0,
        margin: float = 0.2,
    ) -> None:
        """Двигает игрока с учётом dt и скольжением вдоль стен (оси проверяются отдельно)."""
        right_x = -self.dir_y
        right_y = self.dir_x

        dx = (self.dir_x * forward + right_x * strafe) * speed * dt
        dy = (self.dir_y * forward + right_y * strafe) * speed * dt

        if dx != 0.0:
            new_x = self.x + dx
            offset_x = margin if dx > 0 else -margin
            if game_map.is_walkable(math.floor(new_x + offset_x), math.floor(self.y)):
                self.x = new_x

        if dy != 0.0:
            new_y = self.y + dy
            offset_y = margin if dy > 0 else -margin
            if game_map.is_walkable(math.floor(self.x), math.floor(new_y + offset_y)):
                self.y = new_y


class Map:
    """Двумерная карта клеток лабиринта."""

    def __init__(self, grid: list[list[str]]) -> None:
        self.grid: list[list[str]] = grid
        self.height: int = len(grid)
        self.width: int = len(grid[0]) if grid else 0

    def cell(self, x: int, y: int) -> str:
        """Возвращает символ клетки или пробел за пределами карты."""
        if 0 <= y < self.height and 0 <= x < self.width:
            return self.grid[y][x]
        return " "

    def is_blocking(self, x: int, y: int) -> bool:
        """Проверяет, блокирует ли клетка луч и движение игрока."""
        return self.cell(x, y) in ("1", "D", " ")

    def is_walkable(self, x: int, y: int) -> bool:
        """Проверяет, может ли игрок находиться в этой клетке."""
        return not self.is_blocking(x, y)


@dataclass
class Scene:
    """Полное описание загруженной сцены."""

    textures: Textures
    floor_color: Color
    ceiling_color: Color
    game_map: Map
    player: Player
