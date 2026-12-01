from __future__ import annotations

import math
from pathlib import Path

import pytest

from cub3d.app import Renderer
from cub3d.parser import parse_color, parse_scene, parse_scene_text
from cub3d.raycast import (
    camera_x,
    cast_ray,
    ray_direction,
    strip_bounds,
    texture_column,
)
from cub3d.scene import PLANE_LENGTH, Map, Player, SceneFormatError
from main import main


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0,0,0", (0, 0, 0)),
        ("255,255,255", (255, 255, 255)),
        (" 60 , 70 , 80 ", (60, 70, 80)),
    ],
)
def test_parse_color_valid(raw: str, expected: tuple[int, int, int]) -> None:
    assert parse_color(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "60,60",
        "60,60,70,80",
        "60,60,256",
        "-1,0,0",
        "60,abc,70",
        "",
    ],
)
def test_parse_color_invalid(raw: str) -> None:
    with pytest.raises(SceneFormatError):
        parse_color(raw)


def test_parse_reordered_elements_and_blank_lines() -> None:
    text = """
C 10,20,30

EA textures/east.png
NO textures/north.png

F 40,50,60
SO textures/south.png
WE textures/west.png

111
1S1
111

"""
    scene = parse_scene_text(text, base_dir=Path("."))
    assert scene.ceiling_color == (10, 20, 30)
    assert scene.floor_color == (40, 50, 60)
    assert (scene.player.dir_x, scene.player.dir_y) == (0.0, 1.0)


def test_parse_irregular_map() -> None:
    scene = parse_scene("maps/irregular.cub")
    assert scene.game_map.width == 11
    assert scene.game_map.height == 6
    assert (scene.player.dir_x, scene.player.dir_y) == (1.0, 0.0)


@pytest.mark.parametrize(
    ("bad_file", "expected_fragment"),
    [
        ("maps/bad/open_edge.cub", "не замкнута"),
        ("maps/bad/open_space.cub", "не замкнута"),
        ("maps/bad/bad_char.cub", "строка 9, колонка 3"),
        ("maps/bad/no_player.cub", "отсутствует стартовая позиция"),
        ("maps/bad/two_players.cub", "более одного игрока"),
        ("maps/bad/bad_color.cub", "0..255"),
    ],
)
def test_bad_maps_raise_format_error(bad_file: str, expected_fragment: str) -> None:
    with pytest.raises(SceneFormatError, match=expected_fragment):
        parse_scene(bad_file)


@pytest.mark.parametrize(
    ("facing", "expected_dir", "expected_plane"),
    [
        ("N", (0.0, -1.0), (PLANE_LENGTH, 0.0)),
        ("S", (0.0, 1.0), (-PLANE_LENGTH, 0.0)),
        ("E", (1.0, 0.0), (0.0, PLANE_LENGTH)),
        ("W", (-1.0, 0.0), (0.0, -PLANE_LENGTH)),
    ],
)
def test_player_spawn_vectors_and_perpendicularity(
    facing: str,
    expected_dir: tuple[float, float],
    expected_plane: tuple[float, float],
) -> None:
    player = Player.from_spawn(2, 3, facing)
    assert (player.dir_x, player.dir_y) == expected_dir
    assert math.isclose(player.plane_x, expected_plane[0])
    assert math.isclose(player.plane_y, expected_plane[1])
    dot = player.dir_x * player.plane_x + player.dir_y * player.plane_y
    assert math.isclose(dot, 0.0, abs_tol=1e-9)


def test_cli_returns_error_on_missing_file(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["maps/does_not_exist.cub"])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("Error\n")


def _make_room_map() -> Map:
    rows = [
        "11111",
        "10001",
        "10001",
        "10001",
        "11111",
    ]
    return Map([list(r) for r in rows])


def test_player_rotate_90_and_360() -> None:
    player = Player.from_spawn(2, 2, "N")
    player.rotate(math.pi / 2)
    assert math.isclose(player.dir_x, 1.0, abs_tol=1e-9)
    assert math.isclose(player.dir_y, 0.0, abs_tol=1e-9)

    player.rotate(2 * math.pi)
    assert math.isclose(player.dir_x, 1.0, abs_tol=1e-9)
    assert math.isclose(player.dir_y, 0.0, abs_tol=1e-9)


def test_player_move_forward_and_strafe() -> None:
    game_map = _make_room_map()
    player = Player.from_spawn(2, 2, "N")
    player.move(game_map, forward=1.0, strafe=0.0, dt=0.1, speed=3.0)
    assert math.isclose(player.x, 2.5)
    assert math.isclose(player.y, 2.2)

    player.move(game_map, forward=0.0, strafe=1.0, dt=0.1, speed=3.0)
    assert math.isclose(player.x, 2.8)
    assert math.isclose(player.y, 2.2)


