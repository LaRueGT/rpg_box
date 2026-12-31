"""Camp menu shown over the shared matte layout."""

from direct.showbase.MessengerGlobal import messenger

from protocol.requests import Rest
from ui.pages.matte_menu_page import MatteMenu


CAMP_ART = "assets/scenes/stone_doorway.png"
MINUTE = 60
HOUR = 60 * MINUTE


def _duration_text(seconds):
    hours, remainder = divmod(seconds, HOUR)
    minutes = remainder // MINUTE
    parts = []
    if hours:
        parts.append(f"{hours} hour{'' if hours == 1 else 's'}")
    if minutes or not hours:
        parts.append(f"{minutes} minute{'' if minutes == 1 else 's'}")
    return " and ".join(parts)


class CampPage(MatteMenu):
    """Offer the camp actions and show the outcome of resting."""

    def __init__(self, base, ui, client, selected_member_index=0):
        text = "The party makes camp."
        camp = client.state.camp
        if camp is not None and camp.safe:
            text += " This is a safe place to rest."
        super().__init__(
            base, ui, client, scene={"pages": [{"art": CAMP_ART, "text": text}]}
        )
        self.selected_member_index = selected_member_index

    def advance(self):
        pass

    def _show_page(self):
        super()._show_page()
        self.prompt["text"] = ""
        self.buttons.clear_items()
        self._add_button("Save", self._save)
        self._add_button("View", self._view_member)
        self._add_button("Rest", self._rest)
        self._add_button("Exit", self.handle_back)

    def _save(self):
        # Placeholder until adventures can be saved.
        self._set_story("Saving the adventure is not available yet.")

    def _rest(self):
        response = self.client.send(Rest())
        if not response.accepted:
            return
        result = response.outcome
        if result.encounter_started is not None:
            messenger.send("encounter_started", [result.encounter_started])
            return
        self._refresh_party_panel()
        self.status_label["text"] = self._status_text()
        outcome = (
            "The party's wounds have healed."
            if result.healed > 0
            else "Everyone is in full health."
        )
        self._set_story(
            f"The party rests for {_duration_text(result.rest_seconds)}. {outcome}"
        )

    def handle_back(self):
        messenger.send("camp_done")
