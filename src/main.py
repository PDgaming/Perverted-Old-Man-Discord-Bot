import os
import logging
from dotenv import load_dotenv
from discord import Intents, Client, Message, NotFound, TextChannel, app_commands
import discord
from discord.ext import commands
from paths import (
    BOT_LOG_PATH,
    CONFIG_DIR,
    CONFIG_FILE_PATH,
    DATA_DIR,
    PROJECT_ROOT,
    ensure_runtime_dirs,
)
from responses import get_response
import responses
import db
import sys
import argparse
import message_filters
import discord_helpers
import random_thoughts
import json
import subprocess
import asyncio
import shlex
import psutil
import prctl
import fcntl
from message_buffer import FlushPayload, MessageDebounceBuffer

ensure_runtime_dirs()

# Single-instance guard: only one bot process may hold this lock. The fd is
# kept open for the life of the process; a second copy gets BlockingIOError
# and exits cleanly (code 0 so systemd Restart=on-failure does not loop).
_LOCK_FH = None


def _acquire_singleton_lock() -> None:
    global _LOCK_FH
    lock_path = os.path.join(DATA_DIR, "bot.lock")
    fh = open(lock_path, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        logger = logging.getLogger(__name__)
        logger.error(
            "Another bot instance already holds %s; exiting.", lock_path
        )
        print(f"Another bot instance is already running (lock: {lock_path})")
        sys.exit(0)
    fh.truncate(0)
    fh.write(str(os.getpid()))
    fh.flush()
    _LOCK_FH = fh  # held open until process exit


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(BOT_LOG_PATH)],
)
logger = logging.getLogger(__name__)

load_dotenv(os.path.join(CONFIG_DIR, ".env"))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))


def _get_channel_id(name: str) -> int:
    value = os.getenv(name)
    if not value:
        logger.error(f"{name} not found in environment variables")
        sys.exit(1)
    try:
        return int(value)
    except ValueError:
        logger.error(f"{name} must be a valid Discord channel ID (integer)")
        sys.exit(1)


def _get_channel_ids(*names: str) -> frozenset[int]:
    """One or more channel IDs from comma/space-separated env vars.

    Accepts multiple var names so a plural list var falls back to a legacy
    singular var. Exits if nothing usable is configured.
    """
    ids: set[int] = set()
    for name in names:
        value = os.getenv(name)
        if not value:
            continue
        # Strip inline comments so `ID # label` entries work.
        value = value.split("#", 1)[0]
        for part in value.replace(",", " ").split():
            part = part.strip().strip("\"'")
            if not part:
                continue
            try:
                ids.add(int(part))
            except ValueError:
                logger.error(
                    f"{name} must hold Discord channel IDs (integers), got {part!r}"
                )
                sys.exit(1)
    if not ids:
        logger.error(f"None of {names} found in environment variables")
        sys.exit(1)
    return frozenset(ids)


def _get_channel_ids_optional(*names: str) -> frozenset[int]:
    """Like _get_channel_ids, but returns an empty frozenset when none of
    the vars is set. Used for strictly opt-in features; the bot still
    boots when the var is missing and the feature simply stays off.
    A set variable holding malformed values still exits hard.
    """
    if not any(os.getenv(name) for name in names):
        return frozenset()
    return _get_channel_ids(*names)



# Lazily loaded startup settings. Importing this module must not take the
# singleton lock, read config files, or exit; the first access to any key
# below performs the load instead.
_STARTUP = None

_STARTUP_KEYS = frozenset(
    {
        "TOKEN",
        "PervertedOldMan_Channels",
        "RandomThoughts_Channels",
        "RandomThoughts_Enabled",
        "RandomThoughts_Min_Minutes",
        "RandomThoughts_Max_Minutes",
        "MinecraftServer_Channel",
        "MC_SCRIPT_PATH",
        "MC_WORKING_DIR",
        "MC_SCRIPT_NAME",
        "MC_TMUX_SESSION",
        "MC_PROCESS_MATCH",
        "MC_TUNNEL_COMMAND",
        "MC_TERMINAL_EMULATOR",
        "MC_TERMINAL_ARGS",
        "MC_TERMINAL_WORKSPACE",
        "Message_Batch_Delay_Seconds",
    }
)


def _load_minecraft_config() -> dict:
    with open(CONFIG_FILE_PATH, "r") as f:
        return json.load(f)["minecraft"]


