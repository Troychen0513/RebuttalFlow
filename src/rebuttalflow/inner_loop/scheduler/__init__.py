import csv
import io
import shutil
import subprocess
from typing import Protocol

from rebuttalflow.controller.task_ctrl import problem
from rebuttalflow.models.run import Gpu


class GpuProbe(Protocol):
    def devices(self) -> list[Gpu]: ...


class NvidiaSmiProbe:
    def devices(self) -> list[Gpu]:
        exe = shutil.which("nvidia-smi")
        if not exe:
            return []
        try:
            result = subprocess.run(
                [
                    exe,
                    "--query-gpu=index,name,memory.free,driver_version",
                    "--format=csv,noheader,nounits",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=5,
            )
            return [
                Gpu(
                    id=int(i),
                    model=name.strip(),
                    free_gb=float(free) / 1024,
                    driver=driver.strip(),
                )
                for i, name, free, driver in csv.reader(
                    io.StringIO(result.stdout), skipinitialspace=True
                )
            ]
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            raise problem(
                "gpu_probe", "Cannot read NVIDIA device inventory", 1
            ) from exc
