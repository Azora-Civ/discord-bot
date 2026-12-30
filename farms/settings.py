from libs.settings import Kind, Setting

SECTION = "Farms"

# Keys match what the old /farms commands stored. The mod roles reuse the key of the former single role.
MOD_ROLES = Setting(
    key="farms.mod_role_id",
    section=SECTION,
    label="Farmers mod roles",
    kind=Kind.ROLE_LIST,
    description="Can create, edit and delete farms. Admins always can.",
)
UPDATES_CHANNEL = Setting(
    key="farms.updates_channel_id",
    section=SECTION,
    label="Updates channel",
    kind=Kind.TEXT_CHANNEL,
    description="Monthly leaderboard and farming milestones are posted here. Can be a thread.",
    allow_threads=True,
)
MILESTONES = Setting(
    key="farms.milestones",
    section=SECTION,
    label="Milestones",
    kind=Kind.INT_LIST,
    description="Total finished farms that earn a shout-out. 1 is always included.",
    default=(1, 25, 100, 250, 500, 1000, 2500, 5000, 10000),
    minimum=1,
    normalize=lambda values: tuple(sorted({1, *values})),
)
COMPACT_PANEL = Setting(
    key="farms.compact_panel",
    section=SECTION,
    label="Compact farms panel",
    kind=Kind.BOOL,
    description="Group the live farms panel by location, one line per material. Shows within a minute.",
    default=False,
)
