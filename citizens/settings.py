from libs.settings import Kind, Setting

SECTION = "Citizens"

MOD_ROLE = Setting(
    key="citizens.mod_role_id",
    section=SECTION,
    label="Citizen mod role",
    kind=Kind.ROLE,
    description="Can approve registrations and manage citizens. Admins always can.",
    env=("CITIZEN_MOD_ROLE_ID",),
)
MEMBER_ROLE = Setting(
    key="citizens.member_role_id",
    section=SECTION,
    label="Member role",
    kind=Kind.ROLE,
    description="Given to every registered citizen and resident.",
    env=("REGISTRATION_MEMBER_ROLE_ID",),
)
RESIDENT_ROLE = Setting(
    key="citizens.resident_role_id",
    section=SECTION,
    label="Resident role",
    kind=Kind.ROLE,
    env=("REGISTRATION_RESIDENT_ROLE_ID",),
)
CITIZEN_ROLE = Setting(
    key="citizens.citizen_role_id",
    section=SECTION,
    label="Azorian role",
    kind=Kind.ROLE,
    description="Primary Azorians get this role too.",
    env=("REGISTRATION_CITIZEN_ROLE_ID",),
)
PRIMARY_CITIZEN_ROLE = Setting(
    key="citizens.primary_citizen_role_id",
    section=SECTION,
    label="Primary Azorian role",
    kind=Kind.ROLE,
    env=("REGISTRATION_PRIMARY_CITIZEN_ROLE_ID",),
)
LEGACY_SECONDARY_ROLE = Setting(
    key="citizens.legacy_secondary_role_id",
    section=SECTION,
    label="Old secondary citizen role",
    kind=Kind.ROLE,
    description="No longer given out; removed from members when their roles sync. Clear once it's gone.",
    env=("REGISTRATION_SECONDARY_CITIZEN_ROLE_ID",),
)

PROMOTION_ACTIVE_DAYS = Setting(
    key="citizens.decay.promotion_active_days",
    section=SECTION,
    label="Promotion: active days",
    kind=Kind.INT,
    description="Azorian -> Primary Azorian after being seen on this many days...",
    default=4,
    minimum=1,
)
PROMOTION_WINDOW_DAYS = Setting(
    key="citizens.decay.promotion_window_days",
    section=SECTION,
    label="Promotion: window in days",
    kind=Kind.INT,
    description="...within this many days.",
    default=14,
    minimum=1,
)
PRIMARY_INACTIVE_DAYS = Setting(
    key="citizens.decay.primary_inactive_days",
    section=SECTION,
    label="Primary demotion: days offline",
    kind=Kind.INT,
    description="Primary Azorian -> Azorian after this long unseen.",
    default=30,
    minimum=1,
)
CITIZEN_INACTIVE_DAYS = Setting(
    key="citizens.decay.citizen_inactive_days",
    section=SECTION,
    label="Azorian demotion: days offline",
    kind=Kind.INT,
    description="Azorian -> Resident after this long unseen.",
    default=365,
    minimum=1,
)
