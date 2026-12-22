"""Master entry point to assemble all 37 slides on top of user-edited slides 1-2."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BUILDER_DIR = Path(__file__).resolve().parent
if str(BUILDER_DIR) not in sys.path:
    sys.path.insert(0, str(BUILDER_DIR))

import part0_intro  # noqa: E402
import part1_problem_srs  # noqa: E402
import part2a_analysis  # noqa: E402
import part2b_design_tech  # noqa: E402
import part3_implementation  # noqa: E402
import part4_evaluation  # noqa: E402
import part5_6_ops_conclusion  # noqa: E402
from theme import (  # noqa: E402
    OUTPUT_PATH,
    TEMPLATE_PATH,
    USER_BASE_SLIDES_PATH,
    load_clean_template,
    load_user_base,
)

ALL_PARTS = ["part0", "part1", "part2a", "part2b", "part3", "part4", "part5_6"]


def build_deck(parts: list[str], output_path: Path, use_user_base: bool = True) -> Path:
    if "part0" in parts and use_user_base and USER_BASE_SLIDES_PATH.exists():
        bundle = load_user_base(USER_BASE_SLIDES_PATH)
        next_num = len(bundle.prs.slides) + 1
    else:
        bundle = load_clean_template(TEMPLATE_PATH)
        next_num = 1
        if "part0" in parts:
            part0_intro.build_part(bundle)
            next_num = 3

    part_builders = [
        ("part1", part1_problem_srs.build_part, 3),
        ("part2a", part2a_analysis.build_part, 9),
        ("part2b", part2b_design_tech.build_part, 14),
        ("part3", part3_implementation.build_part, 20),
        ("part4", part4_evaluation.build_part, 26),
        ("part5_6", part5_6_ops_conclusion.build_part, 32),
    ]
    built_any_prev = "part0" in parts
    for name, fn, default_start in part_builders:
        if name in parts:
            start = next_num if built_any_prev else default_start
            next_num = fn(bundle, start_slide_num=start)
            built_any_prev = True

    output_path.parent.mkdir(parents=True, exist_ok=True)
    bundle.prs.save(str(output_path))
    print(f"Built {len(bundle.prs.slides)} slides ({', '.join(parts)}) -> {output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build MOWSIS Project 3 slides.")
    parser.add_argument(
        "--parts",
        nargs="+",
        default=ALL_PARTS,
        choices=ALL_PARTS,
        help="Slide parts to include.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_PATH,
        help="Output .pptx file path.",
    )
    parser.add_argument(
        "--from-template",
        action="store_true",
        help="Regenerate Slides 1-2 from script instead of preserving user-edited base_slides_1_2.pptx.",
    )
    args = parser.parse_args()
    build_deck(args.parts, args.output, use_user_base=not args.from_template)


if __name__ == "__main__":
    main()