def _load_random_thoughts_config() -> dict:
    with open(CONFIG_FILE_PATH, "r") as f:
        return json.load(f).get("random_thoughts", {})


def _load_random_thoughts_intervals(rt: dict) -> tuple[float, float]:
    """Interval bounds in minutes.

    Second-based keys win when either is present (handy for test runs);
    otherwise the minute-based keys apply.
    """
    if "min_seconds" in rt or "max_seconds" in rt:
        return (
            float(rt.get("min_seconds", 0)) / 60.0,
            float(rt.get("max_seconds", 0)) / 60.0,
        )
    return float(rt.get("min_minutes", 180)), float(rt.get("max_minutes", 360))


def _load_message_batch_delay_seconds() -> float:
    try:
        with open(CONFIG_FILE_PATH, "r") as f:
            cfg = json.load(f)
    except Exception:
        return 3.0
    try:
        value = float(cfg.get("message_batch_delay_seconds", 3.0))
    except (TypeError, ValueError):
        return 3.0
    if value < 0:
        return 3.0
    return value


def _load_startup() -> dict:
    """Acquire the singleton lock and read env + file config.

    Exits exactly like the old import-time code did when configuration
    is missing, but only when a setting is actually needed.
    """
    _acquire_singleton_lock()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        logger.error("Discord token not found in environment variables")
        sys.exit(1)
    mc = _load_minecraft_config()
    rt = _load_random_thoughts_config()
    rt_min, rt_max = _load_random_thoughts_intervals(rt)
    return {
        "TOKEN": token,
        "PervertedOldMan_Channels": _get_channel_ids(
            "PERVERTED_OLD_MAN_CHANNEL_IDS", "PERVERTED_OLD_MAN_CHANNEL_ID"
        ),
        "RandomThoughts_Channels": _get_channel_ids_optional(
            "RANDOM_THOUGHT_CHANNEL_IDS"
        ),
        "RandomThoughts_Enabled": bool(rt.get("enabled", True)),
        "RandomThoughts_Min_Minutes": rt_min,
        "RandomThoughts_Max_Minutes": rt_max,
        "MinecraftServer_Channel": _get_channel_id("MINECRAFT_SERVER_CHANNEL_ID"),
        "MC_SCRIPT_PATH": mc["script_path"],
        "MC_WORKING_DIR": mc["working_dir"],
        "MC_SCRIPT_NAME": mc["script_name"],
        "MC_TMUX_SESSION": mc["tmux_session"],
        "MC_PROCESS_MATCH": mc["process_match"].lower(),
        "MC_TUNNEL_COMMAND": mc["tunnel_command"],
        "MC_TERMINAL_EMULATOR": mc["terminal_emulator"],
        "MC_TERMINAL_ARGS": mc["terminal_args"],
        "MC_TERMINAL_WORKSPACE": str(mc.get("terminal_workspace", "9")),
        "Message_Batch_Delay_Seconds": _load_message_batch_delay_seconds(),
    }


def get_startup() -> dict:
    """Return cached startup settings, loading them on first access."""
    global _STARTUP
    if _STARTUP is None:
        _STARTUP = _load_startup()
    return _STARTUP


def __getattr__(name: str):
    if name in _STARTUP_KEYS:
        return get_startup()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Bare declarations for the lazily loaded names above: they document types
# for checkers without binding values, so first access still loads.
TOKEN: str
PervertedOldMan_Channels: frozenset[int]
RandomThoughts_Channels: frozenset[int]
RandomThoughts_Enabled: bool
RandomThoughts_Min_Minutes: float
RandomThoughts_Max_Minutes: float
MinecraftServer_Channel: int
MC_SCRIPT_PATH: str
MC_WORKING_DIR: str
MC_SCRIPT_NAME: str
MC_TMUX_SESSION: str
MC_PROCESS_MATCH: str
MC_TUNNEL_COMMAND: str
MC_TERMINAL_EMULATOR: str
MC_TERMINAL_ARGS: list
MC_TERMINAL_WORKSPACE: str
Message_Batch_Delay_Seconds: float

intents: Intents = Intents.default()
intents.message_content = True
intents.members = (
    True  # Required so message.author / interaction.member carry role data
)
client: commands.Bot = commands.Bot(command_prefix="/", intents=intents)


