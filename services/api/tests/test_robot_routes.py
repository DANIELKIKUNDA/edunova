"""No route may crash, whatever the caller sends. Writes are sent twice."""
import os
import subprocess
import sys
from pathlib import Path


def test_the_robot_finds_no_crashing_route():
    robot = Path(__file__).parent / "robot" / "route_robot.py"
    env = {k: v for k, v in os.environ.items() if k != "PHASE21_POSTGRES_URL"}
    run = subprocess.run([sys.executable, str(robot)], capture_output=True, text=True,
                         timeout=500, env=env, cwd=robot.parents[2])
    report = "\n".join(line for line in (run.stdout + run.stderr).splitlines() if "frozen" not in line)
    assert run.returncode == 0, report[-6000:]
