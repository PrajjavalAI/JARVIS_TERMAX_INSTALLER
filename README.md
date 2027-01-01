# JARVIS Termux AI Project Agent

One-command bootstrap for the JARVIS AI project agent on Android Termux.

## Install

Run inside Termux:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/PrajjavalAI/JARVIS_TERMAX_INSTALLER/main/tools/termux_one_command_installer.sh)"
```

The installer downloads the two agent scripts from this public repository. The agent can inspect a project ZIP in Android Downloads, stage bounded AI-assisted project changes, run allowlisted Termux checks, and create a ZIP artifact. Google Drive upload is attempted only after the agent confirms completion and final checks pass.

## Requirements and limits

- Android with Termux; this is not a general-purpose unrestricted shell agent.
- Configure a working JARVIS AI provider in the project environment for AI code generation.
- Google Drive requires one-time rclone OAuth setup. Create a remote named `gdrive` or set `JARVIS_DRIVE_REMOTE`.
- Unknown ZIP setup scripts are not executed. Review project dependencies before installing them.
- Agent reports and backups are stored under `~/.jarvis_agent`.
- This repository contains installer/agent code only; it does not contain the private JARVIS_CORE source or credentials.
