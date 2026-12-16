from libs.settings import Kind, Setting

KIRA_USER = Setting(
    key="general.kira_user_id",
    section="General",
    label="Kira bot",
    kind=Kind.USER,
    description="The bot that relays in-game snitch and farm messages.",
    default=952325487663939645,
    env=("KIRA_USER_ID",),
)
LOG_CHANNEL = Setting(
    key="general.log_channel_id",
    section="General",
    label="Logs channel",
    kind=Kind.TEXT_CHANNEL,
    description="Where the bot reports mod actions, automatic changes, warnings and errors. Leave empty to turn off.",
    allow_threads=True,
)