async def send_chunked_message(channel, response: str) -> None:
    """
    Sends a message in chunks to a Discord channel.

    Args:
        channel: The Discord channel to send the message to.
        response: The full response string from the AI.
    """
    import text_utils

    sentences = text_utils.split_sentences(text_utils.normalize_dashes(response))

    if not sentences:
        await channel.send("I'm sorry, I don't have a response for that.")
        return

    # Send each sentence as a separate message
    for sentence in sentences:
        await channel.send(sentence)


async def send_message(
    message: Message,
    user_message: str,
    replied_to_message_content: str | None,
    replied_to_message_author: str | None,
    username: str,
    user_id: int | None = None,
    roles: list[str] | None = None,
    display_name: str | None = None,
    guild_id: str = "dm",
    channel_id: str = "",
) -> None:
    if not user_message:
        logger.warning(f"Empty message received from {username}")
        return

    is_private: bool = user_message.startswith("?")
    user_message = user_message[1:] if is_private else user_message

    try:
        response: str = get_response(
            user_message,
            username,
            replied_to_message_content,
            replied_to_message_author,
            user_id=user_id,
            roles=roles,
            display_name=display_name,
            guild_id=guild_id,
            channel_id=channel_id,
        )

        # The answer itself is always normal text, chunked into bursts.
        if is_private:
            await message.author.send(response)
            logger.info(f"Sent private chunked response to {username}")
        else:
            await message.channel.send(response)
            logger.info(f"Sent public chunked response in {message.channel}")

    except discord.errors.Forbidden as e:
        logger.error(f"Permission error when sending message: {e}")
        await message.channel.send("I don't have permission to perform this action.")
    except Exception as e:
        logger.error(f"Error sending message: {e}")
        await message.channel.send("An error occurred while processing your message.")


_MESSAGE_BUFFER: MessageDebounceBuffer | None = None


async def _flush_message_batch(payload: FlushPayload) -> None:
    replied_to_message_content = None
    replied_to_message_author = None
    if payload.reply_context is not None:
        replied_to_message_content = payload.reply_context.content
        replied_to_message_author = payload.reply_context.author
    # Fire-and-forget so Discord HTTP runs outside the timer task context.
    asyncio.ensure_future(send_message(
        payload.target_message,
        payload.text,
        replied_to_message_content,
        replied_to_message_author,
        payload.username,
        user_id=payload.user_id,
        roles=payload.roles,
        display_name=payload.display_name,
        guild_id=payload.guild_id,
        channel_id=payload.channel_id_str,
    ))


def get_message_buffer() -> MessageDebounceBuffer:
    global _MESSAGE_BUFFER
    if _MESSAGE_BUFFER is None:
        delay = get_startup().get("Message_Batch_Delay_Seconds", 3.0)
        _MESSAGE_BUFFER = MessageDebounceBuffer(
            delay_seconds=delay, flush_callback=_flush_message_batch
        )
        logger.info("Message debounce buffer initialized (delay=%.3fs)", delay)
    return _MESSAGE_BUFFER


async def start_minecraft_server():
    """
    Starts the Minecraft server using the start.sh script with multiple fallback options

    Returns:
        dict: Status information including success, method used, and any errors
    """
    script_path = get_startup()["MC_SCRIPT_PATH"]

    try:
        if not os.path.exists(script_path):
            logger.error(f"Script {script_path} not found.")
            return {"success": False, "method": "none", "error": "Script not found."}

        if is_minecraft_server_running():
            return {
                "success": True,
                "method": "already_running",
                "message": "Minecraft server is already running.",
            }

        try:
            result = await start_with_terminal(script_path)
            if result["success"]:
                return {
                    "success": True,
                    "method": "start_with_terminal",
                    "message": "Starting Minecraft server...",
                }
            else:
                return {
                    "success": False,
                    "method": "start_with_terminal",
                    "error": result["error"],
                }
        except Exception as e:
            logger.error(f"Error starting Minecraft server: {e}")
            return {
                "success": False,
                "method": "start_with_terminal",
                "error": f"Error starting Minecraft server: {e}",
            }

    except Exception as e:
        logger.error(f"Error starting Minecraft server: {e}")
        return {
            "success": False,
            "method": "none",
            "error": f"Error starting Minecraft server: {e}",
        }


def _find_sway_socket(env: dict) -> str | None:
    """Locate the sway IPC socket for swaymsg.

    The systemd user service usually lacks SWAYSOCK, so fall back to
    globbing /run/user/<uid>/sway-ipc.*.sock (the PID part changes on
    every sway restart, so it cannot be hardcoded in the unit file).
    """
    sock = env.get("SWAYSOCK") or os.environ.get("SWAYSOCK")
    if sock and os.path.exists(sock):
        return sock
    import glob as _glob

    candidates = sorted(
        _glob.glob(f"/run/user/{os.getuid()}/sway-ipc.*.sock")
    )
    return candidates[0] if candidates else None


