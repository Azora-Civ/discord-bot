from citizens.models import Citizen
from libs.exceptions import BadRequestException, BadStateException
from registration.models import Registration, RegistrationStatus


class RegistrationService:
    async def submit_citizen_application(self, registration: Registration) -> Registration:
        registration.in_game_name = registration.in_game_name.strip()
        registration.data["about"] = registration.data.get("about", "").strip()

        if not registration.in_game_name:
            raise BadRequestException("In-game name cannot be empty.")

        if not registration.data.get("duchy_name"):
            raise BadRequestException("Choose a duchy/city preference.")

        existing = await Registration.get_or_none(id=registration.id) if registration.id else None

        if registration.is_for_self and await Citizen.get_or_none(user_id=registration.poster_id):
            raise BadRequestException("You are already a citizen!")

        if await Citizen.get_or_none(in_game_name=registration.in_game_name):
            raise BadRequestException("That in-game name already belongs to a citizen!")

        conflict = (
            await Registration.get_or_none(poster_id=registration.poster_id) if registration.is_for_self else None
        )
        if conflict is not None and conflict.id != registration.id:
            raise BadRequestException("You already have a citizen application!")

        conflict = await Registration.get_or_none(in_game_name=registration.in_game_name)
        if conflict is not None and conflict.id != registration.id:
            raise BadRequestException("That in-game name is already used in another application!")

        if existing is not None and existing.in_game_name != registration.in_game_name:
            registration.data["snitch_hit"] = False

        await registration.save()
        return registration

    async def reject_registration(self, registration: Registration) -> Registration:
        registration.status = RegistrationStatus.REJECTED
        await registration.save()
        return registration

    async def accept_registration(self, registration: Registration, force: bool) -> Citizen | None:
        if registration.status == RegistrationStatus.ACCEPTED:
            return None

        if not registration.data.get("snitch_hit", False) and not force:
            raise BadStateException(
                "Snitch has not yet been hit for this person! Therefore, the in-game "
                f"'{registration.in_game_name}' is unconfirmed."
            )

        if await Citizen.get_or_none(in_game_name=registration.in_game_name):
            raise BadRequestException("That in-game name already belongs to a citizen!")

        if registration.is_for_self and await Citizen.get_or_none(user_id=registration.poster_id):
            raise BadRequestException("You are already a citizen!")

        citizen = Citizen(
            user_id=registration.poster_id if registration.is_for_self else None,
            in_game_name=registration.in_game_name,
            citizenship=registration.citizenship_type,
        )
        await citizen.save()

        recruiter_id = registration.data.get("recruiter_citizen_id")
        if recruiter_id is not None:
            recruiter = await Citizen.get_or_none(id=recruiter_id)
            if recruiter is not None:
                recruiter.recruitments += 1
                await recruiter.save(update_fields=["recruitments"])

        registration.status = RegistrationStatus.ACCEPTED
        await registration.save()
        return citizen

    async def select_recruiter(self, registration: Registration, recruiter: Citizen) -> Citizen:
        if registration.status != RegistrationStatus.PENDING:
            raise BadStateException("Recruiter can only be selected for a pending registration.")

        registration.data["recruiter_citizen_id"] = recruiter.id
        await registration.save(update_fields=["data"])
        return recruiter

    async def hit_registration_snitch(self, ign: str) -> Registration | None:
        registration = await Registration.get_or_none(in_game_name=ign)
        if registration is None:
            return None

        registration.data["snitch_hit"] = True
        await registration.save(update_fields=["data"])
        return registration
