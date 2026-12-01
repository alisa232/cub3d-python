from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from cub3d.parser import parse_scene
from cub3d.scene import CubError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python main.py",
        description="cub3D — игра от первого лица методом рейкастинга",
    )
    parser.add_argument("scene_file", help="Путь к файлу сцены формата .cub")
    parser.add_argument("--width", type=int, default=960, help="Ширина окна")
    parser.add_argument("--height", type=int, default=600, help="Высота окна")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arg_parser = build_parser()
    args = arg_parser.parse_args(argv)
    try:
        scene = parse_scene(args.scene_file)
    except (CubError, OSError) as err:
        print("Error", file=sys.stderr)
        print(err, file=sys.stderr)
        return 1

    print(
        f"Сцена загружена: карта {scene.game_map.width}x{scene.game_map.height}, "
        f"игрок в ({scene.player.x:.1f}, {scene.player.y:.1f})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
