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
    parser.add_argument("--input", "-i", type=str, default="../../video/in_metadata.mxf", required=False)
    args = parser.parse_args()

    in_fp: Path = Path(args.input).resolve()
    file_media: MediaStream = denc.open(in_fp)
    file_media.set_seek(start=20, count=10)
    pprint(file_media.video.metadata)

    out_dir: Path = Path(__file__).resolve().parents[1] / "out"
    out_fp: Path = out_dir / "out.mxf"
    out_media = file_media.to_output(filepath=out_fp)
    out_media.video.metadata['comment_99'] = "test"


    # Copy from in video using the seek
    frames = denc.decode_frames(media_stream=file_media)
    out_media.overwrite = True
    out_media.write(frames)

    generated_media: MediaStream = denc.open(out_fp)
    print()
    print(f"frame_count: {generated_media.video.frame_count} (expected {file_media.seek.count})")
    pprint(generated_media.video.metadata)
    pprint(generated_media.video)

    assert generated_media.video.frame_count == file_media.seek.count
    assert generated_media.video.metadata == out_media.video.metadata



if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    main()
