"""Execute all model-controlled file and shell operations under one identity."""
import json
import math
import os
import pwd
import subprocess
import sys
from pathlib import Path


class Executor:
    def __init__(self, workspace, state_dir, worker_user=None, local=False,
                 timeout=60, output_limit=32000, max_revisions=0):
        self.invocation_id = None
        self.worker_user = worker_user
        self.workspace = Path(workspace).absolute()
        self.state_dir = Path(state_dir).absolute()
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("tool_timeout must be positive and finite")
        if type(output_limit) is not int or output_limit <= 0:
            raise ValueError("output_limit must be a positive integer")
        if type(max_revisions) is not int or max_revisions < 0:
            raise ValueError("max_revisions must be a nonnegative integer")
        self.max_revisions = max_revisions
        self.timeout = timeout
        self.output_limit = output_limit
        if local:
            if os.geteuid() == 0:
                raise ValueError("Local mode refuses root; configure a worker user")
            if worker_user:
                raise ValueError("Choose local mode or a worker user")
            account = pwd.getpwuid(os.geteuid())
            prefix = []
        else:
            if not worker_user:
                raise ValueError("Set worker_user, or explicitly use --local for controlled tests")
            if os.geteuid() != 0:
                raise ValueError("runuser mode requires root")
            try:
                account = pwd.getpwnam(worker_user)
            except KeyError as error:
                raise ValueError(f"Unknown worker user: {worker_user}") from error
            if account.pw_uid == 0:
                raise ValueError("The worker must not be root")
            # Model arguments cannot change the identity or executable.
            executable = next((path for path in ("/usr/bin/runuser", "/usr/sbin/runuser")
                               if Path(path).is_file()), None)
            if executable is None:
                raise ValueError("Install util-linux (runuser) for separate-user execution")
            prefix = [executable, "-u", account.pw_name, "--"]
        self.command = [*prefix, sys.executable, "-I", "-B", str(Path(__file__).with_name("worker.py"))]
        self.environment = {"PATH": f"{Path(sys.executable).parent}:/usr/local/bin:/usr/bin:/bin", "HOME": account.pw_dir,
                            "USER": account.pw_name, "LOGNAME": account.pw_name,
                            "LANG": "C.UTF-8"}

    def call(self, action, arguments=None, **extra):
        request = {"action": action, "arguments": arguments or {},
                   "workspace": str(self.workspace), "state_dir": str(self.state_dir),
                   "timeout": self.timeout, "output_limit": self.output_limit,
                   "max_revisions": self.max_revisions, "invocation_id": self.invocation_id, **extra}
        # Launch from a trusted directory, not a worker-selected cwd.
        result = subprocess.run(self.command, input=json.dumps(request), text=True,
                                capture_output=True, env=self.environment, cwd="/",
                                close_fds=True, check=False)
        if result.returncode:
            raise RuntimeError(f"Worker exited with status {result.returncode}")
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise RuntimeError("Worker returned invalid JSON") from error
        if not payload.get("ok"):
            raise ValueError(payload.get("error", "Worker failed"))
        value = payload["result"]
        if isinstance(value, dict) and "graph" in value:
            value["locations"] = {**value.get("locations", {}), "workspace": str(self.workspace)}
        return value
