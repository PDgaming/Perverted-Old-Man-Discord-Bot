# Discord bot

This is the Discord layer. Code lives in `src/main.py`.

## Setup

The bot runs with `commands.Bot(command_prefix="/")` and the `message_content` intent. That intent has to be enabled in the Discord Developer Portal too, or the bot sees nothing.

It reads `DISCORD_TOKEN` from `config/.env` and exits if it is missing. Slash commands sync on `on_ready`, so `/grandpa` and `/start` show up after a restart.

Run it from the repo root with `python -m src.main`.

Logs go to stdout and `logs/bot.log`.

## How William listens

`on_message` only cares about configured channels, `PERVERTED_OLD_MAN_CHANNEL_IDS` (legacy `PERVERTED_OLD_MAN_CHANNEL_ID` is also accepted). Everything else is ignored. Messages from the bot itself are ignored. Threads whose parent channel is configured also qualify; the reply for a thread message is sent into the thread. If the bot lacks permission to send in that thread, the message is still processed but the reply send fails with a logged permission error.

Qualifying channel messages are debounced per `(channel, author)` before one LLM turn is sent. Each surviving message resets the timer (default 3 seconds, `message_batch_delay_seconds` in `config/config.json`). When the window expires, survivor texts are joined with a blank line and sent once through the normal `send_message`/`get_response` path. `!ignore`, filler, reply-to-other-user, and missing replied-to-bot message cases are handled per message as before and do not enter the batch. Prohibited-word refusals are still sent immediately for that message. If a batch contains reply context, the first surviving reply context is used.

Different users and different channels never share a batch. `/grandpa` remains immediate and is not debounced. If the first surviving message in a batch starts with `?`, the combined batch is treated as a private reply and the `?` is stripped by the normal send path.

If a message is a reply to William, the bot fetches the original message and passes its text and author to the LLM. That is how William follows reply threads. Deleted originals just log a warning.

## Slash commands

`/grandpa` takes a message string and works from any channel. It defers the reply, runs the same LLM path as normal chat, echoes the user's line, then sends William's answer. Errors get a "dropped my glasses" fallback.

`/start` is documented separately in [server](server.md). It only runs in the game chat channel.

## Message sending

`send_message` wraps the LLM turn in the stock `channel.typing()` indicator, then sends the answer as normal text via `send_chunked_message`.

`send_chunked_message` splits William's reply on periods, question marks, and newlines, then sends each piece as its own Discord message. That is why he talks in bursts instead of paragraphs. Empty replies get an "I don't have a response for that" fallback.

Starting a channel message with `?` sends the reply by DM instead of in channel. The `?` itself is stripped before the LLM sees it. For debounced channel batches, a leading `?` on the first surviving message makes the whole flushed batch private.

## Filters

A few inputs never reach the model.

`!ignore` at the start skips the LLM entirely. In the channel it stays silent. Through `/grandpa` it replies that the message was ignored.

Messages with both `gf` (or `girlfriend`, fuzzy matched) and `prodeh` are blocked with a short refusal.

Filler gets skipped. Things like "umm", "uh", "hmm", "ok", "lol", "lmao", "brb", "idk", "?", "...". In channel these are silently ignored. Through `/grandpa` they get a short notice.

## What gets passed to the LLM

Every call sends the message text, username, Discord user ID, roles, display name, plus reply context if there is any. User ID and roles feed the memory store, so William can tell people apart even when usernames change.
