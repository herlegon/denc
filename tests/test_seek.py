from argparse import ArgumentParser
import logging
from pathlib import Path
import sys
from pprint import pprint
import signal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import denc
from denc import (
    MediaStream,
    dlogger,
)


def main():
    dlogger.setLevel(logging.INFO)

    parser = ArgumentParser()
    parser.add_argument("--input", "-i", type=str, default="../../video-patterns/in.mxf", required=False)
    args = parser.parse_args()

    in_fp: Path = Path(args.input).resolve()
    file_media: MediaStream = denc.open(in_fp)

    file_media.set_seek(start=20, count=10)
    print(file_media.seek)

    file_media.set_seek(start="00:00:00.800", count="00:00:00.400")
    print(file_media.seek)

    file_media.set_seek(start="00:00:00.800", end="00:00:01.200")
    print(file_media.seek)

    file_media.set_seek(start="00:00:00.800", count=10)
    print(file_media.seek)

    out_dir: Path = Path(__file__).resolve().parents[1] / "out"
    out_media = file_media.to_output(filepath=out_dir / "out.mxf")
    print()
    print(out_media.video)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    main()
