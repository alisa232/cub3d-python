from __future__ import annotations

import math
from pathlib import Path

import pytest

from cub3d.parser import parse_color, parse_scene, parse_scene_text
from cub3d.scene import PLANE_LENGTH, Player, SceneFormatError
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
    # Скалярное произведение перпендикулярных векторов равно нулю
    dot = player.dir_x * player.plane_x + player.dir_y * player.plane_y
    assert math.isclose(dot, 0.0, abs_tol=1e-9)


def test_cli_returns_error_on_missing_file(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["maps/does_not_exist.cub"])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.err.startswith("Error\n")
