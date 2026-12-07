"""Test-only bootstrap inherited by native Python children and grandchildren."""
import os

if os.environ.get("MAPGIS_TEST_NO_SERVICE_LAUNCH") == "1":
    import asyncio
    import subprocess
    from mapgis_mcp import worker_runtime

    original_ensure = worker_runtime.ensure_dogserver
    original_popen = subprocess.Popen

    def external_only(root=None, *, launch=False, timeout=5.0):
        result = original_ensure(root, launch=False, timeout=timeout)
        if not result["running"]:
            raise RuntimeError("ERR_DOGSERVER_NOT_RUNNING")
        return result

    def guarded_popen(args, *positional, **kwargs):
        command = args if isinstance(args, (str, bytes)) else args[0]
        if "dogserver67" in str(command).casefold():
            raise RuntimeError("Tests must use an externally started DogServer67")
        return original_popen(args, *positional, **kwargs)

    worker_runtime.ensure_dogserver = external_only
    subprocess.Popen = guarded_popen
