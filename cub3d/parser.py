from __future__ import annotations

from pathlib import Path

from cub3d.scene import Color, Map, Player, Scene, SceneFormatError, Textures

REQUIRED_TEXTURES: frozenset[str] = frozenset({"NO", "SO", "WE", "EA"})
OPTIONAL_TEXTURES: frozenset[str] = frozenset({"DO", "SP"})
COLOR_KEYS: frozenset[str] = frozenset({"F", "C"})
HEADER_KEYS: frozenset[str] = REQUIRED_TEXTURES | OPTIONAL_TEXTURES | COLOR_KEYS
REQUIRED_KEYS: frozenset[str] = REQUIRED_TEXTURES | COLOR_KEYS

PLAYER_CHARS: frozenset[str] = frozenset({"N", "S", "E", "W"})
MAP_CHARS: frozenset[str] = frozenset({"0", "1", " ", "D", "X"}) | PLAYER_CHARS
WALKABLE_CHARS: frozenset[str] = frozenset({"0", "X", "D"})


def parse_color(raw: str) -> Color:
    """Разбирает строку вида '60,60,70' в кортеж (R, G, B)."""
    parts = raw.split(",")
    if len(parts) != 3:
        raise SceneFormatError(
            f"некорректный цвет '{raw}': ожидаются три числа через запятую"
        )
    values: list[int] = []
    for part in parts:
        token = part.strip()
        if not token or not token.isdigit():
            raise SceneFormatError(
                f"некорректная компонента цвета '{token}': ожидается целое 0..255"
            )
        num = int(token)
        if not 0 <= num <= 255:
            raise SceneFormatError(f"цвет {num} вне допустимого диапазона 0..255")
        values.append(num)
    return (values[0], values[1], values[2])


def _resolve_texture(raw_path: str, base_dir: Path, line_no: int) -> Path:
    """Ищет файл текстуры сначала от текущей папки, затем от папки сцены."""
    candidate = Path(raw_path)
    if candidate.is_file():
        resolved = candidate
    else:
        relative = base_dir / raw_path
        if relative.is_file():
            resolved = relative
        else:
            raise SceneFormatError(
                f"строка {line_no}: файл текстуры не найден: '{raw_path}'"
            )
    if resolved.suffix.lower() != ".png":
        raise SceneFormatError(
            f"строка {line_no}: текстура должна быть файлом PNG: '{raw_path}'"
        )
    return resolved


def _is_map_line(line: str) -> bool:
    """Проверяет, состоит ли непустая строка только из допустимых символов карты."""
    return bool(line) and all(ch in MAP_CHARS for ch in line)


def _validate_closed(grid: list[list[str]]) -> None:
    """Проверяет, что ни одна проходимая клетка не граничит с пустотой или краем."""
    height = len(grid)
    width = len(grid[0])
    for row in range(height):
        for col in range(width):
            if grid[row][col] not in WALKABLE_CHARS:
                continue
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    if dr == 0 and dc == 0:
                        continue
                    nr = row + dr
                    nc = col + dc
                    if (
                        nr < 0
                        or nr >= height
                        or nc < 0
                        or nc >= width
                        or grid[nr][nc] == " "
                    ):
                        raise SceneFormatError(
                            f"карта не замкнута: клетка в строке {row + 1}, "
                            f"колонке {col + 1} граничит с пустотой"
                        )


