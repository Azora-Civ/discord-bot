from libs.settings import Kind, Setting

SECTION = "Registration"

FORUM = Setting(
    key="registration.forum_id",
    section=SECTION,
    label="Applications forum",
    kind=Kind.FORUM,
    description="Each application gets a thread here.",
    env=("REGISTRATION_FORUM_ID",),
)


def _tag(key: str, label: str, env: tuple[str, ...]) -> Setting:
    return Setting(key=key, section=SECTION, label=label, kind=Kind.FORUM_TAG, env=env, forum=FORUM)


PENDING_TAG = _tag("registration.pending_tag_id", "Pending tag", ("REGISTRATION_PENDING_TAG_ID",))
ACCEPTED_TAG = _tag("registration.accepted_tag_id", "Accepted tag", ("REGISTRATION_ACCEPTED_TAG_ID",))
REJECTED_TAG = _tag("registration.rejected_tag_id", "Rejected tag", ("REGISTRATION_REJECTED_TAG_ID",))
CITIZEN_TAG = _tag(
    "registration.citizen_tag_id",
    "Azorian application tag",
    ("REGISTRATION_CITIZEN_TAG_ID", "REGISTRATION_PRIMARY_TAG_ID"),
)
RESIDENCY_TAG = _tag("registration.residency_tag_id", "Residency application tag", ("REGISTRATION_RESIDENCY_TAG_ID",))

REVIEWER_ROLES = Setting(
    key="registration.reviewer_role_ids",
    section=SECTION,
    label="Registration reviewer roles",
    kind=Kind.ROLE_LIST,
    description="Can approve, reject and edit registrations, like the citizen mod role, but are not pinged.",
)

UPDATES_CHANNEL = Setting(
    key="registration.recruiting_updates_channel_id",
    section=SECTION,
    label="Recruiting updates channel",
    kind=Kind.TEXT_CHANNEL,
    description="The monthly recruiting leaderboard is posted here. Can be a thread.",
    allow_threads=True,
)

# Keys match what /registration set-snitch used to store.
SNITCH_NAME = Setting(
    key="registration.snitch_name",
    section=SECTION,
    label="Snitch name",
    kind=Kind.TEXT,
    description="Applicants verify by walking past this snitch.",
)
SNITCH_GROUP = Setting(
    key="registration.snitch_group",
    section=SECTION,
    label="Snitch group",
    kind=Kind.TEXT,
)