def _ghostty_con_ids(env: dict) -> set[int]:
    """Best-effort snapshot of existing ghostty container ids via sway."""
    import shutil as _shutil

    if _shutil.which("swaymsg") is None:
        return set()
    sock = _find_sway_socket(env)
    msg_env = dict(env)
    if sock:
        msg_env["SWAYSOCK"] = sock
    try:
        out = subprocess.run(
            ["swaymsg", "-t", "get_tree"],
            capture_output=True,
            text=True,
            timeout=5,
            env=msg_env,
        )
        if out.returncode != 0:
            return set()
        tree = json.loads(out.stdout)
    except Exception:
        return set()

    ids: set[int] = set()

    def walk(node) -> None:
        if node.get("app_id") == "com.mitchellh.ghostty" and node.get("id") is not None:
            try:
                ids.add(int(node["id"]))
            except (TypeError, ValueError):
                pass
        for child in node.get("nodes", []) + node.get("floating_nodes", []):
            walk(child)

    try:
        walk(tree)
    except Exception:
        pass
    return ids


async def _move_new_ghostty_to_workspace(
    workspace: str, before_ids: set[int], env: dict
) -> bool:
    """Move the freshly opened ghostty window to the given workspace.

    Matches only windows that appeared after the snapshot so the user's
    other ghostty windows stay put. Returns True on success. Never
    raises: a failed move must not fail the server start (tmux is
    already running fine at this point).
    """
    import shutil as _shutil

    if not workspace:
        return True
    if _shutil.which("swaymsg") is None:
        logger.warning("swaymsg not found; leaving terminal where it opened.")
        return False
    sock = _find_sway_socket(env)
    msg_env = dict(env)
    if sock:
        msg_env["SWAYSOCK"] = sock
    try:
        for _ in range(25):  # ~5s for the GTK window to register
            await asyncio.sleep(0.2)
            # Run the blocking swaymsg calls in a thread so the bot stays responsive.
            before = await asyncio.to_thread(_ghostty_con_ids, msg_env)
            new_ids = before - before_ids
            if not new_ids:
                continue
            target = sorted(new_ids)[0]
            move = await asyncio.to_thread(
                subprocess.run,
                [
                    "swaymsg",
                    f'[con_id="{target}"]',
                    "move",
                    "container",
                    "to",
                    "workspace",
                    "number",
                    str(workspace),
                ],
                capture_output=True,
                text=True,
                timeout=5,
                env=msg_env,
            )
            if move.returncode == 0:
                logger.info(
                    "Moved ghostty window %s to workspace %s.", target, workspace
                )
                return True
            logger.warning(
                "swaymsg move failed for con %s: %s",
                target,
                (move.stderr or move.stdout).strip()[-300:],
            )
            return False
        logger.warning(
            "No new ghostty window appeared; leaving terminal where it opened."
        )
        return False
    except Exception as e:
        logger.warning("Could not move terminal to workspace %s: %s", workspace, e)
        return False


