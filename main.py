from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from cub3d.app import App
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
    parser.add_argument(
        "--column-width",
        type=int,
        default=1,
        help="Ширина полосы отрисовки в пикселях (по умолчанию 1)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arg_parser = build_parser()
    args = arg_parser.parse_args(argv)
    width: int = args.width
    height: int = args.height
    column_width: int = args.column_width

    if width <= 0 or height <= 0 or column_width <= 0:
        print("Error", file=sys.stderr)
        print("размеры окна и ширина полосы должны быть больше нуля", file=sys.stderr)
        return 1

    try:
        scene = parse_scene(args.scene_file)
    except (CubError, OSError) as err:
        print("Error", file=sys.stderr)
        print(err, file=sys.stderr)
        return 1

    app = App(
        scene=scene,
        title=str(args.scene_file),
        width=width,
        height=height,
        column_width=column_width,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