def _parse_map(
    map_lines: list[tuple[int, str]],
    has_door_tex: bool,
    has_sprite_tex: bool,
) -> tuple[Map, Player]:
    """Разбирает строки карты, находит игрока и проверяет замкнутость."""
    while map_lines and map_lines[-1][1].strip() == "":
        map_lines.pop()
    if not map_lines:
        raise SceneFormatError("в файле сцены отсутствует карта")

    for line_no, text in map_lines:
        if text.strip() == "":
            raise SceneFormatError(f"строка {line_no}: пустая строка внутри карты")

    max_width = max(len(text) for _, text in map_lines)
    grid: list[list[str]] = []
    player: Player | None = None

    for map_row, (line_no, text) in enumerate(map_lines):
        padded = text.ljust(max_width, " ")
        row_cells: list[str] = []
        for col, ch in enumerate(padded):
            if ch not in MAP_CHARS:
                raise SceneFormatError(
                    f"строка {line_no}, колонка {col + 1}: "
                    f"недопустимый символ '{ch}' в карте"
                )
            if ch == "D" and not has_door_tex:
                raise SceneFormatError(
                    f"строка {line_no}, колонка {col + 1}: "
                    "символ двери 'D' без элемента DO"
                )
            if ch == "X" and not has_sprite_tex:
                raise SceneFormatError(
                    f"строка {line_no}, колонка {col + 1}: "
                    "символ спрайта 'X' без элемента SP"
                )
            if ch in PLAYER_CHARS:
                if player is not None:
                    raise SceneFormatError(
                        f"строка {line_no}, колонка {col + 1}: "
                        "обнаружено более одного игрока на карте"
                    )
                player = Player.from_spawn(col, map_row, ch)
                row_cells.append("0")
            else:
                row_cells.append(ch)
        grid.append(row_cells)

    if player is None:
        raise SceneFormatError("на карте отсутствует стартовая позиция игрока")

    _validate_closed(grid)
    return Map(grid), player


def parse_scene_text(text: str, base_dir: Path | None = None) -> Scene:
    """Разбирает текст файла сцены .cub и возвращает объект Scene."""
    search_dir = base_dir if base_dir is not None else Path.cwd()
    raw_lines = text.splitlines()

    texture_paths: dict[str, Path] = {}
    colors: dict[str, Color] = {}
    seen_keys: set[str] = set()
    map_start_idx: int | None = None

    for idx, raw_line in enumerate(raw_lines):
        line_no = idx + 1
        stripped = raw_line.strip()
        if not stripped:
            continue

        parts = stripped.split(maxsplit=1)
        key = parts[0]

        if key in HEADER_KEYS:
            if key in seen_keys:
                raise SceneFormatError(
                    f"строка {line_no}: повторное объявление элемента '{key}'"
                )
            if len(parts) < 2 or not parts[1].strip():
                raise SceneFormatError(
                    f"строка {line_no}: отсутствует значение для элемента '{key}'"
                )
            value = parts[1].strip()
            seen_keys.add(key)

            if key in COLOR_KEYS:
                try:
                    colors[key] = parse_color(value)
                except SceneFormatError as err:
                    raise SceneFormatError(f"строка {line_no}: {err}") from err
            else:
                texture_paths[key] = _resolve_texture(value, search_dir, line_no)
            continue

        if REQUIRED_KEYS.issubset(seen_keys):
            map_start_idx = idx
            break

        if _is_map_line(raw_line):
            missing = ", ".join(sorted(REQUIRED_KEYS - seen_keys))
            raise SceneFormatError(
                f"строка {line_no}: карта началась раньше, чем заданы элементы: "
                f"{missing}"
            )
        raise SceneFormatError(f"строка {line_no}: неизвестный элемент '{key}'")

    missing_keys = REQUIRED_KEYS - seen_keys
    if missing_keys:
        missing_str = ", ".join(sorted(missing_keys))
        raise SceneFormatError(f"не заданы обязательные элементы: {missing_str}")

    if map_start_idx is None:
        raise SceneFormatError("в файле сцены отсутствует карта")

    map_lines = [
        (i + 1, raw_lines[i]) for i in range(map_start_idx, len(raw_lines))
    ]
    game_map, player = _parse_map(
        map_lines,
        has_door_tex="DO" in texture_paths,
        has_sprite_tex="SP" in texture_paths,
    )

    textures = Textures(
        north=texture_paths["NO"],
        south=texture_paths["SO"],
        west=texture_paths["WE"],
        east=texture_paths["EA"],
        door=texture_paths.get("DO"),
        sprite=texture_paths.get("SP"),
    )
    return Scene(
        textures=textures,
        floor_color=colors["F"],
        ceiling_color=colors["C"],
        game_map=game_map,
        player=player,
    )


def parse_scene(path: str | Path) -> Scene:
    """Читает файл .cub с диска и разбирает сцену."""
    scene_path = Path(path)
    content = scene_path.read_text(encoding="utf-8")
    return parse_scene_text(content, base_dir=scene_path.parent)