async def start_with_terminal(script_path):
    """
    Starts the Minecraft server in a new terminal window
    """
    cfg = get_startup()
    tmux_session = cfg["MC_TMUX_SESSION"]
    working_dir = cfg["MC_WORKING_DIR"]
    script_name = cfg["MC_SCRIPT_NAME"]
    tunnel_command = cfg["MC_TUNNEL_COMMAND"]
    terminal_emulator = cfg["MC_TERMINAL_EMULATOR"]
    terminal_args = cfg["MC_TERMINAL_ARGS"]
    terminal_workspace = cfg.get("MC_TERMINAL_WORKSPACE", "9")
    try:
        # Drop a stale session (exists but no server process behind it)
        # so new-session below starts clean instead of failing on the
        # duplicate name and sending keys into dead panes.
        if not is_minecraft_server_running():
            probe = await asyncio.create_subprocess_exec(
                "tmux",
                "has-session",
                "-t",
                tmux_session,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await probe.wait()
            if probe.returncode == 0:
                logger.warning(
                    "Removing stale tmux session '%s' before fresh start.",
                    tmux_session,
                )
                kill = await asyncio.create_subprocess_exec(
                    "tmux",
                    "kill-session",
                    "-t",
                    tmux_session,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                await kill.wait()

        # Start tunnel in background, then run start script in foreground
        process = await asyncio.create_subprocess_exec(
            "tmux",
            "new-session",
            "-d",
            "-s",
            tmux_session,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await process.wait()

        # Split the window horizontally (creates right pane)
        process = await asyncio.create_subprocess_exec(
            "tmux",
            "split-window",
            "-h",
            "-t",
            tmux_session,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await process.wait()

        # Run start script in the left pane (pane 0)
        process = await asyncio.create_subprocess_exec(
            "tmux",
            "send-keys",
            "-t",
            f"{tmux_session}:0.0",
            f"cd {shlex.quote(working_dir)} && ./{script_name}",
            "C-m",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await process.wait()

        # Run tunnel in the right pane (pane 1)
        process = await asyncio.create_subprocess_exec(
            "tmux",
            "send-keys",
            "-t",
            f"{tmux_session}:0.1",
            tunnel_command,
            "C-m",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        await process.wait()

        # Attach to the tmux session in a new terminal window.
        # Pass the attach command as separate argv entries: ghostty
        # `-e` (like konsole `-e`) expects command + args, not one
        # combined string.
        #
        # The bot runs as a systemd user service, which often lacks
        # WAYLAND_DISPLAY/DISPLAY at startup (PassEnvironment only
        # forwards what the manager had when the service started).
        # Without them ghostty fails with "Failed to open display"
        # while tmux itself works fine, so fill in sane Wayland
        # defaults before spawning the GUI terminal.
        import shutil

        if shutil.which(terminal_emulator) is None:
            logger.error("Terminal emulator %r not found in PATH.", terminal_emulator)
            return {
                "success": False,
                "method": "tmux",
                "error": f"Terminal emulator {terminal_emulator!r} not found.",
            }
        term_env = dict(os.environ)
        term_env.setdefault("WAYLAND_DISPLAY", "wayland-1")
        term_env.setdefault("DISPLAY", ":0")
        term_env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        sway_sock = _find_sway_socket(term_env)
        if sway_sock:
            term_env["SWAYSOCK"] = sway_sock
        # Snapshot existing ghostty windows so only the new one gets moved.
        before_ids = _ghostty_con_ids(term_env)
        try:
            process = await asyncio.create_subprocess_exec(
                terminal_emulator,
                *terminal_args,
                "tmux",
                "attach-session",
                "-t",
                tmux_session,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                env=term_env,
                start_new_session=True,
            )
        except FileNotFoundError as e:
            logger.error("Failed to launch terminal %r: %s", terminal_emulator, e)
            return {
                "success": False,
                "method": "tmux",
                "error": f"Terminal method failed: {e}",
            }

        # Give the terminal a moment, then check it did not exit
        # immediately (e.g. "Failed to open display"). Ghostty
        # daemonizes on success, so an instant non-zero exit means
        # the window never opened even though tmux is fine.
        try:
            await asyncio.wait_for(process.wait(), timeout=2.0)
            stderr = (await process.stderr.read()).decode(errors="replace")
            logger.error(
                "Terminal %r exited quickly (code %s): %s",
                terminal_emulator,
                process.returncode,
                stderr.strip()[-500:],
            )
            return {
                "success": False,
                "method": "tmux",
                "error": (
                    f"tmux session {tmux_session!r} is running but the "
                    f"terminal window failed to open (code {process.returncode}). "
                    "Check WAYLAND_DISPLAY/DISPLAY in the bot's environment."
                ),
            }
        except asyncio.TimeoutError:
            # Still running after 2s: the window opened (or daemonized).
            pass

        # Best effort: park the server console on its own workspace.
        # A failed move only logs; the server is already up in tmux.
        await _move_new_ghostty_to_workspace(terminal_workspace, before_ids, term_env)

        return {
            "success": True,
            "method": "tmux",
            "message": "Terminal window opened successfully.",
        }

    except Exception as e:
        return {
            "success": False,
            "method": "tmux",
            "error": f"Terminal method failed: {e}",
        }


def is_minecraft_server_running():
    """
    Checks if the Minecraft server is running by checking the process list
    and the tmux session.

    Returns:
        bool: True if the server is running, False otherwise
    """
    cfg = get_startup()
    process_match = cfg["MC_PROCESS_MATCH"]
    tmux_session = cfg["MC_TMUX_SESSION"]
    try:
        # Authoritative check first: the actual server process. The
        # process cmdline is `java ... -jar server.jar --nogui`, so
        # MC_PROCESS_MATCH must appear in it (see config).
        for proc in psutil.process_iter(["name", "cmdline"]):
            try:
                name = (proc.info.get("name") or "").lower()
                cmdline_parts = proc.info.get("cmdline") or []
                cmdline = " ".join(cmdline_parts).lower()
                if process_match in name or process_match in cmdline:
                    logger.info("Minecraft server is running.")
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        # No server process. A leftover tmux session without the
        # process behind it is stale (java crashed or was killed) and
        # must NOT count as running, otherwise /start refuses to
        # start a fresh server forever.
        try:
            tmux_check = subprocess.run(
                ["tmux", "has-session", "-t", tmux_session],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if tmux_check.returncode == 0:
                logger.warning(
                    "tmux session '%s' exists but no server process found; "
                    "treating as not running (stale session).",
                    tmux_session,
                )
        except (FileNotFoundError, OSError):
            # tmux is not installed or not available
            pass

        return False
    except Exception:
        logger.info("Minecraft server is not running.")
        return False


@client.tree.command(name="grandpa", description="Chat with Professor William")
async def grandpa(interaction: discord.Interaction, message: str):
    """
    Slash command to chat with William from any channel

    Args:
        interaction: The interaction object
        message: The message to send to William
    """
    try:
        username: str = str(interaction.user)
        channel: str = str(interaction.channel)

        # Defer the response if it might take longer than 3 seconds
        await interaction.response.defer(ephemeral=False)

        # Try to extract reply context if this slash command is used as a reply to a message
        replied_to_message_content: str | None = None
        replied_to_message_author: str | None = None

        # Try to get reply context if the interaction is a reply to a message
        # This is only possible if the interaction has a message reference (discord.py 2.3+)
        # Otherwise, try to parse reply context from the message text (e.g., quoting)
        try:
            # If the interaction was invoked as a reply to a message (e.g., right-click -> Apps -> grandpa)
            if hasattr(interaction, "channel") and hasattr(interaction, "data"):
                # Check for "message_reference" in interaction.data
                # This is not standard for slash commands, but some clients may provide it
                ref = getattr(interaction, "message", None)
                if ref and getattr(ref, "reference", None):
                    ref_msg_id = ref.reference.message_id
                    if ref_msg_id:
                        original_message = (
                            await discord_helpers.fetch_message_or_none(
                                interaction.channel, ref_msg_id
                            )
                        )
                        if original_message is not None:
                            replied_to_message_content = original_message.content
                            replied_to_message_author = str(original_message.author)
                            logger.info(
                                f"[{channel}] {username}: Replied to {replied_to_message_author}: {replied_to_message_content}"
                            )
        except Exception as e:
            logger.error(f"Error fetching replied message for slash command: {e}")

        # Shared content gates: ignore prefix, prohibited pair, filler.
        verdict = message_filters.classify(message)
        if verdict == "ignore":
            logger.info(
                f"[{channel}] {username}: Message ignored due to '!ignore' prefix."
            )
            await interaction.followup.send("Message ignored due to '!ignore' prefix.")
            return
        if verdict == "prohibited":
            await interaction.followup.send(
                "Sorry, your message cannot contain prohibited words 'gf'/'girlfriend' and 'prodeh'."
            )
            return
        if verdict == "filler":
            logger.info(
                f"[{channel}] {username}: Message ignored due to filler/short content ('{message.strip()}')."
            )
            await interaction.followup.send(
                "Message ignored due to filler/short content."
            )
            return

        logger.info(f"[{channel}] {username}: {message}")

        # Get response with reply context (now possibly filled)
        # Prefer interaction.member (guild Member with roles); fall back to user.
        member_or_user = getattr(interaction, "member", None) or interaction.user
        member_roles = discord_helpers.resolve_roles(
            member_or_user, interaction.user
        )
        guild = getattr(interaction, "guild", None)
        response: str = get_response(
            message,
            username,
            replied_to_message_content,
            replied_to_message_author,
            user_id=interaction.user.id,
            roles=member_roles,
            display_name=getattr(interaction.user, "display_name", username),
            guild_id=str(guild.id) if guild is not None else "dm",
            channel_id=str(interaction.channel_id),
        )

        # Send the user's message first
        await interaction.followup.send(f"**{username}:** {message}")

        # Send William's response using chunked messaging
        await send_chunked_message(interaction.channel, f"**William:** {response}")
        logger.info(
            f"Slash command response sent to {username} in {interaction.channel}"
        )

    except discord.errors.Forbidden as e:
        logger.error(f"Permission error in grandpa command: {e}")
        await interaction.followup.send(
            "I don't have permission to perform this action."
        )
    except Exception as e:
        logger.error(f"Error in grandpa command: {e}")
        await interaction.followup.send(
            "Oh my, I seem to have dropped my glasses! Could you try again, dearie?"
        )


@client.tree.command(name="start", description="Start the Minecraft Server")
async def start(interaction: discord.Interaction):
    """
    Slash command to start the Minecraft Server

    Args:
        interaction: The interaction object
    """
    if interaction.channel_id != get_startup()["MinecraftServer_Channel"]:
        await interaction.response.send_message(
            "This command can only be used in the #game-chat channel.", ephemeral=True
        )
        return

    if is_minecraft_server_running():
        await interaction.response.send_message(
            "✅ **Minecraft server is already running!**"
        )
        logger.info(
            f"{interaction.user} tried to start the Minecraft server, but it is already running."
        )
        return

    try:
        await interaction.response.defer()

        result = await start_minecraft_server()

        if isinstance(result, dict) and result["success"]:
            if result.get("method") == "already_running":
                await interaction.followup.send(
                    "✅ **Minecraft server is already running!**"
                )
                logger.info(
                    f"Minecraft server start requested by {interaction.user}, but it was already running."
                )
                return
            message = "🚀 **Starting Minecraft server...**"
            await interaction.followup.send(message)
            logger.info(f"Minecraft server start initiated by {interaction.user}.")
        else:
            error_msg = "❌ **Error starting Minecraft server...**"
            if isinstance(result, dict) and "error" in result:
                error_msg += f"\n{result['error']}"
                logger.error(f"Failed to start Minecraft server: {result.get('error')}")
            await interaction.followup.send(error_msg, ephemeral=True)
            logger.error("Failed to start Minecraft server.")

    except Exception as e:
        logger.error(f"Error executing command: {str(e)}")
        await interaction.followup.send(
            "❌ **Error starting Minecraft server...**", ephemeral=True
        )


# Per-process handle for the random-thoughts background loop so reconnects
# that re-fire on_ready can never stack a second copy.
_RANDOM_THOUGHTS_TASK: asyncio.Task | None = None


@client.event
async def on_ready() -> None:
    global _RANDOM_THOUGHTS_TASK
    logger.info(f"Bot {client.user} is now running!")

    # Sync slash commands
    try:
        synced = await client.tree.sync()
        logger.info(f"Synced {len(synced)} command(s)")
    except Exception as e:
        logger.error(f"Failed to sync commands: {e}")

    # Register every guild in the DB; legacy JSON history imports once
    # under the first guild (sorted for determinism).
    try:
        db.init_db()
        guilds = sorted(client.guilds, key=lambda g: g.id)
        for guild in guilds:
            db.ensure_guild(str(guild.id), name=guild.name)
        if guilds:
            result = db.migrate_legacy_json(str(guilds[0].id))
            if result["messages"] or result["users"]:
                logger.info(f"Legacy JSON migration result: {result}")
    except Exception as e:
        logger.error(f"Guild registration failed: {e}")

    # Random-thoughts scheduler: start exactly once per process (a live task
    # from a previous on_ready, e.g. after a reconnect, is left running).
    if _RANDOM_THOUGHTS_TASK is None or _RANDOM_THOUGHTS_TASK.done():
        cfg = get_startup()
        if cfg["RandomThoughts_Enabled"] and cfg["RandomThoughts_Channels"]:
            _RANDOM_THOUGHTS_TASK = asyncio.create_task(
                random_thoughts.run_forever(
                    client,
                    cfg["RandomThoughts_Channels"],
                    min_minutes=cfg["RandomThoughts_Min_Minutes"],
                    max_minutes=cfg["RandomThoughts_Max_Minutes"],
                )
            )
            logger.info("Random thoughts scheduler started")
        else:
            logger.info("Random thoughts scheduler disabled or has no channels")


@client.event
async def on_guild_join(guild) -> None:
    logger.info(f"Joined guild {guild.id} ({guild.name})")
    try:
        db.ensure_guild(str(guild.id), name=guild.name)
    except Exception as e:
        logger.error(f"Guild registration failed for {guild.id}: {e}")


@client.event
async def on_guild_remove(guild) -> None:
    logger.info(f"Removed from guild {guild.id} ({guild.name}); keeping data.")
    try:
        db.set_guild_active(str(guild.id), False)
    except Exception as e:
        logger.error(f"Guild deactivation failed for {guild.id}: {e}")


@client.event
async def on_message(message: Message) -> None:
    # Threads have their own ID; their parent channel's ID is in parent_id.
    # A thread created in a configured channel qualifies via its parent.
    allowed_channels = get_startup()["PervertedOldMan_Channels"]
    if message.channel.id not in allowed_channels and (
        getattr(message.channel, "parent_id", None) not in allowed_channels
    ):
        return

    if message.author == client.user:
        return

    username: str = str(message.author)
    user_message: str = message.content
    channel: str = str(message.channel)

    replied_to_message_content: str | None = None
    replied_to_message_author: str | None = None

    if message.reference:
        try:
            original_message = await discord_helpers.fetch_message_or_none(
                message.channel, message.reference.message_id
            )
            if original_message is None:
                logger.warning(
                    f"[{channel}] {username} replied to a message, but the original was not found."
                )
                return
            # Skip replies to other users to avoid invoking the model on
            # user-to-user conversations. Only replies to the bot itself
            # fall through to the model.
            if original_message.author != client.user:
                logger.info(
                    f"[{channel}] {username}: Ignored reply to {original_message.author}."
                )
                return

            replied_to_message_content = original_message.content
            replied_to_message_author = str(original_message.author)

            logger.info(
                f"[{channel}] {username}: Replied to {replied_to_message_author}: {replied_to_message_content}"
            )

        except Exception as e:
            logger.error(f"Error fetching replied message: {e}")
            return

    # Shared content gates: ignore prefix, prohibited pair, filler.
    verdict = message_filters.classify(user_message)
    if verdict == "ignore":
        logger.info(f"[{channel}] {username}: Message ignored due to '!ignore' prefix.")
        return
    if verdict == "prohibited":
        await message.channel.send(
            "Sorry, your message cannot contain prohibited words 'gf'/'girlfriend' and 'prodeh'."
        )
        return
    if verdict == "filler":
        logger.info(
            f"[{channel}] {username}: Message ignored due to filler/short content ('{user_message.strip()}')."
        )
        return

    guild = getattr(message, "guild", None)
    logger.info(f"[{channel}] {username}: {user_message}")
    logger.info(f"[{channel}] {username}: Buffering message for debounce.")
    await get_message_buffer().add(
        channel_id=message.channel.id,
        author_id=message.author.id,
        text=user_message,
        username=username,
        user_id=message.author.id,
        roles=discord_helpers.extract_role_names(message.author),
        display_name=getattr(message.author, "display_name", username),
        guild_id=str(guild.id) if guild is not None else "dm",
        channel_id_str=str(message.channel.id),
        target_message=message,
        reply_content=replied_to_message_content,
        reply_author=replied_to_message_author,
    )


@client.event
async def on_error(event: str, *args, **kwargs) -> None:
    logger.error(f"Discord event error in {event}: {sys.exc_info()}")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Perverted Old Man Discord Bot")
    p.add_argument(
        "--no-llm",
        action="store_true",
        help="Run without LLM calls: replies use the offline message "
        "(no Groq; the Clef/Tev router still runs, web tools never execute). "
        "History is still saved locally.",
    )
    p.add_argument(
        "--router",
        choices=["clef", "tev"],
        default=None,
        help="Router backend for tool decisions (default: config.json "
        "'router.backend', currently '%s'). 'tev' uses the local Ollama "
        "daemon instead of Cloudflare clef-flash."
        % responses.ROUTER_CFG.backend,
    )
    return p.parse_args(argv)


def main() -> None:
    args = parse_args()
    if args.no_llm:
        responses.NO_LLM = True
        logger.info("Starting in --no-llm mode: no Groq calls (router still active).")
    if args.router is not None:
        responses.ROUTER_CFG.backend = args.router
        logger.info(f"Router backend overridden to '{args.router}' via CLI flag.")
    logger.info(
        f"Startup: no_llm={responses.NO_LLM} router_backend={responses.ROUTER_CFG.backend}"
    )
    try:
        client.run(token=get_startup()["TOKEN"])
    except discord.errors.LoginFailure:
        logger.error("Failed to login. Please check your Discord token.")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