def test_player_wall_blocking_and_sliding() -> None:
    game_map = _make_room_map()
    player = Player.from_spawn(2, 2, "N")
    player.y = 1.25

    player.move(game_map, forward=1.0, strafe=1.0, dt=0.1, speed=3.0, margin=0.2)
    assert math.isclose(player.x, 2.8)
    assert math.isclose(player.y, 1.25)


@pytest.mark.parametrize(
    ("ray", "expected_side", "expected_facing"),
    [
        ((0.0, -1.0), 1, "NO"),
        ((0.0, 1.0), 1, "SO"),
        ((1.0, 0.0), 0, "EA"),
        ((-1.0, 0.0), 0, "WE"),
    ],
)
def test_cast_ray_four_axes(
    ray: tuple[float, float],
    expected_side: int,
    expected_facing: str,
) -> None:
    game_map = _make_room_map()
    player = Player.from_spawn(2, 2, "N")
    hit = cast_ray(game_map, player, ray[0], ray[1])
    assert math.isclose(hit.distance, 1.5, abs_tol=1e-9)
    assert hit.side == expected_side
    assert hit.facing == expected_facing
    assert math.isclose(hit.wall_x, 0.5, abs_tol=1e-9)


def test_cast_ray_angled_matches_dda_example() -> None:
    rows = [
        "00001",
        "00001",
        "00001",
        "00001",
    ]
    game_map = Map([list(r) for r in rows])
    player = Player(x=0.7, y=2.6, dir_x=1.0, dir_y=0.0, plane_x=0.0, plane_y=0.65)
    hit = cast_ray(game_map, player, 1.0, -0.5)
    assert hit.side == 0
    assert hit.facing == "EA"
    assert math.isclose(hit.distance, 3.3, abs_tol=1e-9)
    assert math.isclose(hit.wall_x, 0.95, abs_tol=1e-9)


def test_no_fisheye_for_straight_wall() -> None:
    game_map = _make_room_map()
    player = Player.from_spawn(2, 2, "N")
    distances = []
    for col in (240, 480, 720):
        ray_x, ray_y = ray_direction(player, camera_x(col, 960))
        hit = cast_ray(game_map, player, ray_x, ray_y)
        distances.append(hit.distance)
    assert all(math.isclose(d, 1.5, abs_tol=1e-9) for d in distances)


def test_strip_bounds_and_texture_column_flip() -> None:
    height, top, bottom = strip_bounds(distance=2.0, screen_height=600)
    assert height == 300
    assert top == 150
    assert bottom == 450

    assert texture_column(0.25, side=0, ray_x=1.0, ray_y=0.0) == 16
    assert texture_column(0.25, side=0, ray_x=-1.0, ray_y=0.0) == 47
    assert texture_column(0.25, side=1, ray_x=0.0, ray_y=-1.0) == 16
    assert texture_column(0.25, side=1, ray_x=0.0, ray_y=1.0) == 47


def test_headless_frame_colors_and_wall_height() -> None:
    text = """
NO textures/north.png
SO textures/south.png
WE textures/west.png
EA textures/east.png
F 10,20,30
C 100,150,200

11111
10001
10N01
10001
11111
"""
    scene = parse_scene_text(text, base_dir=Path("."))
    renderer = Renderer(scene, width=300, height=300)
    surf = renderer.render_headless()

    # Центр кадра: расстояние 1.5 -> высота полосы 200 (с y=50 до y=249)
    assert tuple(surf.get_at((150, 10))[:3]) == (100, 150, 200)
    assert tuple(surf.get_at((150, 49))[:3]) == (100, 150, 200)
    assert tuple(surf.get_at((150, 50))[:3]) not in {(100, 150, 200), (10, 20, 30)}
    assert tuple(surf.get_at((150, 249))[:3]) not in {(100, 150, 200), (10, 20, 30)}
    assert tuple(surf.get_at((150, 250))[:3]) == (10, 20, 30)
    assert tuple(surf.get_at((150, 290))[:3]) == (10, 20, 30)


def test_headless_frame_close_wall() -> None:
    text = """
NO textures/north.png
SO textures/south.png
WE textures/west.png
EA textures/east.png
F 10,20,30
C 100,150,200

111
1N1
111
"""
    scene = parse_scene_text(text, base_dir=Path("."))
    renderer = Renderer(scene, width=300, height=300)
    surf = renderer.render_headless()

    # Расстояние 0.5 (< 1 клетки): стена в центре занимает весь экран по высоте
    assert tuple(surf.get_at((150, 0))[:3]) not in {(100, 150, 200), (10, 20, 30)}
    assert tuple(surf.get_at((150, 150))[:3]) not in {(100, 150, 200), (10, 20, 30)}
    assert tuple(surf.get_at((150, 299))[:3]) not in {(100, 150, 200), (10, 20, 30)}
