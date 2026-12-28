"""The /config panel: one section at a time, a native picker per setting where Discord has one,
and a button opening a modal for typed values (text, numbers, lists)."""

import discord
from discord import ui

import globals
from libs import settings
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.log_channel import report
from libs.settings import MODAL_KINDS, Action, Kind, Setting

MODAL_MAX_INPUTS = 5
BUTTONS_PER_ROW = 5


class ConfigPanel(ui.LayoutView):
    def __init__(self, section: str | None = None):
        super().__init__(timeout=900)
        names = settings.sections()
        self.section = section if section in names else names[0]

        self.add_item(ui.ActionRow(SectionSelect(names, self.section)))

        container = ui.Container(accent_colour=discord.Colour.blurple())
        container.add_item(ui.TextDisplay(f"## ⚙️ Configuration · {self.section}"))

        section_settings = settings.settings_in(self.section)
        for setting in section_settings:
            if setting.kind in MODAL_KINDS:
                continue
            if setting.kind == Kind.BOOL:
                container.add_item(ui.Section(_heading(setting), accessory=ToggleButton(setting)))
                continue
            container.add_item(ui.TextDisplay(_heading(setting)))
            container.add_item(ui.ActionRow(_setting_select(setting)))

        typed = [setting for setting in section_settings if setting.kind in MODAL_KINDS]
        if typed:
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay("\n".join(_typed_line(setting) for setting in typed)))

        buttons: list[ui.Button] = [
            EditTypedButton(self.section, index, len(typed) > MODAL_MAX_INPUTS)
            for index in range(0, len(typed), MODAL_MAX_INPUTS)
        ]
        buttons += [ActionButton(action) for action in settings.actions_in(self.section)]
        for start in range(0, len(buttons), BUTTONS_PER_ROW):
            container.add_item(ui.ActionRow(*buttons[start:start + BUTTONS_PER_ROW]))

        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        user = interaction.user
        if isinstance(user, discord.Member) and user.guild_permissions.administrator:
            return True
        await interaction.response.send_message("Only admins can change the configuration.", ephemeral=True)
        return False


async def refresh(interaction: discord.Interaction, section: str) -> None:
    await interaction.response.edit_message(view=ConfigPanel(section))


