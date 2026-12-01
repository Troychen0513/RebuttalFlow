"""Compatibility launcher for the local inspector, not the historical demo publisher."""

import argparse
from pathlib import Path

from rebuttalflow.cli.inspector import run
from rebuttalflow.controller.project import Project

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", required=True, type=Path)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    run(Project(args.project_dir), args.port)
