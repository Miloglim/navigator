# Runtime tools

Place Linux executables named `codex` and `dws` in this directory when automatic extraction workers are enabled. The container mounts this directory read-only at `/opt/tools`.

The center, admin console and Navigator query API do not need these executables. Set `NAVIGATOR_WORKERS_ENABLED=true` only after both tools are available and authenticated on the server.