class SectionSelect(ui.Select):
    def __init__(self, names: list[str], current: str):
        super().__init__(
            placeholder="Section",
            options=[discord.SelectOption(label=name, value=name, default=name == current) for name in names],
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if should_process:
                await refresh(interaction, self.values[0])


# ===== Pickers =====
def _setting_select(setting: Setting) -> ui.Item:
    min_values = 0 if setting.optional else 1
    current = setting.value
    placeholder = f"Choose {setting.label.lower()}"

    match setting.kind:
        case Kind.ROLE:
            exists = current is not None and globals.guild.get_role(current) is not None
            select = ui.RoleSelect(
                placeholder=placeholder,
                min_values=min_values,
                default_values=_defaults(current if exists else None, discord.SelectDefaultValueType.role),
            )
        case Kind.ROLE_LIST:
            existing = [role_id for role_id in current or () if globals.guild.get_role(role_id) is not None]
            select = ui.RoleSelect(
                placeholder=placeholder,
                min_values=0,
                max_values=25,
                default_values=[
                    discord.SelectDefaultValue(id=role_id, type=discord.SelectDefaultValueType.role)
                    for role_id in existing[:25]
                ],
            )
        case Kind.USER:
            select = ui.UserSelect(
                placeholder=placeholder,
                min_values=min_values,
                default_values=_defaults(current, discord.SelectDefaultValueType.user),
            )
        case Kind.TEXT_CHANNEL | Kind.FORUM:
            exists = current is not None and globals.bot.get_channel(current) is not None
            channel_types = _channel_types(setting)
            select = ui.ChannelSelect(
                placeholder=placeholder,
                min_values=min_values,
                channel_types=channel_types,
                default_values=_defaults(current if exists else None, discord.SelectDefaultValueType.channel),
            )
        case Kind.FORUM_TAG:
            select = _forum_tag_select(setting, placeholder)
        case _:
            raise ValueError(f"No picker for {setting.kind}")

    async def callback(interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            value = None
            if setting.kind == Kind.ROLE_LIST:
                value = tuple(sorted(role.id for role in select.values)) or None
            elif select.values:
                picked = select.values[0]
                value = int(picked) if isinstance(picked, str) else picked.id
            before = settings.display(setting)
            try:
                await settings.set_value(setting, value)
            except ValueError as error:
                raise BadRequestException(str(error)) from None
            _report_change(interaction, setting, before)
            await refresh(interaction, setting.section)

    select.callback = callback
    return select


def _channel_types(setting: Setting) -> list[discord.ChannelType]:
    if setting.kind == Kind.FORUM:
        return [discord.ChannelType.forum]
    types = [discord.ChannelType.text, discord.ChannelType.news]
    if setting.allow_threads:
        types += [
            discord.ChannelType.public_thread,
            discord.ChannelType.private_thread,
            discord.ChannelType.news_thread,
        ]
    return types


def _defaults(value: int | None, kind: discord.SelectDefaultValueType) -> list[discord.SelectDefaultValue]:
    return [] if value is None else [discord.SelectDefaultValue(id=value, type=kind)]


def _forum_tag_select(setting: Setting, placeholder: str) -> ui.Select:
    forum = globals.bot.get_channel(setting.forum.value) if setting.forum and setting.forum.value else None
    tags = forum.available_tags[:25] if isinstance(forum, discord.ForumChannel) else []

    if not tags:
        reason = "Pick the forum first" if forum is None else "That forum has no tags"
        return ui.Select(
            placeholder=reason,
            disabled=True,
            options=[discord.SelectOption(label=reason, value="none")],
        )

    return ui.Select(
        placeholder=placeholder,
        min_values=0,
        options=[
            discord.SelectOption(
                label=tag.name,
                value=str(tag.id),
                emoji=tag.emoji,
                default=tag.id == setting.value,
            )
            for tag in tags
        ],
    )


def _heading(setting: Setting) -> str:
    text = f"**{setting.label}**"
    # The picker can't pre-select a channel the bot hasn't cached (e.g. an archived thread), so name it here.
    if setting.kind in (Kind.TEXT_CHANNEL, Kind.FORUM) and setting.value is not None:
        if globals.bot.get_channel(setting.value) is None:
            text += f" · currently {settings.display(setting)}"
    if setting.description:
        text += f"\n-# {setting.description}"
    return text


def _typed_line(setting: Setting) -> str:
    line = f"**{setting.label}:** {settings.display(setting)}"
    if setting.description:
        line += f"\n-# {setting.description}"
    return line


# ===== On/off =====
class ToggleButton(ui.Button):
    def __init__(self, setting: Setting):
        style = discord.ButtonStyle.success if setting.value else discord.ButtonStyle.secondary
        super().__init__(label=settings.display(setting), style=style)
        self.setting = setting

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            before = settings.display(self.setting)
            await settings.set_value(self.setting, not self.setting.value)
            _report_change(interaction, self.setting, before)
            await refresh(interaction, self.setting.section)


# ===== Typed values (modal) =====
class EditTypedButton(ui.Button):
    def __init__(self, section: str, start: int, numbered: bool):
        label = "Edit values" if not numbered else f"Edit values ({start // MODAL_MAX_INPUTS + 1})"
        super().__init__(label=label, emoji="✏️", style=discord.ButtonStyle.primary)
        self.section = section
        self.start = start

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            typed = [s for s in settings.settings_in(self.section) if s.kind in MODAL_KINDS]
            await interaction.response.send_modal(
                TypedSettingsModal(self.section, typed[self.start:self.start + MODAL_MAX_INPUTS])
            )


class TypedSettingsModal(ui.Modal):
    def __init__(self, section: str, typed: list[Setting]):
        super().__init__(title=f"{section} settings"[:45])
        self.section = section
        self.inputs: list[tuple[Setting, ui.TextInput]] = []

        for setting in typed:
            text_input = ui.TextInput(
                label=setting.label[:45],
                default=_raw(setting),
                placeholder=(setting.description or None) and setting.description[:100],
                required=not setting.optional,
                style=discord.TextStyle.short,
                max_length=400,
            )
            self.inputs.append((setting, text_input))
            self.add_item(text_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            parsed, errors = [], []
            for setting, text_input in self.inputs:
                try:
                    value = settings.parse(setting, text_input.value)
                    if value is None and not setting.optional:
                        raise ValueError(f"{setting.label} cannot be empty.")
                    if value is not None and setting.normalize is not None:
                        value = setting.normalize(value)
                    parsed.append((setting, value))
                except ValueError as error:
                    errors.append(str(error))

            if errors:
                raise BadRequestException("Nothing was saved.\n" + "\n".join(f"- {error}" for error in errors))

            for setting, value in parsed:
                before = settings.display(setting)
                await settings.set_value(setting, value)
                _report_change(interaction, setting, before)
            await refresh(interaction, self.section)


def _report_change(interaction: discord.Interaction, setting: Setting, before: str) -> None:
    after = settings.display(setting)
    if after != before:
        report(
            "Setting changed",
            f"**{setting.section} · {setting.label}**: {before} → {after}",
            actor=interaction.user,
        )


def _raw(setting: Setting) -> str:
    value = setting.value
    if value is None:
        return ""
    if setting.kind == Kind.INT_LIST:
        return ", ".join(str(number) for number in value)
    return str(value)


# ===== Actions =====
class ActionButton(ui.Button):
    def __init__(self, action: Action):
        super().__init__(label=action.label, emoji=action.emoji, style=action.style)
        self.action = action

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if should_process:
                await self.action.callback(interaction)
