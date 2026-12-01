"""Packaging entry point. Run directly with `python run.py` for a normal
(unpackaged) local run, or built into a one-file executable via
`pyinstaller aurora_exam_splitter.spec`.
"""

from aurora_exam_splitter.launcher import run

if __name__ == "__main__":
    run()
