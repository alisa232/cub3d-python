from __future__ import annotations

from cub3d.parser import parse_scene


def test_parse_simple_scene() -> None:
    scene = parse_scene("maps/simple.cub")
    assert scene.game_map.width == 10
    assert scene.game_map.height == 8
    assert scene.floor_color == (60, 60, 70)
    assert scene.ceiling_color == (150, 190, 230)
    assert scene.player.x == 4.5
    assert scene.player.y == 3.5
    assert (scene.player.dir_x, scene.player.dir_y) == (0.0, -1.0)
